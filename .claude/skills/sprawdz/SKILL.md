---
name: sprawdz
description: Buduje kontener i sprawdza go od końca do końca na wygenerowanych zdjęciach. Użyj po zmianach w Dockerfile, compose lub endpointach.
---

Sprawdź działający kontener, nie sam kod.

1. W nowym katalogu tymczasowym wygeneruj przez Pillow: 3 zdjęcia poziome, 2 pionowe, 1 zapisane poziomo z EXIF Orientation 6, 1 kwadratowe i 1 uszkodzony plik `.jpg`. Część umieść w podkatalogach.
2. Zbuduj obraz i uruchom osobny kontener o nazwie `zdjecia-test` na wolnym porcie, z tym katalogiem jako `/photos:ro` i z `--read-only --tmpfs /tmp`.
3. Poczekaj, aż `/health` pokaże `scanning: false`. Oczekiwane: 7 zdjęć, 3 poziome, 3 pionowe.
4. Pobierz po 20 razy `/random.jpg?w=400&h=300` z `orientation=landscape` i `portrait`. Każdy wynik ma mieścić się w 400x300 i mieć właściwą orientację.
5. Sprawdź `/`, nagłówek `Cache-Control: no-store` i odpowiedź 422 dla `w=0`.
6. Sprawdź, że proces nie działa jako root i że zapis do `/photos` się nie udaje.
7. Usuń tylko kontener `zdjecia-test` i katalog tymczasowy.

Podaj tabelę: test, wynik, rozmiar obrazu i zużycie pamięci z `docker stats --no-stream`. Przy błędzie pokaż logi i przyczynę.
