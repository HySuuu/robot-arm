# Utrata USB i zatrzymanie • etapy 264 i 265

Symulacja ramienia z klockiem 18 g. Nie jest pomiarem ani zgodą na próbę z obciążeniem.

## Wnioski

- **Powrót do spoczynku to długi ruch bez nadzoru**, w modelu od 148 do 244 mm. Przy obecnym ustawieniu wieży nie daje kontaktu, także dla wcześniejszych klocków. Przy poprzednim, z wieżą bliżej ramienia, klocek uderzał w sąsiedni z prędkością ok. 0,3 m/s. Tak działał firmware przed zmianą.
- **Zatrzymanie w miejscu nie dało kontaktu w żadnej z pięciu faz.** Droga po zdarzeniu to najwyżej 30 mm. Serwa nadal trzymają ramię, na dalekim zasięgu bark ok. 7,8 kgf·cm. Długie trzymanie grzeje serwa, czego model nie liczy.
- **Hamowanie przez 150 ms zmniejsza przyspieszenie na dalekim zasięgu, ale wydłuża drogę** z 27 do 66 mm. Przy przenoszeniu z 10 do 44 mm. W tych fazach STOP bez hamowania zachowuje zapas chwytu, więc hamowanie nie jest potrzebne.
- **Reset Uno z natychmiastowym rozruchem był najgroźniejszy.** Impulsy spoczynku bez rampy dociążały bark i łokieć do przyjętej granicy 16 kgf·cm, a kontakt następował po 0,06–0,12 s.
- **Bez impulsów ramię opada.** Model nie ma tarcia przekładni, dlatego pokazuje najgorszy przypadek. Rzeczywiste opadanie trzeba sprawdzić z podpartym ramieniem.

## Wyniki

Kolejne fazy dotyczą ostatniego klocka wieży 3 × 3. Czas liczony jest od zdarzenia. Zapas chwytu to najmniejsza różnica między tarciem a siłą od 0,2 s przed zdarzeniem do kontaktu. Wartość ujemna oznacza możliwy poślizg.

| Faza | Strategia | Droga końcówki | Pierwszy kontakt | Przyspieszenie | Zapas chwytu |
| --- | --- | --- | --- | --- | --- |
| podnoszenie | powrót | 244 mm | brak | 8,5 m/s² | 0,45 N |
| podnoszenie | zatrzymanie po 500 ms | 3 mm | brak | 0,9 m/s² | 0,45 N |
| podnoszenie | STOP | 3 mm | brak | 0,9 m/s² | 0,45 N |
| podnoszenie | STOP z hamowaniem | 3 mm | brak | 0,9 m/s² | 0,45 N |
| podnoszenie | brak impulsów | 27 mm | klocek / blat po 0,08 s, 770 mm/s | 12,0 m/s² | 0,45 N |
| podnoszenie | reset Uno | 36 mm | klocek / blat po 0,08 s, 1097 mm/s | 16,1 m/s² | 0,45 N |
| przenoszenie | powrót | 148 mm | brak | 7,5 m/s² | 0,43 N |
| przenoszenie | zatrzymanie po 500 ms | 10 mm | brak | 1,8 m/s² | 0,50 N |
| przenoszenie | STOP | 10 mm | brak | 1,8 m/s² | 0,50 N |
| przenoszenie | STOP z hamowaniem | 44 mm | brak | 3,7 m/s² | 0,50 N |
| przenoszenie | brak impulsów | 60 mm | szczęka / blat po 0,11 s, 965 mm/s | 15,7 m/s² | 0,29 N |
| przenoszenie | reset Uno | 68 mm | szczęka / blat po 0,11 s, 980 mm/s | 16,0 m/s² | 0,28 N |
| opuszczanie nad wieżę | powrót | 204 mm | brak | 8,5 m/s² | 0,43 N |
| opuszczanie nad wieżę | zatrzymanie po 500 ms | 1 mm | brak | 0,2 m/s² | 0,53 N |
| opuszczanie nad wieżę | STOP | 1 mm | brak | 0,2 m/s² | 0,53 N |
| opuszczanie nad wieżę | STOP z hamowaniem | 1 mm | brak | 0,2 m/s² | 0,53 N |
| opuszczanie nad wieżę | brak impulsów | 6 mm | szczęka / wieża po 0,04 s, 469 mm/s | 11,8 m/s² | 0,53 N |
| opuszczanie nad wieżę | reset Uno | 20 mm | klocek / wieża po 0,06 s, 888 mm/s | 14,8 m/s² | 0,52 N |
| tuż nad miejscem | powrót | 202 mm | brak | 8,5 m/s² | 0,44 N |
| tuż nad miejscem | zatrzymanie po 500 ms | 0 mm | brak | 0,0 m/s² | 0,54 N |
| tuż nad miejscem | STOP | 0 mm | brak | 0,0 m/s² | 0,54 N |
| tuż nad miejscem | STOP z hamowaniem | 0 mm | brak | 0,0 m/s² | 0,54 N |
| tuż nad miejscem | brak impulsów | 6 mm | szczęka / wieża po 0,04 s, 414 mm/s | 11,9 m/s² | 0,54 N |
| tuż nad miejscem | reset Uno | 20 mm | klocek / wieża po 0,06 s, 822 mm/s | 14,8 m/s² | 0,52 N |
| daleki zasięg 270 mm | powrót | 161 mm | brak | 7,0 m/s² | 0,44 N |
| daleki zasięg 270 mm | zatrzymanie po 500 ms | 30 mm | brak | 5,5 m/s² | 0,54 N |
| daleki zasięg 270 mm | STOP | 27 mm | brak | 5,6 m/s² | 0,54 N |
| daleki zasięg 270 mm | STOP z hamowaniem | 66 mm | brak | 3,4 m/s² | 0,54 N |
| daleki zasięg 270 mm | brak impulsów | 89 mm | szczęka / blat po 0,12 s, 1120 mm/s | 23,3 m/s² | 0,13 N |
| daleki zasięg 270 mm | reset Uno | 80 mm | szczęka / blat po 0,12 s, 893 mm/s | 22,5 m/s² | 0,14 N |

W tabeli „zatrzymanie po 500 ms” i „brak impulsów” to obecny firmware po utracie USB i po resecie. „Powrót” i „reset Uno” to zachowanie sprzed zmiany.

Po pierwszym kontakcie dane nie opisują dalszego ruchu, bo model nie liczy zderzenia.

## Model

- Kąty zadane odtwarzają rampę i watchdog z arm_logic.h. Test steruje skompilowanym firmware przez program z laptopa, odłącza port w połowie przenoszenia i porównuje oba przebiegi.
- PyBullet liczy podstawę, bark, łokieć i nadgarstek, masy z budżetu R2 i parę sprężyn. Tabela powstała z [masą z ustawień druku](58_dynamika.md) dla stanowiska z płytą 340 × 340 mm. Chwyt to osobna próba tarcia z naciskiem 0,6 N na szczękę i współczynnikiem 0,6.
- Kontakty wykrywa geometria STL, bez przewodów i odkształceń.
- Moment graniczny 10, 16, 16 i 10 kgf·cm, prędkość własna 300°/s i pasmo serwa 30 rad/s to założenia. Dla 15 i 60 rad/s wnioski o wieży są takie same, a droga po STOP zmienia się od 11 do 57 mm.
- Klocek w próbie tarcia jest trzymany na szerokości 25 mm, a w trasie za czoła 75 mm.

Powtórzenie w środowisku z PyBullet:

```bash
python -m studio3.stops
python -m studio3.stops --stiffness 60 --payload 25 --json wynik.json
```

## Decyzje z 23.12.2026

Jenalek wybrał zatrzymanie w miejscu po utracie łączności oraz brak impulsów po resecie aż do uzbrojenia. Obie zmiany są w firmware. Sprawdzono je w testach skompilowanego kodu, bez próby na Uno.

Pozostałe ograniczenia:

- Zatrzymane serwa cały czas trzymają ramię i mogą się grzać. Podeprzyj je i odłącz zasilanie serw, jeśli przerwa się przedłuża.
- Uno jest zasilane z USB. Wyjęcie kabla odbiera mu zasilanie, więc zatrzymanie w miejscu działa tylko wtedy, gdy zniknie sama łączność, np. po zawieszeniu programu lub zamknięciu portu. Trzeba zmierzyć, co po wyjęciu kabla dzieje się z impulsami Motorino.
- Po resecie ramię może opaść, a trzymany klocek wypaść. Zmiana usuwa ruch bez polecenia, nie usuwa opadania.
