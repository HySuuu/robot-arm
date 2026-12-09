# Firmware – arm_controller

Program na Maker Uno sterujący sześcioma serwami przez Motorino. Specyfikacja: [docs/06_software.md](../../docs/06_software.md).

## Wymagania
- Arduino IDE 2.x albo PlatformIO, płytka: Arduino Uno
- Biblioteka **Adafruit PWM Servo Driver Library**
- Sterownik CH340 (Maker Uno), jeśli system nie widzi portu

## Do zrobienia
- [ ] odbiór i walidacja ramek `<a0,...,a5>` oraz komend `<H>`, `<S>`, `<R>`, `<P>`
- [ ] limity kątów, rampa prędkości, watchdog 500 ms
- [ ] start serw po kolei (zasilacz 4 A)
- [ ] wartości `PULSE_MIN/MAX`, `MIN/MAX_DEG`, `REST_DEG` z kalibracji

Uwaga: Motorino zajmuje pin **D7** (włączanie wyjść PCA9685) – ustaw go na `OUTPUT`, `LOW` i nie używaj do niczego innego.
