# Raport końcowy • etapy 245–520

**Program i symulacja są gotowe do przeglądu. Ramię nie jest odebrane.** Nie wykonano żadnego pomiaru na częściach, próby na prawdziwej kamerze, na Uno ani na Windows.

## Stan etapów

| Stan | Liczba | Etapy |
|---|---:|---|
| Gotowe i sprawdzone w programie, modelu lub dokumentacji | 198 | pozostałe |
| Gotowe w programie, czekają na próbę, pomiar lub zdjęcia | 50 | 252, 257, 258, 263, 266–268, 293, 296, 298, 321, 323, 340, 344, 346, 347, 353, 367, 370, 379, 387, 397–401, 404, 405, 409, 411, 413, 415, 416, 437, 440–442, 444, 446, 447, 454–456, 459, 485, 496, 513–516 |
| Czekają na sprzęt lub pomiar | 26 | 262, 269, 270, 272, 273, 282, 285, 333–335, 341, 349–352, 354, 355, 357–363, 498, 499 |
| Zablokowane | 2 | 253 zdjęcie etykiety zasilacza, 356 odbiór zasilania przez osobę z uprawnieniami |

## Gotowość

| Obszar | Można dziś | Brakuje |
|---|---|---|
| Studio 3 | Planować, symulować, programować blokami | Próby na Windows, także przy skalowaniu ekranu |
| Sterowanie dłonią | Podgląd i ramki na ekranie | Pomiaru opóźnienia i próby z ramieniem |
| Wizja | Próby na rysowanych scenach | Zdjęć prawdziwych klocków i kalibracji kamery |
| Autonomia | Układać wieżę w symulacji | Wysyłania FSR przez firmware i prób na ramieniu |
| Firmware | Kompilować i testować logikę na komputerze | Wgrania na Uno i prób 262–273 |
| Mechanika | Liczyć obciążenia i odstępy w modelu | Ważenia, pomiaru sprężyn, luzów i wymiarów wydruków |
| Zasilanie | Korzystać ze schematu i arkuszy | Bezpiecznika toru 5 V, protokołu i pomiarów |

## Sprawdzone automatycznie

- Testy programu, firmware w C++ na komputerze, okna Studio i fizyka w PyBullet.
- Zgodność BOM, kosztorysu i karty kompletacji z R7. Niezgodność zatrzymuje budowę wydania.
- Budowa pakietu przez PyInstaller na Linuksie i start z rozpakowanego ZIP bez Pythona w PATH. To nie zastępuje próby pliku EXE na Windows.
- Długa sesja, opisana niżej.

## Długa sesja

Studio pracowało 45 minut na Linuksie z widokiem OpenGL liczonym przez procesor, powtarzając ruch, planowanie i otwieranie okien.

| Wielkość | Przed poprawką | Po poprawce |
|---|---:|---:|
| Powtórzone cykle | 67 | 66 |
| Pamięć na początku i końcu | 459 → 606 MB | 325 → 342 MB |
| Wzrost pamięci | 118,7 MB/h | 13,3 MB/h |
| Wątki i otwarte uchwyty | bez zmian | bez zmian |
| Błędy | 0 | 0 |

Dopuszczono 30 MB/h. Przyczyną wzrostu była kontrola kolizji pozostająca w pamięci po każdym odtworzeniu. Przerwy w odświeżaniu okna miały p95 91 ms w pierwszej próbie. W drugiej komputer wykonywał też inne testy, więc wynik 120 ms nie służy do porównania. Sesji dłuższej niż 45 minut i pracy na Windows nie sprawdzono:

```bash
python -m tools.long_session raport --minutes 60
```

## Ograniczenia

- Momenty, ugięcia, stateczność i zderzenia pochodzą z modelu. Masa wydruków wynika z ustawień druku, a nie z ważenia.
- Kąty POS z Uno są zadane. Ramię nie mierzy swojego położenia.
- Wieża do 6 warstw mieści się w zasięgu. Dokładności odkładania nie znamy, więc `gap_mm` pozostaje 0.
- Dla Windows nie znaleziono gotowej paczki PyBullet, więc bez kompilatora próby dynamiczne tam nie działają.
- Chwytak adaptacyjny działa tylko w ruchu bez ładunku.
- STOP w programie i zwykły wyłącznik nie są certyfikowanym wyłącznikiem awaryjnym.

## Decyzje do podjęcia

1. Materiał płyty podstawy. Rysunek proponuje S235JR, aluminium wymaga nowego sprawdzenia stateczności.
2. Bezpiecznik toru 5 V i wycięcie obudowy pod IRS-101-8C/D.
3. Drugi czujnik FSR.
4. Numer wydania. Program nadal ma wersję 3.15.0 z etapu 244.

Wsporniki sprężyn są rozstrzygnięte: otwory w obrotnicy [wierci się po druku](04_montaz.md).

## Najbliższe kroki

1. Uruchom GitHub Actions i sprawdź pakiet na swoim komputerze z Windows.
2. Zrób zdjęcie etykiety zasilacza i rozstrzygnij cztery decyzje powyżej.
3. Zważ wydruki i sprężyny, gdy przyjdą części.
4. Wykonaj [otwarte pomiary](84_otwarte_pomiary.md), potem [odbiór](76_odbior_koncowy.md) od góry do dołu.
