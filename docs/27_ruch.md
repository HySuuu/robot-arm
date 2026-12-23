# Studio 3.0 • planowanie ruchu

> Ten opis dotyczy wersji 3.0. Zmiany od etapu 109 opisuje [instrukcja Studio 3.1](30_studio31.md).

Otwórz STUDIO3.cmd i menu Ruch. Wszystkie próby wykonuje symulator offline. Nie ma połączenia z serwami ani nowych zależności. Współrzędne są podane w milimetrach w układzie podstawy. TCP oznacza punkt roboczy na końcu chwytaka.

## Przykład z przeszkodą

1. Wybierz Pick & Place. Pozostaw start (230, −85, 2), cel (230, 85, 2), podnoszenie 42 mm i margines 5 mm.
2. Zaznacz dodatkową przeszkodę o wymiarach 24 × 24 × 80 mm w (235, 0). Kliknij Oblicz i pokaż. Przycisk Anuluj przerywa obliczenia.
3. Po sprawdzeniu planu Studio ustawi pierwszą pozycję nad źródłem. Odtworzy opuszczenie, zamknięcie szczęk, podniesienie, transport, opuszczenie, zwolnienie i odsunięcie. Żółta linia pokazuje drogę TCP. Esc zatrzymuje odtwarzanie. W menu Ruch można powtórzyć cykl.
4. Odznacz przeszkodę w kolejnym planie, aby porównać przebieg. Wczytane przeszkody R2 są niezależne od dodatkowego prostopadłościanu.

Możesz wczytać JSON sceny R2. Wybierz klocek Jenga z listy albo zaznacz go w OpenGL przed otwarciem formularza. Wybrany klocek zostaje wyłączony z listy nieruchomych przeszkód tylko na czas podglądu. Jego obrót początkowy wynika z orientacji źródłowej. Chwytak obraca się razem z podstawą. Dla nowego klocka 75 × 25 × 15 mm ustaw na stole Z = 2 mm. Docelowa wysokość nie sprawdza istnienia podpory. Podgląd nie zmienia oryginalnej sceny.

## 85–86 • mapa

Mapa przestrzeni próbkuje 15 ustawień podstawy i po 7 ustawień barku, łokcia oraz nadgarstka. Pozostałe osie są w 90°. Są to konfiguracje, więc pozycje TCP mogą się powtarzać. Wartość bezwzględna statycznego momentu barku po kompensacji sprężynami jest liczona dla scenariusza R2 z ładunkiem 18 g. Zieleń odpowiada 0 kgf·cm, żółć 10, czerwień 20 lub więcej. Szary oznacza odrzucenie próbki. Model uwzględnia stół, przybliżone kolizje własne oraz obwiednie części i przeszkód. Wykorzystuje symetrię obrotową modelu wokół podstawy. Punkty pod stołem mogą być zasłonięte przez płaszczyznę. Widok przestrzenny wymaga OpenGL. Wyniki liczbowe można wyeksportować również w trybie CPU.

## 87–88 • trajektorie

Linia XYZ, łuk kołowy przez trzeci punkt oraz kwadratowa krzywa Béziera z jednym punktem kontrolnym są próbkowane w 25 węzłach. Każdy punkt jest przeliczany przez IK przy pochyleniu −90°. Interpolacja osi między węzłami przybliża krzywą. Wielomiany Hermite’a zapewniają ciągłość prędkości. Po kolizji podczas wygładzania program ponawia kontrolę z zerowymi prędkościami w węzłach. Jeśli wybranej geometrii nie da się wykonać, użyj osobnej opcji Objazd RRT-Connect.

## 89–91 • kontrola i skracanie

Planer najpierw sprawdza przejazd bezpośredni w przestrzeni kątów. W razie kolizji rozwija dwa drzewa RRT-Connect z limitem 240 iteracji. Próbuje również punktów ponad przeszkodami. Skróty akceptuje po kontroli kolizji i kosztu. Koszt zależy od czasu odcinka i obciążenia barku na jego początku, środku i końcu. Waga 0 pomija obciążenie. Waga nie zmienia parametrów napędu. Algorytm jest heurystyczny i może nie znaleźć istniejącego przejścia.

Czas odcinków uwzględnia limity prędkości i rampę z konfiguracji. Części rozdzielone postojem są skalowane niezależnie. Podany czas jest czasem modelu. Rzeczywista animacja zależy od szybkości renderowania.

Margines 0–100 mm powiększa każdy półwymiar lokalnego pudełka przeszkody. Walec jest reprezentowany przez obwiednię. Kontrola uwzględnia STL, obwiednie szczęk, stół i podczas transportu także pudełko klocka. Planer w oknie i kontrola przed odtwarzaniem sprawdzają też osprzęt oraz [przewody z zapasem 5 mm](55_geometria.md). Odstęp próbek wynosi maksymalnie 0,5° na oś przy przeszkodach i 1,5° bez nich. Sprawdzane są też klatki odtwarzania. Przy małym odstępie [odcinek jest zagęszczany](56_ruch_i_kolizje.md). To kontrola modelu. Nie gwarantuje prześwitu na fizycznym stanowisku.

## 92 • zakres automatyzacji i eksport

Plan zaczyna się nad źródłem, bez dojazdu z bieżącej pozycji. Podejście i odłożenie muszą być wolne w pionie. RRT dotyczy transportu. Klocek podąża kinematycznie za narzędziem. Poślizg i kontakt dynamiczny badaj oddzielnie w menu Fizyka.

Wynik planowania podaje liczbę pozycji, modelowy czas i szczyt statycznego momentu. Eksport CSV zapisuje próbki ruchu lub mapy ze średnikiem jako separatorem. Kopiowanie do sekwencji wymaga potwierdzenia, zachowuje tylko pozycje i podlega cofnięciu. Podgląd oraz parametry planera są tymczasowe. Wyczyść podgląd przywraca wczytaną scenę.
