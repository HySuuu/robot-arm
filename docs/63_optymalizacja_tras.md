# Optymalizacja tras • etapy 389–396

Planowanie działa offline i nie steruje ramieniem. Wyniki pochodzą z modelu, bez próby na robocie.

## Użycie w Studio

1. Wybierz Ruch → Objazd RRT-Connect i ustaw start, cel oraz margines przeszkód.
2. Podaj liczbę prób, limit czasu i ziarno losowania. Domyślnie są to 3 próby, 60 s i ziarno 42.
3. W polu Wybór trasy wskaż, co jest najważniejsze.
4. Po obliczeniach Ruch → Wynik planowania pokazuje porównanie wszystkich tras.

Anuluj przerywa szukanie bez wyniku. Limit czasu zachowuje najlepszą trasę, która przeszła pełną kontrolę kolizji. Gdy żadnej jeszcze nie ma, program podaje błąd.

## Szukanie

Każda próba ma kolejne ziarno: 42, 43, 44. Co druga pomija punkty pomocnicze nad przeszkodami, więc trasy bardziej się różnią. Pierwsza próba szuka tak samo jak poprzednia wersja. Gdy droga wprost jest wolna, dalsze próby są pomijane.

To samo ziarno daje te same trasy. Wyjątkiem jest przekroczenie limitu czasu, bo zależy on od szybkości komputera.

## Skracanie

Program losuje dwa punkty na trasie i próbuje połączyć je ruchem prostym w kątach. Zmiana zostaje, gdy trasa jest krótsza i wolna od kolizji. Kontrola używa przeszkód powiększonych o margines, dlatego skrót może zbliżyć ramię do przeszkody, ale nie bardziej niż pozwala margines.

Krótsza trasa nie zawsze trwa krócej, bo zmiana kierunku osi wymaga hamowania. W porównaniu zostają więc obie wersje.

## Wybór trasy

| Ustawienie | Kryterium |
|---|---|
| Czas i obciążenie barku | Czas × (1 + waga × moment / 10 kgf·cm), jak w planerze |
| Najkrótszy czas | Czas ruchu w modelu |
| Najmniejszy moment barku | Szczyt momentu statycznego |
| Największy odstęp | Odstęp ramienia od przeszkód bez marginesu, mierzony co 0,1 s ruchu do 60 mm |

Trasa oznaczona „gorsza od innej” nie należy do frontu Pareto: inna jest co najmniej tak dobra pod każdym z trzech względów i lepsza pod jednym.

## Benchmark

```
python -m tools.route_benchmark raport
python -m tools.route_benchmark raport --seeds 10 --seconds 60
```

Sceny są w `tools/trudne_sceny.json` i leżą na blacie, przed płytą podstawy. Można podać własny plik opcją `--scenes`. Obiekty mają ten sam format co sceny Studio. Powstają `raport.md` i `trasy.csv`.

Wynik z 23.12.2026, 3 ziarna na scenę i 30 s na próbę:

| Scena | Skuteczność | Obliczenia, mediana | Ruch, mediana |
|---|---:|---:|---:|
| Droga wolna | 3/3 | 0,5 s | 0,99 s |
| Słup | 3/3 | 10,1 s | 2,28 s |
| Szeroka ściana | 3/3 | 19,2 s | 2,23 s |
| Wysoka przeszkoda | 3/3 | 11,0 s | 2,18 s |
| Dwa słupy | 3/3 | 18,5 s | 2,39 s |
| Dwie ściany | 2/3 | 17,5 s | 2,61 s |
| Półka nad trasą | 3/3 | 12,4 s | 2,01 s |
| Ukośna ściana i walec | 3/3 | 15,6 s | 2,40 s |

Razem 23 z 24 prób dało trasę. Przy trzech ziarnach przedziały są szerokie, więc nie jest to jeszcze miara niezawodności. Brak trasy nie dowodzi, że przejście nie istnieje.

Obliczenia używają NumPy. OMPL, pandas i pytest-benchmark nie są potrzebne.
