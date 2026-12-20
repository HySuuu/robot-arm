# Studio na TFNiS

> **R2** · Po zmianie ogniw wygeneruj trasę ponownie. [Instalacja Windows](23_windows.md) opisuje oba warianty uruchomienia.

Rozpakuj cały RobotArm-Windows.zip do folderu użytkownika. Uruchom RobotArm.exe z zachowanym folderem _internal. Ze źródeł użyj `python -m host.studio`. Pokaz działa bez kamery, modelu MediaPipe i Arduino.

## Pokaz dla publiczności

1. Wybierz zakładkę **Pokaz** i **Pokaz TFNiS**. Ramię przenosi klocek w obie strony w pętli na pełnym ekranie. Pokaż widzom, jak bark i łokieć współpracują, by utrzymać szczęki pionowo. Przeciągnij widok myszą.
2. **Zatrzymaj** kończy scenariusz. Esc wychodzi z pełnego ekranu. Porównaj pojedyncze przebiegi **Boki 25 mm** i **Czoła 75 mm**. Zmiana zakładki kończy pokaz. W czasie sesji kamery zakładka jest zablokowana.
3. **Wyzeruj statystyki**, wykonaj pięć przebiegów i porównaj drogę oraz czas. Czas to czas symulacji bez przerw między przebiegami. Droga sumuje odcinki między kolejnymi próbkami końcówki w każdym przebiegu. Ostrzeżenia liczą klatki z możliwą kolizją ramienia. Zatrzymany przebieg wnosi cząstkowy czas i drogę.
4. Klocek 75 × 25 × 15 mm ma uproszczony model kontaktu, tarcia i swobodnego lotu. Licznik przebiegów obejmuje również próby nieudane. Wynik ostatniej próby widnieje nad statystykami. Pięć przebiegów na ekranie nie potwierdza pięciu chwytów na stanowisku. Zapisz wyniki fizycznych prób osobno według docs/08_stanowisko.md.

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

## Próby chwytu i kontrola trasy

Wybierz wariant z listy przed kliknięciem **Boki 25 mm** lub **Czoła 75 mm**.

- **Zwykły chwyt** wymaga ustawienia poziomego klocka między pionowymi szczękami i obustronnego kontaktu podczas zamykania. Odłożenie wymaga podniesienia o ponad 5 mm i zatrzymania na stole w promieniu 3 mm od celu bez upuszczenia.
- **Słaby chwyt** zmniejsza nacisk z 0,6 do 0,1 N na szczękę. Klocek pozostaje na stole. Komunikat „Poślizg” oznacza, że tarcie nie wystarcza do utrzymania klocka.
- **Upuść podczas przenoszenia** otwiera szczęki w trakcie obrotu. Klocek zachowuje prędkość liniową, spada pod wpływem grawitacji i zatrzymuje się na stole. Lot trwa około 0,1 s i przy wolnym renderowaniu może wypaść między klatkami.

Pokaz TFNiS zawsze stosuje zwykły chwyt. Nieudana próba zatrzymuje pętlę. Każda próba zaczyna się od nowego klocka w pozycji startowej.

Model liczy ruch co 10 ms. Przyjęto masę 18 g, współczynnik tarcia 0,45 i grawitację 9,81 m/s². To założenia do demonstracji. Dwie szczęki utrzymują klocek, gdy ich łączna siła tarcia wystarcza na obciążenie i ruch. Po chwycie model stosuje sztywne połączenie do chwili otwarcia lub utraty przyczepności. Brak obrotu w locie, odbić, przewracania, reakcji na uderzenia boczne i pomiaru FSR. Parametry można zmieniać w Material w host/simulation/physics.py.

**Sprawdź trasę JSON** analizuje aktualną listę pozycji bez odtwarzania. Sprawdza węzły i punkty pośrednie oddalone o maksymalnie 3° na oś. Wyświetla czas pierwszego ostrzeżenia i parę elementów. Przycisk **Zatrzymaj** przerywa sprawdzanie. Dla ramienia stosowane są przybliżone bryły i kontrola stołu. Podczas pokazu Jengi dodatkowo sprawdzane są przecięcia trójkątów STL z bryłą klocka. Test szczęk pomija 2,05 mm z każdej strony w osi chwytu ze względu na występy okładzin. Ostrzeżenia dotyczą wyświetlanych klatek. Kontrola próbkowana może pominąć kolizje pomiędzy próbkami. Nie steruje sprzętem.
