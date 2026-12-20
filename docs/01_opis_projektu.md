# Opis projektu

> **R2** · Model Jenga ma ogniwa 200 i 180 mm. Od osi nadgarstka do środka końców szczęk jest 178,85 mm. Pokaz fizyczny wymaga odbioru prototypu. Wariant adaptacyjny służy do podglądu.

## Cel
Biurkowe ramię robota z 5 stopniami swobody i chwytakiem, sterowane ruchem dłoni przed kamerą laptopa. Na pokazie ramię układa klocki Jenga (15 × 25 × 75 mm), chwytając je za boki (rozwarcie 25 mm) albo za czoła (75 mm).

## Kryteria sukcesu
- ramię podąża za dłonią w czasie rzeczywistym (≥ 20 klatek/s po stronie wizji, opóźnienie < 0,2 s),
- otwarta dłoń otwiera chwytak, pięść go zamyka; czujnik nacisku w szczęce zatrzymuje zamykanie, zanim przedmiot zostanie zgnieciony,
- po zniknięciu dłoni z kadru albo zerwaniu połączenia ramię samo wraca do pozycji spoczynkowej,
- żaden przegub nie wychodzi poza swój bezpieczny zakres,
- ramię przenosi i układa klocek Jenga 5 razy z rzędu.

## Podział pracy
| Osoba | Zakres |
| --- | --- |
| Jenalek | mechanika (CAD, druk, montaż), elektronika, dokumentacja |
| *(znajomy)* | oprogramowanie: wizja, mapowanie gestów, firmware |

## Konstrukcja
| Przegub | Ruch | Serwo | Zakres bezpieczny (wstępny) |
| --- | --- | --- | --- |
| 0 Podstawa | obrót wokół pionu | MG946R | 0–180° |
| 1 Bark | podnoszenie ramienia | LF-20MG (20 kg·cm) | 15–150° |
| 2 Łokieć | zginanie przedramienia | LF-20MG | 0–135° |
| 3 Nadgarstek | pochylenie | MG946R | 0–180° |
| 4 Obrót chwytaka | obrót wokół osi przedramienia | MG-90S | 0–180° |
| 5 Chwytak | rozwarcie 5–90 mm | MG-90S | 9–171° |

- Każdy przegub: serwo w „wieży” jednej części, następna część obejmuje wieżę widełkami; z jednej strony orczyk wklejony żywicą, z drugiej czop (bark: łożysko 608).
- Chwytak: zębnik 20 zębów (moduł 1,5) między dwiema listwami zębatymi, szczęki rozjeżdżają się symetrycznie. Pole chwytu 12 × 43 mm z rowkiem V i ogranicznikiem głębokości; na szczęce przedniej czujnik nacisku FSR.
- Wymiary serw z rysunków producentów; projekt sprawdzony na kolizje w całym zakresie ruchu przegubów i rozwarcia chwytaka.

## Ryzyka
| Ryzyko | Objaw | Zabezpieczenie |
| --- | --- | --- |
| Za słabe zasilanie | reset Arduino, szarpanie serw | start serw po kolei, limit prędkości, wyłącznik serw |
| Luz na wałach serw | chwianie ramienia | orczyki wklejone żywicą, podparcie drugiej strony czopem/łożyskiem |
| Drgania sterowania | ramię „podryguje” | filtr EMA, martwa strefa, limit prędkości |
| Przegub poza zakresem | uderzenie, buczenie serwa | limity w firmware, kalibracja po montażu |
