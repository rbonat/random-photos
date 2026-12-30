# Losowe zdjęcia

Lekki serwis HTTP w kontenerze Docker. Pokazuje losowe zdjęcia z katalogu (z podkatalogami) jako sam JPG albo jako stronę, która sama zmienia zdjęcia.

Przed pracą przeczytaj:
- `docs/SPEC.md`: zachowanie widoczne z zewnątrz (adresy, parametry, zmienne środowiskowe, przypadki brzegowe). To źródło prawdy.
- `docs/ARCHITECTURE.md`: moduły, przepływ, decyzje i ich powody.
- `docs/PLAN.md`: etapy i kryteria odbioru. Rób jeden etap naraz.

Gdy kod ma się różnić od specyfikacji, najpierw zapytaj, potem zmień specyfikację i kod w tym samym commicie.

## Stos

Python 3.13, FastAPI, Uvicorn, Pillow. Narzędzia: uv, ruff, pytest. Frontend to jeden plik HTML z JS wpisanym w środku, bez bundlera i bez bibliotek.

Nowa zależność wymaga zgody użytkownika. Projekt ma pozostać mały.

## Polecenia

```bash
uv sync                                         # instalacja zależności
PHOTOS_DIR=./photos uv run uvicorn app.main:app --reload --port 8000
uv run pytest                                   # testy
uv run ruff check . && uv run ruff format .     # lint i format
docker build -t random-photos .                 # obraz lokalny
```

## Zasady, które łatwo złamać

**Zdjęcia**
- Katalog ze zdjęciami jest tylko do odczytu. Kod nigdy w nim nie zapisuje, nie zmienia nazw i nie usuwa.
- Orientację (landscape/portrait) licz po uwzględnieniu EXIF Orientation. Dla wartości 5-8 zamień szerokość z wysokością. Zdjęcia z telefonu często mają w pliku wymiary poziome, a są pionowe.
- Kolejność skalowania: odczytaj EXIF, dla wartości 5-8 zamień `w` z `h`, oblicz zachowaną część zdjęcia (`crop`) i z jej proporcji dokładny rozmiar docelowy, wywołaj `draft(None, 2 x rozmiar całego zdjęcia w tej skali)`, potem `resize(rozmiar, LANCZOS, box=...)` z prostokątem zwróconym przez `draft()`, zawężonym do zachowanej części, na końcu obrót według EXIF.
- Nie używaj `thumbnail((w, h))`. Przy innych proporcjach prostokąta i zdjęcia dekoduje cały JPEG. Dla zdjęcia 24 Mpx zmierzono szczyt pamięci 127 MB zamiast 50 MB.
- Nie wywołuj `load()`, `convert()` ani obrotu przed `draft()`, bo wymuszają pełne dekodowanie.
- Nie zniekształcaj i nie powiększaj. Przycinaj tylko w granicach parametru `crop` (domyślnie 0), przez `box` w `resize()`, nie przez `crop()`.
- Wynik to zawsze JPEG baseline, bez EXIF (EXIF bywa z GPS), z zachowanym profilem ICC.

**Serwer**
- Skanowanie katalogu nie może odbywać się w trakcie żądania. Żądania czytają tylko indeks w pamięci.
- Endpointy, które używają Pillow, deklaruj jako `def`, nie `async def`, żeby nie blokować pętli zdarzeń.
- Uvicorn działa z jednym procesem, bo indeks jest w pamięci procesu.
- Nie pokazuj ścieżek plików w odpowiedziach HTTP. W logach mogą być.

**Strona (`app/static/index.html`)**
- Musi działać w przeglądarce Androida 3.2. JS tylko ES5: `var`, `function`, bez `let/const`, arrow functions, `fetch`, `Promise`, template strings.
- CSS bez flexbox, grid, `object-fit`, zmiennych CSS i jednostek `vh/vw`.
- Następne zdjęcie ładuj przez `new Image()` i podmieniaj dopiero po `onload`, żeby ekran nie migał na czarno.

## Styl

- Nazwy w kodzie po angielsku, dokumentacja i komentarze po polsku.
- Type hints w całym kodzie. Komentarz tylko tam, gdzie wyjaśnia powód.
- Każde zachowanie ze specyfikacji ma test. Obrazy testowe generuj w `tmp_path` przez Pillow, nie dodawaj plików binarnych do repo.
- Konfigurację czytaj tylko w `app/config.py`.

## Zakończenie zadania

Zadanie jest skończone, gdy `ruff check` i `pytest` przechodzą, a kryteria odbioru etapu zostały sprawdzone przez uruchomienie, nie przez samo czytanie kodu. Commituj tylko na prośbę użytkownika.
