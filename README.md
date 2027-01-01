# MyWhoosh FTP Builder

Plan treningowy `.zwo` (16 tygodni do Orient Gravel Mielnik, 17.04.2027), analiza jazd `.fit` oraz dziennik wagi i progresu. Aplikacja działa na Twoim komputerze i nie potrzebuje zewnętrznej bazy danych.

## Instalacja (macOS / Linux)

Potrzebny jest Python 3.11 lub nowszy ([python.org](https://www.python.org/downloads/)).

```bash
git clone https://github.com/pawelkostrzewa81-coder/-mywhoosh-ftp-builder-.git ~/mywhoosh-ftp-builder
cd ~/mywhoosh-ftp-builder
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Uruchamianie

```bash
cd ~/mywhoosh-ftp-builder && .venv/bin/streamlit run app.py
```

Aplikacja otworzy się w przeglądarce pod adresem http://localhost:8501. Zamykasz ją skrótem `Ctrl+C` w terminalu.

W systemie Windows zamiast `.venv/bin/` użyj `.venv\Scripts\`.

## Aktualizacja

```bash
cd ~/mywhoosh-ftp-builder && git pull && .venv/bin/pip install -r requirements.txt
```

## Dane

Jazdy, waga i historia są w pliku `data/trening.db` w folderze aplikacji. Zostają po restarcie komputera i po aktualizacji. Kopia zapasowa to kopia tego pliku. Nie usuwaj folderu aplikacji bez jej zrobienia.
