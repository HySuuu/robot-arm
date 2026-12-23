# Programowanie w symulatorze • 101–108

> Ten opis dotyczy wersji 3.0. Zmiany od etapu 109 opisuje [instrukcja Studio 3.1](30_studio31.md).

Uruchom STUDIO3.cmd i wybierz **Programowanie → Bloki i sterowanie**. Przesuń okno obok modelu. Po pierwszym otwarciu uruchom przykładową pętlę chwytaka. Esc zatrzymuje ruch. Edytor steruje wyłącznie symulatorem. Sprawdza limity kątów, ale nie wykonuje kontroli kolizji ani obciążenia.

Diagram z warunkami, podprogramami i jednostkami opisuje [edytor graficzny](73_program_blokowy.md).

## Bloki

Kliknij nazwę, żeby dodać blok na końcu. Przeciągaj bloki, aby ustalić kolejność, a parametry zmieniaj dwuklikiem. **Zapisz** zastępuje jeden lokalny program z nagraniem. **Wczytaj** przywraca ostatni zapis. Program jest wspólny dla profili gestów i niezależny od pliku projektu.

| Blok | Przykład parametrów | Działanie |
|---|---|---|
| Startowa, Otwórz, Zamknij | — | Powrót do pozycji spoczynkowej lub ruch szczęk |
| Pozycja | 90 75 110 90 90 90 | Ruch sześciu osi w 0,6 s |
| Oś | 1 x | Obrót podstawy do kąta ze zmiennej x |
| Czekaj | 500 | Pauza w ms, zaokrąglana w górę do 40 ms |
| Ustaw, Dodaj | x 10 | Przypisanie lub zwiększenie wartości |
| Jeśli ≥ | x 90 | Wykonanie sekcji przy x ≥ 90 |
| Powtórz | 3 | Powtórzenie sekcji od 0 do 100 razy |
| Koniec | — | Zamknięcie najbliższej sekcji warunku lub pętli |
| Nagranie | — | Dojazd do pierwszej próbki i odtworzenie demonstracji |

Oddziel argumenty spacjami. Używaj kropki dziesiętnej. Przykład do zbudowania w edytorze kolejno od góry

1. Ustaw x 80
2. Powtórz 3
3. Dodaj x 10
4. Jeśli ≥ x 100
5. Oś 1 x
6. Koniec
7. Koniec

Podstawa przejdzie do 100°, potem 110°. Przed odtwarzaniem interpreter rozwija program do klatek. Limity to 500 bloków, 10 000 instrukcji i 10 minut.

## Demonstracja

Włącz nagrywanie. Steruj suwakami głównego okna lub w aktywnej karcie demonstracji korzystaj z trzech drążków ekranowych, klawiatury lub pada rozpoznanego przez SDL. Włącz opcję pada po podłączeniu urządzenia. Odłączenie wymaga ponownego zaznaczenia opcji.

| Osie | Klawisze | Xbox / PlayStation |
|---|---|---|
| Podstawa i bark | A/D i S/W | Lewy drążek |
| Łokieć i nadgarstek | F/G i R/T | Prawy drążek |
| Obrót | H/Y | LB/RB lub L1/R1 |
| Chwytak | J/K | LT/RT lub L2/R2 |

Zakończ nagranie i odtwórz je. Program próbkuje nominalnie 25 razy na sekundę przez maksymalnie 5 minut i wygładza pięciopunktowym filtrem z zachowaniem końców. Po dodaniu bloku Nagranie zapisz program. Nowa demonstracja zastępuje poprzednią we wszystkich blokach.

## Profile gestów

Wpisz nazwę i ustaw dolne oraz górne wartości dla poziomu i pionu dłoni, jej skali oraz dwóch kątów. Współrzędne i skala są znormalizowane względem obrazu. Zapisz profil, wyłącz IK i otwórz nagranie dłoni NPY lub NPZ. Wybór istniejącego profilu aktywuje jego zakresy. Ustawienia są lokalne. Nie zmieniają konfiguracji kontrolera sprzętowego ani kalibracji kamery z menu Wizja.
