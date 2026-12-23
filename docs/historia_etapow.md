# Opis kolejnych etapów

Krótkie opisy z chwili ukończenia etapów, od najnowszych. Część uruchomień i nazw zastąpiły później nowsze. Aktualna instrukcja jest w [README](../README.md).

## Stabilność wieży • etapy 437–444

[Raport stabilności](69_stabilnosc_wiezy.md) sprawdza wieżę z różnych klocków i z błędami odkładania. Zmierzony komplet można wczytać w symulatorze wieży.

[Edytor graficzny programu](73_program_blokowy.md) układa ruchy, warunki i pętle z bloków połączonych strzałkami. [Debugger](74_debugger.md) wykonuje je krok po kroku.

[Scena 3D](72_scena_3d.md) opisuje przesuwanie obiektów, grupy, przekrój i szablony stanowisk.

[Układ okien](71_uklad_okien.md) opisuje gotowe ustawienia paneli, pracę na małym ekranie i reset.

[Autonomia offline](70_autonomia_offline.md) układa wieżę w symulacji, sama sprawdza każdy krok i zatrzymuje się po awarii.

## Wieża wielowarstwowa • etapy 429–436

[Wieża](68_wieza_wielowarstwowa.md) może mieć tyle warstw, ile obejmuje ramię, obecnie 6. Wymiary klocka ustawia się w `host/config.yaml`, a zajęte pola zaznacza w tabeli.

## Kamera • etapy 293–300

Program wykrywa [zamrożony obraz i utratę kamery](52_kamera.md), pokazuje jej rzeczywisty tryb i mierzy opóźnienie podglądu.

## Wznawianie wieży • etapy 285–292

Program [porównuje scenę](51_zmiana_sceny.md) przed użyciem planu i wskazuje klocek przesunięty, zabrany lub zasłonięty.

## Pomiar podstawy • etapy 277–284

[Pomiar podstawy Jengi](50_pomiar_podstawy.md) pokazuje odchylenie każdego klocka, źródło danych i pozwala odtworzyć wynik ze zdjęcia. Otwórz Wizja → Klocki Jenga → Zmierz podstawę.

## Studio 3.15 • etapy 237–244

[Pomiar przesunięcia wieży i korekta planu](44_os_wiezy.md) w symulacji. Wybierz Wizja → Klocki Jenga → Zmierz podstawę.

## Studio 3.14 • etapy 229–236

[Wznawianie wieży](43_wznowienie.md) w symulacji. Wybierz Wizja → Klocki Jenga → Wznów wieżę.

## Studio 3.13 • etapy 221–228

[Obserwacja Jengi](42_obserwacja.md) obejmuje korektę wysokości, kontrolę widoczności i kąta oraz ponowienie planu po nieudanej próbie. Otwórz Wizja → Klocki Jenga → Pozycja kamery.

## Studio 3.12 • etapy 213–220

[Wieża z obrazu](41_wieza.md) łączy mapowanie czterech kolorów i symulację układania do dziewięciu klocków bez podajnika. Wypróbuj Wizja → Klocki Jenga → Demo 9 klocków → Wieża z obrazu.

## Studio 3.11 • etapy 205–212

[Symulator wieży Jenga](40_jenga.md) w menu Mechanika planuje kolejność układania do dziewięciu klocków z podajnika. Panel pokazuje chwyt, poślizg, stabilność i odrzucone próby oraz eksportuje raport JSON.

## Studio 3.10 • etapy 197–204

[Dynamika sekwencji](39_dynamika.md) w menu Mechanika pokazuje rozpędzanie, hamowanie i momenty czterech osi. Porównaj oryginalny przebieg z równomiernym spowolnieniem i wyeksportuj próbki do CSV.

## Studio 3.9 • etapy 189–196

[Statyka i mapa obciążeń](38_statyka.md) w menu Mechanika pozwala porównać obciążenie trzech osi, położenie środka masy i zapas podparcia w 435 pozycjach. Wyniki scenariusza można zapisać jako JSON.

## Studio 3.8 • etapy 181–188

[Wydanie przenośne](37_wydanie.md) zawiera instrukcje, rysunki, szkic Uno i skróty Windows do pokazu, trybu CPU oraz kontroli plików. Proces budowania sprawdza rozpakowaną aplikację, generuje raport JSON i sumę SHA-256 archiwum.

## Studio 3.7 • etapy 173–180

[Płyta podstawy RA-P02](36_plyta.md) • 340 × 340 × 7 mm, cztery gwinty M4, bez profili. Dokumentacja wykonawcza [PDF](../hardware/production/RA-P02-A.pdf) i [DXF](../hardware/production/RA-P02-A.dxf).

## Studio 3.6 • etapy 165–172

[Stanowisko i pokaz](35_pokaz.md) • płyta, znaczniki i mata na blacie, model OpenSCAD i mapowanie pola przed ramieniem. Menu Pokaz → Dla publiczności uruchamia trzy scenariusze offline.

## Studio 3.5 • etapy 157–164

[Stanowisko serwisowe](34_sprzet.md) w menu Sprzęt obsługuje diagnostykę USB, pojedyncze kroki, eksport kalibracji i raport odbioru. Przed połączeniem przeczytaj instrukcję. Reset Uno może uruchomić serwa, a STOP programowy utrzymuje PWM.

## Studio 3.4 • etapy 149–156

[Platforma i kamera](33_platforma.md) • mapowanie czterech kolorowych kwadratów, obserwacja celu i przeliczanie tras offline. Wypróbuj Wizja → Kolory i figury → Demo platformy.

## Studio 3.3 • etapy 141–148

[Analiza modelu 3D](32_analiza_3d.md) obejmuje materiały, cienie między częściami, SSAO, przezroczystość, przekroje, pomiary, momenty statyczne i warstwy zasięgu. Uruchom STUDIO3.cmd i otwórz 3D → Analiza modelu.

## Studio 3.2 • etapy 133–140

[Mechanika i fizyka](31_mechanika.md) • kontrola osprzętu i przewodów, luzy, opóźnienia, momenty trzech osi, transport klocka w PyBullet i seria testów Jengi. Uruchom FIZYKA.cmd do prób dynamicznych.

## Studio 3.1 • etapy 109–132

[Instrukcja Studio 3.1](30_studio31.md) opisuje pakiet Windows, kontrolę ruchu, projekty .robotarm, zakładki, nagrania, odzyskiwanie i import R2. Uruchom STUDIO3.cmd.

## Studio 3.0 • etapy 101–108

[Bloki, nagrywanie, pad i profile](29_programowanie.md). W STUDIO3.cmd wybierz Programowanie → Bloki i sterowanie.

## Studio 3.0 • etapy 93–100

[Kalibracja, śledzenie i sortowanie](28_wizja.md). W STUDIO3.cmd wybierz Wizja → Kolory i figury → Demonstracja.

## Studio 3.0 • etapy 85–92

[Planowanie ruchu i Pick & Place](27_ruch.md). W STUDIO3.cmd wybierz Ruch → Pick & Place i zaznacz przeszkodę demonstracyjną.

## Studio 3.0 • etapy 77–84

[Laboratorium fizyki i ograniczenia modeli](26_fizyka.md). Na Windows uruchom FIZYKA.cmd, aby doinstalować PyBullet. Pozostałe moduły działają bez niego.

## Studio 3.0 • etapy 69–76

[Widok OpenGL, sterowanie i pomiar FPS](25_opengl.md). Uruchom STUDIO3.cmd. Opcja --cpu wymusza podgląd OpenCV.

## Studio 3.0 • etapy 61–68

Uruchom **STUDIO3.cmd** na Windows lub `python -m studio3` po instalacji requirements-studio3.txt. [Zakres migracji do Qt, ustawienia i testy](24_studio3.md).

## Studio R2 • wydanie źródłowe 60

Na Windows z Pythonem 3.12 x64 otwórz **STUDIO.cmd**. Na innych systemach po instalacji zależności wykonaj `python -m host.studio`. Zacznij bez podłączania sprzętu.

[Instalacja i budowa EXE](23_windows.md) · [Audyt architektury](22_audyt.md) · [Trasy wielopunktowe 53–56](21_cel_xyz.md)

## [Etapy 49–52 • sterowanie punktem i kontrola trasy](21_cel_xyz.md)

Uruchom `python -m host.studio`, wybierz **Cel XYZ → Sprawdź → Symuluj**. Nowy widok działa offline.

## [Etapy 45–48 • Sortowanie w Studio](20_sortowanie.md)

Uruchom `python -m host.studio`, wybierz **Sortuj → Demo → Kolor** albo **Kształt**. Symulacja działa bez kamery i USB.

## [Etapy 41–44 • Oś czasu, nauka i Jenga](19_program_tfnis.md)

Uruchom `python -m host.studio`. Nowe funkcje korzystają z symulatora offline.

## [Etapy 37–40 • Studio R2](18_studio_r2.md)

W Studio wybierz **R2 • Chwytaki i rozruch**. Podgląd adaptacyjny jest dostępny offline.

## [Etapy 33–36 • R2 i kontrola offline](17_R2.md)

Konfiguracja dla ogniw 200/180 mm i Jengi z adapterem. Nie odtwarzaj starych trajektorii na sprzęcie. Kosztorys bazowy nie uwzględnia wszystkich zmian R2.

## Etapy 21–24 • Pokaz TFNiS

Uruchom `python -m host.studio --festival` albo TFNIS.cmd w pakiecie Windows. [Instrukcja pokazu](14_tfnis.md) opisuje dodatkowe gesty w podglądzie, pomiar klocków na zdjęciu i symulację układania trzech warstw Jengi bez sterowania sprzętem.

## Etapy 17–20 • Studio

[Instrukcja Studio](13_studio.md) obejmuje nowy pasek STOP i widoki, edytor przeszkód, programowanie sekwencji offline, import gestów i diagnostykę CSV/JSON.

## Etapy 15–16 • Kolizje i chwyt Jengi

W zakładce **Pokaz** wybierz zwykły chwyt, słaby chwyt albo upuszczenie i uruchom próbę 25 lub 75 mm. Przycisk **Sprawdź trasę JSON** wyszukuje możliwe kolizje w sekwencji użytkownika. [Zasady i ograniczenia symulacji](12_pokaz.md).

## Etapy 13–14 • Geometria i planowanie ruchu

Końcówka chwytaka jest oddalona od osi nadgarstka o 178,85 mm. Własne konfiguracje z wartością 95 mm wymagają aktualizacji dla dołączonych STL. Zakładka [Pokaz](12_pokaz.md) dopasowuje czas każdego ruchu do limitów wszystkich osi.

## Etapy 11–12 • [Pokaz TFNiS i wydanie Windows](12_pokaz.md)

Uruchom `python -m host.studio` i wybierz **Pokaz**. Symulacja Jengi, własne sekwencje JSON i statystyki działają offline.

## Etapy 8–10 • Studio

Uruchom `python -m host.studio`. Zakładka **Symulator** składa 19 modeli STL, pokazuje zasięg i wyróżnia możliwe kolizje. Zakładka **USB** umożliwia podgląd, kalibrację i jawne połączenie z Uno. [Instrukcja, interpretacja POS i ograniczenia detekcji](11_studio.md).

### Prezentacja bez sprzętu

Po instalacji zależności uruchom z katalogu projektu `python -m host.studio`. Wymagany jest pulpit graficzny i Tkinter (na Ubuntu pakiet python3-tk). Symulator działa offline, bez kamery, modelu MediaPipe i połączenia z Arduino.

1. Kliknij **Demo**, aby odtworzyć dołączone 180 klatek. Opcja **Otwórz** wczytuje własne NPY lub NPZ. Nagrania NPZ zachowują odstępy czasowe w granicach wydajności komputera.
2. Użyj **Start / pauza** lub **Krok**. Zmiana **IK** podczas odtwarzania uruchamia nagranie od początku. **Pętla** powtarza pokaz, **Ślad** pokazuje ostatnie 180 pozycji końcówki.
3. Przesuń jeden z sześciu suwaków serw, żeby przejść na sterowanie ręczne. Azymut i elewacja zmieniają widok. **Reset** przywraca pozycję spoczynkową. **PNG** zatrzymuje pokaz i zapisuje widok. F11 przełącza pełny ekran, Esc go opuszcza.

Dodatkowe okno 3D w istniejącym programie można włączyć przez `--viz-3d`. Przykłady bez wysyłania poleceń do sprzętu

```bash
python -m host.main --dry-run --replay tests/data/przyklad_dlon.npy --loop --viz-3d
python -m host.main --dry-run --ik --viz-3d
```

Druga komenda wymaga kamery i modelu. Rysunek pokazuje kąty zadane, bez odczytu rzeczywistej pozycji. Przyjęto 90° jako neutralny obrót podstawy i chwytaka. Siatka ma krok 50 mm. Szczegóły szczęk są schematyczne. Ten schemat CLI nie wykrywa kolizji ani obciążeń. Ostrzeżenia są dostępne w trybie STL w Studio.

## Etap 7 • gesty i kalibracja

Uruchom `python -m host.main --dry-run --hand right`. Klawisz **F** zmienia precyzję ruchu XY. [Kalibracja zakresu ruchu i profile](10_sterowanie.md). [Filtry, zmiana operatora i pomiar opóźnienia](75_gesty.md).

## Zmiany po etapie 3

Po resecie lub odzyskaniu USB sprawdź przestrzeń roboczą i wznów klawiszem **s**. W odtwarzaczu najpierw wyłącz pauzę. Po resecie płytki serwa nie mają impulsów do uzbrojenia, więc podeprzyj ramię. Po ciszy w USB ramię staje w miejscu. Przy błędzie PWM wyjścia są wyłączane, co może spowodować opadnięcie ramienia. [Obsługa błędów i nagrań](06_software.md) · [Dopasowanie MG946R](09_serwa.md)

## Etapy 25–28

[Kontrola wydruków, protokół Q, testy ruchu i obciążenia](15_prototyp.md).
Domyślnie obowiązuje dotychczasowy protokół. Demonstracja wieży pozostaje offline.

## Etapy 29–32

Zacznij od [odbioru prototypu](16_odbior.md) oraz [karty kompletacji](kompletacja.csv).
Kalibracja serw w zakładce USB tworzy osobny profil bez sterowania sprzętem.
