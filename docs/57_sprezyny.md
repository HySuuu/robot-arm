# Sprężyny barku • etapy 333–340

Parametry sprężyn są nadal założeniem modelu. Wymaga pomiaru: położenie zaczepów, siła początkowa i sztywność obu sprężyn. Lista części jest w [kompensacji barku](45_kompensacja.md).

## Pomiar

Przygotuj suwmiarkę, siłomierz do 10 N i wydruk lub kopię [arkusza](pomiar_sprezyn.csv). Zamiast siłomierza możesz zawiesić na sprężynie pojemnik zważony na wadze kuchennej. Siła w N to masa w gramach × 0,00981.

**Naciągnięta sprężyna może wyskoczyć. Załóż okulary ochronne, zamocuj oba uchwyty i nie trzymaj twarzy w osi sprężyny.**

1. Oznacz sprężyny A i B według wspornika, przy którym będą pracować.
2. Zmierz długość swobodną między środkami uch.
3. Zmierz siłę przy około 90, 100, 110, 120, 130 i 136 mm. Najpierw rozciągaj, potem zwalniaj. Nie przekraczaj długości dopuszczonej przez sprzedawcę.
4. Przy odłączonym zasilaniu serw i podpartym ramieniu zmierz zaczepy od środka osi barku. Na ramieniu podaj odległość wzdłuż i w poprzek. Na wsporniku podaj X do przodu i Z w górę, więc zaczep za osią ma X ujemne.
5. Opcjonalnie zmierz długość założonych sprężyn przy barku 75, 90 i 120°. To kontrola położenia zaczepów.

Długość zawsze mierz między środkami uch, tak samo na stole i w ramieniu. W arkuszu wypełnij kolumny x i y. Przecinek dziesiętny jest dozwolony.

```bash
python -m tools.measure_springs moj_pomiar.csv --json sprezyny.json
```

Program dopasowuje prostą siła–długość osobno dla A i B. Podaje błąd i różnicę między sprężynami. Ostrzega o zbyt wąskim zakresie, luźnej sprężynie, przekroczeniu dopuszczalnej długości i niezgodnym rozstawie. Na końcu wypisuje sekcję `springs` do wklejenia w `host/config.yaml`. Uruchom potem Studio ponownie. Program sam nie zmienia konfiguracji.

## Raport

```bash
python -m tools.spring_report raport
python -m tools.spring_report raport --pomiar sprezyny.json
```

Pierwsze polecenie liczy z konfiguracji, drugie z pomiaru, i porównuje wynik z założeniami. Folder zawiera `raport.md`, dwa pliki CSV i wykresy. Wykresy wymagają pakietu matplotlib. Bez niego powstaje sam tekst i CSV.

## Wynik dla założeń modelu

| Wielkość | Wartość |
| --- | ---: |
| Zmiana znaku momentu pary | 113,8° |
| Rozrzut tego kąta, p5–p95 | 112,7–114,9° |
| Moment pary przy 15° | 5,18 kgf·cm |
| Rozrzut tego momentu, p5–p95 | 4,88–5,49 kgf·cm |

Rozrzut wynika z 20 000 losowań przy założonych odchyłkach: siła i sztywność ±10%, długość ±1 mm, zaczepy ±1 mm. Odchyłki nie pochodzą od producenta.

| Te same próbki, bez ruchu | Bez sprężyn | Z parą |
| --- | ---: | ---: |
| Klocek na wieżę | 7,90 kgf·cm | 6,13 kgf·cm |
| Daleki zasięg 270 mm | 12,58 kgf·cm | 9,34 kgf·cm |

W przeglądzie barku 15–150° przy łokciu 110° i nadgarstku 90° sprężyny zwiększają obciążenie serwa w 20% pozycji. Kąt zmiany znaku zależy od położenia zaczepów. Przy jednakowych sprężynach siła go nie przesuwa.

## Zakres modelu

- Każda sprężyna ma własną długość, siłę, sztywność i zaczepy w sekcji `springs`. Korzystają z nich statyka, dynamika, PyBullet, planer i oba okna Studio.
- Poniżej długości swobodnej siła wynosi zero.
- Różnica sił A i B daje moment boczny. Raport go podaje, ale nie ocenia łożyska ani ugięcia.
- R2, statyka 3D i PyBullet mają te same masy. Zgodność potwierdza wzory i geometrię, a nie masę wydruków.
- Rysunek sprężyn i kontrola kolizji używają zaczepów z projektu, także po wpisaniu pomiaru.
- Model pomija tarcie w uchach, masę sprężyn i zmęczenie.
