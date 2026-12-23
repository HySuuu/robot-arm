# Kompensacja barku • etap 257

Para sprężyn naciągowych odciąża serwo barku w części zakresu. Lista zawiera wszystko, co występuje w modelu R2 i w wydrukach. Elementów kupowanych nie ma w kosztorysie R7 i nie dodano ich do niego.

| Element | Ilość | Wymiar | Skąd pochodzi | Status |
| --- | ---: | --- | --- | --- |
| Sprężyna naciągowa | 2 | długość swobodna 79,2 mm, siła początkowa 1,86 N, sztywność 0,1 N/mm | założenia, sekcja springs w host/config.yaml | wymaga pomiaru |
| Pręt na ramieniu | 1 | Ø4 × 150 mm | model 3D, otwór Ø4,5 mm w ramie.stl | średnicę i długość potwierdź przymiarką |
| Oś zaczepu przy wsporniku | 2 | Ø4 × 25 mm | model 3D, otwory Ø4,5 mm w obu wspornikach | średnicę i długość potwierdź przymiarką |
| wspornik_A, wspornik_B | po 1 | wydruk | hardware/stl | przymiarka przy obrotnicy |
| Śruba stożkowa M4×20 z nakrętką | 4 | z otworów Ø4,5 i gniazd nakrętek | hardware/stl | otwory w obrotnicy [wierci się po druku](04_montaz.md) |
| Zabezpieczenie pręta i osi przed wysunięciem | do ustalenia | brak w modelu | – | wymaga decyzji |

## Położenie zaczepów

Współrzędne względem osi barku. Ramię: 125 mm wzdłuż członu. Wsporniki: 15 mm za osią i 34 mm nad nią. Sprężyny leżą 66 mm po obu stronach płaszczyzny ramienia. Położenie otworów odczytano z plików STL i zgadza się ono z modelem obciążeń. Test sprawdza to przy każdej zmianie.

## Praca pary w modelu

| Kąt barku | Długość sprężyny | Siła jednej | Moment pary |
| ---: | ---: | ---: | ---: |
| 15° | 135,8 mm | 7,52 N | +5,18 kgf·cm |
| 75° | 98,8 mm | 3,82 N | +2,30 kgf·cm |
| 90° | 92,2 mm | 3,16 N | +1,31 kgf·cm |
| 114° | 87,8 mm | 2,72 N | −0,01 kgf·cm |
| 150° | 97,5 mm | 3,69 N | −2,12 kgf·cm |

Dodatni moment unosi ramię. Powyżej około 114° para działa w przeciwną stronę. Największe wydłużenie względem długości swobodnej to 56,6 mm przy 15°. Dopuszczalne wydłużenie kupionej sprężyny musi być większe.

## Do zmierzenia po zakupie

Pełna procedura, arkusz i program są w [pomiarze sprężyn](57_sprezyny.md).

- [ ] długość swobodna obu sprężyn: ____ / ____ mm
- [ ] siła przy 90 mm: ____ / ____ N
- [ ] siła przy 135 mm: ____ / ____ N
- [ ] dopuszczalne wydłużenie według sprzedawcy: ____ mm
- [ ] pręt i osie przechodzą przez otwory bez luzu bocznego

Naciągnięta sprężyna może wyskoczyć z zaczepu. Mierz ją i zakładaj w okularach ochronnych, przy podpartym ramieniu i odłączonym zasilaniu serw.
