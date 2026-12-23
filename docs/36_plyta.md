# RA-P02 • płyta podstawy R2 • rewizja A

Do wyceny wyślij razem [rysunek](../hardware/production/RA-P02-A.pdf) i [DXF 1:1 w mm](../hardware/production/RA-P02-A.dxf). PDF określa wymagania wykonawcze. W DXF znajduje się wyłącznie kontur i cztery punkty POINT na warstwie TAP_M4x0.7_THRU_CENTERS. Jeżeli CAM pomija punkty, odtwórz je według wymiarów w PDF. Nie stosuj skalowania ani odbicia.

RA-P02 zastępuje płytę RA-P01 (730 × 445 × 7 mm). Plików RA-P01 nie wysyłaj do wykonania.

## Wymiary

- Kwadrat 340 × 340 × 7 mm, bez profili. Oś obrotu ramienia leży w środku, 170 mm od każdego boku.
- Cztery gwinty przelotowe M4 × 0,7, wiercenie Ø3,3. Od lewego dolnego rogu rysunku środki leżą w (215, 225), (215, 115), (125, 115) i (150, 225) mm. Względem robota U = 170 + X, V = 170 + Y.
- Śruby M4×10 z jedną podkładką pod łbem. Wchodzą w płytę na 6,2 mm i nie wystają pod spód.
- Stal, około 6,35 kg. Gatunek S235JR jest propozycją do potwierdzenia przed zamówieniem.

Płyta ma tylko zapobiegać przewróceniu ramienia, a klocki, wieża i znaczniki kamery leżą na blacie. Jej spód musi przylegać całą powierzchnią. Podkładki antypoślizgowe podnoszą ramię, więc ich grubość dodaj do `z_base_mm` w host/config.yaml.

## Kontrola

Test w tests/test_hardware_view.py porównuje punkty DXF, model mocowania i geometrię pliku STL. Przed obróbką sprawdź rozstaw na wydrukowanej obudowie, szczególnie niesymetryczny otwór (150, 225). Po wykonaniu sprawdź gwinty, przyleganie i płaskość. Zapas przed przewróceniem opisuje [statyka](38_statyka.md).
