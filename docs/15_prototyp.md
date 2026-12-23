# Robot-arm • odbiór prototypu po etapie 28

> **R2** · Stare wyniki prób ruchu dotyczą wcześniejszego prototypu. Powtórz kontrolę dla bieżącego zestawu STL. Poniżej przeliczono tabelę statyki dla R2.

## 25. Karta montażu

Porównaj części z kompletacja.csv. Najpierw przymiarka bez zasilania,
bez kleju i bez napędzania mechanizmu serwem. Puste pola oznaczają brak pomiaru.

| Element | Próba | Pomiar przed / po, korekta |
|---|---|---|
| Przednia listwa i szczęka | Zaznacz miejsce styku na nakładce, sprawdź przyleganie bez dociągania śrubą. | |
| Prowadnice | Przesuń każdą listwę osobno, następnie obie z zębatką bez serwa. Sprawdź zacięcia na całej drodze. | |
| Szczęki | Zmierz rozstaw z obu stron przy 25 i 75 mm. Zapisz różnicę po otwieraniu i zamykaniu. | |
| Czopy i łożysko | Sprawdź osiowość, opór ruchu i luz boczny bez napędu. | |
| Gniazda serw | Sprawdź uszy, orczyki i wyjścia przewodów według dokumentu 09. | |
| Bark | Zmierz wysokość osi od blatu, nominalnie 116,15 mm: 109,15 mm i 7 mm płyty. | |
| Przewody | Sprawdź zapas i brak naprężenia w planowanych pozycjach. | |

W modelu przednia listwa i szczęka mają wspólne ok. 0,468 mm³ przy górnej
powierzchni listwy. Maksymalne 0,173 mm to głębokość lokalnego przenikania
w osi Z. Nie zdejmuj tej warstwy z całej powierzchni. Jeśli po przymiarce
widać punkt oporu, popraw tylko ten punkt na nakładce, oczyść i przymierz
ponownie. Nie zmieniaj profilu zębów ani prowadnic. Przy przekoszeniu
sprawdź wypaczenie części i otwory, zanim zdejmiesz więcej materiału.

## 26. Protokół

Domyślnie host wysyła całe stopnie. Najpierw wgraj nowy arm_controller
przy wyłączonym zasilaniu serw. Dopiero potem w host/config.yaml w sekcji
serial ustaw precise_angles na true i uruchom host ponownie. Starszy firmware
odrzuci Q. Powrót do false przywraca stary protokół. Nie ma autonegocjacji.
Format i przykład podaje dokument 06. Limity, STOP, watchdog i blokada FSR
są wspólne dla obu formatów. POS opisuje stan zadany przez sterownik,
bez pomiaru położenia wału.

## 27. Testy offline

Z katalogu repozytorium wykonaj osobno poniższe polecenia.

```bash
python -m tools.check_tower
python -m tools.check_servos --protocol legacy
python -m tools.check_servos --protocol Q
python -m tools.check_servos --protocol Q --ramp
python -m tools.load_budget
```

Pobranie z podajnika odbywa się na Z = 3 mm. Zwolnienie na Z warstwy + 19 mm
zachowuje nominalny spadek klocka 16 mm. Pierwsze polecenie sprawdza model
klocka i nominalną trajektorię. Pozostałe testy ruchu sprawdzają ramię,
stół i wcześniej ustawione klocki przy założeniu poprawnego odkładania.
Nie symulują chwytu po kwantyzacji. Kod wyjścia 1 oznacza wykrytą kolizję
lub prześwit szczęk poniżej --margin (domyślnie 1 mm, próg diagnostyczny).
Opcja --no-pwm pomija kwantyzację impulsów. Przy 50 Hz i 500–2500 µs
jeden krok PCA9685 odpowiada nominalnie ok. 0,439°. Dokładność zapisu
komendy 0,01° nie oznacza takiej dokładności wału.

Opcja --ramp modeluje kolejne podniesienia od ich pierwszego węzła,
30 komend/s, krok 10 ms i limity prędkości z konfiguracji. Zakłada brak
opóźnień USB, brak nacisku na FSR i osiągnięcie pozycji początkowej.
Nie uwzględnia dojazdu z domu, tolerancji zegara, bezwładności, ugięcia,
luzów ani całej geometrii przewodów. Wyniki dotyczą próbek. Błąd TCP
jest odległością od nominalnej końcówki w tym samym czasie.

**Archiwum sprzed R2.** Nie stosuj tych błędów TCP jako kryteriów odbioru.

| Tryb | Próbki | Min. Z szczęk [mm] | Maks. błąd TCP [mm] | Kolizje ramienia |
|---|---:|---:|---:|---:|
| Całe stopnie bez PWM | 1291 | 3,803 | 3,386 | 0 |
| Q bez PWM | 1291 | 3,014 | 0,033 | 0 |
| Całe stopnie z PWM | 1291 | 3,934 | 4,491 | 0 |
| Q z PWM | 1291 | 3,184 | 1,778 | 0 |
| Całe stopnie z PWM i rampą | 10209 | 3,506 | 6,289 | 0 |
| Q z PWM i rampą | 10209 | 3,184 | 5,274 | 0 |

## 28. Masa, moment i zasilanie

Narzędzie load_budget oblicza objętości i środki geometryczne z trójkątów STL.
Przyjęto przykładowo 1,27 g/cm³, pełne czopy, listwy i zębatkę, a dla reszty
trzy udziały materiału w objętości bryły, łącznie ze ściankami. Są to scenariusze,
nie procenty wypełnienia slicera. Przyjęte masy serw 2–5 to 60, 55, 14 i 14 g,
osprzętu 35 g przy 456,85 mm od barku i klocka 18 g przy 552,85 mm. Serwa 0 i 1
nie obciążają unoszonego ramienia własną masą.

| Udział | Masa unoszona z klockiem | Bark | Łokieć | Nadgarstek |
|---|---:|---:|---:|---:|
| 50% | 504,9 g | 16,59 | 7,50 | 2,03 |
| 65% | 579,9 g | 18,85 | 8,50 | 2,30 |
| 80% | 654,9 g | 21,11 | 9,51 | 2,57 |

Momenty w kgf·cm to suma iloczynów gramów i poziomych odległości od osi
w mm podzielona przez 10 000. Poziome wyprostowanie służy wyłącznie
do obliczeń poza limitem barku. Nie zadawaj tej pozycji. Model nie liczy
przyspieszeń, obrotu podstawy ani prądu z momentu. Liczba 20 kgf·cm w BOM
nie potwierdza dopuszczalnego obciążenia ciągłego przy 5 V.

Zważ części osobno i skopiuj wiersz JSON z wyniku do masy.json. Zastąp
wartości pomiarami w gramach. Możesz podać tylko znane pola, np.
`{"ramie": 70, "klocek": 18}`. Pozostałe pozostaną oszacowane.
Uruchom `python -m tools.load_budget --masses masy.json`.

Zasilacz z R7 ma 5 V i 18 A, ale obwód serw ogranicza zacisk śrubowy Motorino.
Karta Joy-IT podaje dla niego 6 A, czyli 30 W przy 5 V. Dla sześciu równocześnie
pracujących serw średnia 1 A na kanał wyczerpuje tę granicę. Przykładowe
obciążenie 1,5 + 1,5 + 1,5 + 1 + 0,4 + 0,4 A przekracza ją o 0,3 A.
To przykład arytmetyczny. Rzeczywiste prądy w tym samym momencie podaj
kolejno po --currents dla kanałów 0–5. Granice pochodzą z sekcji power
w host/config.yaml. Do oceny wspólnego zasilania zapisz także szczyt
na całej linii i minimalne napięcie według dokumentu 05.

| Próba | Prąd szczytowy [A] | Min. napięcie [V] | Reset, drgania, uwagi |
|---|---|---|---|
| Spoczynek | | | |
| Pojedyncza oś bez obciążenia | | | |
| Ruch wspólny bez klocka | | | |
| Chwyt po kalibracji FSR | | | |

Do oceny napędów potrzebne są pomiary oraz dane serw przy faktycznym napięciu.
Pozostaw automatyczną wieżę w symulatorze.
