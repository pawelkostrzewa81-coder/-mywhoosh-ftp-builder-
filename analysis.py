"""Obliczenia treningowe: strefy, przebieg planu, odczyt .fit, statystyki i zgodność."""

import gzip
import io
from dataclasses import dataclass

import numpy as np
import pandas as pd
from fitparse import FitFile

# (nazwa, górna granica jako ułamek FTP)
ZONES = [
    ("Z1 Regeneracja", 0.55),
    ("Z2 Wytrzymałość", 0.75),
    ("Z3 Tempo", 0.90),
    ("Z4 Próg", 1.05),
    ("Z5 VO2max", 1.20),
    ("Z6 Beztlenowa", float("inf")),
]

RAMP_FACTOR = 0.75  # FTP = 0,75 x najlepsza minuta Ramp Testu
PAUSE_GAP_S = 10  # dłuższa przerwa w zapisie = pauza, wycinana z osi czasu
FULL_SCORE_DEV = 0.05  # odchyłka mocy, do której krok jest w pełni zaliczony
ZERO_SCORE_DEV = 0.20  # odchyłka, od której krok ma 0 punktów


@dataclass
class Step:
    name: str
    message: str
    start: int  # s od początku treningu
    duration: int  # s
    power_start: float  # ułamek FTP
    power_end: float
    cadence: int


def zone_index(power):
    return next(i for i, (_, upper) in enumerate(ZONES) if power <= upper + 1e-9)


def expand_steps(nodes):
    """Rozwija kroki XML (w tym IntervalsT) na listę kolejnych odcinków."""
    steps, clock = [], 0

    def add(message, duration, p0, p1, cadence):
        nonlocal clock
        steps.append(Step(message.split(":")[0], message, clock, duration, p0, p1, cadence))
        clock += duration

    for node in nodes:
        messages = [event.get("message") for event in node]
        if node.tag == "IntervalsT":
            for i in range(int(node.get("Repeat"))):
                on, off = float(node.get("OnPower")), float(node.get("OffPower"))
                add(messages[2 * i], int(node.get("OnDuration")), on, on, int(node.get("Cadence")))
                add(messages[2 * i + 1], int(node.get("OffDuration")), off, off,
                    int(node.get("CadenceResting")))
        else:
            p0 = float(node.get("Power") or node.get("PowerLow"))
            p1 = float(node.get("Power") or node.get("PowerHigh"))
            add(messages[0], int(node.get("Duration")), p0, p1, int(node.get("Cadence")))
    return steps


def planned_power(steps, ftp):
    """Moc zadana w watach, sekunda po sekundzie."""
    return ftp * np.concatenate(
        [np.linspace(s.power_start, s.power_end, s.duration, endpoint=False) for s in steps]
    )


def planned_cadence(steps):
    return np.concatenate([np.full(s.duration, s.cadence, dtype=float) for s in steps])


def normalized_power(power):
    power = np.asarray(power, dtype=float)
    if len(power) < 30:
        return float(power.mean())
    rolling = np.convolve(power, np.ones(30) / 30, mode="valid")
    return float(np.mean(rolling**4) ** 0.25)


def training_stress(np_watts, seconds, ftp):
    return seconds * np_watts**2 / (ftp**2 * 3600) * 100


def best_average(power, seconds):
    if len(power) < seconds:
        return None
    return float(np.convolve(power, np.ones(seconds) / seconds, mode="valid").max())


def read_fit(data):
    """Czyta .fit (także .fit.gz) do ramki próbkowanej co 1 s (power, heart_rate, cadence).

    Zwraca (ramka, start UTC). Rzuca ValueError z komunikatem dla użytkownika.
    """
    try:
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        rows = [message.get_values() for message in FitFile(io.BytesIO(data)).get_messages("record")]
    except Exception as error:  # fitparse przy uszkodzonych plikach rzuca różne typy wyjątków
        raise ValueError("Nie udało się odczytać pliku. Czy to poprawny plik .fit?") from error

    columns = ["timestamp", "power", "heart_rate", "cadence"]
    raw = pd.DataFrame(rows).reindex(columns=columns).dropna(subset=["timestamp"])
    if raw.empty:
        raise ValueError("Plik .fit nie zawiera zapisu jazdy.")
    raw[columns[1:]] = raw[columns[1:]].apply(pd.to_numeric, errors="coerce")
    if raw["power"].isna().all():
        raise ValueError("Plik .fit nie zawiera danych o mocy.")

    raw = raw.drop_duplicates("timestamp", keep="last").sort_values("timestamp")
    start = pd.Timestamp(raw["timestamp"].iloc[0])
    gaps = raw["timestamp"].diff().dt.total_seconds().fillna(0)
    clock = gaps.where(gaps <= PAUSE_GAP_S, 1).cumsum().round().astype(int)
    ride = raw[columns[1:]].set_axis(clock.to_numpy(), axis=0)
    ride = ride[~ride.index.duplicated(keep="last")]
    ride = ride.reindex(range(ride.index[-1] + 1)).ffill(limit=PAUSE_GAP_S)
    ride["power"] = ride["power"].fillna(0)
    ride["heart_rate"] = ride["heart_rate"].where(ride["heart_rate"] > 0)
    return ride, start


def summarize(ride, ftp):
    np_watts = normalized_power(ride["power"])
    pedaling = ride["cadence"][ride["cadence"] > 0]  # średnia kadencja bez postojów
    heart_rate = ride["heart_rate"]
    return {
        "duration_s": len(ride),
        "avg_power": float(ride["power"].mean()),
        "np": np_watts,
        "intensity": np_watts / ftp,
        "tss": training_stress(np_watts, len(ride), ftp),
        "avg_hr": None if heart_rate.isna().all() else float(heart_rate.mean()),
        "avg_cadence": None if pedaling.empty else float(pedaling.mean()),
    }


def align(ride, seconds, shift):
    """Dopasowuje jazdę do osi planu: sekunda t planu = sekunda t + shift jazdy."""
    return ride.reindex(range(shift, shift + seconds)).reset_index(drop=True)


def best_shift(power, target, before=300, after=900):
    """Szuka przesunięcia, przy którym moc wykonana najlepiej pasuje do planu."""
    smooth = pd.Series(np.asarray(power, dtype=float)).rolling(5, center=True, min_periods=1).mean()
    padded = np.concatenate([np.zeros(before), smooth, np.zeros(after + len(target))])

    def error(shift):
        window = padded[before + shift : before + shift + len(target)]
        # Drobna kara rozstrzyga remisy na korzyść braku przesunięcia.
        return np.abs(window - target).mean() + 0.005 * abs(shift)

    return min(range(-before, after + 1), key=error)


def evaluate(steps, aligned, ftp):
    """Ocena każdego kroku i łączna zgodność 0-100, ważona pracą zaplanowaną w kroku.

    Krok do ±5% średniej mocy zadanej ma 100%, od ±20% ma 0%, pomiędzy liniowo.
    Wynik jest mnożony przez część kroku, która została przejechana.
    """
    rows, weights = [], []
    for step in steps:
        part = aligned.iloc[step.start : step.start + step.duration]
        done = part["power"].dropna()
        target = (step.power_start + step.power_end) / 2 * ftp
        actual = float(done.mean()) if len(done) else None
        score = 0.0
        if actual is not None:
            deviation = abs(actual - target) / target
            score = np.clip((ZERO_SCORE_DEV - deviation) / (ZERO_SCORE_DEV - FULL_SCORE_DEV), 0, 1)
            score *= len(done) / step.duration
        cadence = part["cadence"][part["cadence"] > 0]
        rows.append({
            "Krok": step.name,
            "Czas": clock(step.duration),
            "Moc zadana (W)": round(target),
            "Moc wykonana (W)": None if actual is None else round(actual),
            "Odchyłka (%)": None if actual is None else round((actual / target - 1) * 100, 1),
            "Kadencja zadana": step.cadence,
            "Kadencja": None if cadence.empty else round(float(cadence.mean())),
            "Zgodność (%)": round(score * 100),
        })
        weights.append(target * step.duration)
    table = pd.DataFrame(rows)
    return table, float(np.average(table["Zgodność (%)"], weights=weights))


def match_workout(ride, workouts, ftp, ramp_tests, threshold=75, margin=3):
    """Rozpoznaje trening z planu. Zwraca (nazwa, przesunięcie) albo (None, 0).

    workouts to {nazwa: lista Step}. Wynik zgodności jest mnożony przez stosunek
    długości, żeby rozróżnić treningi, które różnią się głównie czasem trwania.
    Plan ma bardzo podobne treningi, więc wcześniejszy na liście wygrywa, chyba że
    kolejny pasuje o ponad `margin` punktów lepiej.
    """
    best = (threshold, None, 0)
    for name, steps in workouts.items():
        target = planned_power(steps, ftp)
        if name in ramp_tests:
            # Test kończy się przed końcem pliku: porównujemy tylko przejechane stopnie.
            steps = [s for s in steps if s.start + s.duration <= len(ride)]
            if len(ride) < 15 * 60:
                continue
            target = target[: steps[-1].start + steps[-1].duration]
        shift = best_shift(ride["power"], target)
        _, score = evaluate(steps, align(ride, len(target), shift), ftp)
        score *= min(len(ride), len(target)) / max(len(ride), len(target))
        if score > best[0] + (margin if best[1] else 0):
            best = (score, name, shift)
    return best[1], best[2]


def clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    mins, secs = divmod(rest, 60)
    return f"{hours}:{mins:02d}:{secs:02d}" if hours else f"{mins}:{secs:02d}"
