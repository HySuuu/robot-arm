# Historia zmian

## [Niewydane]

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
