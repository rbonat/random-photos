# Losowe zdjęcia

Lekki serwis HTTP, który pokazuje losowe zdjęcia z katalogu i jego podkatalogów: jako pojedynczy JPEG albo jako stronę, która sama zmienia zdjęcia.

Nie ma logowania. Używaj go w sieci domowej lub przez VPN, nie wystawiaj do internetu.

## Uruchomienie

Wystarczy ten plik compose, na przykład wklejony w Portainerze jako nowy stack. Zmień tylko ścieżkę do zdjęć:

```yaml
services:
  random-photos:
    image: ghcr.io/rbonat/random-photos:latest
    container_name: random-photos
    restart: unless-stopped
    ports:
      - "8000:8000"
    volumes:
      - /sciezka/do/zdjec:/photos:ro
```

Bez Portainera zapisz go jako `compose.yaml` i uruchom `docker compose up -d`.

Strona działa pod adresem <http://localhost:8000/>, a z innych urządzeń w sieci pod adresem IP serwera. Kontener widzi zdjęcia tylko do odczytu. Aby użyć innego portu, zmień pierwszą liczbę w `ports`, np. `"3000:8000"`.

### Ustawienia opcjonalne

Dopisz je do usługi tylko wtedy, gdy są potrzebne:

```yaml
    user: "1000:100"
    environment:
      DEFAULT_INTERVAL: 60
      DEFAULT_CROP: 10
```

- `user`: użytkownik i grupa, z których prawami kontener czyta zdjęcia, domyślnie `1000:1000`. Przydaje się, gdy `/health` pokazuje 0 zdjęć albo mniej, niż powinno. Numery właściciela plików pokazuje `ls -ln`, a przyczynę podają logi kontenera.
- `environment`: wartości domyślne parametrów i odświeżanie listy plików, opisane w [specyfikacji](docs/SPEC.md#zmienne-środowiskowe).

### Budowa obrazu z kodu

```bash
docker build -t random-photos .
docker run -d -p 8000:8000 -v /sciezka/do/zdjec:/photos:ro random-photos
```

### Bez Dockera

Potrzebny jest [uv](https://docs.astral.sh/uv/).

```bash
uv sync
PHOTOS_DIR=/sciezka/do/zdjec uv run uvicorn app.main:app --port 8000
```

Aby otworzyć stronę z innego urządzenia w sieci, dodaj `--host 0.0.0.0`.

## Aktualizacja listy zdjęć

Serwis skanuje katalog przy starcie, a potem co 60 minut. Odstęp w minutach ustawia zmienna `RESCAN_MINUTES`, a `0` zostawia tylko skan przy starcie. Aby odświeżyć listę od razu, zrestartuj kontener.

| Zmiana w katalogu | Skutek |
|---|---|
| Nowe zdjęcie lub podkatalog | Pojawia się po najbliższym skanie |
| Usunięte zdjęcie | Znika po najbliższym skanie, a wylosowane wcześniej jest od razu zastępowane innym |
| Zmienione zdjęcie | Wymiary i orientacja są odczytywane ponownie, gdy zmieniła się data lub rozmiar pliku |
| Dysk chwilowo niedostępny albo katalog nagle pusty | Zostaje poprzednia lista, a w logach pojawia się wpis |

Lista jest tylko w pamięci i po restarcie powstaje od nowa. Serwis nigdy nie zmienia ani nie usuwa plików na dysku.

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

## iPad i iPhone bez pasków Safari

Otwórz stronę w Safari z wybranymi parametrami, a potem wybierz „Udostępnij” i „Do ekranu początkowego”. Strona uruchomiona z tej ikony nie ma paska adresu ani kart. Systemowy pasek stanu z godziną i baterią pozostaje widoczny na tle strony.

## Kody błędów

| Kod | Przyczyna |
|---|---|
| 404 | Brak zdjęć pasujących do `orientation` |
| 422 | Wartość parametru spoza zakresu |
| 503 | Trwa pierwsze skanowanie albo nie udało się odczytać zdjęcia. Spróbuj ponownie za chwilę |
