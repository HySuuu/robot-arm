# Kalibracja • 516

Wykonuj w tej kolejności, bo błąd wcześniejszego kroku przechodzi na następne. Dotychczasowe wartości w `host/config.yaml` są wstępne.

| Krok | Narzędzie | Wynik |
| --- | --- | --- |
| 1. Impulsy i zera serw | servo_setup, kątomierz | `pulse_min_us`, `pulse_max_us`, `rest` |
| 2. Limity osi | stanowisko serwisowe | `min` i `max` osi |
| 3. Chwytak i FSR | suwmiarka, diagnostyka | `direction`, progi FSR, rozwarcie |
| 4. TCP | kreator TCP w Studio | profil narzędzia |
| 5. Kamera | plansza ChArUco | profil obiektywu |
| 6. Mata i wysokość | cztery znaczniki, klocki | położenie kamery |
| 7. Dokładność | 5 punktów × 30 cykli | `gap_mm` |

## 1. Zera serw

1. Zrób to przed montażem, na serwie bez obciążenia, z programem [servo_setup](../tools/servo_setup/README.md).
2. Ustaw 90° i załóż orczyk w pozycji montażowej. Ząb wielowypustu nie zawsze trafia dokładnie, dlatego zapisz różnicę.
3. Zadaj 60° i 120°. Zmierz rzeczywiste kąty. Różnicę popraw skrajnymi impulsami.
4. Utwórz kopię ustawień, program sam nie zmienia konfiguracji:

```bash
python -m tools.calibration --channel 0 --pulses 520 2480 --out ../kalibracja0
```

Wartości 520 i 2480 to przykład. Kolejny kanał dopisz przez `--config ../kalibracja0/config.yaml` i nowy folder.

## 2. Limity

Podjeżdżaj krokami po 1° w [stanowisku serwisowym](34_sprzet.md). Zostaw co najmniej 3° do miejsca, w którym coś ociera, przewód się napina albo serwo głośno pracuje. Limitów nie poszerzaj poza domyślne bez ponownej kontroli kolizji.

Po zatwierdzeniu kroków 1–3 przenieś wartości do `host/config.yaml`, uruchom `python tools/sync_config.py`, wykonaj testy i [wgraj firmware](78_instalacja.md).

## 3. Chwytak i FSR

1. Zmierz rozwarcie przy 5 kątach, zamykając i otwierając. Wpisz do [arkusza](pomiary_chwytaka.csv).
2. Odczytaj FSR bez nacisku i z klockiem:

```bash
python -m tools.diagnostics --port COM3 --samples 25
```

3. Próg zatrzymania ustaw wyraźnie nad szumem, a próg zwolnienia pod nim, na przykład `--fsr 250 150`. Odczyt nie jest siłą w niutonach.
4. Zamknij chwytak 10 razy na klocku. Nie może go zgniatać ani puszczać.

## 4. TCP

Użyj Narzędzie → Kreator TCP. Zapisz 8–10 różnych póz z końcówką w tym samym punkcie i wczytaj profil. Opis i ograniczenia są w [profilach narzędzi](60_narzedzia.md). Powtórz po każdej wymianie chwytaka, dopóki próba szybkozłącza nie potwierdzi powtarzalności.

## 5. Obiektyw kamery

```bash
python -m tools.calibrate_camera board plansza.png
python -m tools.calibrate_camera solve zdjecia archiwum --camera 0
```

Zdjęcia muszą mieć tę samą rozdzielczość co w Studio. Szczegóły podaje [kalibracja kamery](65_kalibracja_kamery.md). Powtórz po zmianie kamery, ostrości lub rozdzielczości.

## 6. Mata i wysokość

Ułóż cztery kolorowe [znaczniki na blacie](33_platforma.md) i zmierz obie przekątne, po 800,2 mm. W Studio wybierz Wizja → Mapuj 4 kolory. Potem sprawdź klocki na trzech wysokościach. Powtórz po każdym przesunięciu ramienia lub kamery.

## 7. Dokładność

[Arkusz powtarzalności](76_odbior_koncowy.md) daje dokładność i rozrzut końcówki. Na tej podstawie dobierz odstęp klocków `gap_mm`.

## Kiedy powtórzyć

| Zmiana | Powtórz od kroku |
| --- | ---: |
| wymiana serwa lub zdjęcie orczyka | 1 |
| wymiana przewodów lub części | 2 |
| guma lub czujnik na szczęce | 3 |
| zmiana chwytaka | 4 |
| kamera, ostrość, rozdzielczość | 5 |
| przesunięcie ramienia lub kamery | 6 |

Zapisz datę, osobę i pliki każdej kalibracji. Starych kopii nie usuwaj.
