# Instalacja firmware i Studio • 513–514

Komendy wykonuj w głównym katalogu projektu.

## Potrzebne programy

| Do czego | Program |
| --- | --- |
| Studio 3 i narzędzia | Python 3.12 x64, działa też 3.11 |
| Fizyka PyBullet | Python 3.11, osobne środowisko |
| Firmware | Arduino IDE 2 albo Arduino CLI |
| Port USB w Windows | sterownik CH340, jeśli Menedżer urządzeń nie pokazuje portu COM |

## Studio 3 w Windows

1. Zainstaluj Python 3.12 x64 z opcją uruchamiania przez `py`.
2. Rozpakuj projekt do zwykłego folderu, nie uruchamiaj go z ZIP.
3. Otwórz `STUDIO3.cmd`. Pierwszy raz potrzebny jest internet, bo skrypt tworzy `.venv-qt` i pobiera biblioteki.
4. Gdy obraz 3D nie działa, uruchom `STUDIO3.cmd --cpu`.

Paczkę bez Pythona opisuje [wydanie przenośne](37_wydanie.md).

## Studio 3 w Linux

```bash
python3.12 -m venv .venv-qt
. .venv-qt/bin/activate
python -m pip install -r requirements-studio3.txt -r requirements-gl.txt
python -m studio3
```

Brak dostępu do portu USB oznacza zwykle brak grupy `dialout`. Dodaj ją przez `sudo usermod -aG dialout $USER` i zaloguj się ponownie.

## Osobne środowiska

| Plik | Zawartość | Uwaga |
| --- | --- | --- |
| requirements-studio3.txt | Studio 3 | używa OpenCV bez okien |
| requirements-gl.txt | szybki podgląd 3D | dodatek do Studio 3 |
| requirements.txt | sterowanie dłonią i Studio R2 | używa innego pakietu OpenCV |
| requirements-dev.txt | testy i narzędzia | zawiera requirements.txt |
| requirements-studio3-dev.txt | testy Studio 3 | zawiera requirements-studio3.txt |
| requirements-physics.txt | PyBullet | Python 3.11 |

Nie łącz `requirements.txt` i `requirements-studio3.txt`, bo dwa pakiety OpenCV nadpisują te same pliki.

Do sterowania dłonią pobierz jeszcze model według [models/README.md](../models/README.md).

## Firmware

**Wyłącz zasilanie serw na czas wgrywania.** Uno zasila się z USB.

W Arduino IDE:

1. W Menedżerze bibliotek zainstaluj **Adafruit PWM Servo Driver Library** razem z Adafruit BusIO.
2. Otwórz `firmware/arm_controller/arm_controller.ino`. Pozostałe pliki muszą być w tym samym folderze.
3. Wybierz płytkę **Arduino Uno** i port, potem Wgraj.
4. Zamknij monitor portu, bo blokuje połączenie ze Studio.

To samo w Arduino CLI, z wersjami używanymi w GitHub Actions:

```bash
arduino-cli core update-index
arduino-cli core install arduino:avr@1.8.8
arduino-cli lib install "Adafruit BusIO@1.17.4" "Adafruit PWM Servo Driver Library@3.0.3"
arduino-cli compile -b arduino:avr:uno firmware/arm_controller
arduino-cli upload -b arduino:avr:uno -p COM3 firmware/arm_controller
```

`COM3` zamień na swój port. Listę pokazuje `arduino-cli board list`.

Po każdej zmianie `host/config.yaml` odśwież nagłówki i wgraj program ponownie:

```bash
python tools/sync_config.py
python tools/sync_config.py --check
```

## Kontrola instalacji

```bash
python -m tools.release_gate
python -m tools.diagnostics
python -m tools.check_reset --port COM3 --out reset.json --servos-unpowered
```

Pierwsze polecenie sprawdza pliki projektu, drugie zgodność ustawień z nagłówkiem. Trzecie wymaga podłączonego Uno i odłączonego zasilania serw. Kompilacji i wgrania nie sprawdzono jeszcze na prawdziwej płytce.
