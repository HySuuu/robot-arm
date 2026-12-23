# Lista otwartych pomiarów i prób

**Nic z tej listy nie jest wykonane.** Kopiuj puste arkusze poza folder projektu i zapisuj datę, osobę i przyrząd. Kolejność pozwala uniknąć powtarzania pracy.

## Bez złożonego ramienia

| Pomiar | Przyrząd | Arkusz lub polecenie | Od czego zależy wynik | Etapy |
| --- | --- | --- | --- | --- |
| Etykieta zasilacza | zdjęcie telefonem | [elektronika](05_elektronika.md) | schemat i odbiór zasilania | 253 |
| GitHub Actions i paczka EXE | komputer z Windows | [wydanie](37_wydanie.md) | wydanie programu | 252, 454–456, 459, 496, 514 |
| Kamera w Windows, FPS i opóźnienie | kamera, telefon | [kamera](52_kamera.md), [gesty](75_gesty.md) | sterowanie dłonią i wizja | 293, 296, 298, 485 |
| Kalibracja kamery i trzy wysokości | plansza ChArUco, suwmiarka | [arkusz](pomiar_wysokosci.csv) | położenie klocków | 282, 405, 409, 411 |
| Zdjęcia klocków w różnym świetle | aparat | [arkusz](zbior_zdjec.csv) | progi detekcji | 413, 415, 416 |
| Wymiary i masa klocków Jenga | suwmiarka, waga | `config.yaml`, sekcja `block` | podajnik i wieża | 285 |
| Wymiary i luzy wydruków | suwmiarka | [odstępy](55_geometria.md) | pasowania | 321 |
| Masy wydruków i chwytaków | waga 1 g | [arkusz](masy_wydrukow.csv) | momenty i stateczność | 341, 344, 346, 347, 367 |
| Sprężyny | suwmiarka, siłomierz | [arkusz](pomiar_sprezyn.csv) | moment barku | 333–335, 340 |

## Z elektroniką

| Pomiar | Przyrząd | Arkusz lub polecenie | Od czego zależy wynik | Etapy |
| --- | --- | --- | --- | --- |
| Odbiór strony 230 V | osoba z uprawnieniami | protokół | możliwość włączenia serw | 356 |
| Reset, cisza w USB i wyjęcie kabla | Uno, bez zasilania serw | `tools.check_reset` | bezpieczne uruchomienie | 257, 258, 262, 263, 266–270, 272, 273, 513, 515 |
| Napięcia, prądy i temperatury | multimetr, cęgi DC, termometr | [arkusz](pomiary_elektroniki.csv) | przewody i bezpiecznik | 349–355 |
| Zera, impulsy i limity serw | kątomierz | `tools.calibration` | każda następna kalibracja | 516 |

## Ze złożonym ramieniem

| Pomiar | Przyrząd | Arkusz lub polecenie | Od czego zależy wynik | Etapy |
| --- | --- | --- | --- | --- |
| Ułożenie przewodów w całym zakresie | oględziny | [przewody](05_elektronika.md) | limity osi | 323 |
| Rozwarcie, nacisk, szybkozłącze | suwmiarka, siłomierz | [arkusz](pomiary_chwytaka.csv) | progi FSR i luz szczęk | 357–363, 379 |
| TCP obu chwytaków | ostry punkt | [arkusz](punkty_tcp.csv) | położenie końcówki | 370 |
| Reakcja serwa i film z ruchu | kamera, znaczniki | [porównanie](64_fizyka.md) | wierność symulacji | 387, 397–401, 404 |
| Powtarzalność, 5 punktów × 30 cykli | zegar lub kalka | [arkusz](powtarzalnosc.csv) | `gap_mm` i autonomia | 499 |
| Wieża i autonomia | klocki, druga osoba | [autonomia](70_autonomia_offline.md) | praca z klockami | 437, 440–442, 444, 446, 447 |
| Odbiór całości | wszystkie powyższe | [arkusz](odbior_prototypu.csv) | dopuszczenie prototypu | 498 |

Autonomia na ramieniu wymaga najpierw wysyłania odczytu FSR przez firmware. Tej funkcji jeszcze nie ma.
