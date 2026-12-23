# Firmware – arm_controller

Program na Maker Uno sterujący sześcioma serwami przez Motorino (PCA9685) z obsługą czujnika nacisku FSR na `A0`. Specyfikacja: [docs/06_software.md](../../docs/06_software.md).

## Pliki
- `arm_controller.ino` – szkic Arduino (I²C/PCA9685, pin `D7`, pętla główna bez `delay()`).
- `arm_logic.h` – niezależna od sprzętu logika sterownika (parser ramek, limity, rampa prędkości, watchdog 500 ms, zatrzymanie chwytaka z FSR).
- `controller_config.h` – parametry sterownika, ich wartości domyślne i przeliczanie kątów na PWM.
- `config.h` – stałe generowane automatycznie z [host/config.yaml](../../host/config.yaml).

## Wymagania
- Arduino IDE 2.x albo PlatformIO, płytka: **Arduino Uno**
- Biblioteka **Adafruit PWM Servo Driver Library**
- Sterownik CH340 (Maker Uno), jeśli system nie widzi portu

## Synchronizacja konfiguracji
Po każdej zmianie limitów, pozycji spoczynkowej, `direction`, progów FSR lub `pulse_min_us`/`pulse_max_us` w `host/config.yaml` zaktualizuj `config.h` przed wgraniem szkicu:

```bash
python tools/sync_config.py
```

Sprawdzenie zgodności bez zapisu (uruchamiane również w `pytest`, razem z testami logiki w C++ – `tests/test_firmware_logic.cpp`, wymaga `g++`):

```bash
python tools/sync_config.py --check
```

## Szybki test w Serial Monitorze (115200, „Nowa linia”)
Po otwarciu portu poczekaj na `READY`. Serwa dostają impulsy dopiero po `<R>`, po kolei przez ok. 2,4 s:

| Wysyłka | Oczekiwana reakcja |
| --- | --- |
| `<110,75,110,90,90,90>` przed `<R>` | `ERR arm`, sterownik czeka na uzbrojenie |
| `<P>` | `POS 90,75,110,90,90,90 F=0` (aktualne kąty i odczyt FSR) |
| `<R>` | pierwszy kanał włącza się od razu. Po 500 ms bez kolejnej ramki włączanie się przerywa. Powtarzaj `<R>`, aż ruszy szósty |
| `<R>`, zaraz potem `<110,75,110,90,90,90>` | płynny ruch podstawy na 110°, po 500 ms bez kolejnej ramki zatrzymanie w miejscu. Kolejny ruch wymaga ponownie `<R>` |
| `<S>` | natychmiastowe zatrzymanie (ignoruje kolejne kąty i watchdog) |
| `<R>` | uzbrojenie po starcie, wznowienie po STOP |
| `<H>` | płynny powrót do pozycji spoczynkowej (również chwytak) |
| `<1,2,3>` / `<200,90,90,90,90,90>` / `<X>` | odrzucenie ramki (`ERR count`, `ERR range`, `ERR cmd`) |

## Stan prac
- [x] odbiór i walidacja ramek `<a0,...,a5>` oraz komend `<H>`, `<S>`, `<R>`, `<P>`
- [x] oczekiwanie na uzbrojenie, sesja i numery poleceń, blokada po awarii I²C ([stany](../../docs/47_stany.md))
- [x] limity kątów, rampa prędkości, zatrzymanie po 500 ms ciszy w USB
- [x] brak impulsów po resecie, start serw po kolei po `<R>` ([rozruch](../../docs/46_rozruch.md))
- [x] obsługa czujnika nacisku FSR (`A0`) z histerezą podczas zamykania chwytaka
- [x] automatyczna synchronizacja `config.h` z `host/config.yaml`
- [ ] wartości `PULSE_MIN/MAX`, `MIN/MAX_DEG`, `REST_DEG`, `GRIP_DIRECTION` i `FSR_THRESHOLD` z kalibracji po montażu (Etap 4)

Uwaga: Motorino zajmuje pin **D7** (włączanie wyjść PCA9685) – szkic ustawia go na `OUTPUT`, `LOW` po starcie i `HIGH` po awarii; nie używaj go do niczego innego.
