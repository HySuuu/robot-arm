# Studio • etapy 8–10

> **R2** · Do demonstracji użyj profilu Jenga. [Cel XYZ](21_cel_xyz.md) obsługuje punkty pośrednie. [Podgląd adaptacyjny](18_studio_r2.md) ma osobne sterowanie.

Z katalogu projektu uruchom `python -m host.studio`. Wymagane są Python 3.11 lub 3.12, Tkinter i pakiety z requirements.txt. Domyślnie działa symulator bez połączenia USB. Zostaw katalog hardware/stl w strukturze projektu.

## Symulator

1. Wybierz **Demo** albo otwórz plik NPY lub NPZ. Suwak czasu zatrzymuje nagranie i odtwarza obliczenia od początku do wybranej klatki, co zachowuje stan filtrów. Dla długiego nagrania może to chwilę potrwać. Tempo 0,25–2× jest ograniczone czasem renderowania.
2. Sześć suwaków porusza wyłącznie modelem. Przeciąganie myszą obraca widok. Kółko lub przyciski − i + zmieniają powiększenie STL. Przycisk widoku domyślnego przywraca kamerę. Opcja STL przełącza między złożeniem i schematem. PNG zapisuje aktualny widok modelu.
3. **Zasięg** włącza chmurę próbek środka końca szczęk powyżej płaszczyzny stołu. Włącz też **Ślad**, aby porównać ostatnie 180 pozycji z zasięgiem. Próbki uwzględniają limity przegubów, lecz nie odrzucają kolizji własnych. Nie stanowią mapy dopuszczalnych trajektorii.

## USB • kamera i sterowanie

- Zacznij od **Podglądu**. Wymaga [modelu MediaPipe](../models/README.md) i kamery. Tryb ten nie otwiera portu. Wybierz indeks kamery, stronę dłoni, czułość, współczynnik EMA i martwą strefę. Studio zapamiętuje te pola w pliku ~/.robot-arm-studio.json. Port zawsze wybierasz ręcznie.
- **Kalibruj** uruchamia kamerę bez USB. Wybierz nową nazwę JSON. Po stabilnym wykryciu dłoni ustaw nadgarstek w lewym górnym rogu i użyj przycisku 1, potem w prawym dolnym i użyj 2. Po zapisie Studio wybiera nowy profil. Przycisk profilu wczytuje także pliki z [etapu 7](10_sterowanie.md).
- Przed połączeniem przejdź [kontrolę stanowiska](08_stanowisko.md). **Odśwież** wyświetla porty. **Połącz z Uno** wymaga potwierdzenia. Otwarcie portu może zresetować płytkę. Serwa tracą wtedy impulsy i ramię może opaść, więc je podeprzyj. Po READY Studio wysyła STOP. Wznów dopiero po stabilnym wykryciu dłoni i sprawdzeniu obszaru ruchu.
- **STOP** lub spacja żądają zatrzymania. **Wznów** wymaga widocznej, stabilnej dłoni. **Zakończ** kończy sesję i przy dostępnym USB wysyła STOP bez komendy H. Komenda programowa zależy od czasu obsługi kamery, portu i działania płytki. Nie zastępuje fizycznego wyłącznika. Po zaniku impulsów obciążone przeguby mogą opaść.
- **Cel** oznacza pozycję obliczoną z gestu, także podczas STOP. **POS** jest stanem wyliczonym przez firmware, bez pomiaru wału serwa. W trybie POS model używa odpowiedzi do sekundy od odebrania, potem wraca do celu. Sprawdzaj źródło opisane obok FPS. FSR podano w jednostkach ADC.
- Przyciski **IK**, **Precyzja** i **Nagrywaj / zapisz** korzystają z potoku sterowania kamerą. Nagrania trafiają do tests/recorded_hand.npz i jego kolejnych wariantów. Zakładka symulatora jest zablokowana do zakończenia sesji.

## Geometria i interpretacja ostrzeżeń

Złożenie wykorzystuje 19 binarnych STL i 20 instancji części, w tym dwa identyczne czopy. Transformacje odwracają orientacje do druku z ramie_robota.scad. Po zmianach w CAD sprawdź stałe w host/simulation/assembly.py i host/simulation/hardware_view.py.

### Osprzęt i chwytak

- **Osprzęt** pokazuje sześć serw z wałami i orczykami, mocowania oraz płytę 340 × 340 × 7 mm bez profili. Blat stołu leży na Z = 0, a wierzch płyty na Z = 7 mm.
- **Przewody** pokazują wiązkę przy włączonym osprzęcie. Przebieg zmienia się z pozą. Długość, naprężenia i promienie gięcia nie są symulowane.
- **Zbliżenie chwytaka** śledzi nadgarstek. Obróć widok od spodu, aby zobaczyć MG90S łączące nadgarstek z płytą chwytaka i drugie MG90S napędzające zębatkę szczęk.

Osprzęt jest poglądowy. Nie uczestniczy w wykrywaniu kolizji ani w obliczeniach kinematyki. Model pomija obciążenia i luzy.

Model R2 przyjmuje 76,85 mm do mocowania i kolejne 102 mm do końca szczęk. Dołączone STL wymagają l1_mm=200, l2_mm=180 i l_tool_mm=178.85.

Czerwone części wskazują możliwą kolizję. Stół jest płaszczyzną Z = 0, a płyta podstawy jest osobną bryłą. Dla par z nieprzyległych zespołów wykonywany jest test osiowo wyrównanych prostopadłościanów, następnie test 15 osi rozdzielających dla prostopadłościanów obróconych z częściami. Nie ma dokładnych przecięć trójkątów, testu sąsiednich zespołów ani ruchu między klatkami. Możliwe są pominięcia i fałszywe alarmy. Ostrzeżenie nie blokuje transmisji i nie potwierdza bezpieczeństwa ruchu.

## Kontrola po instalacji

Uruchom `python -m pytest -q`, `ruff check host tests tools` oraz na pulpicie `python -m tools.check_studio`. Ostatnia komenda otwiera i zamyka okno offline. Przed testem mechaniki sprawdź najpierw podgląd bez USB.
