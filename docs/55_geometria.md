# Odstępy i kolizje na siatkach STL • etapy 317–324

Wyniki pochodzą z modelu. Prototyp nie był mierzony, a plików STL nie zmieniono.

## Pozycje ostrzegawcze

Przybliżony test brył zgłasza kontakt w 9 z 322 osiągalnych pozycji pionowego chwytaka Jenga. Rzeczywiste siatki stykają się w trzech. Z liczy się od blatu, a podstawa stoi na płycie 7 mm. Podstawa i obrót nadgarstka stoją na 90°, rozwarcie wynosi 47,5 mm.

| R [mm] | Z [mm] | Najmniejszy odstęp szczęk | Od części |
| ---: | ---: | ---: | --- |
| 40, 50, 60 | 80 | **kontakt** | obrotnica |
| 70 | 70, 80 | 3,11 mm | obrotnica |
| 60 | 90 | 3,85 mm | obrotnica |
| 70 | 90 | 5,53 mm | obrotnica |
| 80 | 70 | 6,00 mm | pokrywa podstawy |
| 70 | 100 | 14,50 mm | obrotnica |

Odstęp 3 mm też nie jest bezpieczny. Przy założonym błędzie 1° na oś i 0,3 mm na powierzchnię wydruku części mogą się zetknąć. Dlatego planer nadal odrzuca wszystkie dziewięć pozycji.

Obrót nadgarstka pogarsza sytuację. Przy 0–180° mocowanie chwytaka Jenga dotyka obrotnicy w 7 z 9 pozycji, a w pozostałych ma 4–5 mm. Mocowanie chwytaka adaptacyjnego jej nie dotyka, ale przy R=40 i 50, Z=80 ma tylko 2,2 mm.

```bash
python -m pip install -r requirements-dev.txt
python -m tools.check_clearance --json raport.json
```

Położenia i odstępy są zapisane w `tests/data/pozycje_ostrzegawcze.json` i sprawdzane w testach. Po celowej zmianie geometrii odśwież je opcją `--write-cases`.

## Luzy do pomiaru

Te luzy w STL są mniejsze niż suma założonych odchyłek dwóch wydruków (0,6 mm). Zmierz je po druku:

| Części | Luz w modelu |
| --- | ---: |
| zębatka / listwy | 0,19 mm |
| korpus chwytaka / listwa tylna | 0,20 mm |
| palce chwytaka adaptacyjnego między sobą | 0,24 mm |
| pokrywa podstawy / obrotnica | 0,30 mm |
| korpus chwytaka / szczęka tylna | 0,30 mm |
| palce / korpus adaptacyjny i stopki | 0,40 mm |

Wpisz pomiary suwmiarką do CSV. Dla każdej części program bierze największą odchyłkę, dzieli ją na dwie powierzchnie i dodaje 0,05 mm błędu suwmiarki:

```csv
czesc;nominalnie_mm;zmierzono_mm
obrotnica;110;110,2
podstawa_pokrywa;140;139,8
```

```bash
python -m tools.check_clearance --measured pomiary.csv
```

## Widok 3D

**3D → Analiza modelu → Najmniejszy odstęp części** rysuje różową linię między najbliższymi częściami i podaje odległość. Uwzględnia przeszkody oraz stół. Kliknij część, aby zobaczyć jej najbliższego sąsiada. Pomiar nie obejmuje serw, śrub i przewodów.

## Przewody

Planer w oknie, mapa obciążeń i kontrola przed odtwarzaniem omijają przewody z zapasem 5 mm. Niesiony klocek też nie może ich dotknąć. Trasy, które przechodziły tuż obok wiązki, mogą teraz zostać odrzucone. Zapas i ułożenie przewodów to założenia. Po montażu porównaj je z rzeczywistą wiązką, stała `SLACK` jest w `host/simulation/wires.py`. Przewody zasilania za podstawą nie są sprawdzane.

## Pary pomijane

`host/simulation/pairs.py` wymienia pary, których planer nie sprawdza, i podaje powód. Test przechodzi pełny zakres każdej osi, obrót nadgarstka i rozwarcie obu chwytaków co kilka stopni. Poza stykami konstrukcyjnymi, np. czopem w gnieździe, żadna z tych par się nie dotyka. Nowa część bez wpisu zgłasza błąd zamiast być pomijana.

## Porównanie metod

2000 losowych pozycji w limitach osi, odniesieniem są siatki STL:

| Metoda | Fałszywe alarmy | Pominięte kontakty | Czas mediana |
| --- | ---: | ---: | ---: |
| AABB, pudełka osiowe | 622 | 0 | 0,7 ms |
| OBB, pudełka obrócone, używane w planerze | 5 | 0 | 0,8 ms |
| FCL, siatki STL | odniesienie | odniesienie | 1,0 ms |
| trimesh, 200 pozycji | 0 | 0 | 112 ms |

Czas zmierzono na jednym komputerze w chmurze, więc na innym będzie inny. trimesh korzysta z tej samej biblioteki FCL i sprawdza wszystkie pary, także wykluczone, więc potwierdza układ części, a nie samą bibliotekę. Powtórz przez `python -m tools.compare_collisions`.
