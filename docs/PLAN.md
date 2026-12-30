# Plan

Jeden etap na sesję. Polecenie w Claude Code: `/etap 1`. Po zakończeniu zaznacz pola.

## Etap 1: obróbka zdjęć

- [x] `app/config.py`, `app/imaging.py` i testy
- [x] Test, że JPEG 6000x4000 w pudełku 800x1280 jest dekodowany w mniejszej skali
- [x] Testy: proporcje, brak powiększania, jeden wymiar, EXIF Orientation 1-8, przezroczysty PNG, brak EXIF w wyniku

Odbiór: zdjęcie 6000x4000 z EXIF Orientation 6 w pudełku 1280x800 daje 533x800.

## Etap 2: indeks i losowanie

- [x] `app/library.py` i testy
- [x] Testy: podkatalogi, pomijane pliki, filtr orientacji ze zdjęciem obróconym przez EXIF, kwadrat, brak powtórek, plik usunięty po skanie, uszkodzony plik, katalog zniknął przy ponownym skanie

Odbiór: ponowny skan bez zmian nie otwiera żadnego pliku (test liczy wywołania).

## Etap 3: HTTP i strona

- [x] `app/main.py`, `app/static/index.html` i testy przez `TestClient`
- [x] Testy: wszystkie kody z tabeli błędów, `no-store`, pierwszeństwo URL przed zmienną środowiskową

Odbiór: w przeglądarce zdjęcie zmienia się po czasie i po kliknięciu, a po zatrzymaniu serwera ostatnie zostaje na ekranie.

## Etap 4: kontener

- [x] `Dockerfile`, `.dockerignore`, `compose.yaml`, `README.md` z instrukcją uruchomienia
- [x] `/sprawdz` przechodzi w całości

Odbiór: kontener działa z `read_only: true`, bez roota, a zapis do `/photos` jest niemożliwy.

## Etap 5: opcjonalnie, tylko na prośbę

- [ ] HEIC z iPhone'a (`pillow-heif`)
- [ ] Parametr `dir` ograniczający losowanie do podkatalogu, odporny na `../`
- [ ] Zapis indeksu na dysk, jeśli pierwszy skan dużej kolekcji trwa zbyt długo
- [x] GitHub Actions: testy i obraz dla amd64
- [ ] GitHub Actions: obraz także dla arm64
