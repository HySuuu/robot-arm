# Pierwsze uruchomienie • 515

**Stan: niewykonane.** Zatrzymaj się na pierwszym punkcie, którego nie możesz zaznaczyć.

## A. Bez zasilania serw

- [ ] [montaż](04_montaz.md) zakończony, sprężyny **zdjęte**
- [ ] ramię podparte blisko pozycji spoczynkowej 90, 75, 110, 90, 90, 90°
- [ ] wolna przestrzeń co najmniej 60 cm wokół podstawy, nikt nie stoi w zasięgu
- [ ] wtyki serw zgodne z nadrukiem, żadna żyła nie wystaje z zacisku
- [ ] brak zwarcia między V+ i GND, sprawdzony miernikiem przy odłączonym zasilaczu
- [ ] [arm_controller wgrany](78_instalacja.md), `check_reset` bez wyniku NIEZGODNE
- [ ] `python -m tools.diagnostics --port COM3 --samples 25` odczytuje FSR

## B. Zasilacz bez ramienia

- [ ] osoba z uprawnieniami odebrała stronę 230 V, PE, obudowę i bezpiecznik toru 5 V
- [ ] przewód V+ odłączony od Motorino, napięcie na jego końcu 5,0–5,3 V, biegunowość zgodna
- [ ] wyłącznik roboczy rzeczywiście odcina +5 V

Wyłącz zasilacz, poczekaj aż napięcie spadnie i podłącz V+ do Motorino.

## C. Pierwszy ruch, jedna oś

Jedna osoba obsługuje Studio, druga trzyma rękę przy wyłączniku. Ramię nadal jest podparte, ale podpora nie może zablokować ruchu.

1. Podłącz USB. Otwórz Studio → Sprzęt → Stanowisko serwisowe i wybierz port.
2. Naciśnij Połącz. Oczekiwany stan to blokada, bez ruchu.
3. Włącz zasilanie serw. **Żadne serwo nie powinno ruszyć.** Jeśli rusza, wyłącz i sprawdź wersję firmware.
4. Zacznij od chwytaka, potem obrót, nadgarstek, łokieć, bark i na końcu podstawa. Zaznacz zgodę i wykonaj jeden krok +1°. Pierwszy krok włącza oś i może ją gwałtownie doprowadzić do kąta spoczynkowego.
5. Zapisz, w którą stronę ruszyła oś. Zły kierunek lub przeskok oznacza powrót do [kalibracji](80_kalibracja.md).
6. Naciśnij STOP programowy. Kolejne kroki mają być odrzucone.

Po każdej osi: serwo nie buczy głośno, nie grzeje się i nie opiera o ogranicznik.

## D. Uzbrojenie i zatrzymanie

- [ ] po Połącz i uzbrojeniu serwa włączają się po kolei przez około 2,4 s
- [ ] STOP zatrzymuje ruch w trakcie przejazdu
- [ ] zamknięcie programu zatrzymuje ramię po 0,5 s, a serwa dalej trzymają
- [ ] reset Uno odcina impulsy i ramię opada na podporę
- [ ] wyłącznik roboczy odcina serwa
- [ ] wynik po wyjęciu kabla USB zapisany, bo Uno traci wtedy zasilanie

Te próby opisują dokładniej [rozruch](46_rozruch.md) i [stany sterownika](47_stany.md).

## E. Pełny zakres

1. Przejedź każdą osią osobno do jej limitów krokami. Obserwuj przewody i prześwity.
2. Zmierz napięcie w ruchu. Poniżej 4,8 V przerwij próbę.
3. Odłącz zasilanie, podeprzyj ramię przy około 114° i [załóż sprężyny](04_montaz.md). Powtórz bark krokami od 114° w obie strony.
4. Wykonaj [pomiary elektroniki](59_pomiary.md), potem [kalibrację](80_kalibracja.md).
5. Klocek wprowadź dopiero po kalibracji FSR. Wieżę i autonomię zostaw w symulatorze do [odbioru](76_odbior_koncowy.md).

## Wyłączanie

Podeprzyj ramię → STOP → wyłącznik serw → zasilacz → USB. Bez podpory ramię opadnie.
