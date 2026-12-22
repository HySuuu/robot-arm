# Ramię robota sterowane gestami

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

## Studio 3.0 • etapy 101–108

[Bloki, nagrywanie, pad i profile](docs/29_programowanie.md). W STUDIO3.cmd wybierz Programowanie → Bloki i sterowanie.

## Studio 3.0 • etapy 93–100

[Kalibracja, śledzenie i sortowanie](docs/28_wizja.md). W STUDIO3.cmd wybierz Wizja → Kolory i figury → Demonstracja.

## Studio 3.0 • etapy 85–92

[Planowanie ruchu i Pick & Place](docs/27_ruch.md). W STUDIO3.cmd wybierz Ruch → Pick & Place i zaznacz przeszkodę demonstracyjną.

## Studio 3.0 • etapy 77–84

[Laboratorium fizyki i ograniczenia modeli](docs/26_fizyka.md). Na Windows uruchom FIZYKA.cmd, aby doinstalować PyBullet. Pozostałe moduły działają bez niego.

## Studio 3.0 • etapy 69–76

[Widok OpenGL, sterowanie i pomiar FPS](docs/25_opengl.md). Uruchom STUDIO3.cmd. Opcja --cpu wymusza podgląd OpenCV.

## Studio 3.0 • etapy 61–68

Uruchom **STUDIO3.cmd** na Windows lub `python -m studio3` po instalacji requirements-studio3.txt. [Zakres migracji do Qt, ustawienia i testy](docs/24_studio3.md).

## Studio R2 • wydanie źródłowe 60

Na Windows z Pythonem 3.12 x64 otwórz **STUDIO.cmd**. Na innych systemach po instalacji zależności wykonaj `python -m host.studio`. Zacznij bez podłączania sprzętu.

[Instalacja i budowa EXE](docs/23_windows.md) · [Audyt architektury](docs/22_audyt.md) · [Trasy wielopunktowe 53–56](docs/21_cel_xyz.md)

## [Etapy 49–52 • sterowanie punktem i kontrola trasy](docs/21_cel_xyz.md)

Uruchom `python -m host.studio`, wybierz **Cel XYZ → Sprawdź → Symuluj**. Nowy widok działa offline.

## [Etapy 45–48 • Sortowanie w Studio](docs/20_sortowanie.md)

Uruchom `python -m host.studio`, wybierz **Sortuj → Demo → Kolor** albo **Kształt**. Symulacja działa bez kamery i USB.

## [Etapy 41–44 • Oś czasu, nauka i Jenga](docs/19_program_tfnis.md)

Uruchom `python -m host.studio`. Nowe funkcje korzystają z symulatora offline.

## [Etapy 37–40 • Studio R2](docs/18_studio_r2.md)

W Studio wybierz **R2 • Chwytaki i rozruch**. Podgląd adaptacyjny jest dostępny offline.

## [Etapy 33–36 • R2 i kontrola offline](docs/17_R2.md)

Konfiguracja dla ogniw 200/180 mm i Jengi z adapterem. Nie odtwarzaj starych trajektorii na sprzęcie. Kosztorys bazowy nie uwzględnia wszystkich zmian R2.

## Etapy 21–24 • Pokaz TFNiS

Uruchom `python -m host.studio --festival` albo TFNIS.cmd w pakiecie Windows. [Instrukcja pokazu](docs/14_tfnis.md) opisuje dodatkowe gesty w podglądzie, pomiar klocków na zdjęciu i symulację układania trzech warstw Jengi bez sterowania sprzętem.

## Etapy 17–20 • Studio

[Instrukcja Studio](docs/13_studio.md) obejmuje nowy pasek STOP i widoki, edytor przeszkód, programowanie sekwencji offline, import gestów i diagnostykę CSV/JSON.

## Etapy 15–16 • Kolizje i chwyt Jengi

W zakładce **Pokaz** wybierz zwykły chwyt, słaby chwyt albo upuszczenie i uruchom próbę 25 lub 75 mm. Przycisk **Sprawdź trasę JSON** wyszukuje możliwe kolizje w sekwencji użytkownika. [Zasady i ograniczenia symulacji](docs/12_pokaz.md).

## Etapy 13–14 • Geometria i planowanie ruchu

Końcówka chwytaka jest oddalona od osi nadgarstka o 178,85 mm. Własne konfiguracje z wartością 95 mm wymagają aktualizacji dla dołączonych STL. Zakładka [Pokaz](docs/12_pokaz.md) dopasowuje czas każdego ruchu do limitów wszystkich osi.

## Etapy 11–12 • [Pokaz TFNiS i wydanie Windows](docs/12_pokaz.md)

Uruchom `python -m host.studio` i wybierz **Pokaz**. Symulacja Jengi, własne sekwencje JSON i statystyki działają offline.


Projekt na zajęcia **Projektowanie i produkcja** (UMK). Ramię będzie również prezentowane podczas wydarzenia **TFNiS 2027**. Biurkowe ramię robota z 5 stopniami swobody i chwytakiem, sterowane w czasie rzeczywistym ruchem dłoni przed kamerą laptopa.

![Ramię – widok złożenia](docs/img/ramie_calosc.png)

## Etapy 8–10 • Studio

Uruchom `python -m host.studio`. Zakładka **Symulator** składa 19 modeli STL, pokazuje zasięg i wyróżnia możliwe kolizje. Zakładka **USB** umożliwia podgląd, kalibrację i jawne połączenie z Uno. [Instrukcja, interpretacja POS i ograniczenia detekcji](docs/11_studio.md).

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

Uruchom `python -m host.main --dry-run --hand right`. Klawisz **F** zmienia precyzję ruchu XY. [Kalibracja zakresu ruchu i profile](docs/10_sterowanie.md).

## Zmiany po etapie 3

Po resecie lub odzyskaniu USB sprawdź przestrzeń roboczą i wznów klawiszem **s**. W odtwarzaczu najpierw wyłącz pauzę. Po włączeniu płytki serwa nadal mogą ruszyć przed READY. Przy błędzie PWM wyjścia są wyłączane, co może spowodować opadnięcie ramienia. [Obsługa błędów i nagrań](docs/06_software.md) · [Dopasowanie MG946R](docs/09_serwa.md)

## Jak to działa

```
Kamera → Laptop (Python, MediaPipe) ──USB──▶ Maker Uno ──I²C──▶ Motorino (PCA9685) ──PWM──▶ 6 serw
```

- **Laptop** rozpoznaje dłoń (21 punktów), liczy z nich kąty przegubów, filtruje je i wysyła ramki `<a0,a1,a2,a3,a4,a5>`.
- **Arduino (Maker Uno)** przyjmuje kąty, przycina je do bezpiecznych zakresów, wygładza ruch i pilnuje watchdoga.
- **Chwytak** ma dwie ruchome szczęki (zębnik + dwie listwy), rozwarcie 5–90 mm. Na pokazie układamy klocki Jenga.

## Parametry

| Parametr | Wartość |
| --- | --- |
| Stopnie swobody | 5 + chwytak |
| Długości członów | ramię 200 mm, przedramię 180 mm |
| Serwa | 2× LF-20MG (bark, łokieć), 2× MG946R (podstawa, nadgarstek), 2× MG-90S (obrót chwytaka, chwytak) |
| Chwytak | równoległy, obie szczęki ruchome, 5–90 mm, docisk ok. 7 N |
| Sterowanie | Maker Uno + Motorino (PCA9685), zasilacz 5 V / 4 A |
| Materiał | PETG, druk 3D |

## Struktura repozytorium

```
docs/                   dokumentacja (opis, BOM, druk, montaż, elektronika, software)
hardware/cad/           model parametryczny OpenSCAD (źródło wszystkich części)
hardware/stl/           pliki do druku, ułożone na stół
hardware/PARAMETRY_DRUKU.txt
firmware/arm_controller/  program Arduino sterujący ramieniem
tools/servo_setup/      program serwisowy: serwa na 90° do montażu, test serw
host/                   program na laptopie (wizja, mapowanie gestów, komunikacja)
tests/                  testy pytest
models/                 model MediaPipe hand_landmarker.task (pobierany, nie w repo)
```

### Architektura programu

Polecenia `python -m host.main` i `python -m host.studio` pozostają punktami wejścia.
Plik ustawień nadal znajduje się w `host/config.yaml`.

| Pakiet | Odpowiedzialność |
| --- | --- |
| `host.config` | Modele ustawień, odczyt YAML i walidacja |
| `host.vision` | Kamera, śledzenie dłoni, profile i nakładki obrazu |
| `host.motion` | Mapowanie gestów, filtrowanie i przetwarzanie klatek |
| `host.ik` | Geometria, rozwiązanie IK, cel wyznaczany z dłoni i widok 2D |
| `host.serial_link` | Wykrywanie portów, protokół, połączenie i polecenia operatora |
| `host.runtime` | Sterowanie na żywo, nagrania, odtwarzanie i sesja kamery |
| `host.simulation` | Model STL, osprzęt, scena 3D, odtwarzanie i pokaz |
| `host.ui` | Styl Studio oraz panele kamery i pokazu |

Własne skrypty korzystające z przeniesionych modułów wymagają aktualizacji importów.
Przykładowo `host.mapping` to teraz `host.motion.mapping`, a `host.assembly` to
`host.simulation.assembly`. Importy z `host.config`, `host.ik` i `host.serial_link`
używane w projekcie pozostają dostępne.

## Środowisko (Python)

Python 3.11 lub 3.12. Wszystkie polecenia z głównego katalogu repo.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Model `hand_landmarker.task` pobierz do `models/` (szczegóły w [models/README.md](models/README.md)).

```bash
python -m host.main --dry-run                       # podgląd kamery, ramki tylko wypisywane
python -m host.main --dry-run --ik --viz-2d         # tryb IK (Etap 2) + boczny podgląd 2D ramienia
python -m host.main --port COM3                     # sterowanie ramieniem (lub bez --port: auto-detekcja CH340)
python -m host.main --replay tests/data/przyklad_dlon.npy --dry-run  # odtwarzanie przykładowego nagrania
pytest                                              # testy (Python + C++ firmware, wymaga g++)
ruff check host tests tools                         # lint (konfiguracja w pyproject.toml)
```

`tests/data/przyklad_dlon.npy` to syntetyczne nagranie (generator: `python tools/generate_sample_npy.py`). Własne nagrania zapisują się do `tests/recorded_hand.npz` – istniejący plik nie jest nadpisywany, nowe nagranie dostaje w nazwie datę i godzinę.

W podglądzie kamery: `s` lub `Spacja` – stop (`<S>`) / wznów (`<R>`), `i` – przełącz tryb bezpośredni/IK, `h` – pozycja spoczynkowa (`<H>`), `p` – status/FSR (`<P>`), `r` – start/stop nagrywania punktów dłoni do `.npz`, `q` / `Esc` – wyjście.
W replay: `Spacja` – pauza, `n` – krok o jedną klatkę, `s` – stop / wznów, `r` – od początku; pozostałe klawisze jak wyżej.

Do samego sterowania wystarczy `requirements.txt`. Zestaw wersji sprawdzonych na Linuxie z Pythonem 3.12 zawiera `requirements-lock.txt`. Instaluj w świeżym środowisku. Pakiet `opencv-contrib-python` dostarcza moduł `cv2`.

Przed pokazem uruchom `python -m tools.diagnostics --model`. Szczegóły testów kamery, odczytu FSR i kalibracji opisuje [instrukcja stanowiska](docs/08_stanowisko.md).

## Dokumentacja

1. [Opis projektu](docs/01_opis_projektu.md)
2. [Zestawienie materiałowe (BOM)](docs/02_bom.md)
3. [Druk 3D](docs/03_druk.md)
4. [Montaż](docs/04_montaz.md)
5. [Elektronika i połączenia](docs/05_elektronika.md)
6. [Oprogramowanie](docs/06_software.md)
7. [Kosztorys](docs/07_kosztorys.md)
8. [Diagnostyka i kalibracja](docs/08_stanowisko.md)
9. [MG945 i MG946R w podstawie i nadgarstku](docs/09_serwa.md)
10. [Etap 7 | Sterowanie kamerą](docs/10_sterowanie.md)
11. [Studio • etapy 8–10](docs/11_studio.md)
12. [Studio na TFNiS](docs/12_pokaz.md)
13. [Studio • etapy 17–20](docs/13_studio.md)
14. [TFNiS • pokaz wieży Jenga](docs/14_tfnis.md)
15. [Robot-arm • odbiór prototypu po etapie 28](docs/15_prototyp.md)
16. [Odbiór prototypu • etapy 29–32](docs/16_odbior.md)
17. [Robot-arm R2 • etapy 33–36](docs/17_R2.md)
18. [Studio R2 • etapy 37–40](docs/18_studio_r2.md)
19. [Studio • etapy 41–44](docs/19_program_tfnis.md)
20. [Studio R2 • sortowanie offline](docs/20_sortowanie.md)
21. [Studio R2 • cel XYZ i kontrola trasy](docs/21_cel_xyz.md)
22. [Audyt architektury R2 • etapy 57–58](docs/22_audyt.md)
23. [Studio R2 na Windows • etap 60](docs/23_windows.md)

## Status

| Obszar | Stan |
| --- | --- |
| Projekt mechaniczny (OpenSCAD) | R2 w symulacji, przymiarka i odbiór fizyczny pozostają otwarte |
| Pliki STL | gotowe |
| Zakupy | do potwierdzenia zamówienie 2× MG946R |
| Druk | w trakcie |
| Montaż | – |
| Firmware | napisany i przetestowany jednostkowo (g++), czeka na test na sprzęcie i kalibrację |
| Program na laptopie | wizja, mapowanie, filtry, IK 2D, komunikacja szeregowa, replay, testy; czeka na kalibrację |
| Pokaz z Jengą | – |

Historia zmian: [CHANGELOG.md](CHANGELOG.md).

## Etapy 25–28

[Kontrola wydruków, protokół Q, testy ruchu i obciążenia](docs/15_prototyp.md).
Domyślnie obowiązuje dotychczasowy protokół. Demonstracja wieży pozostaje offline.

## Etapy 29–32

Zacznij od [odbioru prototypu](docs/16_odbior.md) oraz [karty kompletacji](docs/kompletacja.csv).
Kalibracja serw w zakładce USB tworzy osobny profil bez sterowania sprzętem.
