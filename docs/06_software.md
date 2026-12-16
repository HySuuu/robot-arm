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
Cała „inteligencja” jest w Pythonie; Arduino jest proste, ale bezpieczne: przycina kąty do limitów, wygładza ruch i po 500 ms bez ramek wraca do spoczynku.

## Protokół szeregowy (115200 8N1)
| Laptop → Arduino | Znaczenie |
| --- | --- |
| `<a0,a1,a2,a3,a4,a5>` | kąty kanałów 0–5 (całkowite, 0–180) |
| `<H>` | pozycja spoczynkowa |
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

Wartości trzymamy w dwóch miejscach, zawsze zgodnych: tablice w firmware i `host/config.yaml`.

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
| Łokieć | wielkość dłoni w kadrze (odległość od kamery) |
| Nadgarstek | kąt wektora 0 → 9 względem pionu |
| Obrót | kąt linii knykci 5 → 17 |
| Chwytak | otwarta dłoń = otwórz (90 mm), pięść = zamknij – szczęki zatrzymuje czujnik nacisku |

Etap 2: kinematyka odwrotna barku i łokcia (L1 = 14 cm, L2 = 12 cm).

## Plan prac
| Etap | Zakres | Test zaliczający |
| --- | --- | --- |
| 1 | wizja + mapowanie, tryb `--dry-run` | ≥ 20 FPS, kąty zmieniają się płynnie |
| 2 | firmware na jednym serwie | reaguje na ramki z Serial Monitora, złe ramki odrzucone |
| 3 | połączenie Python ↔ Arduino | zasłonięcie kamery → powrót do spoczynku po 0,5 s |
| 4 | kalibracja na złożonym ramieniu | pełny ruch dłoni bez uderzeń i buczenia |
| 5 | IK i chwytanie | klocek Jenga przeniesiony 5 razy z rzędu |
| 6 | oddanie | README, film, scenariusz pokazu |
