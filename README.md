# MyWhoosh FTP Builder

Plan treningowy `.zwo`, analiza jazd `.fit` oraz dziennik wagi i progresu.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Dane są domyślnie w pliku `data/trening.db` na komputerze, na którym działa aplikacja.

## Trwała baza w Streamlit Cloud

Pliki w Streamlit Cloud znikają przy restarcie serwera, dlatego dane trzeba trzymać w zewnętrznej bazie PostgreSQL, np. [Neon](https://neon.tech) (ma darmowy plan).

1. Załóż konto w Neon i utwórz projekt.
2. Skopiuj **connection string** (zaczyna się od `postgresql://`).
3. W Streamlit Cloud otwórz ustawienia aplikacji, sekcję **Secrets**, i wklej:

   ```toml
   DATABASE_URL = "postgresql://..."
   ```

4. Zapisz i odśwież aplikację. W zakładce „Progres i waga” pojawi się napis „Dane są zapisywane w trwałej bazie”.

Przy pierwszym połączeniu aplikacja sama kopiuje do nowej bazy to, co jest w `data/trening.db`.

Adres bazy zawiera hasło: nie wklejaj go do repozytorium ani do czatu.
Każdy, kto może otworzyć aplikację, widzi zapisane dane. Dostęp ograniczysz w ustawieniach aplikacji, w sekcji **Sharing**.
