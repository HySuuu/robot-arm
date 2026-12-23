# Audyt architektury R2 • etapy 57–58

## Co sprawdzono

Od etapu 251 skaner obejmuje katalogi host, studio3, tools i tests. Liczbę modułów wypisuje polecenie. Polecenie `python -m tools.audit_r2` czyta składnię Pythona, porównuje bezpośrednie importy lokalne, szuka cykli, sprawdza granice warstw, odsyłacze lokalne README i rozdziałów oraz nazwy STL w CSV. W Studio 3 kod aplikacji nie może importować narzędzi ani testów, a cykle są sprawdzane dla importów wykonywanych przy ładowaniu modułu. Importy wewnątrz funkcji, np. okna otwierane z menu, podlegają kontroli istnienia i warstw, ale nie cykli. Nie wykrywa importów dynamicznych ani wszystkich zależności ukrytych w reeksporcie. Firmware i CAD nie wchodzą do grafu Pythona.

| Obszar | Wynik przeglądu i kontrola regresji |
| --- | --- |
| config, nagłówki C++ | Generator i eksport kalibracji działają w host/config. Interfejsy narzędzi pozostają dostępne. Polecenie `python tools/sync_config.py --check` porównuje nagłówki obu szkiców z YAML. |
| vision, motion, ik | Kamera dostarcza punkty dłoni. Filtry i mapowanie wyznaczają pozycję nadgarstka. Planner Jengi rozwiązuje cel szczęk. Rozdzielone układy odniesienia opisuje rozdział 06. |
| runtime, serial_link, main | Sesja sprzętowa i odtwarzanie pozostają oddzielone od ścieżki XYZ. W paczce Windows wyszukiwanie modelu zaczyna się przy EXE. Testy protokołu nie zastępują próby portu i FSR. |
| simulation, hardware | Wymiary z models.py obowiązują w domyślnej konfiguracji i kontroli zgodności STL. Statyka przeszła z tools do simulation/loads.py. Dwie ramki pozostają poza modelem. |
| ui, studio | Usunięto zależności wykonawcze hosta od tools. Program, Pokaz, Cel XYZ, wieża, sortowanie i rampa PWM stosują motion_duration. Czas pierwszego wiersza nie zwiększa czasu pierwszego przejazdu. |
| Narzędzia i wydanie | CLI i EXE korzystają ze wspólnej funkcji startowej. Budowa lokalna i CI uruchamiają tools/build_windows.py. Test po rozpakowaniu jest warunkiem wygenerowania nowego artefaktu. |

## Kontrola modelu i dalsze ryzyka

- `python -m tools.check_tower` daje 9 klocków, 102 s i 1215 próbek bez ostrzeżeń. `python -m tools.check_sorting` daje po trzy obiekty i odpowiednio 462 oraz 465 próbek.
- `python -m tools.check_workspace` obejmuje 1271 pozycji pionowego chwytaka. 962 odpadają na etapie IK lub limitów, 299 nie daje ostrzeżeń, 10 wskazuje kontakt w pobliżu podstawy. Lista współrzędnych znajduje się w rozdziale 17. Na siatkach STL [stykają się tylko dwie z nich](55_geometria.md).
- Obliczenia dotyczą próbek. Model nie uwzględnia wszystkich elementów przy kolizjach. Potrzebne są pomiary prototypu, w tym przymiarka adaptera, masy, prądy i kalibracja obu wariantów. Ilustracje starszych kroków montażowych są poglądowe.
- Nadal istnieje powiązanie paneli Tk ze stanem głównego okna. Przed zmianami w cyklu sesji uruchom `python -m tools.check_studio` na pulpicie. Osobno sprawdź zachowanie STOP na stanowisku.
- Audyt nie potwierdza kompilacji Arduino, renderowania OpenSCAD ani działania EXE. Wersje zależności Windows są wybierane z zakresów w requirements, więc dwie budowy mogą się różnić.
