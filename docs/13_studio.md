# Studio • etapy 17–20

> **R2** · Plik z [Cel XYZ](21_cel_xyz.md) zawiera pozycję początkową i kąty kolejnych węzłów. Wczytaj scenę osobno i powtórz kontrolę przed odtworzeniem.

Uruchom `python -m host.studio`. Interfejs nadal korzysta z Tkinter i renderera STL. Nowe funkcje nie wymagają instalowania kolejnych bibliotek.

## 17. Widok i STOP

Nagłówek pokazuje tryb, pozycję końcówki w mm i liczbę obiektów. Przycisk **Motyw** przełącza jasne i ciemne kontrolki. Obraz STL pozostaje ciemny. Przyciski nad modelem ustawiają widok z góry (85°), przodu, boku i izometryczny.

**STOP** zatrzymuje odtwarzanie offline. Podczas sesji kamery lub USB zgłasza żądanie zatrzymania w istniejącym mechanizmie sesji. Działa również z zakładki **Dane**. To polecenie programowe. Nie odcina zasilania i nie zastępuje sprzętowego wyłącznika awaryjnego. W trakcie sesji dostępne są tylko **USB** i **Dane**. Przejście między nimi nie wyłącza sesji.

## 18. Scena

1. Wybierz bryłę, wpisz X i Y środka oraz Z dolnej powierzchni. Wysokość stołu to 0 mm. Obrót wokół pionu podaje się w stopniach. Dla walca długość i szerokość oznaczają tę samą średnicę.
2. Kliknij **Dodaj**. Aby przesunąć obiekt, wybierz go na liście, zmień współrzędne i kliknij **Zmień**. Etykieta SC1 oznacza pierwszy obiekt.
3. Zapisz scenę w osobnym pliku JSON. Wczytanie poprawnej sceny zastępuje listę. Limit wynosi 24 obiekty i 64 kB. Przed zamknięciem aplikacji zapisz ręcznie zmiany.

Bryły są statycznymi przeszkodami. Nie można ich chwycić. Ruchomy klocek jest dostępny w pokazach Jengi. Przecięcia z ramieniem sprawdzane są w STL. Walce wykorzystują prostokątną obwiednię, co może dać ostrzeżenie w pobliżu narożników. Obiekty nie odbijają klocka ani nie blokują sprzętu. W zakładce **Pokaz** wybierz **Sprawdź trasę JSON**, aby zbadać również pozycje pośrednie jednej sekwencji. Kontrola nie obejmuje przejść między cyklami.

## 19. Program

Przykład bez sprzętu

1. Wybierz **HOME** i kliknij **Dodaj**. Wybierz **Otwórz** i ponownie dodaj.
2. W **Symulatorze** zmień kąt podstawy. Wróć do **Programu**, wybierz **Pozycja** i dodaj aktualne kąty. Dodaj **Czekaj** z czasem 2 s, **Zamknij** oraz **HOME**.
3. Ustaw dwa powtórzenia. **Krok** pokazuje wybrany punkt bez interpolacji i zaznacza następny. **Uruchom** odtwarza zaplanowany ruch offline. Zmiana zakładki przerywa program. Domyślna opcja zatrzymania działa po wyświetleniu klatki z ostrzeżeniem lub utracie STL. Nie jest ciągłym testem trajektorii.

Polecenia od razu tworzą wiersze z czasem i sześcioma kątami. Zmiana kolejności nie przelicza już zapisanych pozycji. Pierwsza pozycja jest ustawiana od razu, jej czas jest używany przy powrocie do początku w kolejnym cyklu. Obowiązuje limit 1–20 cykli i łącznie 200 punktów. Lista jest wspólna z **Pokazem**. Plik JSON zapisuje jeden cykl bez ustawień powtórzeń i zatrzymania. Do zapisu potrzeba minimum dwóch pozycji.

**Import gestów NPY / NPZ** przelicza nagranie przy bieżącym ustawieniu IK. Próbki pobierane są co około 0,25 s wraz z początkiem i końcem. Planista może wydłużyć ruch ze względu na limity osi. Program nie wysyła poleceń do Uno.

## 20. Dane

Wybierz oś, FSR lub FPS. Wykres pokazuje ostatnie 180 próbek w kolejności ich zebrania. Po odtworzeniu programu można przejść do danych, aby obejrzeć historię. Podczas sesji USB wykres odświeża się na żywo. Cel oznacza kąty modelu lub cel wyliczony przez hosta, także w trybie STOP. POS opisuje stan obliczony przez sterownik. Prędkość jest różnicą kolejnych celów podzieloną przez czas między próbkami interfejsu.

**Eksport CSV** zapisuje do 6000 ostatnich próbek z czasem względnym, stanem, STOP, FPS, FSR, wiekiem POS, ostrzeżeniem, celami, POS i prędkościami. Brak danych to puste pole. POS i FSR po sekundzie od ostatniego raportu znikają z bieżącej próbki. Wiek POS nie mierzy czasu transmisji. **Raport** tworzy JSON z podsumowaniem bufora i ostatnimi 60 zdarzeniami. Liczby próbek nie oznaczają liczby niezależnych awarii. Przed oddzielną próbą użyj **Wyczyść**. Historia jest przechowywana w pamięci, bez obrazu kamery.
