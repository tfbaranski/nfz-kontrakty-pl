# Kontrakty NFZ na programy lekowe

Interaktywna przeglądarka wartości kontraktów NFZ na programy lekowe (programy → ośrodki → miesiące, agregacja do województw, ulubione, eksport do Excela).
Dane pobiera co tydzień automat GitHub Actions z publicznego API „Umowy NFZ” – bez udziału Claude i bez klucza API.

## Jak to działa

| Element | Opis |
|---|---|
| `scripts/fetch_branch.py` | pobiera umowy jednego oddziału NFZ (produkty `03.0000.*` i `03.0001.*` o nazwach programów lekowych) i układa je tak jak arkusz „Kontrakty” |
| `scripts/merge.py` | scala 16 oddziałów w `data/kontrakty.json` |
| `data/oddzialy/NN.json` | ostatnie pobranie każdego oddziału (podstawa trybu przyrostowego) |
| `index.html` | dashboard; sam wczytuje `data/kontrakty.json` |
| `.github/workflows/update.yml` | niedziela ok. 3:17: 16 równoległych pobrań → scalenie → zapis w repo → publikacja strony |

Tryb przyrostowy pobiera tylko umowy zmienione od ostatniego razu. W pierwszą niedzielę miesiąca (i przy pierwszym uruchomieniu) robione jest pełne pobranie, które wyłapuje też umowy usunięte.
Jeśli któryś oddział się nie powiedzie, zostają jego dane z poprzedniego tygodnia, a reszta jest odświeżona.

## Uruchomienie (jednorazowo)

1. **Settings → Pages → Source: GitHub Actions.**
2. **Actions → „Aktualizacja danych i dashboardu” → Run workflow** (zaznacz „Pobranie pełne”). Pierwsze pobranie trwa kilkadziesiąt minut.
3. Strona pojawi się pod adresem `https://<użytkownik>.github.io/<repozytorium>/`.

Dalej wszystko dzieje się samo co tydzień.

## Uruchomienie lokalne

```bash
python3 scripts/fetch_branch.py --branch 08 --full --out data/oddzialy/08.json   # jeden oddział (Opolskie ≈ 7 min)
python3 scripts/merge.py --in-dir data/oddzialy --out data/kontrakty.json
python3 -m http.server   # i otwórz http://localhost:8000
```

Wymagany jest tylko Python 3 (bez zewnętrznych pakietów).

## Weryfikacja

Wynik dla oddziału Opolskiego jest zgodny 1:1 z raportem „program_lekowy_2026-11-30” (265 wierszy: kwoty, liczby, miesiące, adresy, załączniki, rodzaje i liczba wyróżników).

## Uwagi

- Serwer NFZ ma zabezpieczenie antybotowe, które czasem zwraca stronę HTML zamiast danych; skrypt ponawia zapytania z przerwami.
- Źródło danych: Narodowy Fundusz Zdrowia, API Umowy NFZ (`api.nfz.gov.pl/app-umw-api`).
