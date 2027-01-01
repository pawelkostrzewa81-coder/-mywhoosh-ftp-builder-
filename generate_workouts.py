#!/usr/bin/env python3
"""Generuje plan treningowy (.zwo) dla MyWhoosh / Zwift: 16 tygodni do startu w Mielniku.

Moc w plikach jest zapisana jako ułamek FTP (0.90 = 90% FTP), a wartość FTP służy
tylko do podania watów w opisach. Z tego modułu korzysta też aplikacja (app.py).
Użycie: python3 generate_workouts.py [--ftp 213]
"""

import argparse
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

DEFAULT_FTP = 213  # W
AUTHOR = "MyWhoosh Workout Generator"
OUTPUT_DIR = Path(__file__).resolve().parent

# Sugerowana kadencja: (opis, wartość docelowa w pliku)
CAD_EASY = ("85-90 RPM", 87)
CAD_Z2 = ("85-90 RPM", 87)
CAD_SWEET_SPOT = ("90-95 RPM", 92)
CAD_VO2 = ("95-105 RPM", 100)
CAD_TEST = ("85-95 RPM", 90)
CAD_TEMPO = ("85-95 RPM", 90)
CAD_THRESHOLD = ("90-95 RPM", 92)
CAD_CLIMB = ("75-90 RPM", 82)

RACE_NAME = "Orient Gravel Mielnik, 100 km"
RACE_DATE = date(2027, 4, 17)

OPTIONAL = "Przy zapasie czasu dodaj 45 min Z2 (plik W2D1)."
OUTDOOR = "Plik jest na złą pogodę: przejedź go wtedy w sobotę i w niedzielę."

# tydzień: (pierwszy dzień, ostatni dzień, etap, wskazówka)
WEEKS = {
    1: (date(2026, 12, 30), date(2027, 1, 5), "Wejście w plan", ""),
    2: (date(2027, 1, 6), date(2027, 1, 12), "Wejście w plan", ""),
    3: (date(2027, 1, 13), date(2027, 1, 19), "Wejście w plan", ""),
    4: (date(2027, 1, 20), date(2027, 1, 24), "Lżejszy tydzień i test",
        "Po Ramp Teście ustaw nowe FTP."),
    5: (date(2027, 1, 25), date(2027, 1, 31), "Próg i wytrzymałość", OPTIONAL),
    6: (date(2027, 2, 1), date(2027, 2, 7), "Próg i wytrzymałość", OPTIONAL),
    7: (date(2027, 2, 8), date(2027, 2, 14), "Próg i wytrzymałość", OPTIONAL),
    8: (date(2027, 2, 15), date(2027, 2, 21), "Lżejszy tydzień i test",
        "Po Ramp Teście ustaw nowe FTP. Odpocznij, bez dokładania jazd."),
    9: (date(2027, 2, 22), date(2027, 2, 28), "Pod trasę wyścigu",
        "Przy dobrej pogodzie długą jazdę zrób na dworze."),
    10: (date(2027, 3, 1), date(2027, 3, 7), "Pod trasę wyścigu",
         "Długa jazda najlepiej w terenie, ok. 3 h."),
    11: (date(2027, 3, 8), date(2027, 3, 14), "Pod trasę wyścigu",
         "Długa jazda najlepiej w terenie, 3-3,5 h."),
    12: (date(2027, 3, 15), date(2027, 3, 21), "Lżejszy tydzień i test",
         "Po Ramp Teście ustaw nowe FTP."),
    13: (date(2027, 3, 22), date(2027, 3, 28), "Pod trasę wyścigu",
         "Długa jazda w terenie, ok. 3,5 h. " + OUTDOOR),
    14: (date(2027, 3, 29), date(2027, 4, 4), "Próba generalna",
         "Przejedź 90-100 km w terenie na sprzęcie, oponach i jedzeniu z wyścigu. " + OUTDOOR),
    15: (date(2027, 4, 5), date(2027, 4, 11), "Świeżość przed startem", "Mniej jazdy, ta sama moc."),
    16: (date(2027, 4, 12), RACE_DATE, "Tydzień startowy",
         "Trening W16D2 zrób w piątek 16.04. Start: sobota 17.04."),
}


def minutes(value):
    return round(value * 60)


def element(tag, texts, **attributes):
    """Krok treningu; texts to pary (sekunda od początku kroku, komunikat)."""
    node = ET.Element(
        tag,
        {k: f"{v:.2f}" if isinstance(v, float) else str(v) for k, v in attributes.items()},
    )
    for offset, message in texts:
        ET.SubElement(node, "textevent", timeoffset=str(offset), message=message)
    return node


# Orientacyjna prognoza FTP przy pełnym wykonaniu planu: (dzień, dolna, górna granica w W).
# Szacunek własny od wyniku 213 W z 28.12.2026, nie gwarancja.
FTP_FORECAST = [
    (date(2026, 12, 28), 213, 213),
    (WEEKS[4][1], 213, 220),
    (WEEKS[8][1], 217, 227),
    (WEEKS[12][1], 220, 234),
    (RACE_DATE, 220, 236),
]


class PlanBuilder:
    """Buduje treningi z opisami przeliczonymi na waty dla podanego FTP."""

    def __init__(self, ftp):
        self.ftp = ftp

    def label(self, power):
        return f"{power * 100:.0f}% FTP ({power * self.ftp:.0f} W)"

    def warmup(self, mins, low=0.45, high=0.75):
        text = f"Rozgrzewka: {self.label(low)} -> {self.label(high)}, {CAD_EASY[0]}"
        return element("Warmup", [(5, text)], Duration=minutes(mins),
                       PowerLow=low, PowerHigh=high, Cadence=CAD_EASY[1])

    def cooldown(self, mins, start=0.60, end=0.40):
        # Zgodnie z konwencją Zwift w Cooldown PowerLow to moc początkowa, a PowerHigh końcowa.
        text = f"Schłodzenie: {self.label(start)} -> {self.label(end)}, {CAD_EASY[0]}"
        return element("Cooldown", [(5, text)], Duration=minutes(mins),
                       PowerLow=start, PowerHigh=end, Cadence=CAD_EASY[1])

    def steady(self, name, mins, power, cadence):
        text = f"{name}: {self.label(power)}, {cadence[0]}"
        return element("SteadyState", [(5, text)], Duration=minutes(mins),
                       Power=power, Cadence=cadence[1])

    def intervals(self, name, repeat, on, off, on_power, off_power, cadence):
        on_s, off_s = minutes(on), minutes(off)
        texts = []
        for i in range(repeat):
            start = i * (on_s + off_s)
            texts.append((start + 5, f"{name} {i + 1}/{repeat}: {self.label(on_power)}, {cadence[0]}"))
            texts.append((start + on_s + 5, f"Odpoczynek: {self.label(off_power)}, {CAD_EASY[0]}"))
        return element("IntervalsT", texts, Repeat=repeat, OnDuration=on_s, OffDuration=off_s,
                       OnPower=on_power, OffPower=off_power,
                       Cadence=cadence[1], CadenceResting=CAD_EASY[1])

    def endurance(self, week, day, title, main_mins, power):
        description = (f"Baza tlenowa Z2: {main_mins} min @ {self.label(power)}, {CAD_Z2[0]}. "
                       "Spokojny oddech, powinieneś móc swobodnie rozmawiać.")
        # Główny blok dzielimy na trzy części, by przypomnienia pojawiały się regularnie.
        blocks = [self.steady(f"Z2 część {i}/3", main_mins / 3, power, CAD_Z2) for i in (1, 2, 3)]
        return f"W{week}D{day}_{title}", description, [self.warmup(10, 0.45, 0.65), *blocks, self.cooldown(5)]

    def sweet_spot(self, week, repeat, on, power):
        description = (f"Sweet Spot: {repeat}x{on} min @ {self.label(power)}, {CAD_SWEET_SPOT[0]}; "
                       f"przerwy 5 min @ {self.label(0.55)}, {CAD_EASY[0]}.")
        return f"W{week}D2_SweetSpot_{week}", description, [
            self.warmup(12),
            self.intervals("Sweet Spot", repeat, on, 5, power, 0.55, CAD_SWEET_SPOT),
            self.cooldown(8),
        ]

    def vo2max(self, week, repeat, on, off, power):
        description = (f"VO2max: {repeat}x{on} min @ {self.label(power)}, {CAD_VO2[0]}; "
                       f"przerwy {off} min @ {self.label(0.50)}, {CAD_EASY[0]}. "
                       "Rozkręć kadencję tuż przed startem interwału (ERG).")
        return f"W{week}D3_VO2Max_{week}", description, [
            self.warmup(12),
            self.intervals("Aktywacja", 2, 0.5, 1, 1.00, 0.55, CAD_VO2),
            self.steady("Spokojnie przed interwałami", 3, 0.55, CAD_EASY),
            self.intervals("VO2max", repeat, on, off, power, 0.50, CAD_VO2),
            self.cooldown(8),
        ]

    def session(self, name, title, blocks, warm=12, cool=8):
        """Trening z rozgrzewką i schłodzeniem; opis powstaje z tytułu i bloków interwałów."""
        return name, title, [self.warmup(warm), *blocks, self.cooldown(cool)]

    def repeats(self, name, kind, repeat, on, off, power, cadence):
        """Interwały o stałej mocy z przerwami @ 55% FTP."""
        title = (f"{kind}: {repeat}x{on} min @ {self.label(power)}, {cadence[0]}; "
                 f"przerwy {off} min @ {self.label(0.55)}, {CAD_EASY[0]}.")
        return self.session(name, title, [self.intervals(kind, repeat, on, off, power, 0.55, cadence)])

    def vo2_repeats(self, name, repeat, on, off):
        title = (f"VO2max: {repeat}x{on} min @ {self.label(1.12)}, {CAD_VO2[0]}; "
                 f"przerwy {off} min @ {self.label(0.50)}, {CAD_EASY[0]}. "
                 "Rozkręć kadencję tuż przed startem interwału (ERG).")
        return self.session(name, title, [
            self.intervals("Aktywacja", 2, 0.5, 1, 1.00, 0.55, CAD_VO2),
            self.steady("Spokojnie przed interwałami", 3, 0.55, CAD_EASY),
            self.intervals("VO2max", repeat, on, off, 1.12, 0.50, CAD_VO2),
        ])

    def easy(self, name):
        title = f"Spokojnie: 30 min @ {self.label(0.65)}, {CAD_Z2[0]}."
        return self.session(name, title, [self.steady("Z2", 30, 0.65, CAD_Z2)], warm=10, cool=5)

    def long_ride(self, name, total, tempo=0):
        """Długa jazda Z2 (total minut razem z rozgrzewką); tempo = liczba bloków 20 min @ 80%."""
        main = total - 15 - 30 * tempo
        parts = round(main / 15)
        blocks = [self.steady(f"Z2 część {i + 1}/{parts}", main / parts, 0.66, CAD_Z2)
                  for i in range(parts)]
        for block in blocks:
            ET.SubElement(block, "textevent", timeoffset="60",
                          message="Jedz i pij regularnie: 60-90 g węglowodanów na godzinę")
        title = (f"Długa jazda: {total} min, głównie @ {self.label(0.66)}, {CAD_Z2[0]}. "
                 "Ćwicz jedzenie: 60-90 g węglowodanów na godzinę.")
        if tempo:
            title += f" Pod koniec {tempo}x20 min @ {self.label(0.80)}, {CAD_TEMPO[0]}."
            blocks.append(self.intervals("Tempo", tempo, 20, 10, 0.80, 0.60, CAD_TEMPO))
        return self.session(name, title, blocks, warm=10, cool=5)

    def race_start(self, name):
        """Pierwsze 20 km trasy w Mielniku: dwa krótkie podjazdy, 4 km podjazdu, pagórki."""
        title = (f"Symulacja początku trasy: podjazdy @ {self.label(1.00)}, ścianki do "
                 f"{self.label(1.20)}, potem równa jazda. Podjazdy {CAD_CLIMB[0]}. "
                 "Ćwicz spokojny start: nie przekraczaj zadanej mocy.")
        return self.session(name, title, [
            self.steady("Podjazd 1", 4, 1.00, CAD_CLIMB),
            self.steady("Zjazd", 2, 0.60, CAD_EASY),
            self.steady("Podjazd 2", 3, 1.00, CAD_CLIMB),
            self.steady("Ścianka", 1, 1.20, CAD_CLIMB),
            self.steady("Płasko", 10, 0.80, CAD_TEMPO),
            self.steady("Długi podjazd", 10, 0.95, CAD_CLIMB),
            self.steady("Końcówka podjazdu", 1, 1.15, CAD_CLIMB),
            self.steady("Spokojnie", 5, 0.65, CAD_Z2),
            self.intervals("Pagórek", 4, 1, 3, 1.10, 0.80, CAD_CLIMB),
            self.steady("Równa jazda", 10, 0.80, CAD_TEMPO),
        ])

    def recovery(self):
        description = (f"Regeneracja: 30 min @ {self.label(0.50)}, {CAD_EASY[0]}. "
                       "Bardzo lekko, bez dokładania mocy.")
        return "W4D1_Regeneracja", description, [
            self.warmup(5, 0.40, 0.50),
            self.steady("Regeneracja", 30, 0.50, CAD_EASY),
            self.cooldown(5, 0.50, 0.40),
        ]

    def openers(self, name="W4D2_Openers", repeat=4, easy=8, event="testem",
                when="; najlepiej dzień przed testem"):
        description = (f"Openers przed {event}: {repeat}x1 min @ {self.label(1.10)}, {CAD_VO2[0]}; "
                       f"przerwy 3 min @ {self.label(0.55)}, {CAD_EASY[0]}. "
                       f"Pobudzenie nóg bez zmęczenia{when}.")
        return name, description, [
            self.warmup(10, 0.45, 0.70),
            self.steady("Z2", easy, 0.65, CAD_Z2),
            self.intervals("Opener", repeat, 1, 3, 1.10, 0.55, CAD_VO2),
            self.cooldown(6),
        ]

    def ramp_test(self, name="W4D3_RampTest"):
        description = (f"Ramp Test: start {self.label(0.50)}, co 1 min +6% FTP (ok. {0.06 * self.ftp:.0f} W), "
                       f"{CAD_TEST[0]}. Jedź do odmowy, potem zakończ trening i pokręć 5-10 min lekko. "
                       "Nowe FTP = 0.75 x najlepsza średnia moc z 1 minuty.")
        steps = [self.steady(f"Stopień {i + 1}", 1, 0.50 + 0.06 * i, CAD_TEST) for i in range(21)]
        return name, description, [
            self.warmup(8, 0.40, 0.60),
            self.steady("Spokojnie przed testem", 2, 0.45, CAD_EASY),
            *steps,
            self.cooldown(8, 0.50, 0.40),
        ]

    def build(self):
        """Zwraca {tydzień: [(nazwa, opis, kroki XML), ...]}."""
        return {
            1: [self.endurance(1, 1, "Baza_Z2", 45, 0.65),
                self.sweet_spot(1, 3, 10, 0.88),
                self.vo2max(1, 5, 3, 3, 1.10),
                self.endurance(1, 4, "Baza_Z2_Long", 75, 0.65)],
            2: [self.endurance(2, 1, "Baza_Z2", 30, 0.66),
                self.sweet_spot(2, 3, 12, 0.90),
                self.vo2max(2, 6, 3, 3, 1.12),
                self.endurance(2, 4, "Baza_Z2_Long", 90, 0.66)],
            3: [self.endurance(3, 1, "Baza_Z2", 25, 0.68),
                self.sweet_spot(3, 3, 15, 0.90),
                self.vo2max(3, 5, 4, 4, 1.12),
                self.endurance(3, 4, "Baza_Z2_Long", 105, 0.67)],
            4: [self.recovery(), self.openers(), self.ramp_test()],
            5: [self.repeats("W5D1_SweetSpot_3x15", "Sweet Spot", 3, 15, 5, 0.90, CAD_SWEET_SPOT),
                self.repeats("W5D2_Prog_4x8", "Próg", 4, 8, 4, 1.00, CAD_THRESHOLD),
                self.long_ride("W5D3_Dluga", 120)],
            6: [self.repeats("W6D1_SweetSpot_2x25", "Sweet Spot", 2, 25, 5, 0.90, CAD_SWEET_SPOT),
                self.repeats("W6D2_Prog_5x8", "Próg", 5, 8, 4, 1.00, CAD_THRESHOLD),
                self.long_ride("W6D3_Dluga", 135)],
            7: [self.repeats("W7D1_SweetSpot_3x20", "Sweet Spot", 3, 20, 5, 0.90, CAD_SWEET_SPOT),
                self.repeats("W7D2_Prog_4x10", "Próg", 4, 10, 4, 1.00, CAD_THRESHOLD),
                self.long_ride("W7D3_Dluga_Tempo", 125, tempo=2)],
            8: [self.easy("W8D1_Spokojnie"),
                self.ramp_test("W8D2_RampTest"),
                self.long_ride("W8D3_Dluga", 90)],
            9: [self.vo2_repeats("W9D1_VO2Max_6x3", 6, 3, 3),
                self.repeats("W9D2_Tempo_2x25", "Tempo", 2, 25, 5, 0.85, CAD_TEMPO),
                self.long_ride("W9D3_Dluga", 150)],
            10: [self.race_start("W10D1_Start_Mielnik"),
                 self.repeats("W10D2_SweetSpot_2x20", "Sweet Spot", 2, 20, 5, 0.90, CAD_SWEET_SPOT),
                 self.long_ride("W10D3_Dluga", 150)],
            11: [self.vo2_repeats("W11D1_VO2Max_5x4", 5, 4, 4),
                 self.repeats("W11D2_Tempo_2x25", "Tempo", 2, 25, 5, 0.85, CAD_TEMPO),
                 self.long_ride("W11D3_Dluga", 150)],
            12: [self.easy("W12D1_Spokojnie"),
                 self.ramp_test("W12D2_RampTest"),
                 self.long_ride("W12D3_Dluga", 90)],
            13: [self.race_start("W13D1_Start_Mielnik"),
                 self.repeats("W13D2_SweetSpot_2x25", "Sweet Spot", 2, 25, 5, 0.90, CAD_SWEET_SPOT),
                 self.long_ride("W13D3_Dluga", 120)],
            14: [self.vo2_repeats("W14D1_VO2Max_4x4", 4, 4, 4),
                 self.easy("W14D2_Spokojnie"),
                 self.long_ride("W14D3_Proba_Generalna", 120)],
            15: [self.vo2_repeats("W15D1_VO2Max_3x4", 3, 4, 4),
                 self.repeats("W15D2_SweetSpot_2x12", "Sweet Spot", 2, 12, 5, 0.90, CAD_SWEET_SPOT),
                 self.long_ride("W15D3_Dluga", 90)],
            16: [self.openers("W16D1_Pobudzenie", 3, 12, "startem", ", na początku tygodnia"),
                 self.openers("W16D2_Openers_Start", 3, 2, "startem", "; dzień przed startem")],
        }


def build_plan(ftp=DEFAULT_FTP):
    return PlanBuilder(ftp).build()


def week_for(day):
    """Tydzień planu dla daty; poza planem najbliższy."""
    return min(WEEKS, key=lambda w: max((WEEKS[w][0] - day).days, (day - WEEKS[w][1]).days, 0))


def workout_xml(name, description, steps):
    """Zwraca zawartość pliku .zwo jako bajty UTF-8."""
    root = ET.Element("workout_file")
    ET.SubElement(root, "author").text = AUTHOR
    ET.SubElement(root, "name").text = name.replace("_", " ")
    ET.SubElement(root, "description").text = description
    ET.SubElement(root, "sportType").text = "bike"
    ET.SubElement(root, "tags")
    ET.SubElement(root, "workout").extend(steps)
    ET.indent(root, space="    ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description="Generuje plan .zwo do startu w Mielniku")
    parser.add_argument("--ftp", type=int, default=DEFAULT_FTP, help="FTP w watach")
    args = parser.parse_args()
    for week, workouts in build_plan(args.ftp).items():
        for name, description, steps in workouts:
            path = OUTPUT_DIR / f"Tydzien_{week}" / f"{name}.zwo"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(workout_xml(name, description, steps))
            print(path.relative_to(OUTPUT_DIR))


if __name__ == "__main__":
    main()
