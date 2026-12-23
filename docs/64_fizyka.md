# Fizyka chwytu i serw • etapy 397–404

Próby działają offline w PyBullet i nie sterują ramieniem. Tarcie, sztywność okładzin, moment chwytaka i parametry serwa są założeniami do czasu pomiaru.

## Chwyt ze stołu

Wybierz Fizyka → Chwyt • ze stołu. Klocek leży na stole, a szczęki zamykają się z rozwarcia 37 mm. Potem ramię unosi go o 60 mm, rozpędza i hamuje.

Siła wynika z momentu na zębatce i kontaktu. Moment 1,8 N·cm daje 0,6 N na szczękę, tak jak w poprzednich próbach. Model pomija tarcie listew, więc prawdziwy nacisk będzie mniejszy. Gdy zadane rozwarcie jest większe od klocka, nacisku nie ma i klocek zostaje na stole.

Poślizg to przesunięcie klocka wzdłuż szczęk o ponad 1 mm. Wynik podaje czas i fazę jego początku. Utrata oznacza brak kontaktu z co najmniej jedną szczęką.

Dla klocka 18 g i gumy granica utrzymania w spoczynku to około 0,15 N na szczękę. Przy 0,6 N poślizg zaczyna się w modelu powyżej około 38 m/s². Obie granice zgadzają się ze wzorem 2μN = m√(g² + a²).

## Materiały

Tarcie pary jest iloczynem udziałów obu powierzchni, tak jak liczy PyBullet. Wartości są w `host/simulation/materials.py`.

| Okładzina | Tarcie z drewnem | Sztywność |
|---|---:|---:|
| Guma | 0,60 | 20 N/mm |
| Taśma antypoślizgowa | 0,74 | 60 N/mm |
| Wydruk PETG | 0,30 | sztywny |

Kontakt okładziny działa jak sprężyna z tłumikiem. Guma pod naciskiem 0,6 N ugina się w modelu o 0,03 mm.

## Serwo

| Parametr | Znaczenie |
|---|---|
| Opóźnienie | Czas od polecenia do początku ruchu |
| Stała czasowa | Po tym czasie zostaje 37% drogi |
| Martwa strefa | Zmiana polecenia o mniej niż połowę strefy nie wywołuje ruchu |

Te same parametry ma próba Ramię • utrzymanie i ruch. Domyślnie stała czasowa i martwa strefa są tam równe zero.

### Pomiar serwa

Pomiar czeka na zmontowane ramię i musi go wykonać osoba przy robocie, bez ładunku i z małą prędkością.

1. Nagraj ruch osi skokiem o około 20°, powrót i kilka zmian po 1°.
2. Zapisz plik CSV z kolumnami `t_s;zadane_deg;zmierzone_deg`, co najmniej 50 próbek na sekundę.
3. Uruchom:

```
python -m tools.servo_response proba.csv --json reakcja.json
```

Program dopasowuje trzy parametry i podaje błąd. Na sztucznych danych z szumem 0,1° odtwarza czasy z dokładnością 12 ms, a strefę 0,3°.

## Losowanie tolerancji

```
python -m tools.grasp_trials raport --count 200 --torque 0.6
python -m tools.grasp_trials raport --repeat 17
```

Potrzebny jest Python 3.11 z PyBullet. Każda próba losuje masę, szerokość i położenie klocka, moment, tarcie, sztywność oraz parametry serwa. `proby.csv` zawiera komplet danych, a `--repeat` odtwarza wybraną próbę.

| 200 prób, ziarno 0 | Utrzymane |
|---|---:|
| Moment 1,8 N·cm, 4 m/s² | 200 |
| Moment 0,6 N·cm, 4 m/s² | 162 |
| Moment 1,8 N·cm, 30 m/s² | 165 |

O wyniku decydują głównie moment i tarcie okładziny. Skuteczność opisuje model z założonym rozrzutem, a nie prawdziwy chwytak.

## Porównanie z nagraniem

Narzędzie jest gotowe, ale prototypu jeszcze nie nagrano. Test używa nagrania narysowanego przez program.

1. Wydrukuj 5 znaczników ArUco ze słownika 4×4 (50). Cztery umieść w płaszczyźnie ruchu i zmierz położenie ich środków. Piąty przyklej do chwytaka w tej samej płaszczyźnie.
2. Ustaw kamerę na statywie, najlepiej prostopadle do płaszczyzny.
3. Opisz znaczniki w pliku JSON. Przykład podaje `python -m tools.compare_video --help`.
4. Wyeksportuj próbki ruchu z menu Ruch i uruchom:

```
python -m tools.compare_video nagranie.mp4 ruch.csv znaczniki.json raport --plane yz
```

Raport podaje błąd średniokwadratowy, 95. percentyl, największą różnicę i różnicę po ruchu. Program sam dopasowuje początek ruchu, więc nie mierzy opóźnienia startu. Znacznik poza płaszczyzną odniesienia i zniekształcenie obiektywu powiększają błąd.
