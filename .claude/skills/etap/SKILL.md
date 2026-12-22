---
name: etap
description: Realizuje wskazany etap z docs/PLAN.md
argument-hint: "[numer etapu]"
disable-model-invocation: true
---

Zrealizuj etap $ARGUMENTS z `docs/PLAN.md`. Bez numeru weź pierwszy z niezaznaczonymi polami, oprócz opcjonalnego.

1. Przeczytaj etap, `docs/SPEC.md` i `docs/ARCHITECTURE.md`. Sprawdź, czy wcześniejsze etapy są gotowe i testy przechodzą.
2. Podaj w kilku punktach, co powstanie. Zapytaj tylko o to, czego specyfikacja nie rozstrzyga.
3. Napisz testy z listy etapu, potem kod.
4. Uruchom `uv run ruff check .` i `uv run pytest`.
5. Sprawdź kryterium z wiersza "Odbiór" przez uruchomienie i pokaż wynik. Czego nie da się sprawdzić tutaj, opisz jako krok dla użytkownika.
6. Zaznacz w planie tylko to, co zostało sprawdzone.

Nie zaczynaj następnego etapu i nie commituj bez prośby.
