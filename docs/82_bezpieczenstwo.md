# Bezpieczeństwo, awarie i konserwacja • 518

## Zasady

- **Prototyp nie jest odebrany.** Bez protokołu osoby z uprawnieniami nie włączaj zasilacza 230 V.
- STOP w programie i wyłącznik roboczy nie są certyfikowanym wyłącznikiem awaryjnym.
- Po odcięciu zasilania ramię opada. Podpieraj je przy każdym włączaniu i wyłączaniu.
- W zasięgu ramienia, około 60 cm od osi, nie trzymaj rąk ani twarzy. Podczas pokazu wyznacz strefę dla publiczności.
- Nie zostawiaj zasilonego ramienia bez opieki. Zatrzymane serwa nadal pobierają prąd i się grzeją.
- Sprężyny zakładaj i zdejmuj w okularach, przy wyłączonym zasilaniu.
- Nie pracuj przy przewodach i mechanice pod napięciem.

## W razie zagrożenia

1. Odetnij zasilanie serw wyłącznikiem albo odłącz zasilacz. Nie licz na sam program.
2. Nie łap opadającego ramienia ręką.
3. Przy dymie, zapachu lub iskrzeniu odłącz sieć i nie włączaj ponownie.
4. Zapisz, co się stało, zanim zmienisz ustawienia.

## Co robi ramię po awarii

| Zdarzenie | Zachowanie | Wznowienie |
| --- | --- | --- |
| STOP w programie | zatrzymanie, serwa trzymają | Wznów lub `s` |
| Utrata łączności przez 0,5 s | zatrzymanie w miejscu, serwa trzymają | połączenie i ponowne uzbrojenie |
| Brak dłoni w kadrze, USB działa | zatrzymanie, potem powrót do spoczynku | pokaż dłoń |
| Reset Uno | brak impulsów, ramię może opaść | ponowne uzbrojenie |
| Wyjęty kabel USB | Uno traci zasilanie, zachowanie wymaga próby | połączenie i uzbrojenie |
| Błąd PWM lub I²C | impulsy wyłączone, ramię może opaść | reset po usunięciu przyczyny |
| Wyłącznik serw | brak zasilania, ramię opada | podeprzyj, uzbrój od nowa |

## Komunikaty sterownika

| Komunikat | Przyczyna | Co zrobić |
| --- | --- | --- |
| `ERR arm` | brak uzbrojenia | sprawdź stanowisko i uzbrój |
| `ERR stop` | sterownik w STOP | wznów, gdy jest bezpiecznie |
| `ERR PWM` | brak odpowiedzi PCA9685 | wyłącz serwa, sprawdź nakładkę, zresetuj |
| `ERR session`, `ERR stale` | ramka z innego lub starego połączenia | rozłącz i połącz ponownie |
| `ERR crc`, `ERR format`, `ERR overflow` | uszkodzona ramka | sprawdź kabel USB i drugi program na porcie |
| `ERR range`, `ERR count`, `ERR cmd`, `ERR empty` | błędna ramka | sprawdź wersję programu lub własny skrypt |
| `ERR limit`, `ERR jog`, `ERR service` | krok poza limitem albo bez zgody | zaznacz zgodę ponownie, zmniejsz ruch |

## Najczęstsze problemy

| Objaw | Sprawdź |
| --- | --- |
| Brak portu COM | kabel z transmisją danych, sterownik CH340, zamknięty monitor Arduino |
| Brak READY | wgrany arm_controller, prędkość 115200, wybrana płytka Uno |
| Serwa nie ruszają | uzbrojenie, wyłącznik, napięcie na V+, wtyk według nadruku |
| Uno się resetuje w ruchu | spadek napięcia, wspólna masa, zasilanie serw z zasilacza, nie z USB |
| Serwo drży lub grzeje się | tarcie, ogranicznik, za duże obciążenie, napięcie pod obciążeniem |
| Końcówka trafia obok | kalibracja serw, TCP, wybrany profil narzędzia, luz szybkozłącza |
| Klocek wypada | progi FSR, guma, rozwarcie przy chwycie |
| Kamera nie wykrywa klocków | światło, mata, kalibracja, [warunki detekcji](66_detekcja_klockow.md) |
| Studio odrzuca trasę | zderzenie pokazane w podglądzie, wybrany chwytak, przeszkody w scenie |
| Obraz 3D nie działa | tryb CPU: `STUDIO3.cmd --cpu` albo `python -m studio3 --cpu` |
| Czarne okno kamery | inny program używa kamery, zły numer urządzenia |

## Dzienniki

```bash
python -m host.main --port COM3 --log praca.log --serial-log usb.jsonl
```

`praca.log` zawiera zdarzenia programu, `usb.jsonl` każdą ramkę z czasem. Do zgłoszenia błędu dołącz oba pliki, wersję z Pomoc → O programie i opis kroków. Przejrzyj je wcześniej, bo mogą zawierać ścieżki z nazwą użytkownika.

## Konserwacja

| Kiedy | Co |
| --- | --- |
| Przed każdym uruchomieniem | śruby płyty, pokrętło szybkozłącza, zaczepy sprężyn, izolacja przewodów |
| Po każdym pokazie | temperatura serw, luz osi, okładziny szczęk |
| Co około 10 godzin pracy | śruby czopów i orczyków, zadziory na zębatce, smar listew |
| Po upadku lub zderzeniu | pęknięcia wydruków przy otworach, zera serw, TCP |
| Po miesiącu przerwy | próba bez ładunku i powtórzenie [pierwszego uruchomienia](79_pierwsze_uruchomienie.md) od części C |

Terminy są propozycją do poprawienia po pierwszych godzinach pracy. Pękniętej części nie sklejaj, tylko wydrukuj nową. Po wymianie serwa wróć do kroku 1 [kalibracji](80_kalibracja.md).
