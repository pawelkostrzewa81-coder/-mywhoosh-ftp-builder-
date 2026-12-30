#!/usr/bin/env python3
"""Generuje 4-tygodniowy plan treningowy (.zwo) dla MyWhoosh / Zwift.

Moc w plikach jest zapisana jako ułamek FTP (0.90 = 90% FTP), a wartość FTP służy
tylko do podania watów w opisach. Z tego modułu korzysta też aplikacja (app.py).
Użycie: python3 generate_workouts.py [--ftp 213]
"""

import argparse
import xml.etree.ElementTree as ET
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

    def recovery(self):
        description = (f"Regeneracja: 30 min @ {self.label(0.50)}, {CAD_EASY[0]}. "
                       "Bardzo lekko, bez dokładania mocy.")
        return "W4D1_Regeneracja", description, [
            self.warmup(5, 0.40, 0.50),
            self.steady("Regeneracja", 30, 0.50, CAD_EASY),
            self.cooldown(5, 0.50, 0.40),
        ]

    def openers(self):
        description = (f"Openers przed testem: 4x1 min @ {self.label(1.10)}, {CAD_VO2[0]}; "
                       f"przerwy 3 min @ {self.label(0.55)}, {CAD_EASY[0]}. "
                       "Pobudzenie nóg bez zmęczenia; najlepiej dzień przed testem.")
        return "W4D2_Openers", description, [
            self.warmup(10, 0.45, 0.70),
            self.steady("Z2", 8, 0.65, CAD_Z2),
            self.intervals("Opener", 4, 1, 3, 1.10, 0.55, CAD_VO2),
            self.cooldown(6),
        ]

    def ramp_test(self):
        description = (f"Ramp Test: start {self.label(0.50)}, co 1 min +6% FTP (ok. {0.06 * self.ftp:.0f} W), "
                       f"{CAD_TEST[0]}. Jedź do odmowy, potem zakończ trening i pokręć 5-10 min lekko. "
                       "Nowe FTP = 0.75 x najlepsza średnia moc z 1 minuty.")
        steps = [self.steady(f"Stopień {i + 1}", 1, 0.50 + 0.06 * i, CAD_TEST) for i in range(21)]
        return "W4D3_RampTest", description, [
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
            2: [self.endurance(2, 1, "Baza_Z2", 51, 0.66),
                self.sweet_spot(2, 3, 12, 0.90),
                self.vo2max(2, 6, 3, 3, 1.12),
                self.endurance(2, 4, "Baza_Z2_Long", 90, 0.66)],
            3: [self.endurance(3, 1, "Baza_Z2", 57, 0.68),
                self.sweet_spot(3, 3, 15, 0.90),
                self.vo2max(3, 5, 4, 4, 1.12),
                self.endurance(3, 4, "Baza_Z2_Long", 105, 0.67)],
            4: [self.recovery(), self.openers(), self.ramp_test()],
        }


def build_plan(ftp=DEFAULT_FTP):
    return PlanBuilder(ftp).build()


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
    parser = argparse.ArgumentParser(description="Generuje 4-tygodniowy plan .zwo")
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
