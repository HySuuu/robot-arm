# Odbiór prototypu • etapy 29–32

> **R2** · Dla Jengi sprawdź 19 nazw STL i 20 instancji w modelu. Pięć części adaptacyjnych i dwie ramki są osobno oznaczone w arkuszu.

## 1. Kompletacja

Otwórz kompletacja.csv w arkuszu z separatorem średnikowym. Zapisz liczbę
odebranych sztuk i uwagi. Ceny pochodzą z kosztorysu R7. Dziesięć pozycji
daje 676,70 zł brutto bez dostawy. Nie obejmują łożyska, sprężyn, wydruków i drobnych części.

| Kontrola | Wynik porównania BOM, instrukcji i ramie_robota.scad |
|---|---|
| Druk | 19 nazw STL, 20 sztuk dla Jengi. Dwa zwykłe czopy, jeden do łożyska 608-2RS w barku. |
| Serwa | 6 osi, 7 kupowanych serw z zapasowym MG-90S. Cztery duże serwa mają po cztery mocowania, dwa małe po dwa otwory pilotowe Ø1,8 mm. |
| M3 | 31 śrub i 19 nakrętek oraz M3×16 i M3×18 z nakrętkami do adaptera i szybkozłącza. M3×10 podziel na cztery do pokrywy i po dwie na każdą szczękę. Nie doliczaj zestawu zbiorczego. |
| Czopy | Długość czopa w CAD to 2 + 9,5 + 0,3 + 3,5 = 15,3 mm. Ze ścianą 6 mm daje 21,3 mm. Przy M3×25 sprawdź wystawanie ok. 3,7 mm za ścianę przy osadzonej nakrętce i luz do osprzętu. |
| Platforma | Cztery otwory Ø4,5 mm względem środka w mm, (45,55), (45,−55), (−45,−55), (−20,55). Rozstaw asymetryczny. Przymierz dno przed wierceniem. |
| M4×10 | Przy dnie 3 mm i podkładce 0,8 mm śruba wchodzi nominalnie 6,2 mm w płytę 7 mm. Sprawdź rzeczywiste wymiary, brak wystawania i prześwit pod elektroniką. |
| Orczyki | Sprawdź wielowypusty, śruby centralne oraz wkręty w kompletach. Liczba dodatkowych wkrętów dużych orczyków zależy od ich wykonania. |

Dalsza kolejność to dokument 15 (przymiarka i masy), 09 (serwa), 04 (montaż),
05 (elektronika), 08 (pomiary). Nie wymuszaj pasowania przedniej szczęki.
Zapisz wynik każdej przymiarki. Wydruki pozostają zgodne z etapem 24.

## 2. Profil zmierzonych serw

1. Zapisz pomiary kanałów 0–5, w tym spoczynek w stopniach, dolny i górny impuls w µs. Skorzystaj z procedury 08. Domyślne wartości nie potwierdzają zakresów danego egzemplarza.
2. Uruchom Studio i zakończ podgląd lub sesję sprzętową. W zakładce USB wybierz „Kalibracja serw…”. Przycisk „Kalibruj” dotyczy kamery.
3. Wpisz sześć zestawów, kierunek 1 lub −1 i progi FSR. Próg 0 wyłącza blokadę. Eksport sprawdza zakresy logiczne i zapisuje config.yaml oraz config.h w nowym podfolderze kalibracja. Wybierz inny katalog nadrzędny dla kolejnego profilu.
4. Porównaj oba pliki z projektem. Po wykonaniu kopii zapasowej podmień host/config.yaml i firmware/arm_controller/config.h w źródłach. Uruchom kontrolę synchronizacji, ponownie skompiluj firmware i uruchom Studio ze źródeł. Wersja EXE z osadzoną konfiguracją wymaga ponownego zbudowania.
5. Zapisz wyniki testów stanowiska w dokumencie 08. Eksport nie przesyła komend, nie mierzy ruchu i nie potwierdza prawidłowości podanych impulsów.

## 3. Wieża i próby offline

Studio i check_tower uwzględniają rzuty już ułożonych klocków. Przyjęty
współczynnik odbicia pionowego 0,2 jest założeniem. Krok wynosi 10 ms.
Dla każdego klocka sprawdzany jest rzut środka na otoczkę wypukłą pól styku.
Dla każdej warstwy sprawdzany jest też wspólny środek masy warstwy i klocków
powyżej, przy równych masach. Margines to najmniejsza podpisana odległość
od brzegu podparcia. Brak podparcia, nakładanie lub margines niedodatni
zatrzymuje pokaz. Model nie rozwiązuje przewracania, bocznych zderzeń
ani odkształceń. Demonstracja pozostaje offline.

## 4. Kontrola paczki

W katalogu głównym użyj Pythona 3.11 lub 3.12. ZIP zawiera źródła, dokumentację,
CAD, STL, firmware i testy. Sumę ZIP wydania Windows opisuje [instrukcja](23_windows.md).
Budowanie EXE opisuje przepływ Studio Windows. Plik modelu kamery pobiera się
oddzielnie według models/README.md. Test wieży nie wymaga kamery.

```bash
python -m pip install -r requirements-dev.txt
python tools/sync_config.py --check
python -m pytest -q
python -m tools.check_tower
python -m tools.check_servos --protocol Q --ramp
python -m tools.check_studio
python -m host.studio
```

Odbiór sprzętowy pozostaje otwarty do wpisania mas, pomiaru prądu i napięcia,
sprawdzenia mocowań, FSR, STOP i testu pojedynczego klocka. Nie uruchamiaj
automatycznej wieży na sprzęcie na podstawie wyników symulacji.
