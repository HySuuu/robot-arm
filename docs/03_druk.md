# Druk 3D

> Pliki STL są tylko do odczytu. `ramie.stl` i `przedramie.stl` nie powstają z OpenSCAD, więc nie zapisuj eksportu w ich miejsce.

Pliki leżą w `hardware/stl/`, a parametry także w `hardware/PARAMETRY_DRUKU.txt`.

## Ustawienia

| Parametr | Wartość |
| --- | --- |
| Materiał | PETG. PLA mięknie przy 55–60 °C, więc nagrzane serwo odkształci gniazdo |
| Dysza / stół | 240 °C / 80 °C, chłodzenie 40% |
| Dysza, warstwa | 0,4 mm, warstwa 0,2 mm, pierwsza 0,25 mm |
| Obrysy | 5 |
| Góra / dół | 5 / 5 warstw |
| Wypełnienie | 40% gyroid, wyjątki w tabeli |

To ustawienia startowe. Dopasuj temperatury do filamentu i drukarki.

## Części

Każdą część drukuj w położeniu z pliku. Można ją obracać tylko na stole, wokół osi pionowej.

| Plik | Szt. | Wymiary [mm] | Wypełnienie | Uwagi |
| --- | ---: | --- | ---: | --- |
| podstawa_pokrywa | 1 | 140 × 140 × 18 | 40% | drukuj pierwszą, sprawdzisz pasowanie serwa |
| podstawa_dol | 1 | 140 × 140 × 52 | 25% | |
| obrotnica | 1 | 110 × 110 × 56 | 40% | po druku [wywierć 4 otwory](04_montaz.md) |
| ramie | 1 | 237 × 76 × 34 | 40% | na stole 220 × 220 obróć o 46° |
| przedramie | 1 | 217 × 76 × 34 | 40% | na stole 220 × 220 obróć o 38° |
| nadgarstek | 1 | 65 × 75 × 34 | 40% | |
| czop_lozysko | 1 | 12 × 12 × 15 | 100% | bark |
| czop | 2 | 14 × 14 × 15 | 100% | łokieć i nadgarstek |
| wspornik_A, wspornik_B | po 1 | 48 × 20 × 73 | 40%, do prób | wysokie i wąskie, dodaj brim |
| gniazdo_nadgarstka | 1 | 59 × 44 × 12 | 40%, do prób | |
| pokretlo_blokady | 1 | 19 × 17 × 6 | 40%, do prób | |
| adapter_Jenga | 1 | 54 × 42 × 13 | 40%, do prób | **wymaga podpór** pod płytą |
| chwytak_baza | 1 | 64 × 108 × 37 | 40% | |
| zebatka | 1 | 38 × 38 × 12 | 100% | |
| listwa_przednia, listwa_tylna | po 1 | 16 × 61 × 11, 15 × 61 × 10 | 100% | |
| szczeka_przednia, szczeka_tylna | po 1 | 53 × 47 × 10, 96 × 47 × 15 | 50% | |

Chwytak adaptacyjny jest opcją: `korpus_adaptacyjny` (54 × 60 × 59, **wymaga podpór**), `palec_napedowy`, `palec_bierny`, `stopka_A`, `stopka_B`, po jednej sztuce. Ramki `ramka_przod` i `ramka_tyl` nie należą do złożenia.

Adapter i korpus stoją na jaskółczym ogonie, a ich płyta wystaje poza niego na wysokości 5,5 mm. Mostek w `ramie` i `przedramie` ma 30 mm szerokości i leży 29 mm nad stołem, w kanale przewodów. Wydrukuj najpierw krótką próbę mostka. Podpory w kanale trudno usunąć.

## Kontrola plików

```bash
python -m tools.check_prints --stol 220 220
```

Program podaje wymiary, sprawdza szczelność siatek i miejsce na stole z marginesem 5 mm. Wypisuje też pola mostków i zwisów. Wszystkie 26 plików przeszło kontrolę na stole 220 × 220. Nie zastępuje to podglądu w slicerze.

## Pasowanie po druku

1. Obejrzyj części. Odrzuć te z rozwarstwieniem lub pęknięciem przy otworze.
2. Usuń nitki i poszerzoną pierwszą warstwę.
3. Sprawdź otwory: M3 na śrubę (Ø3,4), czopy (Ø8,3), M4 (Ø4,5). Za ciasne przeczyść wiertłem 3,4, 8,5 albo 4,5 mm.
4. Włóż na próbę nakrętki, łożysko 608 i wszystkie serwa. Serwo ma wejść bez siły i bez luzu.
5. Wsuń adapter w gniazdo nadgarstka. W modelu ma tylko 0,05 mm luzu na wysokości i 0,6 mm po bokach, więc może wymagać przeszlifowania.
6. Przesuń listwy w prowadnicach. Usuń zadziory z zębów i użyj smaru PTFE lub silikonowego.
7. Zmierz suwmiarką części z listy [luzów krytycznych](55_geometria.md) i zważ wydruki do [arkusza mas](masy_wydrukow.csv).

## Dziennik druku

| Data | Część | Wynik | Uwagi |
| --- | --- | --- | --- |
| | | | |
