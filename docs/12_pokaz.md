# Studio na TFNiS

Rozpakuj cały RobotArm-Windows.zip do folderu użytkownika. Uruchom RobotArm.exe z zachowanym folderem _internal. Ze źródeł użyj `python -m host.studio`. Pokaz działa bez kamery, modelu MediaPipe i Arduino.

## Pokaz dla publiczności

1. Wybierz zakładkę **Pokaz** i **Pokaz TFNiS**. Ramię przenosi klocek w obie strony w pętli na pełnym ekranie. Pokaż widzom, jak bark i łokieć współpracują, by utrzymać szczęki pionowo. Przeciągnij widok myszą.
2. **Zatrzymaj** kończy scenariusz. Esc wychodzi z pełnego ekranu. Porównaj pojedyncze przebiegi **Boki 25 mm** i **Czoła 75 mm**. Zmiana zakładki kończy pokaz. W czasie sesji kamery zakładka jest zablokowana.
3. **Wyzeruj statystyki**, wykonaj pięć przebiegów i porównaj drogę oraz czas. Czas to czas symulacji bez przerw między przebiegami. Droga sumuje odcinki między kolejnymi próbkami końcówki w każdym przebiegu. Ostrzeżenia liczą klatki z możliwą kolizją ramienia. Zatrzymany przebieg wnosi cząstkowy czas i drogę.
4. Klocek 75 × 25 × 15 mm jest przenoszony według scenariusza. Model nie bada sił, kontaktu z klockiem ani poślizgu. Pięć przebiegów na ekranie nie potwierdza pięciu chwytów na stanowisku. Zapisz wyniki fizycznych prób osobno według docs/08_stanowisko.md.

## Własny ruch

W Symulatorze ustaw sześć suwaków. W zakładce Pokaz kliknij Dodaj. Powtórz dla kolejnych pozycji, podając czas dojścia do każdej. Pierwsza pozycja jest ustawiana od razu. Odtwórz używa płynnej interpolacji kątów. Usuń kasuje zaznaczony wiersz. Zapisz JSON przed zamknięciem programu. Wczytanie poprawnego pliku zastępuje listę.

JSON zawiera 2–200 wierszy w formacie [sekundy, podstawa, bark, łokieć, nadgarstek, obrót, chwytak]. Czas 0,1–60 s, kąty w stopniach według konfiguracji. Przykład do wczytania po zapisaniu w pliku .json

```json
[[1,90,75,110,90,90,90],[2,120,75,110,90,90,47]]
```

## Wydanie Windows

GitHub Actions → Studio Windows uruchamia się po pushu na main, po tagu studio-v* lub ręcznie. Pobierz artefakt Studio-Windows po przejściu testu RobotArm.exe --check. Porównaj wynik Get-FileHash RobotArm-Windows.zip z plikiem .sha256. Przed pokazem sprawdź rozpakowaną paczkę na docelowym laptopie. Model hand_landmarker.task nie jest dołączony. Dla kamery dodaj go do models w katalogu roboczym zgodnie z models/README.md w źródłach.

## Limity ruchu w pokazie offline

Przy starcie Studio planuje każdy odcinek od spoczynku do spoczynku. Dla każdej osi oblicza minimalny czas z profilu 3t² − 2t³. Dla zmiany kąta D (wartość bezwzględna) czas musi wynosić co najmniej 1,5 D / V oraz √(6 D / A). Wszystkie osie kończą odcinek jednocześnie. Program zachowuje dłuższy czas użytkownika. Przy korekcie pokazuje liczbę wydłużonych odcinków i czas całego planu. Zapis JSON zachowuje czasy użytkownika.

V pochodzi z firmware.max_speed_deg_s. A = V / kinematics.simulation_ramp_s. Domyślne 0,3 s to założenie symulacji, które wymaga pomiaru na sprzęcie. Przykładowo obrót podstawy 55° → 125° zadany w 0,1 s zajmie około 1,025 s przy V = 120°/s i A = 400°/s².

Plan dotyczy zakładki Pokaz. Pierwsza pozycja jest ustawiana od razu. Suwaki, odtwarzanie nagrań dłoni, sterowanie USB i firmware zachowują dotychczasowe działanie. Limity nie potwierdzają braku kolizji ani osiągów mechaniki pod obciążeniem.
