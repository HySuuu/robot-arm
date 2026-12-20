# Laboratorium fizyki • Studio 3.0

## Start

Na Windows otwórz FIZYKA.cmd. Skrypt przygotowuje środowisko Studio 3, sprawdza import PyBullet, w razie potrzeby instaluje zależność i uruchamia Studio. Dla Python 3.11 i 3.12 x64 w sprawdzonym indeksie nie znaleziono gotowej paczki binarnej Windows. Instalacja ze źródeł może wymagać Visual Studio Build Tools z narzędziami C++ i Windows SDK. Skrypt nie instaluje kompilatora. W przypadku niepowodzenia STUDIO3.cmd nadal otwiera Studio. Na innych systemach zainstaluj requirements-physics.txt w środowisku Studio 3 i uruchom python -m studio3.

Z menu Fizyka wybierz próbę. Ustaw parametry i kliknij Uruchom próbę. Po obliczeniach możesz przewinąć zapis, odtworzyć go i wyeksportować raport JSON. Wykres pokazuje pierwszą wielkość podaną pod wykresem. Bieżące wartości odnoszą się do wybranej klatki. Tabela po lewej dotyczy całej ostatniej próby. Zmiana parametrów wymaga ponownego uruchomienia. Zamknięcie okna przerywa obliczenia przy najbliższej próbce.

## Jak odczytać wyniki

Każda próba działa w osobnym świecie PyBullet DIRECT. Krok wynosi 1/240 s, zapis co 10 kroków daje 24 klatki na sekundę. Podgląd korzysta z TinyRenderer, niezależnie od ustawienia grafiki Studio. Żadna próba nie wysyła kątów do serw.

### 77–80 i 82 • Ramię

Ustaw pozycję początkową suwakami. Aby zasymulować ruch, zaznacz wcześniej wiersz sekwencji i włącz Cel z zaznaczonej pozycji. Bez celu regulator przez 2 s próbuje utrzymać pozycję. Model obejmuje bark, łokieć i nadgarstek w płaszczyźnie pionowej. Podstawa i obrót chwytaka są stałe. Obciążenie jest połączone sztywno. Wizualizacja STL nie uczestniczy w kolizjach ramienia.

Masy i osiowe położenia środków pochodzą z budżetu R2. Model zastępuje części prostopadłościanami o wymiarach obwiedni STL. Dla pręta przyjęto 250 × 6 × 6 mm, dla klocka 75 × 25 × 15 mm, dla pozostałego osprzętu bez siatek 40 × 20 × 36 mm. Bezwładności są sumowane zgodnie z twierdzeniem Steinera. Są to oszacowania.

Regulator PD z odwrotną dynamiką ogranicza zadaną prędkość według suwaka i konfiguracji firmware, następnie przyspieszenie i moment. Limit momentu dotyczy każdej z trzech osi. Przeciążenie może wywołać niekontrolowany ruch modelu poza zadany zakres. Brak mechanicznych ograniczników i modelu termicznego. Opcja sprężyn uwzględnia zmienny moment pary sprężyn R2. Porównaj tę samą próbę z kompensacją i bez niej.

### 81 • Chwyt

Dwie szczęki przesuwne naciskają na klocek z obu stron. W układzie chwytaka na klocek działa siła bezwładności −ma. Przyspieszanie trwa od 0,25 do 0,35 s, hamowanie od 0,65 do 0,75 s. Tarcie jest jednakowe na obu stykach. Przemieszczenie to maksymalna odległość środka od startu w płaszczyźnie XZ, także po wypadnięciu. Wypadnięcie rejestrowane jest po przekroczeniu 55 mm w X lub 22,5 mm w Z. Kontakt dotyczy końca próby. Model nie symuluje fazy podnoszenia ze stołu.

### 83 • Wieża

Wybierz 2–18 pięter po trzy klocki 18 g. Po 0,5 s osiadania na najwyższe piętra (jedną trzecią zaokrągloną w dół, minimum jedno) działa przez 0,2 s łączna siła pozioma. Siła jest rozdzielona równomiernie. Wynik liczy środki obniżone o ponad 20 mm po 2 s, również przy częściowym osunięciu. Wysokość jest mierzona do najwyższego środka.

### 84 • Kontrola obliczeń

Moment grawitacji barku na starcie porównywany jest z sumą momentów modelu R2 bez sprężyn. Oba obliczenia mają te same dane wejściowe. Zapas tarcia dla chwytu to 2μN − m√(g² + a²), gdzie N jest naciskiem jednej szczęki. Ujemny zapas oznacza przekroczenie idealnego limitu tarcia statycznego. Czas utraty zależy również od długości impulsu, obrotu i kontaktów. Porównania nie zastępują pomiarów sprzętowych. Trzy doświadczenia nie są sprzężone w jedną symulację.
