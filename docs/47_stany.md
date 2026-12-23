# Stany sterownika • etapy 261, 263, 266–268

Opis odpowiada [arm_logic.h](../firmware/arm_controller/arm_logic.h). Przejścia z tabeli sprawdza test na skompilowanym firmware.

```mermaid
stateDiagram-v2
    [*] --> Oczekiwanie: reset, READY
    Oczekiwanie --> Gotowosc: R
    Gotowosc --> Gotowosc: kąty lub H, ruch z limitem prędkości
    Gotowosc --> Stop: S
    Stop --> Gotowosc: R
    Gotowosc --> Powrot: 500 ms bez celu, P nadal przychodzi
    Gotowosc --> Oczekiwanie: 500 ms bez żadnej ramki, zatrzymanie
    Powrot --> Gotowosc: nowy cel, gdy P nadal przychodzi
    Powrot --> Stop: S
    Powrot --> Oczekiwanie: 500 ms bez żadnej ramki, zatrzymanie
    Oczekiwanie --> Zgoda: A
    Stop --> Zgoda: A
    Zgoda --> Krok: J, w ciągu 500 ms
    Zgoda --> Stop: inna ramka lub 500 ms
    Krok --> Stop: koniec kroku, inna ramka lub 500 ms
    Gotowosc --> Awaria: błąd PWM lub I²C
    Awaria --> [*]: tylko reset
    state "Gotowość" as Gotowosc
    state "Powrót do spoczynku" as Powrot
    state "STOP" as Stop
```

Awaria i nowa sesja `<N..>` są możliwe z każdego stanu. Nowa sesja zawsze prowadzi do oczekiwania. Krok serwisowy rozpoczęty z oczekiwania kończy się w oczekiwaniu, więc zwykły ruch nadal wymaga `<R>`.

| Stan | Ramka | Odpowiedź | Stan po ramce |
| --- | --- | --- | --- |
| Oczekiwanie | `<120,75,110,90,90,90>` | `ERR arm` | Oczekiwanie |
| Oczekiwanie | `<H>` | `ERR arm` | Oczekiwanie |
| Oczekiwanie | `<S>` | brak | Oczekiwanie |
| Oczekiwanie | `<J0+>` | `ERR jog` | Oczekiwanie |
| Oczekiwanie | `<R>` | brak | Gotowość |
| Oczekiwanie | `<A>` | `JOG ARMED` | Zgoda |
| Gotowość | `<120,75,110,90,90,90>` | brak | Gotowość |
| Gotowość | `<H>` | brak | Gotowość |
| Gotowość | `<S>` | brak | STOP |
| Gotowość | `<A>` | `ERR cmd` | Gotowość |
| Gotowość | `<N5A3C>` | `SESSION 5A3C` | Oczekiwanie |
| STOP | `<120,75,110,90,90,90>` | brak | STOP |
| STOP | `<H>` | brak | STOP |
| STOP | `<R>` | brak | Gotowość |
| STOP | `<A>` | `JOG ARMED` | Zgoda |
| Zgoda | `<J0+>` | `JOG BUSY` | Krok |
| Zgoda | `<R>` | `ERR service` | STOP |
| Zgoda | `<S>` | brak | STOP |
| Krok | `<120,75,110,90,90,90>` | `ERR service` | STOP |
| Krok | `<S>` | brak | STOP |

`<P>` i `<V>` tylko odczytują stan. STOP zatrzymuje cel w obliczonej pozycji i utrzymuje impulsy PWM. Nie odcina zasilania i nie jest certyfikowanym wyłącznikiem awaryjnym.

## Uzbrojenie

Po READY sterownik odrzuca kąty i `<H>`, także zaległe w buforze, i nie wysyła impulsów do serw. Pierwsze `<R>` włącza kanały po kolei, a ruch zaczyna się po ostatnim, po 2,4 s. STOP i cisza w porcie przerywają włączanie, kolejne `<R>` je dokańcza. Szczegóły opisuje [rozruch](46_rozruch.md).

Program na laptopie po każdym połączeniu wysyła STOP i czeka na operatora:

- w oknie kamery i odtwarzania klawisz `s`,
- w Studio przycisk Wznów,
- przy `--replay --no-gui` opcja `--arm`, bez której program nie otworzy portu.

Stary firmware z nowym programem także czeka, bo dostaje STOP zaraz po READY. Stary program z nowym firmware wyświetla `ERR arm`. Naciśnij wtedy dwa razy `s`.

## Utrata łączności

Brak dłoni w kadrze i utrata USB wyglądały dotąd tak samo. Teraz sterownik rozróżnia je po odpytywaniu `<P>`, które program wysyła 4 razy na sekundę.

| Zdarzenie | Po 500 ms | Dalszy ruch |
| --- | --- | --- |
| Brak celów, `<P>` przychodzi | zatrzymanie, po kolejnym `<P>` powrót do spoczynku, chwytak bez zmian | od razu po nowym celu |
| Cisza w porcie | zatrzymanie w miejscu, także w trakcie powrotu, serwa trzymają | dopiero po `<R>`, wcześniej `ERR arm` |
| Reset lub zanik zasilania Uno | brak impulsów, ramię może opaść | dopiero po `<R>` |

Po `ERR arm` program wysyła STOP i blokuje się do decyzji operatora. Przy `--status-hz 0` brak dłoni przez 500 ms też zatrzymuje ramię i wymaga wznowienia. Powrót czeka na ramkę odebraną po upływie 500 ms, bo wcześniejsze `<P>` nie dowodzi, że USB nadal działa.

Po utracie portu program nie łączy się sam, bo otwarcie portu zwykle resetuje Uno i odcina impulsy. Podeprzyj ramię i naciśnij `s` (w Studio R2 Wznów), a po połączeniu jeszcze raz, żeby uzbroić.

## Sesja i numer polecenia

Po READY program otwiera sesję. Ramki sprzed resetu, powtórzone i uszkodzone nie ruszają ramieniem i nie podtrzymują watchdoga. `<S>` działa zawsze. Format opisuje [protokół](49_protokol.md).

## Awaria PWM lub I²C

Sterownik ustawia OE = HIGH, wysyła `ERR PWM` i do resetu odpowiada tak na każdą ramkę. Ramię traci moment i może opaść. Awarię wykrywa:

- błąd zapisu kanału,
- limit 25 ms na operację I²C, dzięki któremu zwarta linia nie zawiesza programu,
- odczyt preskalera PCA9685 co 500 ms, który wykrywa brak układu i jego samodzielny reset.

Zachowanie sprawdzono na atrapie PCA9685. Próba na prawdziwej magistrali pozostaje do wykonania.
