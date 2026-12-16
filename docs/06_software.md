# Oprogramowanie

## Architektura
```
Kamera ─▶ Laptop (Python)                 ─USB─▶  Maker Uno           ─I²C─▶ Motorino ─PWM─▶ 6 serw
          ├ OpenCV: klatki 640×480          115200  ├ parsowanie ramek
          ├ MediaPipe Hands: 21 punktów     ~30/s   ├ limity kątów + rampa
          ├ mapowanie → 6 kątów                     └ watchdog 500 ms
          ├ filtr EMA + martwa strefa
          └ wysyłka ramki
```
Cała „inteligencja” jest w Pythonie; Arduino jest proste, ale bezpieczne: przycina kąty do limitów, wygładza ruch i po 500 ms bez ramek wraca do spoczynku. Watchdog **nie rusza chwytaka** – chwilowa utrata dłoni w kadrze nie upuszcza trzymanego klocka. Jawne `<H>` wraca do spoczynku razem z chwytakiem.

## Protokół szeregowy (115200 8N1)
| Laptop → Arduino | Znaczenie |
| --- | --- |
| `<a0,a1,a2,a3,a4,a5>` | kąty kanałów 0–5 (całkowite, 0–180) |
| `<H>` | pozycja spoczynkowa (również chwytak) |
| `<S>` / `<R>` | stop (ignoruj kąty) / wznów |
| `<P>` | odczyt pozycji i nacisku (`POS a0,...,a5 F=123`) |

| Arduino → laptop | Znaczenie |
| --- | --- |
| `READY` | po starcie (otwarcie portu resetuje Uno – czekać na READY) |
| `ERR <opis>` | odrzucona ramka |
| `POS a0,...,a5 F=123` | odpowiedź na `<P>` (kąty i odczyt FSR z A0) |

## Limity i pozycja spoczynkowa (wstępne, do kalibracji)
| Kanał | Przegub | Min | Max | Spoczynek |
| --- | --- | --- | --- | --- |
| 0 | podstawa | 0 | 180 | 90 |
| 1 | bark | 15 | 150 | 75 |
| 2 | łokieć | 0 | 135 | 110 |
| 3 | nadgarstek | 0 | 180 | 90 |
| 4 | obrót | 0 | 180 | 90 |
| 5 | chwytak | 9 | 171 | 90 |

Źródłem prawdy jest `host/config.yaml`; `firmware/arm_controller/config.h` generuje `python tools/sync_config.py` (zgodność sprawdza `pytest`).

## Chwytak
Rozwarcie W (mm) zależy liniowo od kąta serwa (zębnik r = 15 mm, obie szczęki ruchome):

```
W = 47,5 ± 0,5236 · (kąt − 90°)        kąt = 90° ± (W − 47,5) / 0,5236
```
| Rozwarcie | Kąt | Zastosowanie |
| --- | --- | --- |
| 5 mm | ≈ 9° | minimum |
| 25 mm | ≈ 47° | Jenga za boki |
| 47,5 mm | 90° | pozycja montażowa |
| 75 mm | ≈ 142° | Jenga za czoła |
| 90 mm | ≈ 171° | maksimum |

Znak „±” ustalić po złożeniu. Zamykanie zadaje 5 mm; firmware zatrzymuje szczęki, gdy czujnik nacisku FSR (A0) przekroczy próg.

## Mapowanie gestów (etap 1)
| Przegub | Źródło w dłoni |
| --- | --- |
| Podstawa | położenie nadgarstka w poziomie |
| Bark | położenie nadgarstka w pionie |
| Łokieć | wielkość dłoni w kadrze: bliżej kamery = wysunięcie = mniejsze zgięcie (kąt serwa łokcia = zgięcie, jak w IK) |
| Nadgarstek | kąt wektora 0 → 9 względem pionu |
| Obrót | kąt linii knykci 5 → 17 (śledzony w sposób ciągły – bez skoku przy pionowej linii knykci) |
| Chwytak | otwarta dłoń = otwórz (90 mm), pięść = zamknij – szczęki zatrzymuje czujnik nacisku |

## Kinematyka odwrotna (etap 2, `--ik`, klawisz `i`)
Wielkość dłoni → wysięg nadgarstka `r`, wysokość dłoni → wysokość `z` (zakresy `kinematics.r_range_mm`, `z_range_mm`), L1 = 14 cm, L2 = 12 cm, chwytak domyślnie poziomo (`--no-level` – pochylenie z dłoni).
Konwencja serw: `bark = θ1` (elewacja), `łokieć = −θ2` (zgięcie), `nadgarstek = 90° + θ3`; zera i znaki (`*_zero_deg`, `*_sign`) do potwierdzenia przy kalibracji.
Gdy rozwiązanie wychodzi poza limity barku lub łokcia, wybierany jest najbliższy osiągalny punkt nadgarstka (a nie przycinanie każdego serwa osobno), a podgląd `--viz-2d` oznacza cel na pomarańczowo.

## Klawisze
| Klawisz | Kamera | Replay |
| --- | --- | --- |
| `s` | STOP / wznów | STOP / wznów |
| `Spacja` | STOP / wznów | pauza |
| `n` | – | krok o klatkę |
| `i` | tryb bezpośredni / IK | tryb bezpośredni / IK |
| `h`, `p` | `<H>`, `<P>` | `<H>`, `<P>` |
| `r` | nagrywanie `.npy` | od początku |
| `q`, `Esc` | wyjście | wyjście |

Po utracie portu program próbuje połączyć się ponownie co 2 s. Replay `--no-gui` z aktywnym portem zawsze zachowuje tempo nagrania.

## Plan prac
| Etap | Zakres | Test zaliczający |
| --- | --- | --- |
| 1 | wizja + mapowanie, tryb `--dry-run` | ≥ 20 FPS, kąty zmieniają się płynnie |
| 2 | firmware na jednym serwie | reaguje na ramki z Serial Monitora, złe ramki odrzucone |
| 3 | połączenie Python ↔ Arduino | zasłonięcie kamery → powrót do spoczynku po 0,5 s |
| 4 | kalibracja na złożonym ramieniu | pełny ruch dłoni bez uderzeń i buczenia |
| 5 | IK i chwytanie | klocek Jenga przeniesiony 5 razy z rzędu |
| 6 | oddanie | README, film, scenariusz pokazu |
