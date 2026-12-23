# Elektronika i połączenia

> **R2** · Kanały sterownika pozostają wspólne z poprzednią wersją. Długości w tabeli pochodzą z modelu, a nie z pomiaru.

Pełny schemat: [schemat_polaczen.pdf](schemat_polaczen.pdf), źródło [schemat_polaczen.svg](schemat_polaczen.svg)

![Schemat połączeń](img/schemat_polaczen.png)

## Zasady
- Dwa obwody: Maker Uno zasilany z USB laptopa, serwa z zasilacza Mean Well LRS-100-5 (5 V, 18 A) przez wyłącznik roboczy. Wspólna masa – przez Motorino.
- Plus zasilacza przez zabezpieczenie i wyłącznik do zacisku V+ Motorino, minus prosto do GND. Gniazda DC na Motorino nie używamy.
- Wyłącznik IRS-101-8C/D odcina tylko +5 V serw. Nie jest certyfikowanym wyłącznikiem awaryjnym. Po odłączeniu zasilania ramię może opaść, więc najpierw je podeprzyj.
- Motorino zajmuje piny SDA, SCL i D7.
- Kolejność włączania: USB → wyłącznik serw. Wyłączanie odwrotnie. Skutki tej kolejności opisuje [rozruch](46_rozruch.md).

## Granice toru zasilania serw

Wartości z kart katalogowych i sklepu, bez pomiaru. Te same liczby są w sekcji `power` pliku host/config.yaml.

| Element | Dane | Źródło |
| --- | --- | --- |
| Zasilacz LRS-100-5 | 5 V, 18 A, 90 W, regulacja 4,5–5,5 V, próg przeciążenia 110–150% mocy | [karta Mean Well](https://www.meanwellaustralia.com.au/sites/default/files/2025-05/MEAN%20WELL%20LRS-100%20DATA%20SHEET.pdf) |
| Wyłącznik IRS-101-8C/D | 12 V DC, 20 A, styki 1 i 2, styk 3 to podświetlenie | [Botland](https://botland.store/switches-kolyskowe/6686-switch-on-off-irs-101-8c-d-12vdc-20a-with-5904422334932.html) |
| Zacisk śrubowy Motorino | 4,8–6 V, **maks. 6 A** | [karta Joy-IT](https://www.joy-it.net/files/files/Produkte/ARD-Moto3/ARD-Moto3-Datasheet.pdf) |
| Gniazda 5 × 20 mm z przewodami | sklep nie podaje prądu ani przekroju | [Botland](https://botland.store/fuses/5473-fuse-holder-5x20mm-with-wires-10pcs-5903351245982.html) |

Najsłabszym znanym elementem jest zacisk Motorino. Zasilacz może oddać trzykrotnie więcej, a jego zabezpieczenie zadziała dopiero powyżej 18 A. Nie ochroni więc zacisku, przewodów ani płytki. Tor +5 V wymaga osobnego zabezpieczenia nie większego niż obciążalność najsłabszego elementu, umieszczonego blisko zasilacza. Wartość i charakterystykę wkładki dobiera osoba z odpowiednimi kwalifikacjami po pomiarze prądów i sprawdzeniu gniazda oraz przewodów.

Budżet dla zmierzonych prądów liczy `python -m tools.load_budget --currents K0 K1 K2 K3 K4 K5`.

LF-20MG osiąga 20 kg·cm przy 6,6 V. Przy 4,8 V [sklep podaje](https://botland.store/standard-servos/3576-servo-powerhd-lf-20mg-standard-6939670200387.html) 16,5 kg·cm. Przy 5 V nie zakładaj pełnych 20 kg·cm.

## Strona sieciowa

LRS-100-5 to zasilacz montażowy z odsłoniętymi zaciskami 230 V AC. Podłączenie L, N i PE, obudowę, zabezpieczenie i odciążenie przewodu wykonuje i sprawdza osoba z odpowiednimi kwalifikacjami. Ten dokument nie jest instrukcją tego podłączenia. Nie uruchamiaj instalacji przed odbiorem.

## Kanały
| Kanał | Przegub | Serwo | Trasa od pokrywy | Przewód od Motorino |
| --- | --- | --- | ---: | ---: |
| 0 | Podstawa | MG946R | 14 cm | 29 cm |
| 1 | Bark | LF-20MG | 22 cm | 37 cm |
| 2 | Łokieć | LF-20MG | 40–41 cm | 57 cm |
| 3 | Nadgarstek (pochylenie) | MG946R | 58–63 cm | 79 cm |
| 4 | Obrót chwytaka | MG-90S | 62–73 cm | 88 cm |
| 5 | Chwytak | MG-90S | 70–86 cm | 101 cm |

Długości liczy z modelu `python -m tools.wire_lengths` dla całego zakresu osi. Ostatnia kolumna ma 15 cm zapasu w skrzynce. Długość przedłużacza to ta liczba minus zmierzony przewód serwa. Wcześniejsze szacunki 30, 40 i 50 cm były za małe dla kanałów 4 i 5. Rozrzut trasy mówi, ile luzu musi zostać w pętlach.

## Tabela połączeń

| Z | Do | Napięcie | Funkcja |
| --- | --- | --- | --- |
| Laptop, USB | Maker Uno, micro-USB | 5 V z USB | dane 115200 8N1 i zasilanie Uno |
| Uno D7 | Motorino OE | 5 V, logika | włączanie wyjść PWM, stan wysoki wyłącza |
| Uno A4 / SDA | Motorino SDA | 5 V, logika | I²C, PCA9685 pod adresem 0x40 |
| Uno A5 / SCL | Motorino SCL | 5 V, logika | I²C |
| Uno 5V, GND | Motorino 5V, GND | 5 V z USB | logika nakładki, wspólna masa |
| 5V | FSR → A0 | 0–5 V | odczyt 0–1023, bez biegunowości |
| A0 | 10 kΩ → GND | 0–5 V | dolna część dzielnika |
| Zasilacz +V | bezpiecznik F1 → wyłącznik 1 | 5 V DC | plus toru serw |
| Wyłącznik 2 | Motorino V+ | 5 V DC, do 6 A | zasilanie serw |
| Zasilacz −V | Motorino GND | 0 V | masa, bez wyłącznika i bezpiecznika |
| Motorino K0–K5 | serwa 0–5 | 5 V i PWM 50 Hz | impulsy 500–2500 µs |

Piny D7, A0, A4, A5, adres i impulsy sprawdza test z nagłówkiem firmware. Motorino zajmuje D7, SDA i SCL. R7 zawiera dwa czujniki FSR, a program odczytuje jeden. Przeznaczenie drugiego wymaga decyzji.

Wtyk serwa: brązowy to GND, czerwony V+, pomarańczowy sygnał. Wpinaj według nadruku na Motorino. Odwrócony wtyk może uszkodzić serwo.

## Prowadzenie przewodów

1. Przewody sieciowe prowadź osobno od 5 V i sygnałów, w obudowie zasilacza. Ta część należy do osoby z uprawnieniami.
2. Plus i minus serw prowadź obok siebie, jak najkrócej. Skręcone żyły zakończ tulejkami.
3. Wiązkę wyprowadź otworem w pokrywie po stronie −Y, z dala od sprężyn. Krawędź otworu zabezpiecz przelotką.
4. Zostaw pętlę przy podstawie na obrót 0–180° oraz przy barku, łokciu i nadgarstku. Model nie liczy skręcania wiązki przez podstawę.
5. Opaski zakładaj na członach, nie na osiach. Przewód nie może ciągnąć za wtyk.
6. Przewód FSR prowadź osobno od przewodów serw, bo to słaby sygnał analogowy.

W modelu wiązka mija wszystkie części z zapasem 5 mm w pozycjach, które przepuszcza planer. [Test przewodów](55_geometria.md) nie obejmuje kabli za podstawą, więc po montażu sprawdź cały zakres osi krokami.

## Pomiary kontrolne
| Punkt | Oczekiwane | Zmierzone |
| --- | --- | --- |
| Zacisk V+ – GND, bez obciążenia | 5,0–5,3 V | |
| j.w., wszystkie serwa w ruchu | ≥ 4,8 V | |

## Weryfikacja schematu • etap 258

Schemat porównano z firmware, konfiguracją i R7. Testy pilnują zgodności kanałów, pinów i nazw podzespołów.

| Element | Poprzedni schemat | Obecnie |
| --- | --- | --- |
| Zasilacz | 4 A z wtykiem DC | LRS-100-5 z R7 |
| Wyłącznik | IRS-201 | IRS-101-8C/D z R7 |
| Serwa K0 i K3 | MG945 | MG946R |
| Piny D7, A0, A4, A5 i adres 0x40 | zgodne | bez zmian |
| Zabezpieczenie toru 5 V | brak | miejsce na bezpiecznik, wartość do doboru |

Do sprawdzenia na rzeczywistych częściach:

- Skrzynka ma wycięcie 22,2 × 28,2 mm pod poprzedni wyłącznik. Sklep podaje dla IRS-101-8C/D średnicę 23 mm, więc może nie pasować. Zmiana wydruku wymaga decyzji.
- Podświetlenie wyłącznika jest przeznaczone dla 12 V. Styk 3 pozostaje niepodłączony.
- Przekroje przewodów i długości przedłużaczy wymagają pomiaru na złożonym ramieniu.
