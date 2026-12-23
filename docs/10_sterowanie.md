# Etap 7 | Sterowanie kamerą

> **R2** · Domyślny zakres promienia nadgarstka wynosi 160–310 mm, wysokości 40–240 mm. Po zmianie geometrii powtórz kalibrację i sprawdź przebieg w podglądzie.

Najpierw uruchom podgląd bez USB. Wymagany jest model opisany w models/README.md. Pozycję dłoni oceniaj na obrazie w oknie.

```bash
python -m host.main --dry-run --hand right --calibrate profil.json
```

1. Pokaż wybraną dłoń. Dla lewej użyj `--hand left`. Przy `auto` pokaż tylko jedną dłoń.
2. Przesuń nadgarstek do wygodnego lewego górnego rogu, poczekaj na stabilizację i naciśnij **1**.
3. Przesuń nadgarstek do prawego dolnego rogu i naciśnij **2**. Obszar musi mieć co najmniej 15% szerokości i wysokości obrazu. Po zapisie okno się zamknie. Profil zapamiętuje także dłoń. Podaj nową nazwę dla kolejnej osoby.
4. Sprawdź profil bez sprzętu. Zielony prostokąt wskazuje skalibrowany zakres wejściowy przy domyślnej czułości.

```bash
python -m host.main --dry-run --hand right --profile profil.json --sensitivity 1 --viz-3d
```

**F** przełącza precyzję. Ruch nadgarstka w osiach X i Y ma wtedy 30% zwykłej czułości. Przełączanie zachowuje ostatni punkt docelowy, dlatego po powrocie środek ruchu może być przesunięty. Ponowne uruchomienie przywraca środek profilu. Czułość 0,1–2 dotyczy tylko XY. Chwytak, głębokość i obroty zachowują dotychczasowe mapowanie. LIMIT XY sygnalizuje przycięcie zadanej współrzędnej.

## Ograniczenia

Detektor analizuje do dwóch dłoni. Wymagane są cztery kolejne poprawne klatki z pewnością strony od 0,7. Program pamięta, która dłoń steruje, i nie oddaje ramienia drugiej. Przy dwóch pasujących dłoniach lub skoku nadgarstka powyżej 0,18 albo medianie przesunięć powyżej 0,16 w znormalizowanych współrzędnych obrazu transmisja kątów ustaje. Brak ramek może uruchomić powrót watchdogiem. Po przerwie pozycja jest ustalana ponownie. Strona pozostaje wybrana do końca sesji lub zmiany operatora podczas STOP.

To nie identyfikuje osoby. Inna osoba pokazująca tę samą stronę może zostać wybrana po utracie śledzenia. Przy zmianie operatora naciśnij STOP i zmień [profil lub dłoń](75_gesty.md). Sprawdź poprawność strony w trybie dry-run, zwłaszcza gdy sterownik kamery dodatkowo odbija obraz.

Nagrania zawierają punkty po przeliczeniu XY. Replay nie wymaga profilu. Kalibracja i opcje sterowania kamerą są wyłączone w replay. Przed przejściem na sprzęt przeczytaj docs/08_stanowisko.md.
