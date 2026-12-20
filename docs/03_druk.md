# Druk 3D

> **R2** · Zachowaj kopie źródłowych ramie.stl i przedramie.stl. SCAD importuje te pliki. Nie eksportuj na ich miejsce. Przed drukiem sprawdź orientację, podpory i pasowanie dodanych części w slicerze.

Pliki: `hardware/stl/`, parametry: `hardware/PARAMETRY_DRUKU.txt`. Źródło: `hardware/cad/ramie_robota.scad` (część wybiera się zmienną `CZESC`, eksport F6 → F7).

## Ustawienia
| Parametr | Wartość |
| --- | --- |
| Materiał | PETG (PLA mięknie przy 55–60 °C – nagrzane serwo deformuje gniazda) |
| Dysza / stół | 240 °C / 80 °C, chłodzenie 40 % |
| Warstwa | 0,2 mm (pierwsza 0,25 mm) |
| Obrysy | 5 |
| Góra / dół | 5 / 5 warstw |
| Wypełnienie | 40 % gyroid (wyjątki w tabeli) |
| Podpory | brak |

## Części
| Plik | Szt. | Wypełnienie | Uwagi |
| --- | --- | --- | --- |
| podstawa_pokrywa | 1 | 40 % | drukować pierwszą – test pasowania |
| podstawa_dol | 1 | 25 % | |
| obrotnica | 1 | 40 % | |
| ramie | 1 | 40 % | |
| przedramie | 1 | 40 % | |
| nadgarstek | 1 | 40 % | |
| chwytak_baza | 1 | 40 % | |
| zebatka | 1 | 100 % | |
| listwa_przednia | 1 | 100 % | |
| listwa_tylna | 1 | 100 % | płasko, jak w STL |
| szczeka_przednia | 1 | 50 % | |
| szczeka_tylna | 1 | 50 % | |
| czop_lozysko | 1 | 100 % | |
| czop | 2 | 100 % | |

Dla Jengi dodaj po jednej sztuce wspornik_A, wspornik_B, gniazdo_nadgarstka, pokretlo_blokady, adapter_Jenga. Parametry tych pięciu wydruków wymagają prób. Wariant adaptacyjny opisuje [rozdział 18](18_studio_r2.md). Ramki przód i tył nie występują w złożeniu symulatora.

## Obróbka po druku
1. Kontrola: bez rozwarstwień i pęknięć przy otworach i gniazdach serw.
2. Usunąć nitki i „stopę słonia” z dolnych krawędzi.
3. Otwory M3 (Ø3,4) i otwory na czopy (Ø8,3): sprawdzić śrubą/czopem; jeśli za ciasne, przeczyścić wiertłem 3,4 / 8,5 mm.
4. Nakrętki M3 wcisnąć próbnie w gniazda sześciokątne.
5. Łożysko 608 – na wcisk w ramieniu.
6. Serwa włożyć na sucho w gniazda: bez siły, bez luzu.
7. Listwy chwytaka mają chodzić lekko w prowadnicach; zadziory z zębów usunąć, prowadnice posmarować smarem PTFE/silikonowym.

## Dziennik druku
| Data | Część | Wynik | Uwagi |
| --- | --- | --- | --- |
| | | | |
