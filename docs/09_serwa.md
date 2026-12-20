# MG945 i MG946R w podstawie i nadgarstku

> **R2** · Sprawdź też przejście przewodów przy gnieździe nadgarstka, położenie blokady i luz na adapterze. Osobno zapisz wyniki dla każdej wersji chwytaka.

| Model TowerPro | Długość | Szerokość | Wysokość katalogowa |
| --- | ---: | ---: | ---: |
| [MG945](https://towerpro.com.tw/product/mg945/) | 40,7 mm | 19,7 mm | 42,9 mm |
| [MG946R](https://towerpro.com.tw/product/mg946r/) | 40,7 mm | 19,7 mm | 42,9 mm |
| Różnica | 0 mm | 0 mm | 0 mm |

[Botland, DNG-24412](https://botland.com.pl/serwa-typu-standard/24412-serwo-mg946r-serwomechanizm-cyfrowy-z-metalowa-przekladnia-200-stopni-standard-tower-pro.html) podaje taki sam gabaryt MG946R. Dane porównano 19.12.2026.

## Dopasowanie w OpenSCAD

W ramie_robota.scad funkcja std_window_2d dodaje po 0,3 mm do każdego boku wymiarów odniesienia 40,9 × 20,5 mm. Otwór 41,5 × 21,1 mm zostawia nominalnie 0,8 mm wzdłuż i 1,4 mm w poprzek. Przy centrycznym ustawieniu daje to 0,4 oraz 0,7 mm na stronę przed uwzględnieniem tolerancji wydruku.

Liczba 42,7 mm w MG_SPLINE oznacza wysokość do wierzchu wałka na rysunku referencyjnym. Nie wiadomo, czy wysokość katalogową 42,9 mm zmierzono do tego samego punktu. Nie przesuwaj automatycznie osi o 0,2 mm.

## Kontrola przed klejeniem

1. Zmierz oba egzemplarze i przymierz do pokrywy podstawy i wieży przedramienia. Sprawdź również wyjście przewodu.
2. Porównaj odległość osi od krótszej krawędzi z 10,2 mm, wysokość do spodu uszu z 26,8 mm i długość z uszami z miejscem przewidzianym na 54,5 mm.
3. Porównaj otwory ze wzorcem 49,2 × 10 mm. Fasolka przesuwa środek pojedynczego otworu o ±0,8 mm wzdłuż osi. Sprawdź cztery śruby i nakrętki razem, bez wymuszania położenia.
4. Sprawdź osiowość orczyka i luz od sąsiednich części. Zapisz pomiary przed decyzją o zmianie CAD. Identyczny gabaryt nie gwarantuje zgodności mocowań.
