# Studio 3.6 • platforma i pokaz

![Rysunek platformy z osią przy tylnej krawędzi](platforma-730.svg)

## 165–168 • płyta, mocowanie, zasięg i kamera

Wymiary odnoszą się do domyślnej geometrii R2. Dla pionowego chwytu w połowie wysokości klocka 15 mm nadgarstek leży 178,85 + 7,5 − 109,15 = 77,2 mm powyżej barku. Granicą jest serwo nadgarstka ustawione na 0°, przy poziomym przedramieniu. Promień wynosi wtedy 180 + √(200² − 77,2²) ≈ 364,50 mm. Test IK sprawdza 364,49 oraz 365 mm. Obrót podstawy o 180° daje półkole. Wymiary zaokrąglono w górę do 2 × 365 mm szerokości i 365 + 80 mm głębokości.

Półkole pokazuje zewnętrzną granicę geometryczną. Uwzględnij martwą strefę wokół obudowy, wymiary przedmiotu, prześwit dla podniesionego ładunku i ograniczenia udźwigu. Narożniki służą do kalibracji. Wyższe stosy i inne pochylenia wymagają ponownego sprawdzenia trasy. Po zmianie geometrii ramienia przelicz płytę osobno.

Model [OpenSCAD](../hardware/cad/platforma.scad) zawiera płytę 7 mm bez profili i obrys obudowy 140 × 140 mm. Parametr bare=true eksportuje samą płytę z czterema uproszczonymi otworami pod gwint M4 według rysunku RA-P01. Oś leży pośrodku tylnego boku, 80 mm od brzegu. Zostaje 10 mm za obudową. Przed wykonaniem sprawdź sztywność, rozstaw otworów i miejsce na wtyki na rzeczywistym stanowisku.

Po zmianie płyty ponownie zmapuj [kolorowe znaczniki](33_platforma.md). Widok powyżej ma przód +X u góry. W podglądzie po korekcji kamery przód +X jest po prawej. Ręczna mata zachowuje stare wymiary.

## 169–172 • pokaz dla publiczności

169. W menu Pokaz → Dla publiczności wybierz zadanie klawiszem 1, 2 lub 3. F11 przełącza pełny ekran, Esc kończy pokaz.
170. Studio tworzy obraz testowy, rozpoznaje znaczniki i obiekty, a następnie oblicza trasę sortowania według koloru, kształtu albo budowy wieży. Pierwsze obliczenie może potrwać. Trasy pozostają w pamięci na czas pokazu.
171. Pauza zatrzymuje zegar prezentacji. Licznik zlicza pełne odtworzenia. Przy zaznaczonej opcji Kolejne zadania następny scenariusz rusza po 3 sekundach.
172. Po błędzie planowania lub renderowania scenariusz jest pomijany w cyklu. Po wyczerpaniu listy pokaz czeka na ponowny wybór. Wybór ręczny zeruje listę błędów. Pokaz działa na osobnej scenie bez wysyłania poleceń USB.
