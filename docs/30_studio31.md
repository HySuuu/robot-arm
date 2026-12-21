# Studio 3.1 • etapy 109–132

## Pierwsze uruchomienie

W katalogu repozytorium uruchom STUDIO3.cmd. Pierwsze uruchomienie po aktualizacji odświeża zależności w .venv-qt. Opcja `STUDIO3.cmd --cpu` wymusza OpenCV. Alternatywnie po udanej budowie w GitHub Actions pobierz artefakt **Studio3-Windows**, rozpakuj również wewnętrzny ZIP i uruchom Studio3.exe obok katalogu _internal. Paczka zawiera symulator offline bez PyBullet. Do laboratorium użyj FIZYKA.cmd ze źródeł. STUDIO.cmd nadal otwiera R2.

## 109–116 • kontrola i wydanie

Workflow Studio 3 oddziela testy Qt i programowego OpenGL od fizyki na Pythonie 3.11. Pliki results.xml w artefaktach tests-qt-gl i tests-physics zawierają raporty JUnit. Kontrola projektu nadal wykonuje osobne testy R2 i kompilację Arduino. Domyślne pytest obejmuje tests oraz studio3. Bez opcjonalnych bibliotek część testów może zostać pominięta.

W osobnym środowisku Python 3.12 x64 można odtworzyć budowę Windows z katalogu repozytorium.

```powershell
python -m pip install -r requirements-studio3-dev.txt "pyinstaller>=6.12,<7"
python -m pip check
python -m tools.build_studio3
```

Skrypt porównuje wersje w pyproject.toml i studio3/__init__.py, tworzy dist/Studio3-3.1.0.zip, rozpakowuje archiwum w katalogu tymczasowym i uruchamia test CPU z modelem STL oraz zapisem i odczytem projektu. Test nie sprawdza konkretnego sterownika GPU ani urządzeń USB.

## 117–124 • ruch

W sekwencji czasy oznaczają minimalny czas dojścia do pozycji. Panele → Czas pozycji zmienia czas wszystkich wierszy. Kopiowanie planu zachowuje czasy przejść między węzłami. Przy odtwarzaniu sekwencja ponownie interpoluje węzły. Przebieg może się różnić od pierwotnego planu z ładunkiem.

Bloki ruchu, dojazd i sekwencje używają wspólnego profilu 10t³ − 15t⁴ + 6t⁵ dla sześciu osi. Krok wynosi 40 ms. Dla każdej osi przyjęto limit prędkości v z firmware.max_speed_deg_s, przyspieszenie v/T i limit zmiany przyspieszenia 4v/T². T pochodzi z kinematics.simulation_ramp_s. To założenia symulacji. Rzeczywiste czasy klatek zależą od renderera.

Przed odtworzeniem Studio sprawdza kąty, czasy i dyskretne pochodne całego strumienia. Może wydłużyć czas wszystkich próbek, zachowując ich kolejność. Obsługuje maksymalnie 60 000 próbek wejściowych. Dla bloków obowiązuje dodatkowo limit 15 000 próbek przed skalowaniem. Podgląd planera i CSV nadal opisują czas pierwotnego planu bez dodatkowego dojazdu.

Dojazd od aktualnego położenia do pierwszej próbki jest prosty w przestrzeni kątów. W razie kolizji wybierz inną pozycję startową. Dla planera i wizji kontrola dalszej trasy odbywa się podczas jej generowania. Inne sekwencje przechodzą próbkowaną kontrolę przed startem. Długie kontrole można anulować. Sprawdzanie nie obejmuje wszystkich przewodów i osprzętu ani ciągłego kontaktu. Laboratorium PyBullet oraz ręczne suwaki działają oddzielnie. Studio 3 nie wysyła poleceń do serw.

## 125–132 • praca z dokumentami

- Ctrl+N lub plus tworzy zakładkę. Ctrl+O otwiera plik w kolejnej zakładce. Przełączenie zatrzymuje ruch, kończy nagranie i czyści historię cofania. Zamknięcie pyta o zmiany.
- Ctrl+S zapisuje atomowo plik .robotarm w formacie JSON wersji 1 do 32 MB. Dokument przechowuje kąty, sekwencję i jej czasy, przeszkody, figury z wizji, warstwy, kamery CPU i 3D, cień, rozstrzelenie, program i nagrania. Tymczasowe wyniki planera, mapa, ruchomy ładunek, obrazy z kamery, raporty i ustawienia operatora pozostają poza dokumentem. Przed zapisem skopiuj plan do sekwencji.
- Programowanie → Bloki i sterowanie → Demonstracja dodaje kolejne pozycje Ruch 1, Ruch 2 itd. Wybierz nagranie przed dodaniem bloku. Dwuklik bloku Nagranie przypisuje bieżący wybór. Przyciski Zapisz i Wczytaj w edytorze bloków korzystają z lokalnych ustawień programu.
- Co 30 sekund Studio zapisuje zmieniony projekt do osobnej kopii. Podczas ruchu lub nagrywania kopia czeka na kolejny cykl. Przy zmianie zakładki Studio zapisuje również kopię opuszczanego projektu. Po awarii wybierz Studio → Odzyskaj autosave, wybierz plik według daty modyfikacji i zapisz odzyskaną zakładkę pod własną nazwą. Zwykłe zamknięcie usuwa kopie bieżącej sesji.
- Ctrl+O odczytuje także JSON Studio 3.0, sekwencje R2 z czasem i sześcioma kątami oraz sceny R2 wersji 1. Aby dołączyć przeszkody do aktywnej sekwencji, użyj Symulacja R2 → Wczytaj przeszkody R2. Oryginalny plik pozostaje bez zmian.
