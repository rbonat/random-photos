# Losowe zdjęcia

Lekki serwis HTTP, który pokazuje losowe zdjęcia z katalogu i jego podkatalogów: jako pojedynczy JPEG albo jako stronę, która sama zmienia zdjęcia.

Nie ma logowania. Używaj go w sieci domowej lub przez VPN, nie wystawiaj do internetu.

## Uruchomienie

Potrzebny jest Docker z Compose. W katalogu projektu utwórz plik `.env` ze ścieżką do zdjęć:

```bash
PHOTOS_PATH=/sciezka/do/zdjec
```

Potem zbuduj i uruchom kontener:

```bash
docker compose up -d --build
```

Strona działa pod adresem <http://localhost:8000/>, a z innych urządzeń w sieci pod adresem IP serwera. Kontener widzi zdjęcia tylko do odczytu.

W `.env` można też ustawić:

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `PORT` | `8000` | Port na serwerze |
| `PUID`, `PGID` | `1000` | Użytkownik i grupa, z których prawami kontener czyta zdjęcia. Numery właściciela plików pokazuje `ls -ln` |
| `DEFAULT_*`, `RESCAN_MINUTES` | | Wartości domyślne parametrów i odświeżanie listy plików, opisane w [specyfikacji](docs/SPEC.md#zmienne-środowiskowe) |

Po zmianie `.env` uruchom ponownie `docker compose up -d`. Gdy `/health` pokazuje 0 zdjęć, przyczynę podają logi: `docker compose logs`. Zwykle chodzi o prawa do plików, czyli `PUID` i `PGID`.

### Bez Dockera

Potrzebny jest [uv](https://docs.astral.sh/uv/).

```bash
uv sync
PHOTOS_DIR=/sciezka/do/zdjec uv run uvicorn app.main:app --port 8000
```

Aby otworzyć stronę z innego urządzenia w sieci, dodaj `--host 0.0.0.0`.

## Adresy

| Adres | Co zwraca |
|---|---|
| `/` | Strona ze zdjęciem na cały ekran. Zmienia je co `interval` sekund oraz po kliknięciu lub dotknięciu |
| `/random.jpg` | Jedno losowe zdjęcie jako JPEG |
| `/health` | Stan serwisu w JSON: liczba zdjęć i informacja, czy trwa skanowanie |

## Parametry

Wszystkie są opcjonalne. Działają dla `/` i `/random.jpg`, a `interval` tylko dla `/`.

| Parametr | Wartości | Domyślnie | Znaczenie |
|---|---|---|---|
| `w` | 16-4096 | brak | Maksymalna szerokość w px |
| `h` | 16-4096 | brak | Maksymalna wysokość w px |
| `orientation` | `any`, `landscape`, `portrait` | `any` | Wszystkie zdjęcia, tylko poziome albo tylko pionowe |
| `q` | 1-95 | 85 | Jakość JPEG |
| `crop` | 0-50 | 0 | Ile najwyżej procent szerokości albo wysokości wolno przyciąć, żeby zdjęcie lepiej wypełniło `w` x `h` |
| `interval` | 3-86400 | 30 | Co ile sekund strona zmienia zdjęcie |

Zdjęcie jest zmniejszane bez zniekształcania i nigdy nie jest powiększane. Przycinanie jest domyślnie wyłączone, a po włączeniu zabiera po równo z obu stron i tylko tyle, ile trzeba. Bez `w` i `h` strona dopasowuje je do okna przeglądarki, a `/random.jpg` zwraca pierwotny rozmiar.

Wartości domyślne można zmienić zmiennymi środowiskowymi, opisanymi w [specyfikacji](docs/SPEC.md#zmienne-środowiskowe).

## Przykłady

```
http://localhost:8000/?interval=60&orientation=landscape
http://localhost:8000/?crop=10
http://localhost:8000/random.jpg?w=1280&h=800
http://localhost:8000/random.jpg?h=600&orientation=portrait&q=70
```

## Kody błędów

| Kod | Przyczyna |
|---|---|
| 404 | Brak zdjęć pasujących do `orientation` |
| 422 | Wartość parametru spoza zakresu |
| 503 | Trwa pierwsze skanowanie albo nie udało się odczytać zdjęcia. Spróbuj ponownie za chwilę |
