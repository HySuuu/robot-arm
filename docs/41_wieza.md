# Studio 3.12 • wieża z obrazu

Wybierz Wizja → Klocki Jenga → Demo 9 klocków → Wieża z obrazu. Podgląd pokazuje symulację z rozpoznanych pozycji. Nie wysyła komend do ramienia. Tryb z podajnikiem pozostaje w menu Mechanika.

## 213–216 • obraz i plan

213. Zamiast demonstracji możesz otworzyć zdjęcie lub uruchomić kamerę. Wymagane są [cztery znaczniki](33_platforma.md) na blacie. Tryb ręcznej maty obsługuje dotychczasowe układanie małego stosu. Wybierz Mapuj 4 kolory po wczytaniu statycznego profilu.
214. Rozłóż osobno jasne klocki 75 × 25 × 15 mm (najwyżej tyle, ile mieści [wieża w zasięgu ramienia](68_wieza_wielowarstwowa.md)) na ciemnym, kontrastowym tle w jednej warstwie. Pozostaw wolny obrys wieży. Sprawdź liczbę, położenie, orientację i ID w tabeli. Kamera nie rozpoznaje pewnie elementów stykających się, zasłoniętych i już ułożonych jeden na drugim. Obiekty niewykryte nie trafią do modelu przeszkód.
215. Wieża z obrazu sprawdza pozycje i rezerwuje całą podstawę wieży. Do każdego ruchu symulator bierze rzeczywistą pozycję z detekcji oraz kierunek dłuższej osi. Pozostałe źródła i odłożone klocki są przeszkodami. Symulacja zaczyna się nad pierwszym wybranym klockiem, bez dojazdu z bieżącej pozycji robota.
216. Docelowe warstwy po trzy klocki zmieniają kierunek o 90°. Planer preferuje stabilną, wycentrowaną warstwę i bliższe źródła. Gdy próba się nie powiedzie, sprawdza inne pary ID i pola oraz cofa wcześniejsze wybory. Budżet to 36 prób, a przy więcej niż 9 klockach po 4 na klocek. Po jego wyczerpaniu możliwy jest plan częściowy. Nie jest to dowód, że dłuższa trasa nie istnieje.

## 217–220 • kontrola i odtwarzanie

217. Każdy ruch przechodzi testy kinematyki, kolizji w próbkach, poślizgu, odłożenia i minimalnego podparcia 2 mm. [Model chwytu](40_jenga.md) przyjmuje 18 g, tarcie 0,45 i nacisk 0,60 N na szczękę. W widoku z obrazu parametry są stałe.
218. Przy aktywnej kamerze Studio porównuje wynik z nowszym kadrem. Zmiana ID, liczby klocków, przesunięcie powyżej 5 mm lub obrót powyżej 8° wywołuje do dwóch przeliczeń. Brak świeżego kadru lub utrata mapowania blokuje wynik. Po akceptacji kamera zatrzymuje się. Dalszy podgląd pokazuje zapisany scenariusz.
219. Lista kroków łączy ID z obrazu z numerem pola. Wybierz krok lub Odtwórz. Po każdym przeniesieniu źródło znika z pierwotnego miejsca, a klocek pozostaje na wieży. Zakończenie podglądu nie zmienia projektu.
220. Raport JSON zawiera źródła w mm, kąty w stopniach, kolejność pobierania, czasy, marginesy, odrzucone próby i liczbę przeliczeń. Porównaj completed z count. Raport obejmuje wykryte klocki, a nie potwierdzenie wykonania ruchu na stanowisku.
