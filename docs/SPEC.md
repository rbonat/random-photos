# Specyfikacja

## Adresy

| Adres | Odpowiedź |
|---|---|
| `GET /` | Strona HTML ze zdjęciem na cały ekran |
| `GET /random.jpg` | Losowe zdjęcie, `image/jpeg` |
| `GET /health` | JSON: `status`, `photos`, `landscape`, `portrait`, `scanning` |

Nie ma logowania. Serwis jest przeznaczony do sieci domowej lub VPN, nie do wystawienia do internetu.

## Parametry w URL

Te same dla `/` i `/random.jpg`, oprócz `interval`, który dotyczy tylko strony.

| Parametr | Wartości | Znaczenie |
|---|---|---|
| `w` | 16-4096 | Maksymalna szerokość w px |
| `h` | 16-4096 | Maksymalna wysokość w px |
| `orientation` | `any`, `landscape`, `portrait` | Filtr zdjęć |
| `q` | 1-95 | Jakość JPEG |
| `interval` | 3-86400 | Co ile sekund strona zmienia zdjęcie |

Wartość spoza zakresu daje 422.

Przykłady:

```
/random.jpg?w=1280&h=800&orientation=landscape
/?interval=60&w=1280&h=800&orientation=landscape
```

## Zmienne środowiskowe

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `PHOTOS_DIR` | `/photos` | Katalog ze zdjęciami |
| `DEFAULT_WIDTH` | puste | Domyślne `w` |
| `DEFAULT_HEIGHT` | puste | Domyślne `h` |
| `DEFAULT_ORIENTATION` | `any` | Domyślne `orientation` |
| `DEFAULT_QUALITY` | `85` | Domyślne `q` |
| `DEFAULT_INTERVAL` | `30` | Domyślne `interval` |
| `RESCAN_MINUTES` | `60` | Co ile minut odświeżać listę plików, `0` wyłącza |

Pusta wartość znaczy to samo co brak zmiennej. Błędna wartość zatrzymuje start z czytelnym komunikatem.

Pierwszeństwo rozmiaru: URL, potem zmienna środowiskowa. Gdy brak obu, strona wysyła rozmiar okna przeglądarki, a `/random.jpg` oddaje zdjęcie w pierwotnym rozmiarze.

## Skalowanie

- Zdjęcie mieści się w prostokącie `w` x `h`. Proporcje bez zmian, bez przycinania i bez pasów.
- Gdy podano tylko jeden wymiar, drugi nie jest ograniczony.
- Mniejsze zdjęcia nie są powiększane.

## Orientacja

- Liczy się obraz po obrocie z EXIF.
- `landscape`: szerokość większa od wysokości. `portrait`: odwrotnie.
- Zdjęcia kwadratowe pojawiają się tylko przy `any`.

## Losowanie

- Ostatnio pokazane zdjęcia są pomijane. Długość tej historii to mniejsza z liczb: 50 albo połowa pasujących zdjęć.
- Historia jest wspólna dla wszystkich klientów i znika po restarcie.
- Przy jednym pasującym zdjęciu zawsze wraca to samo.

## Pliki

- Rozszerzenia: `.jpg`, `.jpeg`, `.png`, `.webp`, bez rozróżniania wielkości liter.
- Pomijane: pliki i katalogi zaczynające się od kropki, katalogi `@eaDir`, dowiązania symboliczne.
- Plik, którego nagłówka nie da się odczytać, nie trafia do indeksu.
- PNG i WebP z przezroczystością dostają czarne tło.

## Strona

- Czarne tło, zdjęcie wyśrodkowane, bez marginesów, pasków przewijania i przycisków.
- Zmiana co `interval` sekund. Kliknięcie lub dotknięcie dowolnego miejsca zmienia zdjęcie od razu i zeruje odliczanie.
- Stare zdjęcie jest widoczne do pełnego załadowania nowego.
- Kliknięcia w trakcie ładowania są pomijane. Po 30 s bez odpowiedzi blokada znika.
- Błąd sieci nie usuwa zdjęcia z ekranu. Kolejna próba następuje po `interval`.
- Bez JavaScript działa wersja zapasowa: `meta refresh` w `noscript` i zdjęcie w linku do tej samej strony.

## Błędy i nagłówki

| Sytuacja | Odpowiedź |
|---|---|
| Trwa pierwsze skanowanie i nic jeszcze nie znaleziono | 503 i `Retry-After: 5` |
| Brak zdjęć pasujących do filtra | 404 |
| Plik zniknął lub jest uszkodzony | Usuń z indeksu i wylosuj inny, do 5 prób, potem 503 |
| Katalog chwilowo niedostępny przy ponownym skanowaniu | Zachowaj poprzedni indeks, wpis w logu |

`/random.jpg` i `/` zawsze wysyłają `Cache-Control: no-store`.
