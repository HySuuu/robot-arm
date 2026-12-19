# servo_setup – serwa na 90° i test

Szkic do wgrania przed montażem. Po starcie ustawia kanały 0–5 po kolei na 90° (pozycja montażowa).
Serial Monitor: 115200, „Nowa linia”.

| Komenda | Działanie |
| --- | --- |
| `m` | wszystkie serwa na 90° |
| `t k` | test kanału k: 90 → 60 → 120 → 90 |
| `x` | test wszystkich kanałów |
| `k a` | kanał k na kąt a (np. `1 100`) |
| `o` | wyłącz impulsy |

Komendy wpisuj w osobnych liniach z pojedynczą spacją. Przyjmowane są kąty całkowite w limitach kanału. W trakcie ruchu działa tylko komenda `o`, pozostałe pełne linie są pomijane. Wyłączenie impulsów może zwolnić obciążone serwa. Po OFF użyj `m`, aby ponownie rozpocząć centrowanie. Błąd PWM blokuje pracę do resetu.

Szkic używa własnej generowanej kopii config.h. Po zmianie host/config.yaml uruchom z katalogu projektu `python tools/sync_config.py`, a następnie `python tools/sync_config.py --check`. Sprawdzenie obejmuje oba szkice.
