# RA-P01 • płyta podstawy R2 • rewizja A

Do wyceny wyślij razem [rysunek A3](../hardware/production/RA-P01-A.pdf) i [DXF 1:1 w mm](../hardware/production/RA-P01-A.dxf). PDF określa wymagania wykonawcze. W DXF znajduje się wyłącznie kontur i cztery punkty POINT na warstwie TAP_M4x0.7_THRU_CENTERS. Jeżeli CAM pomija punkty, odtwórz je według wymiarów w PDF. Nie stosuj skalowania ani odbicia.

## Etapy 173–176

173. Płaska stalowa płyta 730 × 445 × 7 mm bez profili i wystających mocowań. Zachowano powierzchnię roboczą na Z = 0. Dla gęstości 7850 kg/m³ masa przed obróbką wynosi około 17,85 kg.
174. Cztery gwinty przelotowe M4 × 0,7–6H. W obudowie pozostają otwory przelotowe Ø4,5. Model OpenSCAD przedstawia otwory przygotowawcze bez zarysu gwintu. Do podglądu znaczników ustaw bare=false.
175. Przyjęto po jednej podkładce pod łbem i śrubie M4×10 na otwór. Sprawdź prześwit przed montażem elektroniki oraz brak wystawania śrub poniżej Z = −7 mm.
176. Widok Studio uwzględnia płytę, podkładki i śruby. Położenie względem kamery pozostaje bez zmian. Kolorowe kwadraty nakleja się po obróbce.

## Etapy 177–180

177. Układ rysunku ma początek w lewym tylnym narożniku od strony montażu. Oś obrotu ma U = 365 i V = 80 mm. Względem modelu robota U = 365 − Y oraz V = 80 + X.
178. Rysunek wykonawczy PDF zawiera grubość, wymiary położenia osi i oznaczenie gwintów. Przed zamówieniem potwierdź dostępność S235JR, tolerancje i wykończenie. Zakres obejmuje płytę bez malowania.
179. Zamknięty kontur DXF jest oddzielony od osi gwintów. Płyta nie wymaga dodatkowego otworu w osi obrotu.
180. Test w tests/test_hardware_view.py porównuje punkty DXF, model mocowania i rzeczywistą geometrię pliku STL. Przed obróbką sprawdź rozstaw na wydrukowanej obudowie, szczególnie niesymetryczny otwór U = 310, V = 60 mm. Po wykonaniu sprawdź gwinty, przyleganie i płaskość.
