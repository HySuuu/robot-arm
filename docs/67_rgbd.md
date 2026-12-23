# Głębia RGB-D z zapisu • etapy 421–428

Funkcja opcjonalna. Działa na zapisanych danych, nie wymaga kamery głębi i nie steruje ramieniem. Zakup kamery nie jest potrzebny do dalszych etapów.

## Użycie

```bash
python -m tools.depth_report example zapis            # rysowana scena z prawdą
python -m tools.depth_report compare zapis raport     # porównanie RGB i RGB-D
python -m tools.depth_report scene zapis scena.json   # przeszkody dla Studio
```

Plik `scena.json` otwórz w Studio przyciskiem Otwórz. Przeszkody biorą wtedy udział w planowaniu ruchu. Przed zapisem sceny odsuń ramię z widoku. Widoczne ramię zostanie uznane za przeszkodę i plan będzie odrzucany.

## Format zapisu

Folder jest zgodny z listami TUM RGB-D:

| Plik | Zawartość |
|---|---|
| `rgb.txt`, `depth.txt` | W każdym wierszu czas w sekundach i nazwa pliku. Czasy muszą rosnąć i pochodzić z jednego zegara |
| `kamera.json` | `version` 1, `mm_per_unit`, kalibracja `color` i `depth` (`size`, `matrix`, `distortion`) oraz macierz `depth_to_color` 4 × 4 w mm |
| obrazy głębi | PNG 16 bitów, jeden kanał. Zero oznacza brak pomiaru |

Głębia to odległość wzdłuż osi kamery, nie wzdłuż promienia. W zbiorach TUM skala wynosi zwykle 0,2 mm na jednostkę.

## Jak powstają przeszkody

1. Obraz dostaje najbliższą w czasie głębię, najdalej o 20 ms. Każda klatka jest użyta najwyżej raz, a pominięte są liczone.
2. Filtr odrzuca brak pomiaru, zakres poza 0,15–2 m, krawędzie ze skokiem ponad 10 mm i plamy do 40 pikseli.
3. Cztery [znaczniki na blacie](33_platforma.md) dają położenie kamery, a kalibracja przenosi punkty do układu robota.
4. RANSAC znajduje blat pochylony najwyżej o 10°, a program usuwa resztkowy przechył. Przy odchyłce ponad 1° lub 5 mm pojawia się ostrzeżenie.
5. Punkty wyższe niż 8 mm nad blatem są łączone w grupy. Każda grupa to prostopadłościan od blatu w górę, z zapasem 8 mm. Domyślnie jest obrócony (OBB), w kodzie można wybrać też AABB.

Płyta podstawy i obudowa ramienia nie są przeszkodami, bo planer je zna.

## Ograniczenia

- Przedmiotów niższych niż 8 mm i cieńszych niż około 6 mm program nie wykryje.
- Szkło, lustra i czarne błyszczące powierzchnie mogą nie dać pomiaru. Program podaje, ile blatu w zasięgu nie widać, ale nie wstawia tam przeszkody.
- Z góry nie widać spodu, dlatego półka zostanie potraktowana jak pełna bryła.
- Stos klocków jest jedną przeszkodą.

## Porównanie RGB i RGB-D

Wynik z rysowanej sceny: 6 klatek, kamera 85 cm nad blatem, szum głębi 0,15% odległości, 2% braków. To nie jest pomiar prawdziwej kamery.

| Metoda | Klocki | XY [mm] | Wysokość [mm] | Ciemne przeszkody |
|---|---:|---:|---:|---:|
| RGB, rzut na blat | 15/18 | 2,7 | – | 0/6 |
| RGB, założona wysokość 15 mm | 15/18 | 1,0 | – | 0/6 |
| RGB i zmierzona wysokość | 15/18 | 1,0 | 0,2 | – |
| sama głębia | 18/18 | 1,7 | 2,8 | 6/6 |

Dla jednej warstwy klocków wystarcza zwykły obraz z poprawką 15 mm. Głębia daje wysokość stosu i wykrywa przedmioty, które nie odróżniają się jasnością od blatu. Wysokość z samej głębi jest zawyżona o około 3 mm, bo program bierze prawie najwyższe punkty.

Własny zbiór porównasz po dodaniu `prawda.csv` do folderu zapisu. Kolumny i przykład tworzy polecenie `example`.

## Zależności

Open3D nie zostało dodane. Płaszczyznę, filtr i obwiednie liczą NumPy oraz OpenCV, które już są w projekcie.
