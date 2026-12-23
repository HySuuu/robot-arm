# Kalibracja kamery • etapy 405–412

Narzędzie nie łączy się z Uno. Sprawdzono je na zdjęciach narysowanych przez program. Próby z prawdziwą kamerą są opisane niżej i jeszcze ich nie wykonano.

## Plansza

```
python -m tools.calibrate_camera board plansza.png
```

Plansza ChArUco ma 10 × 7 pól po 25 mm, czyli 250 × 175 mm. Wydrukuj ją w skali 100% na A4 i przyklej do sztywnej, płaskiej płyty. Zmierz bok pola suwmiarką. Jeśli nie ma 25 mm, podaj wynik w `--square`.

W odróżnieniu od szachownicy plansza może wystawać poza kadr, więc łatwiej pokryć brzegi. Studio nadal przyjmuje też zdjęcia szachownicy. Rodzaj planszy rozpoznaje po pierwszym zdjęciu.

## Zdjęcia i obliczenia

1. Ustaw w kamerze tę samą rozdzielczość co w Studio i wyłącz autofokus, jeśli to możliwe.
2. Zrób 15–20 ostrych zdjęć. Plansza ma się pojawić w każdej części kadru, w tym w rogach, i być pochylona w różne strony o 15–40°.
3. Uruchom obliczenia z podłączoną kamerą:

```
python -m tools.calibrate_camera solve zdjecia archiwum --camera 0
```

Program podaje błąd RMS, pokrycie kadru i brakujące miejsca, np. „górny prawy”. Wymaga 6 różnych ujęć. Ostrzega, gdy narożniki są w mniej niż 80% z 48 pól albo pochylenia różnią się o mniej niż 15°. Oba progi są założeniami.

## Archiwum

Każda kalibracja tworzy osobny katalog:

| Plik | Zawartość |
|---|---|
| `sesja.json` | ID sesji, czas, kamera, plansza, SHA-256 zdjęć, wyniki i niepewność |
| `profil.json` | profil obiektywu do narzędzi i Studio |
| `mapa.png` | błąd w każdej części kadru |
| `raport.md` | podsumowanie i lista ujęć |
| `zdjecia/` | kopie zdjęć |

`python -m tools.calibrate_camera replay KATALOG` powtarza obliczenia i zgłasza różnice.

## Profil i kamera

Profil zawiera rozdzielczość oraz identyfikator kamery. Inna rozdzielczość jest odrzucana, także przy tych samych proporcjach. Studio odrzuca profil innej kamery. Starsze profile bez identyfikatora działają jak wcześniej.

Na Linux identyfikator pochodzi z USB. W Windows program zna go tylko wtedy, gdy podłączona jest jedna kamera. W innym razie podaj własny przez `--camera-id`, a Studio pokaże ostrzeżenie zamiast blokady. Odczyt w Windows nie był jeszcze sprawdzony.

## Niepewność w mm

```
python -m tools.calibrate_camera precision KATALOG --mat mata.json --height 15
```

`mata.json` to profil z narożnikami maty zapisany w Wizji po korekcji obiektywu. Wynik podaje jedno odchylenie standardowe w 9 punktach maty. Uwzględnia błąd wskazania narożników i środka klocka (domyślnie 1 px) oraz niepewność obiektywu. Nie obejmuje przesunięcia maty ani drgań kamery. Wzór zgadza się z symulacją 80 losowych kalibracji do 25%.

## Próby do wykonania

**Niezależna walidacja.** Zrób co najmniej 5 nowych zdjęć planszy, najlepiej w wysokości maty:

```
python -m tools.calibrate_camera validate KATALOG nowe_zdjecia
```

Połowa narożników ustala położenie planszy, a druga sprawdza błąd. Zdjęcia użyte w kalibracji są odrzucane.

**Trzy wysokości.** Połóż klocek kolejno na 0, 1 i 2 klockach. Zmierz suwmiarką położenie środka i wysokość górnej powierzchni. Zdjęcia zapisz obok arkusza `docs/pomiar_wysokosci.csv` i uzupełnij go:

```
python -m tools.calibrate_camera heights KATALOG pomiar_wysokosci.csv --mat mata.json
```

Program podaje błąd z poprawką na wysokość i bez niej. Bez poprawki wyższy klocek jest przesunięty i może wyglądać na za duży do rozpoznania.
