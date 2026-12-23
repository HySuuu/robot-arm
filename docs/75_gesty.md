# Sterowanie dłonią • 485–492

Obsługę kamery i kalibrację zakresu opisuje [sterowanie kamerą](10_sterowanie.md). Poniższe zasady dotyczą zakładki **USB** w Studio oraz `python -m host.main`.

Program sprawdzono na nagranej i sztucznie poruszanej dłoni z atrapą kamery i portu. Próba z prawdziwą kamerą, modelem MediaPipe i ramieniem jeszcze się nie odbyła.

## Podgląd i sterowanie

| Tryb | Kąty trafiają do |
|---|---|
| Podgląd | modelu na ekranie |
| `--dry-run` | konsoli jako ramki |
| Połączenie z Uno | ramienia, po wznowieniu i bez STOP |

Pętla kamery wysyła ramki tylko przez `host/runtime/control.py`. Wybór trybu następuje na początku sesji, więc podgląd nie może zacząć sterować w trakcie pracy. STOP w programie nie jest wyłącznikiem awaryjnym.

## Dwie dłonie

Program śledzi obie dłonie w kadrze i pamięta, która steruje. Gdy model pomyli lewą z prawą, pojawia się **ZAMIANA DLONI**, a kąty przestają płynąć. Druga dłoń przejmie sterowanie dopiero wtedy, gdy pierwsza zniknie z kadru na co najmniej `filter.reset_after_lost_s`.

Dwie dłonie tej samej strony zawsze wstrzymują sterowanie. Przy `auto` pokaż na początku jedną dłoń. Program nie rozpoznaje osób.

## Operator i zmiana w przerwie

Kalibracja zapisuje w profilu zakres ruchu i dłoń. Wybór `left` lub `right` w programie ma pierwszeństwo przed profilem. Starsze profile z samym zakresem nadal działają. Starsza wersja programu nie odczyta nowego profilu.

W czasie sesji naciśnij **STOP**, a potem **Zmień profil…** lub **Zmień dłoń**. W oknie OpenCV dłoń zmienia klawisz **d**. Bez STOP program odmawia zmiany. Po niej ramię nadal stoi, dopóki nie naciśniesz **Wznów**.

## Powrót po przerwie

Po zgubieniu dłoni, STOP lub zmianie operatora polecenia dojeżdżają do nowej pozycji najwyżej `filter.recover_deg_s`, domyślnie 60° na sekundę. Przy dłuższych odstępach klatek jeden krok nie przekracza 6°. Po dogonieniu dłoni limit się wyłącza. Ruch po wznowieniu zaczyna się od kątów zadanych przez Uno, a bez świeżego statusu od ostatniej wysłanej ramki. Szczęk limit nie dotyczy. Wartość 0 go wyłącza.

## Martwa strefa

Opcja **Martwa strefa według drżenia dłoni** (`--adaptive-deadband`) mierzy odchylenie standardowe w ostatnich 15 klatkach. Strefa ma trzy odchylenia, nie mniej niż `deadband_deg` i nie więcej niż `max_deadband_deg`. Równy ruch jej nie powiększa. Opcja jest domyślnie wyłączona, bo szersza strefa zwiększa stały błąd położenia.

## Porównanie filtrów

```bash
python -m tools.filter_report
python -m tools.filter_report nagranie.npz --csv raport.csv
```

Pierwsze polecenie używa sygnału o znanym przebiegu: 30 klatek na sekundę z wahaniem, szum 1°, przejazd o 60° w 3 s i w 0,5 s. Filtry są dostrojone do drżenia najwyżej 0,4°, żeby porównywać opóźnienie przy podobnym wygładzeniu.

| Filtr | Drżenie | Opóźnienie, ruch wolny | Opóźnienie, ruch szybki | Największy błąd, ruch szybki |
|---|---:|---:|---:|---:|
| EMA z `config.yaml` | 0,37° | 78 ms | 71 ms | 14,5° |
| EMA dostrojona | 0,35° | 88 ms | 79 ms | 16,0° |
| One Euro z `config.yaml` | 0,27° | 61 ms | 31 ms | 7,1° |
| One Euro dostrojony | 0,34° | 27 ms | 11 ms | 3,5° |
| Kalman z `config.yaml` | 0,50° | 2 ms | 25 ms | 7,0° |
| Kalman dostrojony | 0,35° | 8 ms | 61 ms | 14,1° |

W tym sygnale najlepiej wypada One Euro. Szum prawdziwej dłoni może być inny, dlatego domyślna pozostaje EMA. Nagraj własną dłoń klawiszem **r** i porównaj filtry przed zmianą. Raport z nagrania podaje opóźnienie względem sygnału surowego, bo prawdziwy ruch dłoni nie jest znany.

Filtr wybierasz w polu **Wygładzanie**, opcją `--filter one_euro` lub w `filter.kind`. Pole **Filtr EMA** dotyczy tylko EMA.

## Opóźnienie dłoń–model

```bash
python -m host.main --dry-run --hand right --viz-3d --latency opoznienie.csv
```

Program mierzy czas od odebrania klatki do wykrycia dłoni, obliczenia kątów, wysłania ramki i narysowania modelu. Po sesji podaje medianę i 95. percentyl. W Studio wynik pojawia się po zakończeniu sesji. Opóźnienie samego filtra podaje raport powyżej.

Pomiar nie obejmuje kamery przed oddaniem klatki ani wyświetlania na monitorze. Całość zmierzysz telefonem:

1. Uruchom podgląd modelu 3D i ustaw telefon tak, by widział dłoń oraz ekran.
2. Nagraj w trybie 120 lub 240 klatek na sekundę co najmniej 10 szybkich ruchów dłoni.
3. Policz klatki od początku ruchu dłoni do początku ruchu modelu i podziel przez liczbę klatek na sekundę.
4. Zapisz medianę, model kamery, monitor i wybrany filtr.
