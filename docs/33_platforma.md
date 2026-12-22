# Studio 3.4 • platforma i kamera

## 149–150 • cztery kolory

Wizja → Kolory i figury lub Klocki Jenga → Demo platformy sprawdza cały proces na obrazie testowym. Włącz kamerę lub otwórz zdjęcie. Studio próbuje rozpoznać narożniki przy pierwszym kadrze. Po zmianie oświetlenia lub ustawienia wybierz Mapuj 4 kolory. Kalibruj matę przywraca ręczne wskazywanie czterech rogów pola detekcji. Po wczytaniu statycznego profilu wybierz ponownie Mapuj 4 kolory, aby śledzić znaczniki na każdej klatce.

[Płyta R2](35_pokaz.md) ma 730 × 445 mm. W układzie kamery X rośnie w prawo, Y do góry. Kontur płyty ma X od −80 do 365 i Y od −365 do 365 mm. Rozstaw mocowań względem osi pozostaje taki sam. Przed wykonaniem sprawdź wymiary, otwory, wyprowadzenie przewodów i miejsce na profile. Parametry modelu i detekcji są wspólne w host/vision/platform.py.

| Róg | Kolor | Środek X, Y [mm] | RGB |
|---|---|---|---|
| Lewy górny | Żółty | −60, 345 | #FFEB00 |
| Prawy górny | Magenta | 345, 345 | #E600C8 |
| Prawy dolny | Cyjan | 345, −345 | #00EBEB |
| Lewy dolny | Pomarańczowy | −60, −345 | #FF8200 |

Kwadraty mają bok 24 mm, ich krawędzie leżą 8 mm od krawędzi płyty. Użyj matowych powierzchni i równomiernego światła. Ustaw kamerę nad środkiem platformy, bez lustrzanego odbicia. Wszystkie kwadraty muszą mieścić się w kadrze. Program sprawdza liczbę, kolejność i kształt znaczników. Przy utracie znacznika blokuje użycie poprzednich współrzędnych. Podobnie zabarwione kwadratowe przedmioty mogą zakłócić rozpoznanie.

Automatyczne mapowanie obejmuje X od 0 do 365 i Y od −365 do 365 mm. Program zasłania obszar obudowy i przednich znaczników. Łuk wyznacza granicę zasięgu geometrycznego. Ręczna kalibracja małej maty zachowuje pole 240 × 300 mm, X od 30 do 270 i Y od −150 do 150. Przed testem odsuń ramię z pola widzenia, sprawdź odczyt na znanym przedmiocie i zachowaj kontrastowe tło. Kamera mierzy jedną płaszczyznę. Wysokość klocka i dystorsja mogą przesuwać odczyt.

## 151–156 • obserwacja i planowanie offline

- Tabela pokazuje orientację w stopniach. Przy porównywaniu kadrów koło nie ma kierunku, kwadrat ma okres 90°, a prostokąt 180°. Różnica ponad 5 mm lub 8° wywołuje zmianę. Zmiana liczby lub identyfikacji obiektów również unieważnia stary plan.
- Z kamerą na żywo wybierz Obserwuj cel, ID i współrzędne docelowe. Trzy kolejne obserwacje unikalnego przedmiotu w promieniu 10 mm od celu przy pustym źródle i zachowaniu liczby elementów wskazują zgodność przeniesienia. Zniknięcie przedmiotu nie potwierdza chwytu. Przy kilku identycznych klockach ocena może być nierozstrzygająca.
- W trybie Jenga wybierz widoczny szczyt stosu. Wzrost liczby wykrytych klocków i widoczny klocek dalej niż 35 mm od pozycji odniesienia przez trzy klatki sygnalizują możliwe rozsypanie. To ostrzeżenie wymaga oceny człowieka. Kamera z góry nie mierzy wysokości stosu.
- Przy sortowaniu z kamery Studio porównuje wynik planowania z nowszą klatką. Po zmianie sceny przelicza trasę maksymalnie dwa razy. Brak świeżego kadru lub dalsze zmiany blokują odtworzenie. Po przyjęciu planu kamera jest zatrzymywana.
- Jeżeli symulator odrzuci plan dla kilku elementów, ponawia obliczenia raz z odwróconą kolejnością. Wszystkie kontrole pozostają aktywne. Program nie steruje serwami i nie ponawia fizycznych chwytów.
