# Stabilność wieży • etapy 437–444

Program potrafi teraz liczyć wieżę z prawdziwych, różniących się klocków i z niedokładnym odkładaniem. Wszystkie wyniki poniżej pochodzą z modelu. Rozrzuty są założeniami do czasu pomiarów.

## Własny komplet

Zważ i zmierz klocki, a wyniki wpisz do kopii pliku [komplet_klockow.yaml](komplet_klockow.yaml). Kolejność w pliku to kolejność w podajniku. Plik wczytasz w **Mechanika → Jenga • podajnik i wieża… → Komplet klocków…**. Anulowanie wyboru pliku przywraca klocki nominalne.

Masa każdego klocka wpływa na poślizg w szczękach i na podparcie. Trasy ramienia nadal korzystają z wymiarów z `host/config.yaml`.

## Co liczy model

- **Środek masy.** Dla każdej warstwy średnia ważona wszystkiego, co leży na niej i wyżej, z przesunięciem środka masy klocka.
- **Wielokąt podparcia.** Obrys miejsc, w których klocki faktycznie stykają się z niższą warstwą. Zapas to odległość środka masy od krawędzi. Raport JSON planu zawiera wielokąt każdej warstwy w polu `supports`.
- **Różne wysokości.** Klocek opiera się na najwyższych sąsiadach pod sobą. Podparcie znika przy różnicy ponad 0,05 mm, co jest założeniem.
- **Błędy.** Losowane są położenie, kąt, masa, środek masy i wymiary. Zapas jest najmniejszą wartością z całej budowy, nie tylko z końca.

Shapely z planu nie dodano, wielokąty liczy OpenCV.

## Raport

```bash
python -m tools.tower_report raport --layers 6
python -m tools.tower_report raport --set moj_komplet.yaml --xy 0.5
python -m tools.tower_report raport --physics 40
```

Ostatnie polecenie wymaga Pythona 3.11 i pakietu z `requirements-physics.txt`. Tabele trafiają do `raport.md`, a wszystkie próby do CSV.

## Wyniki dla ustawień domyślnych

Przyjęto błąd odłożenia 1 mm na oś i 0,7° oraz rozrzut wysokości klocków 0,1 mm (odchylenia standardowe).

W statyce wszystkie 500 losowych wież z 18 klocków pozostało stabilnych. W 95% prób zapas nie spadł poniżej 5,1 mm. Kolejność znaleziona przez beam search dała 5,0 mm zamiast 4,9 mm, czyli praktycznie to samo. Dla równych klocków zostaje więc obecna kolejność, a opcja **Kolejność odporna na błędy odłożenia** ma sens głównie przy nierównym komplecie.

Słabym punktem jest samo odkładanie. Klocki leżą bez odstępu, więc nawet mały błąd w bok trafia nad sąsiada:

| Wysokość puszczenia [mm] | Odstęp [mm] | Klocek leży płasko, wieża bez zmian | Największy ruch wieży [mm] | Szczęki dotknęły wieży |
|---:|---:|---:|---:|---:|
| 16 | 0,0 | 38% (24%–53%) | 0,15 | 0 z 40 |
| 16 | 0,5 | 60% (45%–74%) | 0,40 | 0 z 40 |
| 16 | 1,0 | 80% (65%–90%) | 0,46 | 0 z 40 |
| 16 | 1,5 | 92% (80%–97%) | 0,18 | 0 z 40 |
| 8 | 0,0 | 85% (71%–93%) | 2,55 | 40 z 40 |
| 8 | 0,5 | 85% (71%–93%) | 2,59 | 40 z 40 |
| 8 | 1,0 | 85% (71%–93%) | 2,57 | 40 z 40 |
| 8 | 1,5 | 85% (71%–93%) | 2,57 | 40 z 40 |

Przy 16 mm klocek spada swobodnie i może oprzeć się na krawędzi sąsiada. Przy 8 mm szczęki częściej prowadzą go do końca, ale za każdym razem dotykają sąsiednich klocków i potrafią je przesunąć o ponad 2 mm. Szczęka ma 47 mm szerokości, a klocek 25 mm.

## Odstęp w warstwie

`gap_mm` w sekcji `block` rozsuwa pola warstwy. Domyślnie wynosi 0, więc plany się nie zmieniły. Dla klocka 75 × 25 mm największy odstęp to 1,5 mm. Przy takim odstępie model daje najlepszy wynik. Przed zmianą trzeba zmierzyć, jak dokładnie odkłada prawdziwe ramię.

## Ograniczenia

- Klocki w symulacji są sztywne i mają ostre krawędzie. Prawdziwe drewno z zaokrągleniem może łatwiej zsunąć się na miejsce.
- Szczęki są prostopadłościanami, bez sprężystości ramienia i okładzin.
- Model nie liczy drgań stołu ani wolnego pełzania wieży.
- Błędy kolejnych klocków są niezależne. Stały błąd kalibracji przesuwa całą wieżę, ale nie pogarsza odstępów.
