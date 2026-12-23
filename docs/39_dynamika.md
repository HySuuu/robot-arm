# Studio 3.10 • dynamika sekwencji

Dodaj pozycje w panelu Sekwencja. Ustaw początkową pozę, wybierz Mechanika → Dynamika sekwencji i wpisz masę stałego ładunku oraz własne progi. Kliknij Analizuj sekwencję. Obliczenia działają offline. Zamknięcie okna pozostawia pozycje i czasy projektu bez zmian.

## 197–200 • obliczenia

197. Studio stosuje interpolację piątego stopnia i ograniczenia czasowe odtwarzacza. Uwzględnia dojazd do pierwszej próbki. Czas całkowity zawiera też czas utrzymania końcowej pozycji. Wykres kończy się w chwili osiągnięcia tej pozycji.
198. Prędkość oznacza zmianę kąta na następnym odcinku. Przyspieszenie jest różnicą kolejnych prędkości podzieloną przez średni czas odcinków. Model zakłada spoczynek na obu końcach. Przeciwne znaki prędkości i przyspieszenia oznaczają hamowanie.
199. Domyślnie masy punktowe R2 z [modelu statycznego](38_statyka.md) poruszają się w trzech wymiarach. Z różnic położeń wynikają przyspieszenia liniowe. Model sumuje momenty sił potrzebnych do tych przyspieszeń i dodaje składową grawitacyjną z korektą sprężyn barku. Dla pionowej osi podstawy składowa grawitacyjna wynosi zero.
200. Początkowe progi 5, 10, 10 i 5 kgf·cm są przykładowe. Procent oznacza wartość bezwzględną sumy podzieloną przez próg osi. Domyślny model pomija m.in. bezwładność obrotnicy i przekładni oraz tarcie, które obejmują [pełniejsze modele](58_dynamika.md). Wszystkie pomijają szarpnięcia między próbkami i elastyczność konstrukcji. Zmianę ładunku przy chwycie włącza osobne pole. Nie ocenia momentu skrętu chwytaka, siły zacisku, stabilności dynamicznej ani kolizji. Wynik nie wyznacza dopuszczalnej prędkości sprzętu.

## 201–204 • porównanie i zapis

201. Na wykresie każda oś ma kolor odpowiadający tabeli. Czerwona linia wyznacza 100%. Dla wielu próbek na piksel rysowany jest szczyt każdej osi.
202. Suwak wybiera chwilę. Największe obciążenie wskazuje próbkę z najwyższym wykorzystaniem progu którejkolwiek osi. Licznik zlicza próbki z przynajmniej jednym przekroczeniem.
203. Porównaj spowolnienie przelicza cały przebieg dla jednego mnożnika czasu k ≥ 1. Prędkość maleje k razy, a moment bezwładnościowy k² razy. Program wyznacza najmniejsze k spełniające progi próbek przy zachowaniu dopuszczalnej statyki. Gdy już ciężar przekracza próg, program nie proponuje spowolnienia. Porównanie jest dostępne tylko wtedy, gdy jest potrzebne i możliwe.
204. Eksport CSV zapisuje wybrany wariant. Separatorem jest średnik, a znakiem dziesiętnym kropka. Kanały 0–5 odpowiadają osiom sterownika. Momenty w kgf·cm obejmują kanały 0–3. Zmiana masy lub progu usuwa poprzedni wynik do czasu ponownej analizy.
