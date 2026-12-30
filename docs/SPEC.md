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
| `crop` | 0-50 | Ile najwyżej procent szerokości albo wysokości wolno przyciąć, `0` wyłącza |
| `interval` | 3-86400 | Co ile sekund strona zmienia zdjęcie |

Wartość spoza zakresu daje 422.

Przykłady:

```
/random.jpg?w=1280&h=800&orientation=landscape
/?interval=60&w=1280&h=800&orientation=landscape
/?crop=10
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
| `DEFAULT_CROP` | `0` | Domyślne `crop` |
| `RESCAN_MINUTES` | `60` | Co ile minut odświeżać listę plików, `0` wyłącza |

Pusta wartość znaczy to samo co brak zmiennej. Błędna wartość zatrzymuje start z czytelnym komunikatem.

Pierwszeństwo rozmiaru: URL, potem zmienna środowiskowa. Gdy brak obu, strona wysyła rozmiar okna przeglądarki, a `/random.jpg` oddaje zdjęcie w pierwotnym rozmiarze.

## Skalowanie

- Zdjęcie mieści się w prostokącie `w` x `h`. Obraz nie jest zniekształcany i nie ma dodanych pasów.
- Gdy podano tylko jeden wymiar, drugi nie jest ograniczony.
- Mniejsze zdjęcia nie są powiększane.

## Przycinanie

- Domyślnie wyłączone (`crop=0`): widać całe zdjęcie.
- Działa tylko wtedy, gdy znane są oba wymiary, `w` i `h`, a po przycięciu zdjęcie lepiej wypełni prostokąt. Strona bez podanego rozmiaru wysyła rozmiar okna, więc wystarczy samo `crop`.
- Przycinany jest tylko jeden wymiar, po równo z obu stron. `crop` to łączna część tego wymiaru, np. `crop=10` zabiera najwyżej 5% z lewej i 5% z prawej.
- Zdjęcie jest przycinane tylko tyle, ile trzeba do wypełnienia prostokąta. Gdy trzeba więcej niż `crop`, przycinane jest o `crop`, a reszta prostokąta zostaje pusta.
- Zdjęcie, które mieści się w prostokącie bez zmniejszania, nie jest przycinane.
- Wymiary dotyczą obrazu po obrocie z EXIF. Filtr `orientation` patrzy na zdjęcie przed przycięciem.

Przykłady dla `w=1280&h=800`:

| Zdjęcie | `crop` | Wynik |
|---|---|---|
| 6000x4000 | `0` | 1200x800 |
| 6000x4000 | `10` | 1280x800, ubywa 6,25% wysokości |
| 4000x3000 | `10` | 1185x800, ubywa 10% wysokości |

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
- Na iPadzie i iPhonie strona dodana do ekranu początkowego otwiera się bez pasków Safari, a pasek stanu jest przezroczysty.

## Błędy i nagłówki

| Sytuacja | Odpowiedź |
|---|---|
| Trwa pierwsze skanowanie i nic jeszcze nie znaleziono | 503 i `Retry-After: 5` |
| Brak zdjęć pasujących do filtra | 404 |
| Plik zniknął lub jest uszkodzony | Usuń z indeksu i wylosuj inny, do 5 prób, potem 503 |
| Katalog chwilowo niedostępny przy ponownym skanowaniu | Zachowaj poprzedni indeks, wpis w logu |

`/random.jpg` i `/` zawsze wysyłają `Cache-Control: no-store`.
