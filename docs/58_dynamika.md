# Dynamika ramienia • etapy 341–348

Model używa mas z budżetu R2, kształtu części z plików STL oraz założonych parametrów napędów. **Mas wydruków, tarcia i luzów jeszcze nie zmierzono.**

## Ważenie części

1. Weź wagę z dokładnością co najmniej 0,1 g dla małych części i 1 g dla dużych.
2. Zważ każdy wydruk przed montażem, bez śrub i nakrętek. Serwo zważ z przewodem i orczykiem.
3. Lekkie elementy zważ po kilka sztuk i wpisz ich liczbę w kolumnie `sztuk`. Program podzieli wynik.
4. Wpisz masę do [arkusza](masy_wydrukow.csv). Puste wiersze zachowują wartość z modelu.

```bash
python -m tools.mass_model moje_masy.csv
```

Program porównuje wynik z modelem i wypisuje sekcję `masses` do wklejenia w `host/config.yaml`. Korzystają z niej statyka, dynamika, planer i raporty. Uruchom potem Studio ponownie.

## Szacunek z ustawień druku

To samo polecenie bez arkusza liczy masę z siatek STL i `hardware/PARAMETRY_DRUKU.txt`: 5 obrysów po 0,42 mm, 5 warstw góra i dół, wypełnienie 40%, PETG 1,27 g/cm³.

| Część | Jednolite 65% | Ustawienia druku |
| --- | ---: | ---: |
| ramie | 99 g | 127 g |
| przedramie | 90 g | 114 g |
| chwytak_baza | 54 g | 73 g |
| Moment barku, ramię poziomo | 18,85 kgf·cm | 21,67 kgf·cm |

Ścianki są cienkie, więc obrysy zajmują większość objętości i udział materiału wynosi 73–87%, a nie 65%. Model używa teraz tych wartości zamiast 65%. **To rozwiązanie tymczasowe do czasu zważenia części.** Poprzedni wynik da się odtworzyć przez `budget(0.65)`.

## Dynamika sekwencji

Mechanika → Dynamika sekwencji ma dwa nowe pola.

| Model | Zawiera |
| --- | --- |
| Masy punktowe R2 | dotychczasowe obliczenie, nadal domyślne |
| Pełne bryły | środki mas 3D i tensory z STL, obrotnica ze wspornikami, serwa |
| Pełne bryły, przekładnie i tarcie | dodatkowo bezwładność wirników, tarcie suche i lepkie |

**Ładunek po chwycie na szerokości** dodaje masę dopiero po zamknięciu szczęk do podanej wartości i usuwa ją po otwarciu. Szczęki muszą najpierw być szerzej otwarte. Ustawienie „stały” działa jak wcześniej.

Tarcie suche nie maleje przy zwolnieniu ruchu, lepkie maleje k razy, a bezwładność k² razy. Mnożnik czasu to uwzględnia.

## Parametry napędów

| Wielkość, sekcja `drives` | Osie 0–3 | Obrót | Skąd |
| --- | ---: | ---: | --- |
| Bezwładność na wale | 0,028 kg·m² | 0,002 kg·m² | model [SO-101](https://github.com/TheRobotStudio/SO-ARM100/blob/main/Simulation/SO101/so101_new_calib.xml) z innym serwem podobnej wielkości, obrót założony |
| Tarcie suche | 0,05 N·m | 0,01 N·m | jak wyżej, obrót założony |
| Tarcie lepkie | 0,02 N·m·s/rad | 0,005 N·m·s/rad | założenie |
| Luz całkowity | 0,5° | 1° | założenie |

Nie znaleziono danych o bezwładności dla LF20MG i MG946R. Przy tej wartości przekładnia stanowi około połowy bezwładności podstawy, barku i łokcia, więc wynik „przekładnie i tarcie” traktuj jako rząd wielkości. Po pomiarze wpisz wartości i ustaw `measured: true`.

## Raport

```bash
python -m tools.dynamics_report raport
```

| Największy moment bez sprężyn | Podstawa | Bark |
| --- | ---: | ---: |
| 270 mm, masy punktowe | 1,94 kgf·cm | 12,94 kgf·cm |
| 270 mm, pełne bryły | 2,03 kgf·cm | 12,93 kgf·cm |
| 270 mm, z przekładniami i tarciem | 4,44 kgf·cm | 12,93 kgf·cm |

Pełne bryły dają ten sam wynik co PyBullet dla losowych położeń, prędkości i przyspieszeń pięciu osi. Masy punktowe wystarczają dla barku i łokcia.

Luz 0,5° na oś przesuwa końcówkę przeciętnie o 1,5–3,4 mm w dół, bo ciężar dociska przekładnie do jednej strony. To przesunięcie można ująć w kalibracji. Podstawy ciężar nie dociska. Pozostaje rozrzut p95 od 1,0 do 1,4 mm, porównywalny z limitem 1,5 mm dla klocków podstawy Jengi.

## Zakres modelu

- Wydruki mają stałą gęstość. Przesunięcie środka masy z ustawień druku zapisuje opcja `--json` programu `tools.mass_model`.
- Serwa i osprzęt to prostopadłościany. Śruby i przewody mieszczą się w masie osprzętu.
- Ugięcie części, moment zaciskania szczęk i tarcie zależne od obciążenia są pominięte.
- Prędkości i przyspieszenia pochodzą z różnic próbek.
