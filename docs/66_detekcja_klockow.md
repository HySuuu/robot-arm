# Detekcja klocków • etapy 413–420

Wizja rozdziela stykające się klocki i nie planuje ruchu, gdy nie wie, co leży na macie. Sprawdzono to na obrazach narysowanych przez program. Skuteczność na prawdziwych zdjęciach nie jest jeszcze znana.

## Stykające się klocki

Klocki leżące bokiem do siebie nie mają przewężenia, więc sam distance transform z watershed ich nie dzieli. Program szuka układów prostokątów 75 × 25 mm pokrywających całą plamę i przyjmuje wynik tylko wtedy, gdy układ jest jeden. Obsługuje do 5 klocków w jednej plamie. Watershed dzieli kolorowe figury, które stykają się rogiem lub łukiem.

Trzy klocki obok siebie tworzą kwadrat 75 × 75 mm. Mogą leżeć w poziomie albo w pionie, więc program ich nie zgaduje.

Dwie równe figury tego samego koloru przyłożone całym bokiem wyglądają jak jeden prostokąt. Trzeba je rozsunąć.

## Niepewne obrysy

Czerwona ramka ze znakiem „?” oznacza miejsce, które nie trafia do planera. Dopóki jest na obrazie, nie można planować, przenieść obiektów do sceny ani wznowić wieży. Komunikat podaje położenie i przyczynę:

- obrys nie pasuje do klocka, np. przez refleks, cień albo rękę,
- styku nie da się jednoznacznie rozdzielić,
- przedmiot leży przy krawędzi pola,
- klocek za mało różni się od tła.

Program pomija plamy mniejsze niż 200 mm². Przy wznowieniu wieży nie sprawdza obrysów w promieniu 60 mm od jej środka, bo te pola potwierdza użytkownik.

Jasny przedmiot w polu kamery, także część ramienia, również blokuje plan. Usuń go z kadru lub przykryj ciemnym materiałem.

## Zbiór zdjęć

1. Zrób zdjęcia w co najmniej 3 sesjach, np. w różne dni. W każdej sesji sfotografuj te same układy przy świetle `równe`, a potem z cieniem i z refleksem.
2. Uzupełnij [zbior_zdjec.csv](zbior_zdjec.csv):

| Kolumna | Wartość |
|---|---|
| `zdjecie` | ścieżka względem arkusza, nazwa pliku bez powtórzeń |
| `sesja` | nazwa serii zdjęć |
| `scena` | nazwa układu, taka sama w każdym świetle |
| `swiatlo` | `równe` albo własny opis, np. `cień boczny`, `refleks` |
| `tryb` | `klocki` lub `figury` |
| `profil` | profil JSON zapisany w Wizji. Puste pole oznacza zdjęcie całej platformy ze znacznikami |

3. Oznacz górne ściany przedmiotów wielokątem lub obróconym prostokątem. Etykiety to `klocek` albo kolor i kształt, np. `czerwony koło`, `zielony kwadrat`, `niebieski prostokąt`.
4. Wyeksportuj oznaczenia jako „CVAT for images 1.1” (XML) lub JSON z Label Studio.

```
python -m tools.detection_data check zbior_zdjec.csv oznaczenia.xml
python -m tools.detection_data split zbior_zdjec.csv podzial.json --test 0.3 --seed 1
```

Kontrola zgłasza brakujące pliki, kopie zdjęć, błędne etykiety i podwójne obrysy. Podział przenosi do testu całe sesje. Po dodaniu nowych zdjęć uruchom go ponownie z tym samym plikiem, a dotychczasowe sesje zostaną na miejscu. Progi zmieniaj tylko według zbioru `strojenie`.

## Raport

```
python -m tools.detection_report photos zbior_zdjec.csv oznaczenia.xml podzial.json raport
```

Wykrycie jest trafione, gdy ma właściwą etykietę i co najmniej połowę wspólnego pola z obrysem. `raport.md` podaje precision, recall i F1 oraz błędy położenia i kąta. Klocki odrzucone jako niepewne liczy osobno od pominiętych bez ostrzeżenia. Te drugie są groźniejsze, bo planer o nich nie wie.

Tabela oświetlenia porównuje każde światło ze światłem `równe` na wspólnych scenach. `progi.csv` pokazuje wynik dla różnych progów pewności. Pewność od 0 do 1 wynika z wymiarów, wypełnienia i kontrastu, więc nie jest prawdopodobieństwem.

## Śledzenie po zasłonięciu

```
python -m tools.detection_report video nagranie.mp4 tory.xml raport --profile mata.json
```

Tory to eksport „CVAT for video 1.1”. Ten sam przedmiot musi mieć jeden numer toru w całym nagraniu. Raport liczy numery nowe po przerwie oraz pomylone, czyli przejęte od innego przedmiotu.

Na narysowanym nagraniu klocek po 3 zasłoniętych klatkach zachował numer, a po 8 dostał nowy. Jeśli w miejsce zabranego klocka trafi podobny, program może nadać mu stary numer. Plan sprawdza dlatego położenie klocków, a nie same numery.
