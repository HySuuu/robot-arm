# Montaż

> **R2** · Ilustracje przedstawiają wcześniejszy prototyp. Przymierz wsporniki A i B przy obrotnicy oraz mechanizm kompensacji. Zweryfikuj rozstaw osi 200 i 180 mm. Położenie zaczepów opisuje [model R2](17_R2.md).

Przed montażem każde serwo ustaw na 90° programem `tools/servo_setup` i nie obracaj wałka ręką.
Orczyki dużych serw (MG946R, LF-20MG) wklejamy żywicą epoksydową we wgłębienia (o 1,5 mm głębsze niż orczyk) i dodatkowo przykręcamy wkrętami orczyka.

## Krok 1 – elektronika w skrzynce
W modelu `box()` środki otworów względem środka skrzynki mają współrzędne XY w mm (45, 55), (45, −55), (−45, −55) i (−20, 55). Układ jest asymetryczny. Przed wierceniem przyłóż wydruk do podstawy i sprawdź orientację oraz długość śrub z obiema podkładkami i nakrętką.

Przed wklejeniem orczyków przymierz MG946R do pokrywy i przedramienia. Zmierz wysokość kołnierza i położenie wałka. Geometria CAD pozostała bez zmian.

Skrzynkę przykręć do stalowej platformy (4 otwory Ø4,5 w dnie, 4× M4×10 z jedną podkładką pod każdym łbem, wkręcane w gwinty płyty 7 mm) **przed** włożeniem płytki – jeden otwór jest pod nią. Maker Uno na 4 dystanse (M3×6), Motorino jako nakładka, wyłącznik wciśnięty w otwór w ściance.

![Krok 1](img/montaz_krok_1.png)

## Krok 2 – serwo podstawy w pokrywie
MG946R od góry w gniazdo, nakrętki M3 w gniazda od spodu, 4× M3×12.

![Krok 2](img/montaz_krok_2.png)

## Krok 3 – pokrywa i obrotnica
Orczyk MG946R wklej w spód obrotnicy. Pokrywa do skrzynki 4× M3×10. Obrotnica na wałek, śruba centralna serwa.

![Krok 3](img/montaz_krok_3.png)

## Krok 4 – bark
Łożysko 608 w ramię. LF-20MG w wieżę obrotnicy od zewnątrz (4× M3×12, nakrętki od środka). Ramię nasuń z przesunięciem ok. 3 mm w stronę serwa, dociśnij orczyk na wałek, śruba centralna. Z drugiej strony `czop_lozysko` + M3×25.

![Krok 4](img/montaz_krok_4.png)

## Krok 5 – łokieć
Jak bark: LF-20MG w wieżę ramienia, przedramię, `czop` + M3×25.

![Krok 5](img/montaz_krok_5.png)

## Krok 6 – nadgarstek
MG946R w wieżę przedramienia, nadgarstek, `czop` + M3×25.

![Krok 6](img/montaz_krok_6.png)

## Krok 7 – obrót chwytaka
W R2 sprawdź na sucho kolejność nadgarstek → gniazdo i pokrętło blokady → adapter Jengi → baza chwytaka. Zmierz odległość od osi do bazy (76,85 mm) oraz do końca szczęk (178,85 mm). Zweryfikuj dostęp do orczyka MG-90S i śruby przed osadzeniem listew.

![Krok 7](img/montaz_krok_7.png)

## Krok 8 – serwo chwytaka i listwy
MG-90S w bazę od góry. Listwy wsunięte w prowadnice od boku, ustawione na rozwarcie 47,5 mm.

![Krok 8](img/montaz_krok_8.png)

## Krok 9 – zębnik i szczęki
Orczyk dwuramienny w gniazdo pod zębnikiem (2 wkręty), zębnik z góry między listwy na wałek (serwo na 90°), szczęki 4× M3×10. Guma na powierzchnie chwytu.

![Krok 9](img/montaz_krok_9.png)

## Kontrola po montażu
- [ ] każdy przegub chodzi bez ocierania w całym zakresie
- [ ] przewody mają luz na przegubach i nie zahaczają
- [ ] chwytak przy 90° serwa ma rozwarcie 47,5 mm
- [ ] test wszystkich serw programem `servo_setup` (komenda `x`)

![Chwytak – klocek za boki (25 mm)](img/chwytak_jenga_25mm.png)
![Chwytak – klocek za czoła (75 mm)](img/chwytak_jenga_75mm.png)
