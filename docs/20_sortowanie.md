# Studio R2 • sortowanie offline

> **R2** · Po zmianie przeszkód ponownie zweryfikuj scenę. Wersję demonstracyjną sortowania sprawdzisz przez `python -m tools.check_sorting`.

## Pokaz bez kamery

Uruchom `python -m host.studio`. Wybierz **Sortuj → Demo**. Na liście pojawią się niebieski kwadrat, czerwone koło i zielony prostokąt. Wybierz **Kolor** albo **Kształt**. Studio sprawdzi drogę, po czym odtworzy ruch. STOP lub zmiana zakładki przywraca poprzednią listę przeszkód. Scena sortowania jest niezależna od zakładki Scena. Pokaz zaczyna się nad pierwszym przedmiotem, bez dojazdu z HOME.

## Kalibracja względem podstawy

Mata 240 × 300 mm powinna być neutralna i matowa. Lewy górny róg obrazu maty odpowiada X=180, Y=150 mm względem osi podstawy, prawy dolny X=420, Y=−150 mm. Oś X biegnie w prawo, Y w górę. Macierz perspektywy przelicza płaszczyznę na 2 piksele/mm. Nie kompensuje dystorsji ani paralaksy wynikającej z wysokości obiektu.

1. Zakończ sesję USB. Wybierz zdjęcie albo jedną klatkę z kamery o indeksie ustawionym w zakładce USB.
2. Klikaj narożniki od lewego górnego zgodnie z ruchem wskazówek zegara. Możesz użyć pustej maty. **Od nowa** pozwala ponowić wskazanie.
3. Po zmianie zdjęcia lub klatki wybierz **Użyj kalibracji** wyłącznie przy nieruchomej kamerze, tej samej macie, rozdzielczości i kadrowaniu. Kalibracja jest przechowywana w pamięci okna. Porównaj współrzędne z pomiarem na macie.
4. Sprawdź każdy numer, kolor, kształt i położenie. Niewykryte obiekty nie będą przeszkodami. Używaj jednolitych, nasyconych barw i rozdziel przedmioty. Segmentacja HSV jest wrażliwa na cienie, odbicia i balans bieli.

## Założenia planera

Zakres 1–6 elementów, maksymalnie dwa na grupę. Model zakłada pionowe ścianki i wysokość 15 mm. Wymiary w rzucie 12–50 mm. Koło reprezentuje walec. Kwadrat i prostokąt reprezentują prostopadłościany. Dla próby połóż obiekty w pobliżu X=110, 175, 231 mm przy Y=−100 mm.

| X pola [mm] | Kolor | Kształt |
|---|---|---|
| 115 | czerwony | koło |
| 175 | zielony | kwadrat |
| 235 | niebieski | prostokąt |

Pierwsze miejsce w każdej grupie ma Y=115 mm, drugie 55 mm. Planner pobiera elementy według rosnącego X. Oblicza kinematykę odwrotną, obrót szczęk Jenga, rozwarcie i czasy. Zajęte pole, przekroczenie limitów lub ostrzeżenie STL przerywa próbę. Brak automatycznego objazdu przeszkód. Ruch przedmiotu zakłada idealny chwyt bez poślizgu. Model nie mierzy siły ani poprawności chwytu. Kontrola próbek co najwyżej co 3° na oś nie gwarantuje ciągłego prześwitu. Brak wysyłania komend do robota.

Powtórz kontrolę przez `python -m tools.check_sorting`. Test interfejsu na komputerze z pulpitem uruchom przez `python -m tools.check_studio`.
