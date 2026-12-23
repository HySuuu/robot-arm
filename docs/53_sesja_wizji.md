# Sesja wizji bez okna • etapy 301–308

Logika wizji nie zależy już od okna ani Qt. Wygląd okna, kolejność przycisków i formaty plików pozostały bez zmian.

| Moduł w `studio3` | Zadanie |
| --- | --- |
| `session.py` | stan sesji (`State`), dozwolone działania (`Allowed`), obserwacja, pomiar i plan |
| `source.py` | klatki z kamery: protokół `FrameSource` i odczyt OpenCV w wątku |
| `profiles.py` | wczytanie, zapis i kalibracja profilu obiektywu |
| `measurement.py` | pomiar podstawy, bez GUI od etapów 277–284 |
| `decision.py` | propozycja wznowienia wieży i kontrola sceny po odpowiedzi |
| `jobs.py` | kolejka obliczeń w jednym wątku, z postępem, anulowaniem i limitem czasu |
| `codes.py`, `messages.py` | kody komunikatów i ich polskie teksty |
| `vision_ui.py` | widok i pytania do użytkownika |

## Przebieg

Okno rejestruje `notify`, wywołuje `tick()` z zegara i odbiera wyniki przez `pump()`. Wszystkie metody sesji wywołuj z jednego wątku. W tle działają tylko odczyt kamery i kolejka obliczeń.

```python
from host.config import load_config
from studio3.session import VisionSession

s = VisionSession(load_config())
s.set_mode(True)          # klocki Jenga
s.platform_demo()         # albo start_camera() i tick()
s.finish("tower")
while s.worker:
    s.pump(0.1)
print(s.state, s.info)
s.close()
```

W testach podstaw własną kamerę przez `open_source` i planer przez `tower_planner` lub `sort_planner`. Przykład całej sesji jest w `studio3/test_session.py`.

## Komunikaty

Nowy komunikat dodaj w `codes.py` i `messages.py`. Test sprawdza, czy każdy kod ma tekst. Planer ruchu, kontrola kontaktów i raport zmiany sceny podają nadal gotowy tekst, który przechodzi jako `DETAIL`.

Sesja działa tylko w symulacji. Nie łączy się z Uno.
