# Oprogramowanie

> **R2** · Gesty wyznaczają pozycję nadgarstka. Cel XYZ wyznacza środek między końcami szczęk Jengi. Konfigurację z pliku host/config.yaml porównasz z oboma nagłówkami przez `python tools/sync_config.py --check`.

## Architektura
```
Kamera ─▶ Laptop (Python)                 ─USB─▶  Maker Uno           ─I²C─▶ Motorino ─PWM─▶ 6 serw
          ├ OpenCV: klatki 640×480          115200  ├ parsowanie ramek
          ├ MediaPipe Hands: 21 punktów     ~30/s   ├ limity kątów + rampa
          ├ mapowanie → 6 kątów                     └ watchdog 500 ms
          ├ filtr (EMA, One Euro lub Kalman) + martwa strefa
          └ wysyłka ramki
```
Cała „inteligencja” jest w Pythonie; Arduino jest proste, ale bezpieczne: przycina kąty do limitów, wygładza ruch i po 500 ms bez ramek zatrzymuje ramię w miejscu. Gdy brakuje tylko celów, a program nadal odpytuje `<P>`, wraca do spoczynku. Watchdog **nie rusza chwytaka** – chwilowa utrata dłoni w kadrze nie upuszcza trzymanego klocka. Jawne `<H>` wraca do spoczynku razem z chwytakiem.

## Protokół szeregowy (115200 8N1)
| Laptop → Arduino | Znaczenie |
| --- | --- |
| `<a0,a1,a2,a3,a4,a5>` | kąty kanałów 0–5 (całkowite, 0–180) |
| `<H>` | pozycja spoczynkowa (również chwytak) |
| `<S>` / `<R>` | stop (ignoruj kąty) / uzbrój lub wznów |
| `<P>` | odczyt pozycji i nacisku (`POS a0,...,a5 F=123`) |
| `<I>` | wersja protokołu i funkcje |
| `<N5A3C>`, `<@5A3C0001:R*CRC4>` | nowa sesja, polecenie z sesją, numerem i sumą kontrolną |

| Arduino → laptop | Znaczenie |
| --- | --- |
| `READY` | po starcie (otwarcie portu resetuje Uno – czekać na READY) |
| `ERR <opis>` | odrzucona ramka, np. `ERR arm` przed uzbrojeniem |
| `PROTO 2 01BF` | wersja i funkcje, przed READY i po `<I>` |
| `SESSION 5A3C`, `ACK #0001` | potwierdzenie sesji i polecenia |
| `POS a0,...,a5 F=123` | odpowiedź na `<P>` (kąty i odczyt FSR z A0) |

Po READY i po utracie łączności ruch wymaga `<R>`. Przejścia opisują [stany sterownika](47_stany.md), a format ramek [protokół 2](49_protokol.md).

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
Wielkość dłoni → wysięg nadgarstka `r`, wysokość dłoni → wysokość `z` (zakresy `kinematics.r_range_mm`, `z_range_mm`), L1 = 200 mm, L2 = 180 mm, chwytak domyślnie poziomo (`--no-level` – pochylenie z dłoni).
Konwencja serw: `bark = θ1` (elewacja), `łokieć = −θ2` (zgięcie), `nadgarstek = 90° + θ3`; zera i znaki (`*_zero_deg`, `*_sign`) do potwierdzenia przy kalibracji.
Gdy rozwiązanie wychodzi poza limity barku lub łokcia, wybierany jest najbliższy osiągalny punkt nadgarstka (a nie przycinanie każdego serwa osobno), a podgląd `--viz-2d` oznacza cel na pomarańczowo.

## Klawisze
| Klawisz | Kamera | Replay |
| --- | --- | --- |
| `s` | uzbrój, STOP / wznów | uzbrój, STOP / wznów |
| `Spacja` | STOP / wznów | pauza |
| `n` | – | krok o klatkę |
| `i` | tryb bezpośredni / IK | tryb bezpośredni / IK |
| `h`, `p` | `<H>`, `<P>` | `<H>`, `<P>` |
| `r` | nagrywanie `.npz` | od początku |
| `q`, `Esc` | wyjście | wyjście |

Po utracie portu ramię stoi, a aplikacja okienkowa czeka na klawisz s, potem próbuje połączyć się co najmniej co 2 s. Ze starszym firmware próbuje od razu. Po odzyskaniu USB lub kolejnym READY na otwartym porcie host wysyła STOP i blokuje ruch do ręcznego wznowienia klawiszem s. W replay najpierw wyłącz pauzę. Tryb bez okna przerywa odtwarzanie przy utracie łączności lub wykrytym resecie. Bez połączenia nie ma potwierdzenia stanu sprzętu. Po resecie serwa nie mają impulsów do uzbrojenia, więc przed połączeniem podeprzyj ramię.

### Nagrania i sterowanie

- Domyślny NPZ zawiera `frames` o wymiarach (N, 21, 3), `times` w sekundach i `gaps` oznaczające przerwy przed klatką. Pierwsza widoczna dłoń rozpoczyna odtwarzanie. Odstępy między kolejnymi próbkami obejmują zanik śledzenia. Przerwa przerywa liczenie gestu. Długa przerwa może uruchomić watchdog.
- NPY przechowuje tylko punkty. Odtwarzanie korzysta z FPS kamery w konfiguracji. Opcja `--replay-fps` narzuca stałe dodatnie tempo w obu formatach.
- Replay bez okna z portem wymaga opcji `--arm`, która uzbraja ramię od razu po połączeniu. Uwzględnia odstępy czasowe. Do symulacji czasu bez urządzenia służy `--realtime`. Wysyłka jest ograniczona przez `serial.send_hz`. Zbyt gęste cele pośrednie mogą zostać pominięte. W pętli historia wyników obejmuje najwyżej jeden przebieg.
- Spacja w replay wstrzymuje odtwarzanie i wysyła STOP. Klawisz n przesuwa tylko podgląd. Ręczny STOP dodatkowo zatrzymuje automatyczne przesuwanie nagrania. Po wznowieniu odtwarzanie nie nadrabia opuszczonego czasu. Przy zatrzymaniu wyjście nie wysyła H. Koniec nagrania bez pauzy pozostawia powrót watchdogowi, a zwykłe zamknięcie poza STOP wysyła H, co obejmuje chwytak. Program czeka do 6 s na koniec powrotu, zanim zamknie port.
- Po nieudanym odczycie obrazu program ponawia odczyt. Po drugim błędzie żąda STOP i raz otwiera kamerę ponownie. Po odzyskaniu obrazu wznów klawiszem s. Po kolejnym błędzie program kończy pracę. Brak dłoni w poprawnym obrazie nadal obsługuje watchdog.

## Plan prac
| Etap | Zakres | Test zaliczający |
| --- | --- | --- |
| 1 | wizja + mapowanie, tryb `--dry-run` | ≥ 20 FPS, kąty zmieniają się płynnie |
| 2 | firmware na jednym serwie | reaguje na ramki z Serial Monitora, złe ramki odrzucone |
| 3 | połączenie Python ↔ Arduino | zasłonięcie kamery → powrót do spoczynku po 0,5–0,75 s |
| 4 | kalibracja na złożonym ramieniu | pełny ruch dłoni bez uderzeń i buczenia |
| 5 | IK i chwytanie | klocek Jenga przeniesiony 5 razy z rzędu |
| 6 | oddanie | README, scenariusz pokazu |

## Awarie i nagrania

- Przy błędzie inicjalizacji PCA9685 lub zapisu PWM program wyłącza wyjścia przez OE i zgłasza `ERR PWM`. Do resetu odrzuca każdą ramkę. Ramię może opaść po utracie momentu. Po wykryciu tego błędu host blokuje automatyczne ponowne połączenie. Przed resetem sprawdź układ przy odłączonym zasilaniu serw, następnie uruchom program ponownie.
- STOP w oknie oznacza żądanie zatrzymania. Protokół nie potwierdza fizycznego położenia. Pozycję spoczynkową ustawia dopiero uzbrojenie, bez rampy.
- Nagranie na żywo dzieli się na pliki po 9000 widocznych klatek (około 5 minut przy 30 FPS). Kolejne części otrzymują osobne nazwy i własny czas początkowy. Nagła utrata procesu może usunąć ostatnią niezapisaną część.
- Opcja `--loop` wymaga okna. Przerwy w pliku NPZ są zachowywane, w trybie bez okna z USB host sprawdza port w czasie oczekiwania co najwyżej co 50 ms plus czas obsługi.

## Rozszerzenie Q od etapu 26

Po aktualizacji firmware ustawienie `serial.precise_angles: true` włącza ramki
`<Q5500,6649,10480,3831,9000,14252>`. Sześć nieujemnych liczb całkowitych
0–18000 oznacza setne stopnia. Sterownik obsługuje równolegle stary format.
Odpowiedź POS nadal podaje całe stopnie. [Procedura i ograniczenia](15_prototyp.md).
