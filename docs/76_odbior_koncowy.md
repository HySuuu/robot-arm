# Odbiór prototypu i powtarzalność • 498–499

**Stan: nie wykonano. Prototyp niedopuszczony.** Oba arkusze są puste.

## Zanim zaczniesz

- Instalację 230 V, obudowę zasilacza i zabezpieczenie toru 5 V sprawdza osoba z odpowiednimi uprawnieniami. Bez jej protokołu nie włączaj zasilacza.
- Podeprzyj ramię przy każdym włączaniu i odcinaniu zasilania. Trzymaj rękę przy wyłączniku.
- STOP w programie i zwykły wyłącznik nie są certyfikowanym wyłącznikiem awaryjnym.

## Odbiór

Skopiuj [arkusz odbioru](odbior_prototypu.csv) i wypełnij go po kolei. Kolumna uwag wskazuje dokument z procedurą.

- Przy pustych limitach wpisz `tak` albo `nie`, przy podanych wpisz liczbę.
- Każdy wynik wymaga osoby i daty, np. `2027-01-31`.
- Punktów nie usuwaj. Możesz dopisać własne.

```bash
python -m tools.acceptance odbior moj_odbior.csv
```

Program wypisuje punkty niespełnione i bez wyniku. Kompletny arkusz nie jest dopuszczeniem, decyzję podejmuje osoba odbierająca.

**Decyzja:** ____ **Osoba:** ____ **Data:** ____

## Powtarzalność

Wykonaj po kalibracji serw i TCP, z chwytakiem Jenga i klockiem w szczękach. [Arkusz](powtarzalnosc.csv) ma 5 punktów po 30 cykli, zgodnie z zasadą liczenia z ISO 9283. W modelu wszystkie punkty są osiągalne bez kolizji.

1. Zamocuj na blacie płytę ze znacznikiem albo stolik z czujnikiem zegarowym. Układ współrzędnych ma początek w osi podstawy, na poziomie blatu.
2. Rozgrzewaj ramię cyklem przez 10 minut.
3. Przejeżdżaj punkty zawsze w kolejności P1–P5, z tą samą prędkością i dojazdem z tej samej strony.
4. Po każdym dojeździe poczekaj 2 sekundy i zapisz położenie końcówki w milimetrach.
5. Zmierz najpierw sam przyrząd: 10 odczytów nieruchomego punktu. Jego rozrzut powinien być co najmniej 4 razy mniejszy od rozrzutu ramienia.

Kamera w [stałym miejscu](65_kalibracja_kamery.md) mierzy X i Y. Wysokość Z wymaga czujnika lub suwmiarki. Kąty POS z Uno nie nadają się do tego pomiaru, bo są zadane, a nie zmierzone.

```bash
python -m tools.acceptance powtarzalnosc moje_cykle.csv --json powtarzalnosc.json
```

| Wynik | Znaczenie |
|---|---|
| Dokładność AP | Odległość średniego położenia od zadanego |
| Powtarzalność RP | Średnia odległość od środka plus trzy odchylenia standardowe |
| 95% | Przedział dla RP z losowania pomiarów |
| Dryf | Różnica między pierwszą a drugą połową cykli |

Po pomiarze dobierz odstęp klocków `gap_mm` według [modelu wieży](69_stabilnosc_wiezy.md). Program potrzebuje co najmniej 10 cykli na punkt, a przy mniej niż 30 oznacza wynik jako orientacyjny.
