# Studio R2 • cel XYZ i kontrola trasy

> **R2** · Współrzędne w mm dotyczą końcówki Jengi, 178,85 mm od nadgarstka. [Windows](23_windows.md) opisuje uruchomienie.

## Nawigacja

Pasek główny grupuje symulator, cel, scenę i program, następnie pokazy, a po prawej USB i diagnostykę. Sesja USB lub kamery pozostawia dostęp do USB i diagnostyki. STOP przerywa bieżące zadanie. Dostęp do profili chwytaków pozostaje w oknie R2.

## Pierwszy ruch w symulatorze

1. Zacznij od pozycji spoczynkowej, pustej sceny i profilu Jenga. Wybierz **Cel XYZ**. Wartości początkowe to X=180, Y=0, Z=60 mm oraz pochylenie −90°.
2. Użyj **Sprawdź**. Turkusowa linia pokazuje drogę środka między końcami szczęk. Krzyżyk oznacza ostatnią sprawdzoną próbkę. Czerwony odcinek kończy się przy pierwszym ostrzeżeniu. Ruch z ostrzeżeniem nie wystartuje.
3. **Symuluj** ponownie sprawdza aktualny plan i odtwarza go offline. STOP lub zmiana widoku przerywa obliczenia oraz odtwarzanie.
4. Aby wskazać inny punkt, ustaw Z i kliknij w model. Pozycja XY wynika z przecięcia promienia kamery z poziomą płaszczyzną na zadanej wysokości. Kliknięcie nie mierzy powierzchni przedmiotu. Wybierz **Z góry**, jeśli widok jest zbyt płaski lub włączone jest zbliżenie. Przeciąganie obraca kamerę.
5. Test przeszkody w zakładce Scena można wykonać z prostopadłościanem X=180, Y=0, Z=0, o wymiarach 60 × 90 × 90 mm, obrót 0°. Dla celu początkowego model wykrywa kontakt ze szczękami przy ok. 1,01 s. Przesunięcie środka do Y=135 mm zwalnia tę trasę.

## Interpretacja wskazań

Program zachowuje obrót i rozwarcie. Interpoluje kąty serw, więc ścieżka w przestrzeni może być zakrzywiona. Nie wyznacza objazdu. Sprawdza model STL co najwyżej co 3° na oś i kontroluje wyświetlane klatki. Strefy to graficzne oznaczenia przeszkód SC, bez gwarantowanego bufora w mm. Kontrola jest próbkowana, z ograniczeniami modelu opisanymi w 18_studio_r2.md. Nie chroni fizycznego robota.

Wskaźnik pod modelem podaje statyczny moment barku przy bieżących kątach, z kompensacją i bez niej. Wykres w Cel XYZ przedstawia przebieg z parą sprężyn, maksimum wartości bezwzględnej i kursor odtwarzania. Przyjęto stały scenariusz Jenga, klocek 18 g i [masa wydruków z ustawień druku](58_dynamika.md). Obliczenie nie uwzględnia bezwładności ani masy konkretnego sortowanego obiektu. Nie jest pomiarem prądu, temperatury lub dopuszczalnego obciążenia.

## Kontrola wydajności

Polecenie `python -m tools.bench_studio` mierzy medianę 12 klatek po rozgrzewce CPU, bez Tk. W tym środowisku pełny widok skrócił się z 56,0 do 40,3–41,7 ms, a zbliżenie z 51,7 do 40,4–41,4 ms. Zmiany obejmują wspólne przeliczenie normalnych, projekcję OpenCV, rzadszą siatkę wizualną sprężyn i dwukierunkowe oświetlenie. Czas na innym sprzęcie może się różnić.

Kontrole projektu uruchamiają `python -m pytest -q`, `python -m tools.check_tower`, `python -m tools.check_sorting` oraz na komputerze z pulpitem `python -m tools.check_studio`.

## Etapy 53–56 • Trasa przez punkty pośrednie

1. **53.** W pozycji spoczynkowej wpisz X=165, Y=110, Z=60, pochylenie −90°. Naciśnij **+ Punkt**. Każde naciśnięcie dopisuje pozycję na końcu listy. Możesz wybrać wpis z listy i kliknąć **Usuń**. Lista mieści 198 punktów pośrednich i pozostaje w pamięci do zamknięcia okna. STOP zachowuje listę.
2. **54.** Zmień X na 180 i Y na 0. Pola zawsze oznaczają cel końcowy. Jeśli powtarza ostatni punkt, program pomija dodatkowy postój. **Sprawdź** rozpoczyna kontrolę od aktualnej pozycji. Z przeszkodą opisaną w kroku 5 powyżej oczekuj ostrzeżenia na odcinku 2. Numeracja zaczyna się od 1.
3. **55.** Usuń przeszkodę i wybierz **Symuluj**. Wykres i czas dotyczą całej trasy. Każdy odcinek trwa przynajmniej 1,5 s. W punktach pośrednich model zwalnia do zera. Po odtworzeniu ustaw ponownie pozycję startową, jeśli chcesz powtórzyć ten sam ruch.
4. **56.** **JSON** ponownie sprawdza trasę od bieżącej pozycji. Dopiero po przejściu kontroli wybierasz plik. W zakładce **Program** użyj **Wczytaj**. Plik zawiera start, czasy i kąty sześciu osi. Scena i współrzędne edytora pozostają poza plikiem. Po zmianie sceny sprawdź trasę ponownie.
