# Ramię robota sterowane gestami

Projekt na zajęcia **Projektowanie i produkcja** (UMK). Ramię będzie również prezentowane podczas wydarzenia **TFNiS 2027**. Biurkowe ramię robota z 5 stopniami swobody i chwytakiem, sterowane w czasie rzeczywistym ruchem dłoni przed kamerą laptopa.

![Ramię – widok złożenia](docs/img/ramie_calosc.png)

## Szybki start

### Studio 3, bez sprzętu

**Windows:** zainstaluj Python 3.12 x64, pobierz repozytorium i otwórz **STUDIO3.cmd**. Pierwsze uruchomienie pobiera biblioteki.

**Linux:**

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements-studio3.txt -r requirements-gl.txt
python -m studio3
```

Kliknij **Sterowanie ręczne** i przesuń suwak osi. Wersję i commit pokazuje Pomoc → O programie. Paczkę EXE bez instalacji Pythona opisuje [wydanie przenośne](docs/37_wydanie.md).

### Sterowanie dłonią, bez sprzętu

```bash
python -m pip install -r requirements.txt
python -m host.main --dry-run --hand right --viz-3d
```

Potrzebna jest kamera i [model dłoni](models/README.md). `requirements.txt` i `requirements-studio3.txt` instaluj w osobnych środowiskach, bo używają różnych pakietów OpenCV.

### Prawdziwe ramię

**Prototyp nie jest jeszcze odebrany.** Zasilanie 230 V i zabezpieczenie toru 5 V musi sprawdzić osoba z uprawnieniami. STOP w programie i zwykły wyłącznik nie są certyfikowanym wyłącznikiem awaryjnym.

Całość w jednym pliku: **[instrukcja techniczna PDF](docs/instrukcja_techniczna.pdf)**.

Kolejność pracy: [kompletacja](docs/16_odbior.md) → [druk](docs/03_druk.md) → [montaż](docs/04_montaz.md) → [elektronika](docs/05_elektronika.md) → [instalacja](docs/78_instalacja.md) → [pierwsze uruchomienie](docs/79_pierwsze_uruchomienie.md) → [kalibracja](docs/80_kalibracja.md) → [pomiary](docs/59_pomiary.md) → [odbiór](docs/76_odbior_koncowy.md).

## Co chcesz zrobić

| Cel | Instrukcja |
| --- | --- |
| Sterować dłonią i zmienić operatora | [Kamera](docs/10_sterowanie.md), [filtry i profile](docs/75_gesty.md) |
| Ułożyć program z bloków | [Edytor graficzny](docs/73_program_blokowy.md), [debugger](docs/74_debugger.md) |
| Ułożyć wieżę Jenga w symulacji | [Wieża](docs/68_wieza_wielowarstwowa.md), [stabilność](docs/69_stabilnosc_wiezy.md), [autonomia](docs/70_autonomia_offline.md) |
| Zmienić chwytak | [Profile narzędzi](docs/60_narzedzia.md) |
| Zbudować scenę i dopasować okna | [Scena 3D](docs/72_scena_3d.md), [układ okien](docs/71_uklad_okien.md) |
| Poprowadzić pokaz TFNiS | [Pokaz](docs/35_pokaz.md), [program TFNiS](docs/14_tfnis.md) |
| Poznać okna i skróty Studio | [Obsługa Studio 3](docs/81_obsluga_studio.md) |
| Znaleźć przyczynę awarii | [Bezpieczeństwo i awarie](docs/82_bezpieczenstwo.md) |
| Sprawdzić gotowość projektu | [Raport końcowy](docs/77_raport_koncowy.md) |
| Zobaczyć, co zostało do zrobienia | [TODO](TODO.md) |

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
| Sterowanie | Maker Uno + Motorino (PCA9685), zasilacz Mean Well LRS-100-5 (5 V, 18 A), tor serw do 6 A |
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
studio3/                Studio 3: symulator, planowanie, wizja i programowanie
tools/                  raporty, kontrole i budowa wydań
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

Po połączeniu ramię czeka w STOP. Zabezpiecz stanowisko i uzbrój je klawiszem `s`. Replay bez okna wymaga `--arm`.

W podglądzie kamery: `s` lub `Spacja` – stop (`<S>`) / wznów (`<R>`), `d` – zmiana dłoni podczas STOP, `i` – przełącz tryb bezpośredni/IK, `h` – pozycja spoczynkowa (`<H>`), `p` – status/FSR (`<P>`), `r` – start/stop nagrywania punktów dłoni do `.npz`, `q` / `Esc` – wyjście.
W replay: `Spacja` – pauza, `n` – krok o jedną klatkę, `s` – stop / wznów, `r` – od początku; pozostałe klawisze jak wyżej.

Do samego sterowania wystarczy `requirements.txt`. Zestaw wersji sprawdzonych na Linuxie z Pythonem 3.12 zawiera `requirements-lock.txt`. Instaluj w świeżym środowisku. Pakiet `opencv-contrib-python` dostarcza moduł `cv2`.

Przed pokazem uruchom `python -m tools.diagnostics --model`. Szczegóły testów kamery, odczytu FSR i kalibracji opisuje [instrukcja stanowiska](docs/08_stanowisko.md).

## Dokumentacja

<details>
<summary>Pełna lista dokumentów</summary>

1. [Opis projektu](docs/01_opis_projektu.md)
2. [Zestawienie materiałowe (BOM)](docs/02_bom.md)
3. [Druk 3D](docs/03_druk.md)
4. [Montaż](docs/04_montaz.md)
5. [Elektronika i połączenia](docs/05_elektronika.md)
6. [Oprogramowanie](docs/06_software.md)
7. [Kosztorys R7](docs/07_kosztorys.md)
8. [Diagnostyka i kalibracja stanowiska](docs/08_stanowisko.md)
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
24. [Studio 3.0 • symulator offline](docs/24_studio3.md)
25. [Studio 3.0 • widok 3D](docs/25_opengl.md)
26. [Laboratorium fizyki • Studio 3.0](docs/26_fizyka.md)
27. [Studio 3.0 • planowanie ruchu](docs/27_ruch.md)
28. [Wizja i automatyzacja w Studio 3.0 • 93–100](docs/28_wizja.md)
29. [Programowanie w symulatorze • 101–108](docs/29_programowanie.md)
30. [Studio 3.1 • etapy 109–132](docs/30_studio31.md)
31. [Studio 3.2 • mechanika i fizyka](docs/31_mechanika.md)
32. [Studio 3.3 • analiza modelu](docs/32_analiza_3d.md)
33. [Studio 3.4 • platforma i kamera](docs/33_platforma.md)
34. [Studio 3.5 • stanowisko serwisowe](docs/34_sprzet.md)
35. [Studio 3.6 • platforma i pokaz](docs/35_pokaz.md)
36. [RA-P02 • płyta podstawy R2 • rewizja A](docs/36_plyta.md)
37. [Studio 3.8 • uruchamianie wydania przenośnego](docs/37_wydanie.md)
38. [Studio 3.9 • statyka R2](docs/38_statyka.md)
39. [Studio 3.10 • dynamika sekwencji](docs/39_dynamika.md)
40. [Studio 3.11 • Jenga z podajnikiem](docs/40_jenga.md)
41. [Studio 3.12 • wieża z obrazu](docs/41_wieza.md)
42. [Studio 3.13 • obserwacja przeniesienia](docs/42_obserwacja.md)
43. [Studio 3.14 • wznowienie wieży offline](docs/43_wznowienie.md)
44. [Studio 3.15 • korekta wieży w symulacji](docs/44_os_wiezy.md)
45. [Kompensacja barku • etap 257](docs/45_kompensacja.md)
46. [Rozruch sterownika • etapy 259 i 262](docs/46_rozruch.md)
47. [Stany sterownika • etapy 261, 263, 266–268](docs/47_stany.md)
48. [Utrata USB i zatrzymanie • etapy 264 i 265](docs/48_zatrzymanie.md)
49. [Protokół 2 • etapy 269–276](docs/49_protokol.md)
50. [Pomiar podstawy Jengi • etapy 277–284](docs/50_pomiar_podstawy.md)
51. [Zmiana sceny przy wznawianiu wieży • etapy 285–292](docs/51_zmiana_sceny.md)
52. [Wydajność i utrata kamery • etapy 293–300](docs/52_kamera.md)
53. [Sesja wizji bez okna • etapy 301–308](docs/53_sesja_wizji.md)
54. [Architektura Studio 3 • etapy 309–316](docs/54_architektura_studio.md)
55. [Odstępy i kolizje na siatkach STL • etapy 317–324](docs/55_geometria.md)
56. [Kolizje podczas ruchu • etapy 325–332](docs/56_ruch_i_kolizje.md)
57. [Sprężyny barku • etapy 333–340](docs/57_sprezyny.md)
58. [Dynamika ramienia • etapy 341–348](docs/58_dynamika.md)
59. [Pomiary elektroniki i chwytaków • etapy 349–364](docs/59_pomiary.md)
60. [Profile narzędzi](docs/60_narzedzia.md)
61. [Kinematyka odwrotna](docs/61_kinematyka_odwrotna.md)
62. [Trajektorie • etapy 381–388](docs/62_trajektorie.md)
63. [Optymalizacja tras • etapy 389–396](docs/63_optymalizacja_tras.md)
64. [Fizyka chwytu i serw • etapy 397–404](docs/64_fizyka.md)
65. [Kalibracja kamery • etapy 405–412](docs/65_kalibracja_kamery.md)
66. [Detekcja klocków • etapy 413–420](docs/66_detekcja_klockow.md)
67. [Głębia RGB-D z zapisu • etapy 421–428](docs/67_rgbd.md)
68. [Wieża wielowarstwowa • etapy 429–436](docs/68_wieza_wielowarstwowa.md)
69. [Stabilność wieży • etapy 437–444](docs/69_stabilnosc_wiezy.md)
70. [Autonomia offline • etapy 445–452](docs/70_autonomia_offline.md)
71. [Układ okien • etapy 453–460](docs/71_uklad_okien.md)
72. [Scena 3D • etapy 461–468](docs/72_scena_3d.md)
73. [Edytor graficzny programu • 469–476](docs/73_program_blokowy.md)
74. [Debugger programów • 477–484](docs/74_debugger.md)
75. [Sterowanie dłonią • 485–492](docs/75_gesty.md)
76. [Odbiór prototypu i powtarzalność • 498–499](docs/76_odbior_koncowy.md)
77. [Raport końcowy • etapy 245–520](docs/77_raport_koncowy.md)
78. [Instalacja firmware i Studio • 513–514](docs/78_instalacja.md)
79. [Pierwsze uruchomienie • 515](docs/79_pierwsze_uruchomienie.md)
80. [Kalibracja • 516](docs/80_kalibracja.md)
81. [Obsługa Studio 3 • 517](docs/81_obsluga_studio.md)
82. [Bezpieczeństwo, awarie i konserwacja • 518](docs/82_bezpieczenstwo.md)
83. [Audyt dokumentacji • 501 i 520](docs/83_audyt_koncowy.md)
84. [Lista otwartych pomiarów i prób](docs/84_otwarte_pomiary.md)

</details>

[Opis kolejnych etapów](docs/historia_etapow.md) · [Historia zmian](CHANGELOG.md)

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
