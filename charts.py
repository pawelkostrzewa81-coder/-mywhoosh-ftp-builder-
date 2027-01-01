"""Wykresy Plotly w ciemnym motywie aplikacji."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from analysis import ZONES, clock, zone_index

CARD = "#161B22"
GRID = "#262D36"
TEXT = "#F0F3F6"
MUTED = "#9AA4AF"
ORANGE = "#FC4C02"
BLUE = "#338CED"
MAGENTA = "#E24D8B"
AQUA = "#00A888"

# Z1 celowo neutralna; Z2-Z6 sprawdzone pod kątem rozróżnialności przy daltonizmie.
ZONE_COLORS = ["#5B6470", "#338CED", "#00A888", "#D28E05", "#E24D8B", "#9887EF"]

CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d"]}


def _style(fig, height, **layout):
    fig.update_layout(
        height=height, paper_bgcolor=CARD, plot_bgcolor=CARD, separators=", ",
        font=dict(color=MUTED, size=13), margin=dict(l=12, r=16, t=40, b=12),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(color=TEXT)),
        hoverlabel=dict(bgcolor="#0E1117", bordercolor=GRID, font=dict(color=TEXT)),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True)
    fig.update_layout(**layout)
    return fig


def _zone_pieces(step):
    """Dzieli krok na odcinki leżące w jednej strefie (rampa może przecinać kilka)."""
    p0, p1 = step.power_start, step.power_end
    cuts = [0.0, 1.0]
    if p0 != p1:
        cuts += [(u - p0) / (p1 - p0) for _, u in ZONES[:-1] if min(p0, p1) < u < max(p0, p1)]
    cuts.sort()
    for a, b in zip(cuts, cuts[1:]):
        pa, pb = p0 + (p1 - p0) * a, p0 + (p1 - p0) * b
        yield (zone_index((pa + pb) / 2),
               (step.start + step.duration * a) / 60, (step.start + step.duration * b) / 60, pa, pb)


def workout_chart(steps, ftp):
    fig = go.Figure()
    shapes = {i: ([], []) for i in range(len(ZONES))}
    for step in steps:
        for zone, x0, x1, p0, p1 in _zone_pieces(step):
            xs, ys = shapes[zone]
            xs += [x0, x0, x1, x1, x0, None]
            ys += [0, p0 * ftp, p1 * ftp, 0, 0, None]
    for zone, (xs, ys) in shapes.items():
        if xs:
            fig.add_scatter(x=xs, y=ys, mode="lines", fill="toself", name=ZONES[zone][0],
                            fillcolor=ZONE_COLORS[zone], line=dict(color=CARD, width=1),
                            hoverinfo="skip")

    # Niewidoczna warstwa z gęstymi punktami daje dymek w dowolnym miejscu wykresu.
    xs, ys, info = [], [], []
    for step in steps:
        for t in range(0, step.duration, 5):
            power = step.power_start + (step.power_end - step.power_start) * t / step.duration
            xs.append((step.start + t) / 60)
            ys.append(power * ftp)
            info.append((step.name, power * 100, ZONES[zone_index(power)][0], step.cadence,
                         clock(step.start + t)))
    fig.add_scatter(
        x=xs, y=ys, customdata=info, mode="lines", line=dict(width=0), showlegend=False,
        hovertemplate="<b>%{customdata[0]}</b> · %{customdata[4]}<br>%{y:.0f} W · "
                      "%{customdata[1]:.0f}% FTP<br>%{customdata[2]}<br>"
                      "Kadencja %{customdata[3]} RPM<extra></extra>",
    )
    fig.add_hline(y=ftp, line=dict(color=MUTED, width=1.5, dash="6px,4px"),
                  annotation=dict(text=f"FTP {ftp:.0f} W", font=dict(color=TEXT)),
                  annotation_position="top left")
    end = (steps[-1].start + steps[-1].duration) / 60
    top = max(1.15, 1.08 * max(max(s.power_start, s.power_end) for s in steps)) * ftp
    return _style(fig, 400, hovermode="x",
                  xaxis=dict(title="Czas (min)", range=[0, end], showgrid=False, hoverformat=".1f",
                             showspikes=True, spikemode="across", spikethickness=1,
                             spikecolor=MUTED, spikedash="solid"),
                  yaxis=dict(title="Moc (W)", range=[0, top]))


def ride_chart(aligned, target=None, target_cadence=None):
    """Trzy panele na wspólnej osi czasu: moc (z zadaną, jeśli jest plan), tętno, kadencja."""
    x = np.arange(len(aligned)) / 60
    smooth = aligned["power"].rolling(5, center=True, min_periods=1).mean()
    smooth = smooth.where(aligned["power"].notna())
    step = len(aligned) // 3600 + 1  # lżejszy wykres dla długich jazd
    fig = go.Figure()

    def line(y, name, axis, color, unit, **extra):
        if not pd.Series(y).isna().all():
            fig.add_scatter(x=x[::step], y=np.asarray(y, dtype=float)[::step], name=name,
                            yaxis=axis, mode="lines", line=dict(color=color, width=2),
                            hovertemplate="%{y:.0f} " + unit, **extra)

    if target is not None:
        line(target, "Moc zadana", "y", MUTED, "W", fill="tozeroy",
             fillcolor="rgba(154,164,175,0.22)")
    line(smooth, "Moc wykonana (śr. 5 s)", "y", ORANGE, "W")
    line(aligned["heart_rate"], "Tętno", "y2", MAGENTA, "bpm", showlegend=False)
    if target_cadence is not None:
        line(target_cadence, "Kadencja zadana", "y3", MUTED, "RPM", showlegend=False)
    line(aligned["cadence"], "Kadencja", "y3", BLUE, "RPM", showlegend=False)
    fig.update_traces(line_width=1.5, selector=dict(name="Kadencja zadana"))

    axis = dict(gridcolor=GRID, rangemode="normal")
    _style(fig, 680, hovermode="x unified", hoversubplots="axis",
           xaxis=dict(title="Czas (min)", range=[0, len(aligned) / 60], anchor="y3",
                      showgrid=False, unifiedhovertitle=dict(text="%{x:.1f} min")),
           yaxis=dict(title="Moc (W)", domain=[0.50, 1], rangemode="tozero"),
           yaxis2=dict(title="Tętno (bpm)", domain=[0.26, 0.45], **axis),
           yaxis3=dict(title="Kadencja (RPM)", domain=[0, 0.21], **axis))
    if aligned["heart_rate"].isna().all():
        fig.add_annotation(text="Brak danych o tętnie w pliku", xref="paper", yref="paper",
                           x=0.5, y=0.355, showarrow=False)
    return fig


def trend_chart(dates, values, unit, color, digits):
    fig = go.Figure(go.Scatter(
        x=dates, y=values, mode="lines+markers", line=dict(color=color, width=2),
        marker=dict(size=9, color=color, line=dict(color=CARD, width=2)),
        hovertemplate=f"%{{x|%d.%m.%Y}}<br><b>%{{y:.{digits}f}} {unit}</b><extra></extra>"))
    low, high = min(values), max(values)
    pad = max((high - low) * 0.25, high * 0.02)
    dates = pd.to_datetime(pd.Series(dates))
    margin = max((dates.max() - dates.min()) * 0.05, pd.Timedelta(days=1))
    return _style(fig, 280, margin=dict(l=12, r=16, t=16, b=12),
                  xaxis=dict(tickformat="%d.%m.%y", showgrid=False, nticks=6,
                             range=[dates.min() - margin, dates.max() + margin]),
                  yaxis=dict(title=unit, range=[low - pad, high + pad], tickformat=f".{digits}f"))


def ftp_chart(forecast, dates, values):
    """Wyniki testów FTP na tle przedziału prognozy."""
    days = [d for d, _, _ in forecast]
    fig = go.Figure()
    fig.add_scatter(x=days + days[::-1], y=[hi for *_, hi in forecast] + [lo for _, lo, _ in forecast[::-1]],
                    fill="toself", fillcolor="rgba(154,164,175,0.22)", line=dict(width=0),
                    mode="lines", name="Prognoza", hoverinfo="skip")
    if len(values):
        fig.add_scatter(x=list(dates), y=list(values), mode="lines+markers+text", name="Wynik testu",
                        text=[f"{v:.0f} W" for v in values], textposition="top center",
                        textfont=dict(color=TEXT), line=dict(color=ORANGE, width=2),
                        marker=dict(size=10, color=ORANGE, line=dict(color=CARD, width=2)),
                        hovertemplate="%{x|%d.%m.%Y}<br><b>%{y:.0f} W</b><extra></extra>")
    levels = [lo for _, lo, _ in forecast] + [hi for *_, hi in forecast] + list(values)
    margin = pd.Timedelta(days=5)
    first, last = min([*days, *dates]), max([*days, *dates])
    return _style(fig, 320, xaxis=dict(type="date", tickformat="%d.%m.%y", showgrid=False, nticks=8,
                                      range=[first - margin, last + margin]),
                  yaxis=dict(title="FTP (W)", range=[min(levels) - 8, max(levels) + 10]))


def weekly_tss_chart(weeks, values):
    fig = go.Figure(go.Bar(
        x=weeks, y=values, marker=dict(color=ORANGE, cornerradius=4),
        width=[0.35] * len(weeks), text=[f"{v:.0f}" for v in values], textposition="outside",
        textfont=dict(color=TEXT),
        hovertemplate="Tydzień od %{x}<br><b>%{y:.0f} TSS</b><extra></extra>"))
    return _style(fig, 280, margin=dict(l=12, r=16, t=16, b=12),
                  xaxis=dict(type="category", showgrid=False),
                  yaxis=dict(title="TSS", range=[0, max(values) * 1.18]))
