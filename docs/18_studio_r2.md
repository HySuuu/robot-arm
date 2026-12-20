# Studio R2 • etapy 37–40

> **R2** · Wybór adaptacyjnego narzędzia w oknie R2 pozostawia [planowanie XYZ](21_cel_xyz.md) w profilu Jenga.

Uruchom `python -m host.studio` i wybierz **R2 • Chwytaki i rozruch** na górnym pasku. Okno jest niezależne od sterowania ramieniem. Zamknięcie okna R2 nie kończy działającej sesji sprzętowej.

## Chwytaki 3D

Widok korzysta z pozycji osi i obrotu kamery głównego okna. Wyłącz zbliżenie, żeby zobaczyć parę sprężyn, pręt i wsporniki. Jenga korzysta z osi 5. W modelu adaptacyjnym osobny suwak zmienia kąt palców od 0 do 22°, niezależnie od komendy serwa. Odległość równoległych stopek wynosi 8 + 94 sin(α) mm. Współrzędne w tym widoku odnoszą się do środka między osiami stopek. Podgląd nie przełącza sprzętu, planera ani pokazu Jengi.

Model poglądowy. Położenie szybkozłącza, pokrętła, kół i serwa wymaga przymiarki. Brak symulacji odchylania stopek pod obciążeniem. Sprężyny odwzorowują ruch zaczepów, liczba zwojów jest ilustracyjna. Kontrola uwzględnia bryły STL mocowania względem odległych grup, stołu i przeszkód przekazanych do renderera. Oddzielny podgląd R2 pokazuje samo ramię bez przeszkód sceny. Pomija kolizje sąsiednich grup, wewnątrz narzędzia, sprężyn, pręta i osprzętu. Nie blokuje ruchu.

## Pierwsze uruchomienie

Przejdź pięć kroków listy kontrolnej. Przy serwach i FSR możesz otworzyć dotychczasowy edytor i wyeksportować profil Jengi do nowego folderu kalibracja. Wymaga zakończenia sesji. Potwierdzenia są ręczne i nie są zapisywane. Eksport nie wgrywa firmware. Nie stosuj profilu Jengi do adaptacyjnego narzędzia bez osobnej kalibracji sprzętowej.

## Diagnostyka

Panel wykorzystuje ostatnią próbkę sesji Studio. Tylko raport POS przez USB młodszy niż sekunda udostępnia pozycje i FSR. Po utracie świeżości pola są puste, obciążenie obliczane z celów. POS to raport sterownika, nie enkoder. Progi dotyczą lokalnej konfiguracji. Model statyczny opisuje Jengę i nie przewiduje dopuszczalnego udźwigu. Szczegóły w 17_R2.md.

## Kontrola wersji

Uruchom `python -m pytest -q`, `python -m tools.check_workspace`, `python -m tools.check_tower`. Na pulpicie uruchom też `python -m tools.check_studio`. Test okien nie korzysta z USB ani kamery.
