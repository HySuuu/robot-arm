# Zmiana sceny przy wznawianiu wieży • etapy 285–292

Po obliczeniu planu program porównuje nową klatkę z obserwacją, z której plan powstał. Dotyczy to Wizja → Klocki Jenga z aktywną kamerą. Wszystko działa w symulacji.

## Tolerancja chwytu

Chwytak łapie klocek za czoła, w odstępie 75 mm. Opuszcza się ze szczękami rozwartymi na 87 mm.

| Zmiana od obserwacji | Limit | Dlaczego |
| --- | --- | --- |
| Wzdłuż osi zamykania | 5 mm bez obrotu, mniej przy obrocie | po 6 mm z każdej strony minus 1 mm rezerwy, szczęki wyrównują to przesunięcie |
| W poprzek | 1,5 mm | szczęki tego nie usuwają, błąd trafia do wieży |
| Obrót | 3° | tarcie na szczękach może utrzymać klocek skręcony |

Klocek przesunięty o 4,9 mm wzdłuż chwytu pasuje więc do starego planu, a w poprzek już nie. Dotychczas limit wynosił 5 mm i 8° w każdym kierunku.

Rezerwa 1 mm i zerowy luz szczęk to założenia. Po złożeniu chwytaka zmierz suwmiarką rozwarcie przy zadanych 87 mm, sumę luzów obu szczęk i długość klocka, trzy razy w różnych miejscach. Najmniejsze rozwarcie i największy luz podaj programowi:

```bash
python -m studio3.tolerance --open 86.4 --play 0.6 --length 75.2
```

Polecenie tylko liczy limity. Jeśli wyjdą mniejsze niż w tabeli, zmień wartości `Jaws` w studio3/tolerance.py.

## Co program rozpoznaje

| Wynik | Znaczenie | Dalsze działanie |
| --- | --- | --- |
| bez zmian | położenie w tolerancji, także z nowym numerem śledzenia | plan zostaje |
| przesunięty, nowy | pewna zmiana | nowy plan z nowej klatki, najwyżej 2 razy |
| zabrany | widać puste podłoże w miejscu klocka | nowy plan bez niego |
| niewidoczny | klocek zasłonięty lub zgubiony przez detektor | plan odrzucony, odsłoń klocki |
| niejednoznaczny | kilka klocków pasuje do kilku położeń | plan odrzucony |

Przy wznawianiu wieży każda zmiana wymaga ponownego potwierdzenia pól. Klocki są jednakowe, więc program dopasowuje je po położeniu, nie po numerze. Nie odróżni dwóch klocków zamienionych miejscami. Przedmiot w kolorze podłoża, który dokładnie przykrywa klocek, może wyglądać jak puste miejsce.

**Zapisz zmianę sceny…** tworzy JSON z obiema obserwacjami, nazwą zmienionego klocka, przesunięciem w mm i obrotem.

## Plan częściowy i czas

Raport planu zawiera `status` (pełny lub częściowy), `missing` i dla obrazu `unplaced` z numerami nieułożonych klocków. Okno pokazuje PLAN CZĘŚCIOWY, a pierwsze odtworzenie wymaga potwierdzenia.

Planowanie kończy się po 180 s. Wynik po terminie, z tej samej klatki lub z obrazu starszego niż 1 s jest odrzucany.
