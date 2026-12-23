# Diagnostyka i kalibracja stanowiska

> **R2** · Rozpocznij od `python -m tools.audit_r2` i kontroli opisanych w [odbiorze](16_odbior.md). W protokole zapisz profil chwytaka i faktyczne odległości między osiami.

Polecenia wykonuj w katalogu głównym po instalacji requirements-dev.txt. Przed pierwszym testem ruchu sprawdź mocowanie, dostęp do wyłącznika zasilania serw oraz wolną przestrzeń. Otwarcie portu USB może zresetować płytkę i odciąć impulsy serw. Ramię może wtedy opaść. Starszy firmware od razu porusza serwami. Programowy STOP wymaga działającej komunikacji.

## 1. Kontrola bez ruchu

```bash
python -m tools.diagnostics
python -m tools.diagnostics --model
python -m tools.diagnostics --camera
python -m host.main --dry-run --log pokaz.log
```

Pierwsze polecenie porównuje YAML i nagłówek firmware. Drugie przetwarza czarny obraz testowy, więc wynik 0 dłoni jest oczekiwany. Trzecie pobiera jedną klatkę. W podglądzie sprawdź stabilność punktów dłoni, gest otwarcia i pięść. W trybie dry-run program nie otwiera portu.

## 2. Płytka i czujnik

Zacznij z odłączonym zasilaniem serw, z wgranym arm_controller. Zamknij monitor portu i podstaw właściwy port.

```bash
python -m tools.diagnostics --port COM3 --samples 25
```

Po READY program wysyła tylko STOP, próbę sesji i P. Zachowanie po resecie sprawdza osobno [próba resetu USB](46_rozruch.md). Porównaj zakres odczytów FSR bez nacisku i przy kontrolowanym nacisku. Dobierz próg zatrzymania powyżej szumu, a próg zwolnienia poniżej niego. Odczyt ADC nie jest pomiarem w niutonach. POS podaje kąty obliczane przez sterownik. Panel pokazuje również wiek odpowiedzi w sekundach i liczbę błędów. Po włączeniu --log dziennik obejmuje status, FSR, utratę i odzyskanie portu, widoczność dłoni oraz błędy kamery. Plik ma limit 1 MB i dwie kopie rotacyjne.

## 3. Ustawienia

```bash
python -m tools.calibration --channel 0
python -m tools.calibration --channel 3 --out ../proba
```

Bez dodatkowych parametrów eksport tworzy kopię kontrolną. Na podstawie pomiarów dodaj --rest KAT, --pulses MIN MAX (µs), --direction 1 lub -1 dla chwytaka i --fsr PROG ZWOLNIENIE. Opcje FSR i kierunek dotyczą całego chwytaka. Każdy eksport wymaga nowego katalogu. Aby połączyć pomiary kilku kanałów, podaj poprzedni plik jako --config ../proba/config.yaml i nowy katalog jako --out.

Eksport nie porusza ramieniem. Do ustawień przed montażem służy [servo_setup](../tools/servo_setup/README.md). Ten szkic po starcie centruje wszystkie kanały i ma stały zakres impulsów. Na odłączonym od mechaniki serwie można zmieniać zadany kąt o 1° poleceniami kanał i kąt. Szkic serwisowy nie obsługuje FSR ani ograniczeń arm_controller. Przed pracą na złożonym ramieniu przywróć arm_controller.

Porównaj kopię z host/config.yaml. Po akceptacji przenieś wyłącznie zatwierdzone ustawienia do host/config.yaml, wykonaj poniższe polecenia i ponownie wgraj arm_controller. Zachowaj zakres protokołu 0–180°. Dla MG946R sprawdź oddzielnie kanały 0 i 3.

```bash
python tools/sync_config.py
python tools/sync_config.py --check
python -m pytest -q
```

## 4. Przed pokazem

Sprawdź na stanowisku zachowanie podczas STOP, pauzy, zaniku obrazu, resetu USB i braku dłoni. Potwierdź kierunki, spoczynek, brak kolizji i działanie FSR. Zmierz napięcie pod obciążeniem. Próbę przenoszenia klocka rozpocznij po pozytywnych wynikach. Zanotuj pięć kolejnych prób i czas ich wykonania.
