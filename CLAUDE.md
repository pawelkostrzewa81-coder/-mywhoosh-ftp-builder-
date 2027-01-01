# Projekt: MyWhoosh Workout Generator
- Athlete FTP: 213 W
- Weight: 91 kg
- Target: Podniesienie FTP, trening na trenażerze Wahoo KICKR CORE v2 (ERG mode)
- Cel: Orient Gravel Mielnik 100 km, 17.04.2027; 4-5 h treningu tygodniowo, głównie trenażer
- Output format: Pliki .zwo (Zwift/MyWhoosh Workout XML)

## Aplikacja
- Instalacja: `pip install -r requirements.txt`, uruchomienie: `streamlit run app.py`
- `generate_workouts.py`: definicja planu (16 tygodni, daty w `WEEKS`) i zapis .zwo (także z wiersza poleceń, `--ftp`)
- `analysis.py`: obliczenia i odczyt .fit, `charts.py`: wykresy, `storage.py`: aplikacja działa tylko lokalnie, bez zewnętrznej bazy; dane w `data/trening.db` z historią i wgranymi plikami .fit (poza repozytorium)
