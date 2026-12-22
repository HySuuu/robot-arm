# Historia zmian

## Studio 3.15 • etapy 237–244

[Pomiar przesunięcia wieży i korekta planu](docs/44_os_wiezy.md) w symulacji. Wybierz Wizja → Klocki Jenga → Zmierz podstawę.

## Studio 3.14 • etapy 229–236

[Wznawianie wieży](docs/43_wznowienie.md) w symulacji. Wybierz Wizja → Klocki Jenga → Wznów wieżę.

## Studio 3.13 • etapy 221–228

[Obserwacja Jengi](docs/42_obserwacja.md) obejmuje korektę wysokości, kontrolę widoczności i kąta oraz ponowienie planu po nieudanej próbie. Otwórz Wizja → Klocki Jenga → Pozycja kamery.

## Studio 3.12 • etapy 213–220

[Wieża z obrazu](docs/41_wieza.md) łączy mapowanie czterech kolorów i symulację układania do dziewięciu klocków bez podajnika. Wypróbuj Wizja → Klocki Jenga → Demo 9 klocków → Wieża z obrazu.

## Studio 3.11 • etapy 205–212

[Symulator wieży Jenga](docs/40_jenga.md) w menu Mechanika planuje kolejność układania do dziewięciu klocków z podajnika. Panel pokazuje chwyt, poślizg, stabilność i odrzucone próby oraz eksportuje raport JSON.

## Studio 3.10 • etapy 197–204

[Dynamika sekwencji](docs/39_dynamika.md) w menu Mechanika pokazuje rozpędzanie, hamowanie i momenty czterech osi. Porównaj oryginalny przebieg z równomiernym spowolnieniem i wyeksportuj próbki do CSV.

## Studio 3.9 • etapy 189–196

[Statyka i mapa obciążeń](docs/38_statyka.md) w menu Mechanika pozwala porównać obciążenie trzech osi, położenie środka masy i zapas podparcia w 435 pozycjach. Wyniki scenariusza można zapisać jako JSON.

## Studio 3.8 • etapy 181–188

[Wydanie przenośne](docs/37_wydanie.md) zawiera instrukcje, rysunki, szkic Uno i skróty Windows do pokazu, trybu CPU oraz kontroli plików. Proces budowania sprawdza rozpakowaną aplikację, generuje raport JSON i sumę SHA-256 archiwum.

## Studio 3.7 • etapy 173–180

[Płyta podstawy RA-P01](docs/36_plyta.md) • 730 × 445 × 7 mm, cztery gwinty M4, bez profili. Dokumentacja wykonawcza [PDF](hardware/production/RA-P01-A.pdf) i [DXF](hardware/production/RA-P01-A.dxf).

## Studio 3.6 • etapy 165–172

[Platforma 730 × 445 mm i pokaz](docs/35_pokaz.md) • oś przy tylnej krawędzi, model OpenSCAD i mapowanie pola przed ramieniem. Menu Pokaz → Dla publiczności uruchamia trzy scenariusze offline.

## Studio 3.5 • etapy 157–164

[Stanowisko serwisowe](docs/34_sprzet.md) w menu Sprzęt obsługuje diagnostykę USB, pojedyncze kroki, eksport kalibracji i raport odbioru. Przed połączeniem przeczytaj instrukcję. Reset Uno może uruchomić serwa, a STOP programowy utrzymuje PWM.

## Studio 3.4 • etapy 149–156

[Platforma i kamera](docs/33_platforma.md) • mapowanie czterech kolorowych kwadratów, obserwacja celu i przeliczanie tras offline. Wypróbuj Wizja → Kolory i figury → Demo platformy.

## Studio 3.3 • etapy 141–148

[Analiza modelu 3D](docs/32_analiza_3d.md) obejmuje materiały, cienie między częściami, SSAO, przezroczystość, przekroje, pomiary, momenty statyczne i warstwy zasięgu. Uruchom STUDIO3.cmd i otwórz 3D → Analiza modelu.

## Studio 3.2 • etapy 133–140

[Mechanika i fizyka](docs/31_mechanika.md) • kontrola osprzętu i przewodów, luzy, opóźnienia, momenty trzech osi, transport klocka w PyBullet i seria testów Jengi. Uruchom FIZYKA.cmd do prób dynamicznych.

## Studio 3.1 • etapy 109–132

[Instrukcja Studio 3.1](docs/30_studio31.md) opisuje pakiet Windows, kontrolę ruchu, projekty .robotarm, zakładki, nagrania, odzyskiwanie i import R2. Uruchom STUDIO3.cmd.

## Etapy 57–60 • Studio R2

[Audyt](docs/22_audyt.md), wspólny czas trajektorii i start Studio, przeniesienie statyki oraz kalibracji do hosta, dokumentacja 26 STL, [uruchomienie i budowa na Windows](docs/23_windows.md).


## Etapy 21–24 • Pokaz TFNiS

Uruchom `python -m host.studio --festival` albo TFNIS.cmd w pakiecie Windows. [Instrukcja pokazu](docs/14_tfnis.md) opisuje dodatkowe gesty w podglądzie, pomiar klocków na zdjęciu i symulację układania trzech warstw Jengi bez sterowania sprzętem.

## Etapy 17–20 • Studio

[Instrukcja Studio](docs/13_studio.md) obejmuje nowy pasek STOP i widoki, edytor przeszkód, programowanie sekwencji offline, import gestów i diagnostykę CSV/JSON.

## Etapy 15–16 • Kolizje i chwyt Jengi

W zakładce **Pokaz** wybierz zwykły chwyt, słaby chwyt albo upuszczenie i uruchom próbę 25 lub 75 mm. Przycisk **Sprawdź trasę JSON** wyszukuje możliwe kolizje w sekwencji użytkownika. [Zasady i ograniczenia symulacji](docs/12_pokaz.md).

## Etapy 13–14

- Wspólna długość narzędzia 162 mm w widokach i obliczeniach. Cel końcówki w pokazie Jengi.
- Synchronizacja sześciu osi w pokazie offline z ograniczeniem prędkości i przyspieszenia.
- Ślad końcówki obliczany bez ponownego montażu siatek STL.

## Refaktoryzacja po etapach 11–12

- Podział programu na pakiety opisane w README i wydzielenie konfiguracji sterownika Arduino.
- Wspólny format ramek serw oraz wspólna obsługa przerw w nagraniach dla Studio i CLI.
- Osobny bufor zapisu nagrań z testami podziału sesji na pliki.

## Etapy 11–12

- Pokaz TFNiS, dwa chwyty Jengi, sekwencje JSON i statystyki symulacji.
- Pakiet Windows z testem uruchomienia w GitHub Actions.


## [Niewydane]

### Studio 3D

Dodano widok serw, platformy i przewodów oraz kamerę śledzącą chwytak.

### Etapy 8–10

- Zakładki symulacji i kamery, osobny wątek komunikacji, profil, filtry, podgląd FSR i POS, STOP oraz ręczne wznowienie.
- Odtwarzanie z wyborem klatki i tempa, złożenie STL, animacja szczęk, listew i zębatki, obrót oraz zoom.
- Zasięg teoretyczny końcówki, ostrzeżenia o stole i nakładaniu brył ograniczających. Szczegóły w docs/11_studio.md.

### Etap 7

- Wybór strony dłoni, odrzucanie skoków, stabilizacja wykrycia i sygnalizacja limitów XY.
- Kalibracja bez USB, profile JSON i przełączanie precyzji klawiszem F.

### Etapy 4–6

- STOP po resecie i po odzyskaniu połączenia, obsługa błędów PWM, ścisły parser serwisowy i komenda przerwania.
- Zatrzymanie czasu replay, podział nagrań, ochrona poprzednich plików, osobne moduły kamery, nagrań i nakładek.
- Testy awarii i symulacja sterownika, Windows w CI. Porównanie MG945 i MG946R w dokumentacji montażu.

### Poprawione (przegląd kodu 16.12)
- `pytest` działa z katalogu głównego bez `python -m` (`pyproject.toml`: `pythonpath`, konfiguracja ruff).
- Test logiki firmware w C++ kompiluje się także na Linuksie i macOS (64-bitowy `unsigned long`).
- Watchdog firmware nie otwiera chwytaka – utrata dłoni w kadrze nie upuszcza klocka; `<H>` nadal wraca z chwytakiem.
- Łokieć: ten sam kierunek w trybie bezpośrednim i IK (kąt serwa = zgięcie; `mapping.elbow_scale.dst` odwrócone).
- IK: poza limitami serw wybierany jest najbliższy osiągalny punkt nadgarstka (błąd w narożniku strefy 87 → 32 mm).
- Obrót chwytaka bez skoku 30° ↔ 150° przy pionowej linii knykci (`RollTracker`).
- Replay: krok `n` nie pomija klatki, wznowienie nie powtarza klatki, po końcu nagrania okno czeka (`r` – od nowa), napis PAUZA odświeża się od razu.
- Replay `--no-gui` z aktywnym portem zawsze w tempie nagrania.
- Ponowne łączenie z Maker Uno po utracie portu; auto-detekcja nie wybiera wbudowanego COM1 / `/dev/ttyS*`.
- Czytelne komunikaty `[BŁĄD]` zamiast tracebacków (brak portu, READY, kamery, pliku, zła konfiguracja); sprawdzenie, czy kamera się otworzyła.
- Konfiguracja: ścisłe parsowanie `true/false` i liczb całkowitych, czytelne błędy brakujących pól `joints`, walidacja kamery, progów MediaPipe i `gripper.w_center`.
- Nagrywanie nie nadpisuje istniejącego pliku `.npy`; licznik gestu chwytaka zeruje się, gdy dłoń zniknie z kadru.
- STOP pod klawiszem `s` w obu trybach (w podglądzie kamery także `Spacja`).
- `servo_setup`: samo `t` bez numeru kanału nie testuje po cichu kanału 0.
- Stałe chwytaka w `mapping.py` brane z `GripperConfig` (jedno źródło wartości).

### Zmienione (19.12.2026)
- Serwa podstawy i nadgarstka: MG945 (wycofane) → TowerPro MG946R, wymiary mocowania do sprawdzenia po dostawie.
- Kosztorys `docs/07_kosztorys.md`: ceny z 19.12, FSR w kosztorysie, bez drobnicy; suma 590,82 zł.
- BOM i montaż: stalowa platforma i śruby M4 zamiast sklejki i wkrętów.
- BOM i druk: usunięte informacje o zużyciu filamentu, czasie i masie wydruków.
- Plan prac: zaktualizowano wymagania dotyczące oddania projektu.
- Testy replay: symulowany zegar zastąpił oczekiwanie zależne od szybkości komputera.
- STOP pozostaje aktywny po ponownym połączeniu. Pauza w replay i awaria kamery wstrzymują wysyłanie celów.
- Nagrania NPZ przechowują czasy klatek i przerwy w śledzeniu. Replay obsługuje także NPY, sprawdza FPS i ogranicza historię w pętli.
- Dodano dziennik zdarzeń, diagnostykę, eksport ustawień kalibracji, testy regresji i automatyczną kompilację obu szkiców.

### Dodane (16.12)
- Konfiguracja YAML, filtry EMA i martwa strefa, tryb replay `.npy` (PR #1).
- Firmware `arm_controller` (parser ramek, limity, rampa, watchdog, FSR), komunikacja szeregowa, IK 2D z podglądem, generator `config.h` (PR #2).
- Przykładowe syntetyczne nagranie `tests/data/przyklad_dlon.npy` i generator `tools/generate_sample_npy.py`.

### Poprawione (przegląd części przed drukiem)
- Szczęki: dwie śruby każdej szczęki były w odstępie 3,5 mm – łby M3 się nakładały. Teraz rozstaw 7 mm: listwa przednia szersza (do końca prowadnicy), szczęka tylna ma stopkę nad listwą. Śruby szczęk M3×10 zamiast M3×12 (M3×12 opierały się o dno otworów).
- Listwa tylna: drukowana na płasko zamiast na stojąco (61 mm na podstawie 9 × 15 mm, nawisy pod każdym zębem). Występ ma płaski spód, a rowek w ścianie tylnej bazy chwytaka – górną ściankę pod 45° (wcześniej nawis 3 mm pod kątem 18°). Ściana tylna podwyższona do wierzchu szczęk.
- Zębatka: zęby wisiały 0,4 mm nad własną tarczą (pierwsza warstwa zębów w powietrzu) – teraz zęby stoją na tarczy.
- Gniazda nakrętek M3: 6,4 → 6,8 mm po narożnikach (6,4 nie zostawiało luzu na nakrętkę 6,35 mm).

### Dodane
- Model parametryczny ramienia w OpenSCAD i 14 plików STL do druku.
- Chwytak równoległy z dwiema ruchomymi szczękami (zębnik 20 z, dwie listwy), rozwarcie 5–90 mm.
- Czujnik nacisku FSR w szczęce (A0): zamykanie chwytaka do oporu, sterowanie dwoma gestami (otwórz/zamknij).
- Program na laptopie: wizja (MediaPipe), mapowanie dłoni, gesty chwytaka, nagrywanie do `.npy`, testy pytest.
- Program serwisowy `tools/servo_setup` (serwa na 90°, test serw).
- Dokumentacja: opis, BOM, druk, montaż z rysunkami, schemat połączeń, specyfikacja oprogramowania.
