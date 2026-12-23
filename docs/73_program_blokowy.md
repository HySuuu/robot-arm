# Edytor graficzny programu • 469–476

Wybierz **Programowanie → Edytor graficzny…**. Program to bloki połączone strzałkami. Edytor steruje wyłącznie symulatorem. Dotychczasowe okno [Bloki i sterowanie](29_programowanie.md) działa bez zmian.

## Budowanie

- Przycisk po lewej wstawia blok za zaznaczonym. Bez zaznaczenia blok trafia na koniec.
- Przeciągnij od kropki do bloku, aby je połączyć. Puszczenie w pustym miejscu rozłącza. To samo zrobisz bez myszy w polach **→ dalej**, **→ tak** i **→ nie** po prawej.
- Delete usuwa zaznaczone bloki i łączy sąsiadów. Ctrl+Z i Ctrl+Y cofają i ponawiają zmiany w programie.
- **Ułóż** porządkuje bloki z góry na dół. Ctrl i kółko myszy zmieniają powiększenie.
- **Plik → Zamień listę z okna Bloki i sterowanie** tworzy diagram z dotychczasowej listy.

| Blok | Parametry | Działanie |
|---|---|---|
| Startowa, Otwórz, Zamknij | — | Pozycja spoczynkowa lub ruch szczęk |
| Rozwarcie | `30 mm` | Wybrane rozwarcie szczęk |
| Pozycja, Oś | `90°` | Ruch sześciu osi albo jednej |
| Czekaj | `0,5 s` | Pauza, zaokrąglana w górę do 40 ms |
| Nagranie | nazwa | Demonstracja nagrana w oknie Bloki i sterowanie |
| Ustaw, Dodaj | `x`, `10°` | Przypisanie lub zwiększenie zmiennej |
| Warunek | `@nacisk ≥ 250 ADC` | Droga **tak** albo **nie** |
| Powtórz | `3` | Droga **pętla** tyle razy, potem **dalej** |
| Wywołaj | podprogram i jego parametry | Wykonanie podprogramu |

## Wartości i jednostki

Wartość to liczba z jednostką, nazwa zmiennej albo czujnik ze znakiem `@`. Jednostki: `°`, `deg`, `rad`, `mm`, `cm`, `m`, `ms`, `s`, `ADC`. Liczba bez jednostki to zwykła liczba, np. liczba powtórzeń. Zmienna zachowuje rodzaj wielkości nadany przy pierwszym przypisaniu.

Program z niezgodną jednostką nie wystartuje. Dotyczy to także kąta bez jednostki, porównania nacisku z długością i dodania czasu do kąta.

## Podprogramy

W karcie **Podprogram** utwórz podprogram i jego parametry z rodzajem wielkości. Każde wywołanie podaje własne wartości. Zmienne podprogramu są lokalne, więc `x` w podprogramie i `x` w głównym programie to dwie różne zmienne. Podprogram nie może wywołać samego siebie.

## Czujniki

Karta **Czujniki** zawiera odczyty na czas próby: `@nacisk` w ADC, `@odległość` w mm i `@klocek` jako 0 lub 1. Wartość trwa do następnego wpisu. `@czas` podaje czas programu. Warunek na czujniku bez odczytu zatrzymuje próbę z komunikatem.

Program jest obliczany przed ruchem. Odczyty pochodzą wyłącznie z tej tabeli, a nie z podłączonej płytki.

## Kontrola przed startem

Lista pod diagramem wskazuje blok po kliknięciu. **Błąd** blokuje start:

- niezgodna lub nieznana jednostka,
- wartość poza zakresem osi lub szczęk,
- zmienna, która na którejś drodze może nie mieć wartości,
- brak nagrania, podprogramu lub parametru,
- miejsce, z którego nie ma drogi do końca.

**Uwaga** nie blokuje: blok, który nigdy się nie wykona, pusta pętla, podprogram bez wywołań. Nieużywany blok ma przerywaną ramkę i dopisek.

Limity: 500 bloków, 30 podprogramów, 10 000 instrukcji, 10 minut ruchu, 100 powtórzeń bloku Powtórz i 1000 obiegów pętli ułożonej z samych strzałek. Przed ruchem Studio sprawdza też kolizje, tak jak dla każdej sekwencji.

Program krok po kroku, zmienne i punkty przerwania opisuje [debugger](74_debugger.md).

## Zapis

Program i odczyty czujników zapisują się w projekcie `.robotarm` oraz w kopii awaryjnej. Projekt bez diagramu ma niezmieniony format. Projekt z diagramem nie otworzy się w starszej wersji Studio.

Sam program można zapisać jako JSON. Format opisuje [program_blokow.schema.json](program_blokow.schema.json). Studio sprawdza pliki dokładniej, niż pozwala sam schemat: połączenia, nazwy i parametry.

## Zgodność

Lista bloków zamieniona na diagram daje te same klatki ruchu co dotychczasowy interpreter. Test porównuje oba na przykładach i losowych programach z pętlami i warunkami. Zmienne bez jednostek dostają je na podstawie użycia. Zmienną użytą jednocześnie jako kąt i czas trzeba rozdzielić.

Interpreter (`studio3/flow.py`) działa krok po kroku i nie zależy od Qt. Do grafu i jednostek nie użyto NetworkX ani Pint, bo wystarczyły proste przejścia po grafie i pięć rodzajów wielkości. Studio nie dostało nowych zależności.

```
python -m pytest studio3/test_flow.py studio3/test_flow_ui.py
```
