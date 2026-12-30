# Projekt: MyWhoosh Workout Generator
- Athlete FTP: 213 W
- Weight: 91 kg
- Target: Podniesienie FTP, trening na trenażerze Wahoo KICKR CORE v2 (ERG mode)
- Output format: Pliki .zwo (Zwift/MyWhoosh Workout XML)

## Aplikacja
- Instalacja: `pip install -r requirements.txt`, uruchomienie: `streamlit run app.py`
- `generate_workouts.py`: definicja planu i zapis .zwo (także z wiersza poleceń, `--ftp`)
- `analysis.py`: obliczenia i odczyt .fit, `charts.py`: wykresy, `storage.py`: historia i wgrane pliki .fit w PostgreSQL (`DATABASE_URL`) albo w lokalnym `data/trening.db`
- Aplikacja użytkownika działa w Streamlit Cloud z gałęzi `main`: lokalne pliki nie są tam trwałe
