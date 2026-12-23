# Studio 3.13 • obserwacja przeniesienia

Otwórz Wizja → Klocki Jenga → Włącz kamerę. Ustaw cztery [znaczniki platformy](33_platforma.md) w kadrze. Tryb z ręcznie wyznaczoną małą matą zachowuje poprzednią obserwację. Nowy tryb działa z mapowaniem kolorów. Nie wysyła poleceń do napędów.

## 221–223 • pozycja kamery i wysokość

221. Wybierz Pozycja kamery. Wpisz X, Y i Z środka optycznego w milimetrach w układzie robota. Początek leży na blacie, pod osią podstawy, +X wskazuje przód, +Y lewą stronę. Dla kamery dokładnie nad środkiem pola znaczników X = 142,5 i Y = 0. Zmierz Z nad blatem. Wartość 800 jest przykładowa. Z = 0 wyłącza korektę. Ustawienia obowiązują w tym oknie. Demo resetuje je, ponieważ używa rzutu prostopadłego.
222. Korekta jest domyślnie wyłączona. Po podaniu pozycji kamery program odwzorowuje płaszczyznę górnej powierzchni luźnych klocków na wysokości 15 mm. Dla punktu P na wysokości z pozorny punkt na blacie to C + (P − C) H / (H − z), gdzie C to rzut kamery, a H jej wysokość. Oddzielnie uwzględniany jest profil obiektywu. Sprawdź wynik na znanej pozycji przed użyciem.
223. Obserwuj cel pozwala wskazać ID i numer pola według [planu wieży](41_wieza.md). Pola 1–3, 4–6 i 7–9 określają oczekiwaną wysokość górnej powierzchni 15, 30 lub 45 mm, a każda kolejna trójka 15 mm więcej. Warstwy od drugiej wymagają włączonej korekty. Kamera nie mierzy Z. Sprawdzany jest środek widocznego klocka przy założonej wysokości. Cel musi być wolny w rzucie i widoczny. Klocki stykające się, ułożone jeden nad drugim albo zlewające się w jeden kontur mogą uniemożliwić potwierdzenie.

## 224–226 • kontrola obrazu

224. Po rozpoczęciu obserwacji program porównuje skorygowany obraz z klatką odniesienia. Duży spójny obszar zmian może oznaczać ramię, dłoń lub zmianę światła. Panel wstrzymuje plan i zeruje licznik. Algorytm nie identyfikuje przyczyny. Drobne przesłonięcia mogą pozostać niewykryte.
225. Pozostałe klocki muszą mieć jednoznaczne odpowiedniki w odległości do 5 mm i z różnicą kąta do 8°. Zmiana numeru śledzenia sama w sobie nie wyklucza zgodności. Wymagane są trzy różne kolejne klatki z tym samym wynikiem. Przerwa ponad sekundę, utrata znaczników lub zasłonięcie przerywają serię.
226. Klocek powinien opuścić źródło o co najmniej 10 mm i znaleźć się do 8 mm od celu. Tolerancja kierunku wynosi 8° z uwzględnieniem symetrii 180°. Panel odróżnia nieprawidłowy obrót od zgodnej pozycji. To ocena obrazu, nie dowód tożsamości klocka, nacisku ani stabilności. Zakończ obserwację, wybierając ponownie Obserwuj cel i pole 0, albo ponownie zmapuj platformę.

## 227–228 • ponowienie

227. Jeśli po próbie klocek pozostaje w miejscu pobrania, wybierz Ponów plan po próbie. Przycisk wymaga trzech zgodnych klatek źródła. Widok nieruchomego klocka przed próbą też spełnia ten warunek, więc decyzja należy do operatora. Planer obniża priorytet tego klocka i próbuje najpierw innych źródeł. Nadal może użyć wskazanego klocka, gdy brak alternatywy.
228. Plan powstaje od początku z rozdzielonych klocków na blacie, przy wolnej podstawie wieży. Nie wznawia budowy na istniejących warstwach. Podczas ponowienia kamera nadal obserwuje scenę. Wynik wymaga świeżego obrazu i potwierdzenia źródła. Raport JSON w podglądzie zawiera camera_xyz_mm, deferred_id oraz replans. Po akceptacji wyniku kamera zatrzymuje się i dalsze odtwarzanie jest symulacją.
