# Architektura Studio 3 • etapy 309–316

Zmiany porządkują kod okna. Ruch, modele i limity ramienia pozostały takie same.

## Dla użytkownika

- Zapis CSV, PNG i JSON w Studio 3 podmienia plik dopiero po pełnym zapisie. Dłuższy eksport CSV można anulować, a poprzedni plik zostaje.
- Zamknięcie głównego okna zatrzymuje obliczenia, kamerę i port w otwartych oknach pomocniczych.
- **Wczytaj przeszkody R2** działa tak samo w menu Ruch i Symulacja R2. Błędny plik nie usuwa już bieżącej sceny.
- Każda zmiana rozmiaru widoku 3D zostawiała w pamięci karty nieużywane bufory. Teraz są zwalniane.

## Dla programisty

| Moduł w `studio3` | Zasada |
| --- | --- |
| `actions.py` | akcję dodawaj przez `w.commands.add(nazwa, tytuł, funkcja, menu, pasek)`. Powtórzona nazwa lub skrót to błąd |
| `results.py` | plan ruchu, mapy, sortowania i wieży zwraca `PlanResult` ze statusem pełny, częściowy, anulowany lub błąd |
| `tasks.py` | wątek okna dziedziczy po `Task`, a okno kończy go przez `shutdown()` w `done()` |
| `export.py` | zapis pliku przez `write()` lub `write_with_progress()` |
| `conftest.py`, `fakes.py` | wspólne okno, atrapy kamery i zadań dla testów |

`host/units.py` rozróżnia `Deg` (kąt ogniwa), `ServoDeg` (kąt serwa), `Rad` i `Mm`. Kontrola obejmuje na razie kinematykę w `host/ik` oraz kilka modułów Studio wymienionych w pyproject.toml.

```bash
python -m pip install -r requirements-studio3-dev.txt
python -m mypy
lint-imports
```

Oba polecenia działają też w GitHub Actions. `lint-imports` blokuje cykle modułów, zależność `host` od Studio 3 i użycie Qt w logice wizji. W `host` są cztery znane zależności w obie strony między pakietami. Nie tworzą cyklu modułów i są wypisane w pyproject.toml, a każda nowa zatrzyma kontrolę.

Testy okien są podzielone: `test_window`, `test_console`, `test_panels`, `test_vision_ui`, `test_vision_camera` i `test_lifecycle`.
