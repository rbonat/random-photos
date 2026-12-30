# Architektura

```
przeglądarka / ramka / skrypt
        |  GET /  lub  GET /random.jpg?w=&h=&orientation=
        v
   app/main.py ----------> app/static/index.html
        |
        |  pick(orientation)
        v
   app/library.py  <--- wątek w tle: skan przy starcie i co RESCAN_MINUTES
        |  ścieżka               |
        v                        v
   app/imaging.py ------> /photos (wolumen tylko do odczytu)
        |
        v
      JPEG
```

## Moduły

| Plik | Odpowiedzialność |
|---|---|
| `app/config.py` | Odczyt i walidacja zmiennych środowiskowych do niezmiennego obiektu `Settings` |
| `app/library.py` | Skanowanie, indeks w pamięci, filtr orientacji, losowanie bez powtórek |
| `app/imaging.py` | Odczyt wymiarów z nagłówka, przycinanie, skalowanie, zapis JPEG. Czyste funkcje, bez wiedzy o HTTP |
| `app/main.py` | FastAPI: parametry, kody błędów, nagłówki, start i stop wątku skanującego |
| `app/static/index.html` | Strona z pokazem |

Zależności idą w jedną stronę: `main` zna pozostałe moduły, `library` korzysta z `imaging` do odczytu wymiarów, `imaging` nie zna żadnego.

## Indeks

Wpis: ścieżka, `mtime`, rozmiar pliku, szerokość i wysokość po obrocie z EXIF.

- Skan czyta tylko nagłówek pliku, bez dekodowania obrazu.
- Podczas pierwszego skanu zdjęcia są dostępne od razu po znalezieniu.
- Ponowny skan nie otwiera plików, których `mtime` i rozmiar się nie zmieniły. Gotowy indeks podmienia stary w jednym kroku pod blokadą.
- Gdy katalog główny jest niedostępny albo nagle pusty, zostaje poprzedni indeks. Sieciowy dysk bywa chwilowo odłączony.

## Decyzje

**Python i Pillow zamiast Node i Sharp.** Sharp jest szybszy, ale tu powstaje jedno zdjęcie na kilkadziesiąt sekund. Kod w Pythonie jest krótszy, a obraz kontenera nie wymaga dodatkowych pakietów systemowych.

**Indeks w pamięci zamiast czytania katalogu przy każdym żądaniu.** Filtr orientacji wymaga znajomości wymiarów wszystkich plików, więc bez indeksu każde żądanie otwierałoby całą kolekcję.

**Okresowy skan zamiast inotify.** inotify nie zgłasza zmian zrobionych na serwerze NFS lub SMB.

**Brak pamięci podręcznej przeskalowanych zdjęć.** Losowe zdjęcia rzadko się powtarzają, więc zajmowałaby miejsce bez zysku.

**Jeden adres JPG i jedna strona.** Strona używa `/random.jpg`, więc skalowanie i filtr istnieją tylko w jednym miejscu.

**Limit równoległości.** Najwyżej dwa zdjęcia naraz (`threading.Semaphore(2)`), żeby kilka klientów nie zajęło całej pamięci małego serwera.

## Kontener

- Baza `python:3.13-slim`, budowa dwuetapowa z uv, użytkownik bez uprawnień roota.
- `/photos` montowany z `:ro`. Kontener działa też z `--read-only --tmpfs /tmp`, ale compose tego nie wymaga.
- `HEALTHCHECK` odpytuje `/health` modułem `urllib`, bez instalowania curl.
- Domyślnie UID i GID 1000. Można je zmienić w compose przez `user:`, bo pliki na NAS często mają ograniczone prawa.
- `compose.yaml` zawiera tylko to, co konieczne, żeby dało się go wkleić w Portainerze. Pozostałe ustawienia mają wartości domyślne.
- GitHub Actions po każdym pushu do `main` uruchamia testy i publikuje obraz amd64 w `ghcr.io/rbonat/random-photos`.
