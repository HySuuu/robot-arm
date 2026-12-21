# Studio 3.2 • mechanika i fizyka

Uruchom STUDIO3.cmd do kontroli geometrii. Próby dynamiczne wymagają PyBullet i uruchomienia FIZYKA.cmd ze źródeł. W paczce EXE 3.2 pozostaje dostępna kontrola geometrii. Na Windows instalacja PyBullet ze źródeł może wymagać kompilatora C++ i Windows SDK. Patrz [laboratorium](26_fizyka.md). Wszystkie próby wykonuje symulator offline.

## 133–134 • osprzęt i przewody

Wczytaj scenę przez Symulacja R2 i wybierz **Fizyka → Sprawdź osprzęt i przewody**. Wynik pokazuje długość osi środkowego przewodu wiązki i przewodu chwytaka, różnicę względem pozycji spoczynkowej oraz najmniejszy promień okręgu przechodzącego przez trzy kolejne próbki. Wartości zależą od prowadzenia krzywej. Pomiar służy do porównania pozycji. Nie opisuje naprężenia, zwisu ani długości montażowej przewodu.

Kontrola pokazuje przecięcia siatek osprzętu i sprężyn z obwiedniami obiektów w bieżącym położeniu. Numeracja obiektów zaczyna się od 1. Planer z menu Ruch stosuje również ustawiony margines. Kontrola odtwarzania zwykłych sekwencji i dojazdu korzysta z tych samych siatek niezależnie od widoczności warstw. Płyta, profile podstawy i mocowania M4 pod blatem są pominięte, ponieważ obiekty stoją na stole.

Test dotyczy próbek i powierzchni. Może przeoczyć obiekt całkowicie wewnątrz zamkniętej siatki. Nie obejmuje wzajemnych kontaktów wszystkich elementów osprzętu ani pełnej trasy generowanej osobno przez moduł Wizja. Kontrola z przeszkodami wymaga więcej obliczeń.

## 135–137 • napędy

W **Fizyka → Ramię** ustaw pozycję początkową, wcześniej zaznacz wiersz docelowy i zaznacz opcję celu. Próba trwa 2 s. Opóźnienie określa czas oczekiwania na skok zadania. Model luzu utrzymuje poprzednie zadanie w paśmie o szerokości podanej w stopniach. Poza pasmem wyjście podąża za najbliższą krawędzią. Ustaw oba parametry na 0, aby odtworzyć wcześniejszy model. Domyślne 40 ms i 1° są przykładami do symulacji.

Wyniki zawierają maksymalne wartości bezwzględne żądanych momentów barku, łokcia i nadgarstka przed ograniczeniem napędów. Kompensacja sprężyn zmienia moment barku. Obliczenia dotyczą trzech osi w płaszczyźnie pionowej. Rzeczywiste luzy, opóźnienia i momenty trzeba zmierzyć na prototypie.

## 138–139 • przenoszenie klocka

1. Ustaw chwytak na 45° i podstawę na 115°. Dodaj pozycję do sekwencji.
2. Zostaw zaznaczony wiersz i przestaw sam suwak podstawy na 90°.
3. Otwórz **Fizyka → Transport • ruch z edytora**. Uruchom próbę i zapisz raport JSON.
4. Powtórz z docelowym kątem chwytaka 90°, pozostawiając początkowy kąt 45°. Porównaj czas utraty klocka, kontakt szczęk i poślizg.

Klocek o szerokości 25 mm zaczyna między szczękami. Rozwarcie początkowe musi wynosić najwyżej 25 mm. Model przekłada ruch końcówki w XYZ na siłę bezwładności działającą na klocek w układzie chwytaka przy stałej orientacji szczęk. Profil ruchu ma ograniczenia Studio 3.1 i krok 1/240 s. Symulator dodaje po 0,25 s postoju na początku i na końcu. Czas całkowity do 10 s. Przy zamknięciu działa zadana siła, przy otwarciu szczęki odsuwają się według rozwarcia osi szóstej.

Wynik dotyczy pojedynczego ruchu bez przeszkód. Model pomija obrót układu chwytaka i siły od skręcania. Poślizg oznacza maksymalną odległość środka klocka od położenia początkowego. Próba jest niezależna od animacji Pick & Place.

## 140 • seria Jenga

**Fizyka → Jenga • cztery kierunki** uruchamia cztery niezależne światy z taką samą wieżą. Siła działa przez 0,2 s kolejno w kierunkach +X, +Y, −X i −Y. Przyjęte kryteria porównawcze to brak klocka obniżonego na końcu o ponad 20 mm, maksymalny dryf poziomy do 5 mm i przechył do 10° w próbkach 24 Hz. Raport podaje wynik od 0 do 4, liczbę obniżonych klocków dla każdego kierunku i maksima całej serii. Film, wykres i szczegóły pojedynczej próby dotyczą −Y (270°). Progi są założeniem testowym. Seria bada gotową wieżę, bez symulacji kolejnych odłożeń przez ramię.
