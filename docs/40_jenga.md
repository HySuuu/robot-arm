# Studio 3.11 • Jenga z podajnikiem

Wybierz Mechanika → Jenga • podajnik i wieża. To osobna scena symulacyjna. Otwieranie panelu zatrzymuje odtwarzanie w głównym oknie. Panel nie zmienia projektu, nie otwiera kamery ani portu USB. Wizja → Klocki Jenga nadal obsługuje stos z obrazu do trzech wykrytych klocków.

## 205–208 • chwyt i podparcie

205. Ustaw od 1 do 9 jednakowych klocków 75 × 25 × 15 mm. Podajnik wstawia kolejny klocek w to samo miejsce. Pierwsza próba zaczyna się nad podajnikiem. Czas nie obejmuje dojazdu z bieżącego położenia ani uzupełniania podajnika.
206. Wpisz masę jednego klocka w gramach, współczynnik tarcia i siłę normalną jednej szczęki w niutonach. Domyślne wartości 18 g, 0,45 i 0,60 N stanowią scenariusz obliczeniowy. Nie są odczytami z FSR.
207. Przy chwycie za końce model sprawdza zamknięcie i ustawienie szczęk. Co 10 ms w czasie trzymania porównuje wymaganą siłę translacji z uwzględnieniem ciężaru z granicą tarcia 2 µ N. Zapas oznacza tę granicę pomniejszoną o największe zapotrzebowanie od chwytu. Utrata ustawienia także może przerwać chwyt. Model pomija skręcanie klocka w palcach, ugięcia i różnice nacisków. Spróbuj 0,01 N na szczękę, aby zobaczyć odrzucenie chwytu.
208. Po zwolnieniu model uwzględnia lot pionowy i odbicia. Sprawdza położenie, orientację i zatrzymanie. Dla każdej warstwy ocenia odległość rzutu środka masy od krawędzi podparcia oraz podparcie pojedynczych klocków. Odrzuca niepodparte i nakładające się elementy. Statyczny margines w mm nie opisuje odporności na uderzenie.

## 209–212 • planowanie i przegląd

209. Pola 1–3, 4–6 i 7–9 należą do kolejnych warstw obróconych względem siebie o 90°. Środkowe pola to 2, 5 i 8. Planer porównuje do sześciu kolejności w warstwie. Preferuje większy minimalny margines podparcia, mniejsze przesunięcie środka warstwy i krótsze odległości od podajnika. Nie optymalizuje globalnie czasu wieży.
210. Zaplanuj wieżę sprawdza chwyt, transport i odłożenie. Kontrola kolizji obejmuje węzły i punkty pośrednie o zmianie do 3° na oś, a przy małym odstępie [także ruch między nimi](56_ruch_i_kolizje.md). Po błędzie planer sprawdza alternatywne kolejności w tej samej warstwie. Przy braku rozwiązania pokazuje najdłuższy sprawdzony wariant wraz z zatrzymaną próbą. Licznik ukończonych klocków nie obejmuje niepowodzenia. Zmiana parametrów czyści wynik.
211. Odtwórz uruchamia podgląd od początku, gdy suwak jest na końcu. Kliknij krok po lewej, aby zobaczyć stan po próbie. Suwak przegląda zapisane próbki kontroli kolizji. Odtwarzanie może pomijać klatki na wolnym komputerze. Nie wpływa to na obliczenia chwytu.
212. Eksport raportu JSON zapisuje parametry materiału, wymagany margines, wybraną kolejność i odrzucone próby. Pole peak_n oznacza największą siłę wymaganą do utrzymania klocka. reserve_n to zapas w N. Pole margin_mm ma wartość null, gdy nie można ocenić podparcia. Pole seconds oznacza czas danego ruchu do zakończenia lub wykrycia błędu.
