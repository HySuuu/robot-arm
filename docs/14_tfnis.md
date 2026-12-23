# TFNiS • pokaz wieży Jenga

> **R2** · Wersja demonstracyjna korzysta z Jengi z adapterem. [Program pokazu](19_program_tfnis.md) opisuje przebieg. [Instalacja Windows](23_windows.md) obejmuje tryb festiwalowy.

## Start na stanowisku

Uruchom TFNIS.cmd z rozpakowanego pakietu Windows albo wpisz w katalogu repozytorium

```bash
python -m host.studio --festival
```

Aplikacja otwiera zakładkę TFNiS w pełnym ekranie. Pokaz nie wymaga kamery, modelu MediaPipe, portu USB ani połączenia z internetem. Poczekaj na trzy naprzemienne warstwy po trzy klocki. Pełny cykl to około 102 s ruchu plus przerwy i czas renderowania. W razie ostrzeżenia pętla nie startuje ponownie. STOP przerywa pokaz i przywraca poprzednią listę obiektów. Esc opuszcza pełny ekran. F11 przełącza go ponownie. W zwykłym Studio wybierz TFNiS i Demo 3 × 3.

Przed wydarzeniem sprawdź co najmniej dwa pełne cykle na docelowym laptopie, STOP, powrót do symulatora, zasilanie i wyświetlanie na projektorze. Przy problemach z kamerą wróć do pokazu offline. Aby sprawdzić geometrię bez okna, wykonaj

```bash
python -m tools.check_tower --png wieza.png
```

Kontrola próbuje trasę co maksymalnie 3° na oś. Sprawdza płytę, pozycje końcowe, model ramienia oraz przecięcia z klockami. Zapis PNG nadpisuje wskazany plik. Próbki nie wykluczają kolizji między nimi.

## 21. Gesty

W USB zaznacz **Gesty TFNiS** przed uruchomieniem podglądu kamery. Wymagany jest model hand_landmarker.task. Funkcja jest wyłączona przy połączeniu z Uno i kalibracji. Przytrzymaj gest przez co najmniej 0,55 s. Przerwa powyżej 0,25 s przerywa potwierdzanie.

| Gest | Działanie w podglądzie |
|---|---|
| V z palca wskazującego i środkowego | Przełącza tryb precyzyjny XY. |
| Zetknięcie kciuka i wskazującego, trzy pozostałe wyprostowane | Włącza sterowanie rozwarciem przez odległość palców. Zegnij trzy pozostałe palce, aby wyjść. |
| Kciuk w górę, pozostałe palce zgięte | Dodaje bieżące kąty do listy Programu z czasem 1,5 s. Zakończ podgląd, aby zapisać JSON. |
| Dwie otwarte dłonie | Wstrzymuje model. Wznów przyciskiem z jedną widoczną dłonią. |

Gesty specjalne są heurystyczne. Nie zastępują fizycznego zatrzymania napędu.

## 22. Rozpoznawanie klocków

Użyj zdjęcia z góry lub pojedynczej klatki z kamery wybranej w USB. Zakończ wcześniej aktywny podgląd. Przygotuj ciemne jednolite tło i osobne jasne klocki 75 × 25 mm. Algorytm szuka jasnych prostokątów. Podobny przedmiot może zostać zaklasyfikowany jako klocek. Cienie, stykające się elementy i częściowo widoczne klocki utrudniają pomiar.

Pole odniesienia ma szerokość 240 mm i wysokość 300 mm. Współrzędne wirtualne narożników względem osi obrotu podstawy w mm

| Kliknięcie | X | Y |
|---|---:|---:|
| Lewy górny | 30 | 150 |
| Prawy górny | 420 | 150 |
| Prawy dolny | 420 | −150 |
| Lewy dolny | 30 | −150 |

Po czwartym kliknięciu Studio prostuje obraz i numeruje wyniki. Sprawdź listę X, Y i kąta długiej osi. **Od nowa** powtarza wybór narożników. Kalibracja dotyczy jednej płaszczyzny. Nie kompensuje dystorsji obiektywu i wysokości klocków. To układ odniesienia symulacji, bez automatycznej kalibracji fizycznego ramienia.

## 23–24. Układanie i ograniczenia

**Ułóż wykryte** symuluje przenoszenie od 1 do 9 rozpoznanych klocków w kolejności rosnącego Y. Umieszczaj obiekty w zasięgu, z dala od podstawy i docelowej wieży przy X ≈ 115 mm, Y ≈ 115 mm. Niewykonalna pozycja kończy planowanie z komunikatem. Program ostrzega o kolizjach w widocznych klatkach. Nie wyszukuje objazdów.

Demo używa wirtualnego podajnika. Chwyt za czoła, obrót osi chwytaka i ruch końcówki są obliczane dla kolejnych pozycji. Aby szczęki ominęły sąsiednie klocki, symulacja zwalnia klocek 16 mm nad miejscem odkładania. Skutki sprawdza [symulacja puszczenia](69_stabilnosc_wiezy.md). Model oblicza podparcie z rzutów ułożonych klocków i symuluje pionowe odbicie. Po odłożeniu sprawdza margines stabilności zgodnie z dokumentem 16. Nie rozwiązuje dynamiki przewracania całej wieży. Wynik pokazuje realizację planu w modelu. Nie potwierdza stabilności fizycznej konstrukcji.

Automatyczne układanie jest wyłącznie symulacją. Program nie przesyła tej trajektorii do Arduino. Fizyczne próby wymagają osobnego sprawdzenia według instrukcji stanowiska.
