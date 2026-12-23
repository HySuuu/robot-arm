# Montaż

> Rysunki powstają z plików STL i modelu osprzętu, więc pokazują części R2. Złożenia nie sprawdzono jeszcze na wydrukach. Każde pasowanie najpierw przymierz na sucho.

## Zanim zaczniesz

- Pracuj bez zasilania. Do ustawienia serw na 90° użyj osobno programu [servo_setup](../tools/servo_setup/README.md), zanim założysz orczyki. Potem nie obracaj wałków ręką.
- Orczyki dużych serw wklej żywicą epoksydową. Gniazda są o 1,5 mm głębsze niż orczyk. Poczekaj do pełnego utwardzenia i nie zalej wielowypustu.
- Śruby w plastik wkręcaj ręcznie, do lekkiego oporu.
- Listę części i brakujące śruby znajdziesz w [zestawieniu](02_bom.md), a kontrolę wydruków w [druku](03_druk.md).

Osie: przód ramienia to +X, lewa strona, patrząc od tyłu, to +Y. Serwa barku, łokcia i nadgarstka są po stronie +Y, czopy po stronie −Y.

## 1. Skrzynka na płycie

![Skrzynka na płycie](img/r2_01_plyta.png)

1. Połóż [płytę RA-P02](36_plyta.md) na blacie. Sprawdź, czy przylega całą powierzchnią.
2. Ustaw skrzynkę tak, aby cztery otwory trafiły w gwinty. Od osi podstawy leżą w (45, 55), (45, −55), (−45, −55) i (−20, 55) mm. Układ jest niesymetryczny, więc pasuje tylko jedno ustawienie.
3. Wkręć 4× M4×10, każdą z jedną podkładką. Zrób to przed włożeniem Uno, bo jeden otwór jest pod płytką.
4. Przykręć Maker Uno 4× M3×6 do dystansów, a na nie nałóż Motorino. Wyłącznik wchodzi w otwór w ściance. IRS-101-8C/D może nie pasować do wycięcia 22,2 × 28,2 mm, więc zmierz go wcześniej.

Rozmieszczenie elektroniki pokazuje [rysunek prototypu](img/montaz_krok_1.png).

## 2. Serwo podstawy

![Serwo podstawy w pokrywie](img/r2_02_serwo_podstawy.png)

1. Wciśnij 4 nakrętki M3 w gniazda od spodu pokrywy.
2. Włóż MG946R od góry, wałkiem na oś pierścienia. Przewód wyprowadź do środka skrzynki.
3. Przykręć 4× M3×12. Serwo ma leżeć płasko na uszach.

## 3. Pokrywa i obrotnica

![Pokrywa i obrotnica](img/r2_03_obrotnica.png)

1. Wywierć w obrotnicy otwory pod wsporniki sprężyn według opisu niżej. Zrób to przed klejeniem orczyka.
2. Wklej okrągły orczyk MG946R w spód obrotnicy. Od spodu włóż 4 śruby stożkowe M4×20, **później nie ma do nich dostępu**. Przyklej łby taśmą, żeby nie wypadły.
3. Przykręć pokrywę do skrzynki 4× M3×10.
4. Ustaw serwo na 90° i nałóż obrotnicę wieżą do przodu, czyli otwartą stroną w +X. Dokręć śrubę centralną przez otwór w tarczy. **Zrób to przed montażem barku, bo serwo barku zasłoni śrubę.**
5. Obejrzyj szczelinę dookoła. Obrotnica nie może leżeć na pierścieniu z jednej strony.

### Otwory pod wsporniki

Wsporniki mają gotowe otwory i gniazda nakrętek M4, a obrotnica nie. Jenalek wybrał wiercenie w wydruku (23.12.2026), więc plik STL się nie zmienia. Obrotnicę drukuje się normalnie.

| Otwór | X [mm] | Y [mm] |
| --- | ---: | ---: |
| wspornik_A | −13 i 8 | 45 |
| wspornik_B | −13 i 8 | −45 |

Współrzędne liczą się od osi obrotnicy, +X to otwarta strona wieży.

1. Połóż wsporniki na tarczy jako szablon. Podstawa wspornika_A leży 25 mm od ściany wieży, a wspornika_B 15 mm. Ich przednia krawędź jest 5 mm za przednią krawędzią wieży. Zmierz to suwmiarką i zaznacz otwory.
2. Podłóż pod tarczę drewno. Wierć najpierw 2,5 mm, potem 4,5 mm, powoli i z przerwami, bo PETG się topi. Załóż okulary.
3. Od spodu pogłęb otwory stożkiem 90° do średnicy około 8,5 mm. Łeb ma leżeć 0,2–0,5 mm **pod** powierzchnią. Między tarczą a pierścieniem pokrywy jest tylko 0,3 mm.
4. Przyłóż prostą krawędź do spodu i sprawdź, czy żaden łeb nie wystaje. Usuń zadziory.

## 4. Bark

![Bark](img/r2_04_bark.png)

1. Wciśnij łożysko 608 w płytę ramienia po stronie −Y. Orczyk LF-20MG wklej w gniazdo po stronie +Y.
2. Włóż nakrętki M3 od środka wieży. LF-20MG wsuń z zewnątrz od strony +Y i przykręć 4× M3×12.
3. Zanim dociśniesz orczyk, porusz ramieniem w zakresie 15–150° i sprawdź, czy nie ociera. Serwo ma stać na 90°, czyli ramię pionowo. Nasuń ramię na wieżę z przesunięciem około 3 mm w stronę serwa i dociśnij orczyk na wałek. Dokręć śrubę centralną przez otwór w płycie.
4. Od strony −Y włóż `czop_lozysko` w łożysko. Przełóż M3×25 przez czop i ścianę, nakrętkę włóż w gniazdo. Dokręć tak, aby ramię obracało się bez luzu bocznego.

## 5. Wsporniki sprężyn

![Wsporniki sprężyn](img/r2_05_wsporniki.png)

Wsporniki zakładaj po barku. Wcześniej zasłaniają śrubę czopa.

1. Postaw wspornik_A po stronie +Y, a wspornik_B po stronie −Y, pionową ścianką na zewnątrz.
2. Nałóż wsporniki na śruby z kroku 3 i dokręć 4 nakrętki M4 w gniazdach. Gniazdo ma 2 mm, więc nakrętka trochę wystaje.
3. Zmierz szczelinę między ramieniem a wspornikami. W modelu jest z każdej strony 2–3 mm.

Samych sprężyn jeszcze nie zakładaj.

## 6. Łokieć

![Łokieć](img/r2_06_lokiec.png)

Montaż jest taki sam jak barku, ale zwykły `czop` pracuje bez łożyska. Przedramię ustaw prostopadle do ramienia, gdy serwo stoi na 90°.

## 7. Nadgarstek

![Nadgarstek](img/r2_07_nadgarstek.png)

Tu pracuje MG946R. Jego orczyk może mieć inną średnicę i wysokość niż w LF-20MG, więc [zmierz go](09_serwa.md) przed klejeniem. Przy 90° nadgarstek jest przedłużeniem przedramienia.

## 8. Obrót chwytaka i gniazdo

![Obrót i gniazdo szybkozłącza](img/r2_08_obrot.png)

1. Wsuń MG-90S od przodu w płytę nadgarstka i przykręć dwoma wkrętami z kompletu.
2. Dwuramienny orczyk wklej w spód gniazda. Ustaw serwo na 90°.
3. Nałóż gniazdo na wałek uchem w dół i dokręć śrubę centralną od środka gniazda. **Po założeniu chwytaka nie ma do niej dostępu.**

## 9. Adapter Jengi

![Adapter Jengi na bazie chwytaka](img/r2_09_adapter.png)

1. Włóż występ adaptera w podłużne gniazdo z tyłu bazy. Ucho adaptera skieruj w dół, tak samo jak ucho gniazda.
2. Przełóż M3×16 od strony jaskółczego ogona. Łeb musi schować się w adapterze.
3. Załóż podkładkę i nakrętkę od środka bazy. Zrób to przed montażem serwa chwytaka.

## 10. Serwo, listwy i zębatka

![Serwo, listwy i zębatka](img/r2_10_chwytak.png)

1. Włóż MG-90S od góry w dno bazy i przykręć dwoma wkrętami.
2. Wsuń listwy z boku w prowadnice, zębami do środka. Mają się przesuwać bez oporu.
3. Dwuramienny orczyk przykręć dwoma wkrętami w gnieździe pod zębatką.
4. Ustaw serwo na 90°, a listwy na rozwarcie 47,5 mm. Opuść zębatkę na wałek i dokręć śrubę centralną.

## 11. Szczęki

![Szczęki](img/r2_11_szczeki.png)

Przykręć każdą szczękę 2× M3×10. Zmierz rozwarcie suwmiarką. Przestawienie listwy o jeden ząb przesuwa szczękę o 4,7 mm. Jeśli wynik się różni, podnieś zębatkę i popraw listwy. Na końcu naklej gumę i czujnik FSR.

## 12. Szybkozłącze

![Szybkozłącze](img/r2_12_szybkozlacze.png)

1. Odłącz zasilanie serw. Podeprzyj przedramię.
2. Wsuń adapter w gniazdo od góry, aż ucha się spotkają.
3. Włóż M3×18 od strony nadgarstka przez oba ucha. Nakrętka M3 siedzi w pokrętle.
4. Dokręć pokrętło palcami. Pociągnij chwytak w górę i sprawdź, czy się nie rusza.
5. Podłącz przewód serwa do kanału 5.

Od osi nadgarstka do bazy powinno być 76,85 mm, a do końca szczęk 178,85 mm. Z samych plików STL wychodzi 76,5 mm. Po każdej zmianie chwytaka wybierz jego [profil](60_narzedzia.md) w Studio.

## 13. Chwytak adaptacyjny, opcja

![Chwytak adaptacyjny](img/r2_13_adaptacyjny.png)

1. Włóż MG-90S w korpus wałkiem w dół i przykręć dwoma wkrętami.
2. Wklej orczyk w palec napędowy. Palec bierny ma się swobodnie obracać na śrubie M3.
3. Złóż zęby kół tak, aby oba palce były równoległe przy najmniejszym rozwarciu.
4. Stopki zamocuj na M3. Długości śrub dobierz przymiarką, bo nie ma ich w projekcie.
5. Korpus ma ten sam jaskółczy ogon, więc zakłada się go jak w kroku 12.

Na sprzęcie ten chwytak jest zablokowany do czasu pomiaru serwa i kalibracji.

## 14. Sprężyny

![Para sprężyn](img/r2_14_sprezyny.png)

**Naciągnięta sprężyna może wyskoczyć. Załóż okulary, nie trzymaj twarzy w jej osi i nie pracuj przy włączonych serwach.**

1. Najpierw [zmierz obie sprężyny](57_sprezyny.md). Różnica sił obciąża ramię bokiem.
2. Wsuń pręt Ø4 × 150 mm w otwór ramienia, 125 mm od osi barku. Oba końce mają wystawać tak samo.
3. Wsuń osie Ø4 × 25 mm w górne otwory wsporników. Pręt i osie zabezpiecz przed wysunięciem. Sposób zabezpieczenia nie jest jeszcze ustalony.
4. Podeprzyj ramię przy około 114°. Sprężyny są wtedy najkrótsze, ale nadal napięte: 87,8 mm przy długości swobodnej 79,2 mm.
5. Załóż jedną sprężynę szczypcami, najpierw na wspornik, potem na pręt. Zrób to samo z drugiej strony.
6. Obejrzyj zaczepy. Pozostałe kąty sprawdź dopiero w pierwszym uruchomieniu, krokami po 1° i z odległości. Przy 15° sprężyna ma w modelu 135,8 mm. Jeśli ucho się otwiera albo zsuwa, przerwij i zdejmij parę.

Zdejmuj w odwrotnej kolejności, także przy około 114°. Do czasu montażu sprężyn wpisz w sekcji `springs` pliku host/config.yaml `force_n: 0` i `rate_n_mm: 0.0001`, inaczej Studio policzy bark z odciążeniem.

## 15. Przewody

![Trasa przewodów](img/r2_15_przewody.png)

Wiązka wychodzi przez otwór w pokrywie i biegnie po stronie −Y. Przy każdej osi zostaw pętlę, a między osiami przypnij przewody opaskami do członu. Długości podaje [elektronika](05_elektronika.md).

## Kontrola po montażu

- [ ] żadna oś nie ocierała przy przymiarce, przed dociśnięciem orczyków
- [ ] śruby centralne sześciu serw i trzy czopy są dokręcone
- [ ] przewody mają luz na każdej osi i nie zahaczają o sprężyny
- [ ] chwytak przy 90° ma rozwarcie 47,5 mm
- [ ] zmierzone odległości osi: 200 mm, 180 mm i 178,85 mm do końca szczęk
- [ ] wymiary i uwagi wpisane do [kompletacji](kompletacja.csv)

![Klocek trzymany za boki, 25 mm](img/chwytak_jenga_25mm.png)
![Klocek trzymany za czoła, 75 mm](img/chwytak_jenga_75mm.png)

## Odświeżenie rysunków

```bash
python -m pip install -r requirements-studio3.txt
python -m tools.assembly_pictures docs/img
```
