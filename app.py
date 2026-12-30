"""MyWhoosh FTP Builder. Uruchomienie: streamlit run app.py"""

import io
import zipfile
from datetime import date, timezone

import pandas as pd
import streamlit as st

import analysis
import charts
import storage
from generate_workouts import DEFAULT_FTP, build_plan, workout_xml

DEFAULT_WEIGHT = 91.0
RAMP_TEST = "W4D3_RampTest"

CSS = """
<style>
.stApp { background: #0E1117; }
.block-container { max-width: 1240px; padding-top: 3.5rem; }
h1, h2, h3 { letter-spacing: -0.02em; }
.hero h1 { font-size: 2.3rem; font-weight: 800; padding: 0; }
.hero h1 span { color: #FC4C02; }
.hero p { color: #9AA4AF; margin: 0; }

[data-testid="stMetric"] {
    background: #161B22; border: 1px solid #262D36; border-left: 3px solid #39FF14;
    border-radius: 16px; padding: 14px 18px; transition: border-color .15s, box-shadow .15s;
}
[data-testid="stMetric"]:hover { border-color: #39FF14; box-shadow: 0 0 18px rgba(57,255,20,.14); }
[data-testid="stMetricLabel"] { color: #9AA4AF; }
[data-testid="stMetricValue"] { font-size: 1.7rem; font-weight: 700; }

[class*="st-key-card"] {
    background: #161B22; border: 1px solid #262D36; border-top: 3px solid #FC4C02;
    border-radius: 18px; padding: 20px 22px;
}
.stPlotlyChart { border-radius: 14px; overflow: hidden; }

.stButton button, .stDownloadButton button, .stFormSubmitButton button {
    border-radius: 12px; font-weight: 600;
}
.stTabs [data-baseweb="tab"], .stTabs [role="tab"] { font-weight: 600; padding: 10px 14px; }

.verdict { border-radius: 14px; padding: 14px 18px; background: #0E1117; border: 1px solid; }
.verdict b { font-size: 1.1rem; }
.verdict.good { border-color: #39FF14; }
.verdict.warn { border-color: #FBB315; }
.verdict.bad { border-color: #DC3C3D; }
</style>
"""


@st.cache_data(show_spinner=False)
def plan_zip(ftp):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for week, workouts in build_plan(ftp).items():
            for name, description, steps in workouts:
                archive.writestr(f"Tydzien_{week}/{name}.zwo", workout_xml(name, description, steps))
    return buffer.getvalue()


@st.cache_data(show_spinner="Czytam plik .fit…", max_entries=10)
def load_fit(data):
    return analysis.read_fit(data)


def save_profile():
    storage.save_settings(ftp=st.session_state.ftp, weight=st.session_state.weight)


def set_ftp(value):
    st.session_state.ftp = value
    save_profile()


def show_chart(fig, key):
    st.plotly_chart(fig, width="stretch", theme=None, config=charts.CONFIG, key=key)


def number(value, unit="", digits=0):
    if value is None or pd.isna(value):
        return "–"
    return f"{value:.{digits}f} {unit}".strip().replace(".", ",")


def metrics(items):
    for column, (label, value, hint) in zip(st.columns(len(items)), items):
        column.metric(label, value, help=hint)


def planner_tab():
    left, right, ratio = st.columns(3, vertical_alignment="bottom")
    left.number_input("FTP (W)", 80, 500, step=1, key="ftp", on_change=save_profile)
    right.number_input("Waga (kg)", 35.0, 200.0, step=0.1, format="%.1f", key="weight",
                       on_change=save_profile)
    ftp, weight = st.session_state.ftp, st.session_state.weight
    ratio.metric("Moc względna", number(ftp / weight, "W/kg", 2))

    plan = build_plan(ftp)
    with st.container(key="card_planner"):
        week = st.segmented_control("Tydzień", list(plan), default=1, required=True,
                                    format_func=lambda w: f"Tydzień {w}")
        workouts = {name: (description, nodes) for name, description, nodes in plan[week]}
        name = st.segmented_control("Trening", list(workouts), default=next(iter(workouts)),
                                    required=True, key=f"workout_{week}",
                                    format_func=lambda n: n.replace("_", " "))
        description, nodes = workouts[name]
        steps = analysis.expand_steps(nodes)
        power = analysis.planned_power(steps, ftp)
        np_watts = analysis.normalized_power(power)

        st.subheader(name.replace("_", " "))
        st.write(description)
        tss_hint = None
        if name == RAMP_TEST:
            tss_hint = "Dla pełnego pliku. W praktyce test kończysz wcześniej, przy odmowie."
        metrics([
            ("Czas", analysis.clock(len(power)), None),
            ("Średnia moc", number(power.mean(), "W"), None),
            ("NP", number(np_watts, "W"), "Moc znormalizowana"),
            ("TSS", number(analysis.training_stress(np_watts, len(power), ftp)), tss_hint),
        ])
        show_chart(charts.workout_chart(steps, ftp), "planner_chart")

        with st.expander("Kroki treningu"):
            st.dataframe(pd.DataFrame([{
                "Start": analysis.clock(s.start), "Czas": analysis.clock(s.duration),
                "Opis": s.message,
            } for s in steps]), hide_index=True, width="stretch")

        one, whole = st.columns(2)
        one.download_button("Generuj i pobierz ten trening (.zwo)", workout_xml(name, description, nodes),
                            f"{name}.zwo", "application/xml", type="primary", width="stretch",
                            icon=":material/download:", on_click="ignore")
        whole.download_button("Generuj i pobierz cały plan (.zip)", plan_zip(ftp),
                              f"Plan_FTP_{ftp}W.zip", "application/zip", width="stretch",
                              icon=":material/folder_zip:", on_click="ignore")


def verdict(score):
    if score >= 90:
        kind, icon, text = "good", "✓", "Trening zgodny z planem"
    elif score >= 75:
        kind, icon, text = "warn", "!", "Trening częściowo zgodny z planem"
    else:
        kind, icon, text = "bad", "✕", "Trening niezgodny z planem"
    st.html(f'<div class="verdict {kind}"><b>{icon} {text}: {score:.0f}%</b></div>')


def ramp_result(ride, ftp):
    best = analysis.best_average(ride["power"], 60)
    if best is None:
        st.warning("Jazda jest krótsza niż minuta, nie da się policzyć wyniku testu.")
        return
    new_ftp = round(0.75 * best)
    st.html(f'<div class="verdict good"><b>Wynik testu: FTP {new_ftp} W</b><br>'
            f"Najlepsza minuta {best:.0f} W × 0,75. Obecne FTP: {ftp} W.</div>")
    if new_ftp != ftp and 80 <= new_ftp <= 500:
        st.button(f"Ustaw FTP {new_ftp} W", on_click=set_ftp, args=(new_ftp,))


def verification_tab():
    ftp = st.session_state.ftp
    workouts = {name: nodes for items in build_plan(ftp).values() for name, _, nodes in items}
    with st.container(key="card_upload"):
        left, right = st.columns([3, 2])
        upload = left.file_uploader("Plik .fit z jazdy", type=["fit"])
        name = right.selectbox("Porównaj z treningiem", list(workouts),
                               format_func=lambda n: n.replace("_", " "))
        if upload is None:
            st.info("Wgraj plik .fit, a zobaczysz wykres i statystyki. Plik nie opuszcza tego komputera.")
            return
        try:
            ride, start = load_fit(upload.getvalue())
        except ValueError as error:
            st.error(str(error))
            return

        steps = analysis.expand_steps(workouts[name])
        target = analysis.planned_power(steps, ftp)
        shift = right.number_input(
            "Przesunięcie planu (s)", -300, 900, analysis.best_shift(ride["power"], target), step=5,
            key=f"shift_{name}_{upload.file_id}_{ftp}",
            help="Ile sekund po starcie zapisu zaczął się trening. Dobierane automatycznie.")

    stats = analysis.summarize(ride, ftp)
    aligned = analysis.align(ride, len(target), shift)
    table, score = analysis.evaluate(steps, aligned, ftp)
    local_start = start.tz_localize("UTC").to_pydatetime().astimezone()

    with st.container(key="card_result"):
        st.subheader(f"Jazda z {local_start:%d.%m.%Y, %H:%M}")
        metrics([
            ("Średnia moc", number(stats["avg_power"], "W"), None),
            ("NP", number(stats["np"], "W"), f"Moc znormalizowana, IF {number(stats['intensity'], digits=2)}"),
            ("TSS", number(stats["tss"]), f"Liczone dla FTP {ftp} W"),
            ("Średnie tętno", number(stats["avg_hr"], "bpm"), None),
            ("Kadencja", number(stats["avg_cadence"], "RPM"), "Średnia bez momentów bez pedałowania"),
        ])
        if name == RAMP_TEST:
            # Test kończy się odmową, więc procent wykonania planu nic by nie mówił.
            score = None
            ramp_result(ride, ftp)
        else:
            verdict(score)
        show_chart(charts.comparison_chart(target, analysis.planned_cadence(steps), aligned), "fit_chart")
        with st.expander("Zgodność krok po kroku"):
            st.caption("Średnia moc kroku do ±5% od zadanej daje 100%, od ±20% daje 0%. "
                       "Wynik łączny jest ważony pracą zaplanowaną w kroku.")
            st.dataframe(table, hide_index=True, width="stretch")

        if st.button("Zapisz w historii", type="primary", icon=":material/save:"):
            storage.save_session(
                start=start.replace(microsecond=0).isoformat(), workout=name, ftp=ftp, compliance=score,
                **{k: stats[k] for k in ("duration_s", "avg_power", "np", "tss", "avg_hr", "avg_cadence")})
            st.success("Zapisano. Sesja jest w zakładce Progres i waga.")


def add_weight():
    day, weight = st.session_state.log_date.isoformat(), st.session_state.log_weight
    storage.save_weight(day, weight, st.session_state.log_ftp)
    if day == storage.load_weights()["date"].iloc[-1]:  # najnowszy wpis aktualizuje profil
        st.session_state.weight = weight
        save_profile()


def selectable_table(table, ids, key, delete):
    """Tabela z zaznaczaniem wierszy i przyciskiem usuwania zaznaczonych."""
    # Klucz zależny od zawartości czyści zaznaczenie po każdej zmianie danych.
    event = st.dataframe(table, hide_index=True, width="stretch", on_select="rerun", placeholder="–",
                         selection_mode="multi-row", key=f"{key}_{hash(tuple(ids))}")
    rows = event.selection.rows
    if rows and st.button(f"Usuń zaznaczone ({len(rows)})", key=f"{key}_delete",
                          icon=":material/delete:"):
        delete([ids[i] for i in rows])
        st.rerun()


def progress_tab():
    with st.container(key="card_weight"):
        st.subheader("Dziennik wagi")
        with st.form("weight_form", border=False):
            columns = st.columns(4, vertical_alignment="bottom")
            columns[0].date_input("Data", date.today(), max_value=date.today(), format="DD.MM.YYYY",
                                  key="log_date")
            columns[1].number_input("Waga (kg)", 35.0, 200.0, st.session_state.weight, step=0.1,
                                    format="%.1f", key="log_weight")
            columns[2].number_input("FTP w tym dniu (W)", 80, 500, st.session_state.ftp, key="log_ftp")
            columns[3].form_submit_button("Dodaj wpis", type="primary", width="stretch",
                                          on_click=add_weight)
        weights = storage.load_weights()
        if weights.empty:
            st.info("Dodaj pierwszy wpis, a pojawi się wykres wagi i W/kg.")
        else:
            weights["wkg"] = weights["ftp"] / weights["weight"]
            first, last = weights.iloc[0], weights.iloc[-1]
            left, right = st.columns(2)
            for column, field, label, unit, color, digits, better in (
                (left, "weight", "Waga", "kg", charts.AQUA, 1, "off"),
                (right, "wkg", "Moc względna", "W/kg", charts.ORANGE, 2, "normal"),
            ):
                with column:
                    change = round(last[field] - first[field], digits)
                    delta = None
                    if len(weights) > 1:
                        delta = f"{change:+.{digits}f}".replace(".", ",") + " od pierwszego wpisu"
                    st.metric(label, number(last[field], unit, digits), delta, delta_color=better)
                    show_chart(charts.trend_chart(weights["date"], weights[field], unit, color, digits),
                               f"trend_{field}")
            newest = weights.iloc[::-1]
            with st.expander("Wpisy"):
                selectable_table(pd.DataFrame({
                    "Data": pd.to_datetime(newest["date"]).dt.strftime("%d.%m.%Y"),
                    "Waga (kg)": newest["weight"], "FTP (W)": newest["ftp"].round().astype(int),
                    "W/kg": newest["wkg"].round(2),
                }), list(newest["date"]), "weights", storage.delete_weights)

    with st.container(key="card_history"):
        st.subheader("Historia sesji")
        sessions = storage.load_sessions()
        if sessions.empty:
            st.info("Historia jest pusta. Sprawdź jazdę w zakładce Weryfikacja treningu i ją zapisz.")
            return
        local = [pd.Timestamp(s).to_pydatetime().replace(tzinfo=timezone.utc).astimezone()
                 for s in sessions["start"]]
        metrics([
            ("Sesje", str(len(sessions)), None),
            ("Łączny czas", number(sessions["duration_s"].sum() / 3600, "h", 1), None),
            ("Łączny TSS", number(sessions["tss"].sum()), None),
            ("Średnia zgodność", number(sessions["compliance"].mean(), "%"), "Bez Ramp Testu"),
        ])
        st.markdown("**TSS w tygodniu** (tydzień od poniedziałku)")
        days = pd.Series(pd.to_datetime([moment.date() for moment in local]))
        mondays = days - pd.to_timedelta(days.dt.day_of_week, unit="D")
        weekly = sessions["tss"].groupby(mondays).sum()
        # Tygodnie bez jazdy też są na osi, żeby przerwy były widoczne.
        weekly = weekly.reindex(pd.date_range(weekly.index.min(), weekly.index.max(), freq="7D"),
                                fill_value=0).tail(12)
        show_chart(charts.weekly_tss_chart(weekly.index.strftime("%d.%m.%y"), weekly.to_numpy()),
                   "weekly_tss")
        selectable_table(pd.DataFrame({
            "Data": [f"{moment:%d.%m.%Y %H:%M}" for moment in local],
            "Trening": sessions["workout"].str.replace("_", " "),
            "Czas": sessions["duration_s"].map(analysis.clock),
            "Śr. moc (W)": sessions["avg_power"].round(), "NP (W)": sessions["np"].round(),
            "TSS": sessions["tss"].round(), "Tętno": sessions["avg_hr"].astype(float).round(),
            "Kadencja": sessions["avg_cadence"].astype(float).round(),
            "Zgodność (%)": sessions["compliance"].astype(float).round(),
        }), list(sessions["start"]), "sessions", storage.delete_sessions)


def main():
    st.set_page_config(page_title="MyWhoosh FTP Builder", page_icon="🚴", layout="wide")
    st.html(CSS)
    if "ftp" not in st.session_state:
        saved = storage.load_settings()
        st.session_state.ftp = int(saved.get("ftp", DEFAULT_FTP))
        st.session_state.weight = float(saved.get("weight", DEFAULT_WEIGHT))

    st.html('<div class="hero"><h1>MyWhoosh <span>FTP Builder</span></h1>'
            "<p>Plan, kontrola i progres treningów na trenażerze</p></div>")
    planner, verification, progress = st.tabs(
        ["Planer i generator .zwo", "Weryfikacja treningu (.fit)", "Progres i waga"])
    with planner:
        planner_tab()
    with verification:
        verification_tab()
    with progress:
        progress_tab()


main()
