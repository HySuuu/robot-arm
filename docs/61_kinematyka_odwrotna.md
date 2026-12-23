# Kinematyka odwrotna

> Studio 3 • Ruch → Rozwiązania IK. Progi i wagi są założeniami projektu, nie wynikiem pomiarów. Okno niczego nie wysyła do ramienia.

## Wybór rozwiązania

Podaj cel TCP, pochylenie i obrót osi 5 oraz tolerancje. Program sprawdza orientacje co 5°, odrzuca kolizje i limity, a potem dokładniej szuka wokół najlepszej. Tabela pokazuje do 12 wyników, a Pokaż w widoku ustawia model w wybranej pozie.

| Składnik kosztu | Waga | Najlepsza wartość |
|---|---:|---|
| Odstęp od przeszkód, stołu i własnych części | 1,0 | 40 mm lub więcej |
| Zapas najbliższej limitu osi | 0,5 | oś w środku zakresu |
| Najtrudniejszy kierunek ruchu | 0,5 | 2 mm na 1° lub więcej |
| Droga od bieżącej pozycji | 0,1 | brak ruchu |

Zapas kątowy wynosi 100% w środku zakresu osi i 0% na limicie. Szczęki są symetryczne, więc program porównuje też obrót osi 5 o 180°.

Rozwiązanie z łokciem w dół i z podstawą tyłem do celu jest liczone, ale przy obecnych limitach osi żadne z nich nie jest dozwolone. Wybór dotyczy więc głównie pochylenia i obrotu chwytaka. Planery ruchu zachowują dotychczasową pionową orientację.

Do optymalizacji wystarcza przeszukiwanie z malejącym krokiem. Test porównuje je z `scipy.optimize.minimize`, a sam program nie wymaga SciPy.

## Osobliwości

Jakobian opisuje ruch TCP na 1° podstawy, barku i łokcia przy stałym pochyleniu narzędzia. Rozkład SVD wskazuje najtrudniejszy kierunek.

| Najsłabszy kierunek | Stan |
|---|---|
| 1 mm/° lub więcej | dobrze |
| 0,25–1 mm/° | ostrzeżenie, łokieć zgięty o mniej niż około 39° lub TCP blisko osi podstawy |
| poniżej 0,25 mm/° | osobliwość |

3D → Analiza modelu → Utrudnione kierunki ruchu TCP rysuje trzy odcinki w punkcie roboczym. Krótszy odcinek oznacza trudniejszy kierunek. Najtrudniejszy jest zielony, żółty lub czerwony.

## Ciągłość

Trasa po punktach jest odrzucana, gdy między sąsiednimi punktami oś obraca się o ponad 25°, a TCP zbacza z odcinka o więcej niż 3 mm i ćwierć jego długości. Tak dzieje się na przykład przy przejściu przez oś podstawy.

## Przyczyny braku rozwiązania

| Kod | Znaczenie |
|---|---|
| `FAR`, `NEAR` | Cel za daleko lub za blisko barku, z brakującą odległością w mm |
| `LIMIT` | Numer osi i przekroczenie limitu w stopniach |
| `COLLISION` | Para części, które się stykają |
| `BASE` | Cel zbyt blisko osi podstawy dla narzędzia z bocznym przesunięciem |
| `DATA` | Niepoprawne współrzędne |

Te same opisy podają planery i mapa statyki. Dotychczasowy solver nadal odrzuca pozy z nadgarstkiem za osią podstawy, choć nowe okno może je pokazać.

## Mapa limitu ładunku

Mechanika → Statyka i mapa obciążeń → Szacowany limit ładunku z modelu. Każde pole pokazuje największą masę, przy której momenty i podparcie mieszczą się w podanych progach.

Dla domyślnych progów i Z = 7,5 mm mediana 202 pól z zapasem wynosi 113 g, a zakres 5–95% to 2–382 g. Wynik zależy od progów przykładowych i masy z modelu. Nie uwzględnia siły zacisku, dynamiki ani nagrzewania, więc nie jest dopuszczalnym udźwigiem.
