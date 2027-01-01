"""MyWhoosh FTP Builder. Uruchomienie: streamlit run app.py"""

import importlib
import io
import zipfile
from datetime import date, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

import analysis
import charts
import generate_workouts
import storage


def reload_changed_modules():
    """Wczytuje ponownie moduły zmienione na dysku od ostatniego importu.

    Streamlit Cloud podmienia pliki bez restartu serwera: nowy app.py potrafi wtedy
    trafić na starą wersję modułu w pamięci (AttributeError po wdrożeniu).
    """
    for module in (generate_workouts, analysis, charts, storage):
        modified = Path(module.__file__).stat().st_mtime_ns
        if getattr(module, "loaded_version", None) != modified:
            importlib.reload(module)
            module.loaded_version = modified


reload_changed_modules()
from generate_workouts import (  # noqa: E402
    DEFAULT_FTP, FTP_FORECAST, RACE_DATE, RACE_NAME, WEEKS, build_plan, week_for, workout_xml,
)

DEFAULT_WEIGHT = 91.0
FREE_RIDE = "Jazda spoza planu"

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


@st.cache_data(show_spinner="Wczytuję jazdę…", max_entries=20)
def load_ride(start):
    return analysis.read_fit(storage.load_file(start))[0]


def delete_rides(starts):
    storage.delete_sessions(starts)
    load_ride.clear()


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
        left = (RACE_DATE - date.today()).days
        if left > 0:
            st.caption(f"Cel: {RACE_NAME}, {RACE_DATE:%d.%m.%Y}. Dni do startu: {left}.")
        weeks = list(plan)
        week = st.selectbox(
            "Tydzień", weeks, weeks.index(week_for(date.today())),
            format_func=lambda w: f"Tydzień {w} · {WEEKS[w][0]:%d.%m}–{WEEKS[w][1]:%d.%m} · {WEEKS[w][2]}")
        if WEEKS[week][3]:
            st.info(WEEKS[week][3])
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
        if is_ramp_test(name):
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


def ramp_result(ride):
    ftp = st.session_state.ftp
    best = analysis.best_average(ride["power"], 60)
    if best is None:
        st.warning("Jazda jest krótsza niż minuta, nie da się policzyć wyniku testu.")
        return
    new_ftp = round(analysis.RAMP_FACTOR * best)
    st.html(f'<div class="verdict good"><b>Wynik testu: FTP {new_ftp} W</b><br>'
            f"Najlepsza minuta {best:.0f} W × 0,75. Obecne FTP: {ftp} W.</div>")
    if new_ftp != ftp and 80 <= new_ftp <= 500:
        st.button(f"Ustaw FTP {new_ftp} W", on_click=set_ftp, args=(new_ftp,))


def is_ramp_test(name):
    return name.endswith("RampTest")


def plan_steps(ftp):
    return {name: analysis.expand_steps(nodes)
            for items in build_plan(ftp).values() for name, _, nodes in items}


def local_time(start):
    """Zapisany start (UTC, ISO) jako czas lokalny."""
    return pd.Timestamp(start).to_pydatetime().replace(tzinfo=timezone.utc).astimezone()


def session_row(start, ride, workout, ftp, shift):
    """Wiersz historii z aktualnymi statystykami i zgodnością z wybranym treningiem."""
    stats = analysis.summarize(ride, ftp)
    compliance = None  # w Ramp Teście i poza planem procent wykonania nic nie mówi
    if workout != FREE_RIDE and not is_ramp_test(workout):
        steps = plan_steps(ftp)[workout]
        seconds = steps[-1].start + steps[-1].duration
        compliance = analysis.evaluate(steps, analysis.align(ride, seconds, shift), ftp)[1]
    return {"start": start, "workout": workout, "ftp": ftp, "compliance": compliance,
            **{k: stats[k] for k in ("duration_s", "avg_power", "np", "tss", "avg_hr", "avg_cadence")}}


def recognize(ride, day, ftp):
    """Dopasowuje jazdę do planu, zaczynając od tygodni najbliższych jej dacie."""
    workouts = plan_steps(ftp)
    planned = week_for(day)
    if not WEEKS[planned][0] <= day <= WEEKS[planned][1]:
        # Poza planem zwykła jazda bywa przypadkiem podobna do treningu; test jest jednoznaczny.
        workouts = {n: steps for n, steps in workouts.items() if is_ramp_test(n)}
    names = sorted(workouts, key=lambda n: abs(int(n[1:n.index("D")]) - planned))
    return analysis.match_workout(ride, {n: workouts[n] for n in names}, ftp,
                                  {n for n in names if is_ramp_test(n)})


def import_files(uploads):
    """Zapisuje wgrane pliki w bazie. Zwraca (liczba nowych, liczba znanych, błędy)."""
    ftp = st.session_state.ftp
    sessions = storage.load_sessions()
    added, known, errors, newest = 0, 0, [], None
    progress = st.progress(0.0, "Zapisuję jazdy…")
    for i, upload in enumerate(uploads):
        progress.progress(i / len(uploads), f"Zapisuję {i + 1} z {len(uploads)}…")
        data = upload.getvalue()
        try:
            ride, moment = load_fit(data)
        except ValueError as error:
            errors.append(f"{upload.name}: {error}")
            continue
        start = moment.replace(microsecond=0).isoformat()
        if start in set(storage.load_rides()["start"]):
            known += 1  # nie nadpisujemy treningu wybranego wcześniej ręcznie
        else:
            ride_ftp = ftp
            earlier = sessions[sessions["start"] == start]
            if len(earlier):  # zapisana kiedyś bez pliku: zostaje jej trening i FTP
                workout, ride_ftp = earlier["workout"].iloc[0], int(earlier["ftp"].iloc[0])
                shift = 0
                if workout != FREE_RIDE:
                    target = analysis.planned_power(plan_steps(ride_ftp)[workout], ride_ftp)
                    shift = analysis.best_shift(ride["power"], target)
            else:
                workout, shift = recognize(ride, local_time(start).date(), ftp)
            row = session_row(start, ride, workout or FREE_RIDE, ride_ftp, shift)
            storage.add_ride(row, upload.name, shift, data)
            added += 1
        newest = max(newest or start, start)
    progress.empty()
    if newest:
        st.session_state.ride = newest
    return added, known, errors


def upload_section():
    # Nowy klucz po imporcie opróżnia pole, bo pliki są już w bazie.
    batch = st.session_state.setdefault("upload_batch", 0)
    uploads = st.file_uploader("Wgraj pliki .fit (np. pobrane ze Stravy)", type=["fit", "gz"],
                               accept_multiple_files=True, key=f"upload_{batch}")
    if uploads:
        st.session_state.upload_result = import_files(uploads)
        st.session_state.upload_batch += 1
        st.rerun()
    added, known, errors = st.session_state.pop("upload_result", (0, 0, []))
    if added:
        st.success(f"Zapisano nowe jazdy: {added}. Zostaną tu także po odświeżeniu strony.")
    if known:
        st.info(f"Jazdy, które były już zapisane: {known}.")
    for error in errors:
        st.error(error)


def verification_tab():
    with st.container(key="card_upload"):
        upload_section()
        rides = storage.load_rides().set_index("start")
        if rides.empty:
            st.info("Wgraj pierwszy plik .fit, a jazda pojawi się tu na liście.")
            return
        if st.session_state.get("ride") not in rides.index:  # pierwszy raz albo jazda usunięta
            st.session_state.ride = rides.index[0]
        start = st.selectbox(
            "Zapisana jazda", list(rides.index), key="ride",
            format_func=lambda s: f"{local_time(s):%d.%m.%Y, %H:%M} · "
                                  f"{rides.at[s, 'workout'].replace('_', ' ')} · {rides.at[s, 'name']}")
        saved = rides.loc[start]
        ride = load_ride(start)

        options = [FREE_RIDE, *plan_steps(DEFAULT_FTP)]
        left, middle, right = st.columns([2, 1, 1])
        name = left.selectbox("Porównaj z treningiem", options, options.index(saved["workout"]),
                              format_func=lambda n: n.replace("_", " "), key=f"plan_{start}")
        ftp = middle.number_input("FTP dla tej jazdy (W)", 80, 500, int(saved["ftp"]),
                                  key=f"ride_ftp_{start}")
        steps, target, shift = None, None, 0
        if name != FREE_RIDE:
            steps = plan_steps(ftp)[name]
            target = analysis.planned_power(steps, ftp)
            unchanged = name == saved["workout"] and ftp == saved["ftp"]
            shift = right.number_input(
                "Przesunięcie planu (s)", -300, 900,
                int(saved["shift"]) if unchanged else analysis.best_shift(ride["power"], target),
                step=5, key=f"shift_{start}_{name}_{ftp}",
                help="Ile sekund po starcie zapisu zaczął się trening. Dobierane automatycznie.")
        if (name, ftp, shift) != (saved["workout"], saved["ftp"], saved["shift"]):
            storage.update_ride(session_row(start, ride, name, ftp, shift), shift)
            st.rerun()  # odświeża też nazwę na liście jazd

    stats = analysis.summarize(ride, ftp)
    with st.container(key="card_result"):
        st.subheader(f"Jazda z {local_time(start):%d.%m.%Y, %H:%M}")
        metrics([
            ("Średnia moc", number(stats["avg_power"], "W"), None),
            ("NP", number(stats["np"], "W"), f"Moc znormalizowana, IF {number(stats['intensity'], digits=2)}"),
            ("TSS", number(stats["tss"]), f"Liczone dla FTP {ftp} W"),
            ("Średnie tętno", number(stats["avg_hr"], "bpm"), None),
            ("Kadencja", number(stats["avg_cadence"], "RPM"), "Średnia bez momentów bez pedałowania"),
        ])
        if name == FREE_RIDE:
            show_chart(charts.ride_chart(ride), "fit_chart")
            return
        aligned = analysis.align(ride, len(target), shift)
        table, score = analysis.evaluate(steps, aligned, ftp)
        if is_ramp_test(name):
            ramp_result(ride)
        else:
            verdict(score)
        show_chart(charts.ride_chart(aligned, target, analysis.planned_cadence(steps)), "fit_chart")
        with st.expander("Zgodność krok po kroku"):
            st.caption("Średnia moc kroku do ±5% od zadanej daje 100%, od ±20% daje 0%. "
                       "Wynik łączny jest ważony pracą zaplanowaną w kroku.")
            st.dataframe(table, hide_index=True, width="stretch")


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


def ftp_tests():
    """Wyniki zapisanych Ramp Testów: [(dzień, FTP)], od najstarszego."""
    rides = storage.load_rides()
    results = []
    for start in rides["start"][rides["workout"].map(is_ramp_test)].iloc[::-1]:
        best = analysis.best_average(load_ride(start)["power"], 60)
        if best:
            results.append((local_time(start).date(), analysis.RAMP_FACTOR * best))
    return results


def ftp_section():
    with st.container(key="card_ftp"):
        st.subheader("Postęp FTP")
        tests = ftp_tests()
        show_chart(charts.ftp_chart(FTP_FORECAST, [d for d, _ in tests], [v for _, v in tests]), "ftp_trend")
        st.caption("Szary pas to orientacyjna prognoza przy pełnym wykonaniu planu, nie gwarancja. "
                   "Wyniki pojawiają się po wgraniu pliku .fit z Ramp Testu.")
        coming = [WEEKS[int(n[1:n.index("D")])] for n in plan_steps(DEFAULT_FTP) if is_ramp_test(n)]
        coming = [week for week in coming if week[1] >= date.today()]
        if coming:
            st.write("Najbliższe testy: " + ", ".join(f"{w[0]:%d.%m}–{w[1]:%d.%m}" for w in coming) + ".")


def progress_tab():
    ftp_section()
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
            st.info("Historia jest pusta. Wgraj plik .fit w zakładce Weryfikacja treningu.")
            return
        local = [local_time(start) for start in sessions["start"]]
        metrics([
            ("Sesje", str(len(sessions)), None),
            ("Łączny czas", number(sessions["duration_s"].sum() / 3600, "h", 1), None),
            ("Łączny TSS", number(sessions["tss"].sum()), None),
            ("Średnia zgodność", number(sessions["compliance"].mean(), "%"), "Bez Ramp Testu i jazd spoza planu"),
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
        }), list(sessions["start"]), "sessions", delete_rides)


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
