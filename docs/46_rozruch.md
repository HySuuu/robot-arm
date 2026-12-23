# Rozruch sterownika • etapy 259 i 262

Opis faktycznego działania [arm_controller.ino](../firmware/arm_controller/arm_controller.ino) i [arm_logic.h](../firmware/arm_controller/arm_logic.h). Czasy i kąty pochodzą z host/config.yaml.

```mermaid
flowchart TD
    A[Zasilenie USB, przycisk reset lub otwarcie portu] --> B[OE = HIGH, wyjścia PCA9685 wyłączone]
    B --> C{PCA9685 odpowiada?}
    C -- nie --> X[OE = HIGH, komunikat ERR PWM, blokada do resetu]
    C -- tak --> D[50 Hz, wyzerowanie 16 kanałów]
    D --> E[OE = LOW, wyjścia włączone]
    E --> G[Komunikat READY]
    G --> H[Oczekiwanie bez impulsów, kąty i H dostają ERR arm]
    H -- polecenie R --> F[Kanały 0–5 po kolei: impuls pozycji spoczynkowej, odstęp 400 ms]
    F -- S lub 500 ms ciszy --> H2[Zatrzymanie, włączone kanały trzymają]
    H2 -- polecenie R --> F
    F --> J[Ruch do celu z limitem prędkości]
    J --> K{Ramka w ciągu 500 ms?}
    K -- tak --> J
    K -- nie --> H2
```

Dalsze przejścia opisują [stany sterownika](47_stany.md). Błąd zapisu PWM w dowolnym momencie prowadzi do tego samego stanu blokady co brak PCA9685.

## Co z tego wynika

- **Po resecie serwa nie dostają impulsów.** Ramię nie ma siły, może opaść i nie trzyma klocka. Samo otwarcie portu nie uruchamia ruchu.
- **Pierwszy ruch po uzbrojeniu nie ma rampy.** Firmware nie zna położenia wałów. Zakłada spoczynek 90, 75, 110, 90, 90, 90° i wysyła te impulsy po `<R>`. Serwo ustawione inaczej dojeżdża z własną prędkością. Przed uzbrojeniem ustaw i podeprzyj ramię blisko spoczynku.
- **Włączanie serw trwa 2,4 s** (6 × 400 ms) po `<R>`. STOP działa w tym czasie i przerywa włączanie. Cele są przyjmowane, a ruch zaczyna się po ostatnim kanale.
- **Kolejność: USB, potem wyłącznik serw, na końcu uzbrojenie.** Wtedy serwa startują po kolei. Jeśli włączysz zasilanie serw po uzbrojeniu, ruszą jednocześnie i ich prądy się zsumują. Nie zmierzono, czy ten szczyt mieści się w 6 A zacisku Motorino.
- **Reset Uno odcina impulsy.** Otwarcie portu USB zwykle resetuje płytkę. Trzymany klocek może wypaść. Dlatego po utracie portu program czeka na klawisz `s`, zanim otworzy go ponownie.
- **Krok serwisowy włącza tylko wybraną oś.** Pozostałe osie zostają bez impulsów. Podeprzyj je.
- **Po READY firmware czeka na `<R>`.** Zaległe ramki i brak ramek nie uruchamiają ruchu.
- **Cisza w porcie zatrzymuje ramię.** Po 500 ms bez ramek staje ono w miejscu, a serwa trzymają. Do spoczynku wraca tylko wtedy, gdy brakuje celów, ale `<P>` nadal przychodzi.

## Próba resetu USB • etap 262

Status: narzędzie gotowe, próba na Uno do wykonania. Ustala, czy otwarcie portu resetuje ten egzemplarz, ile trwa start i czy po resecie obowiązuje blokada.

1. Odłącz zasilanie 5 V serw i podeprzyj ramię.
2. Wgraj firmware z tej wersji. Zamknij monitor portu i Studio.

```bash
arduino-cli core install arduino:avr
arduino-cli lib install "Adafruit PWM Servo Driver Library"
arduino-cli compile -b arduino:avr:uno firmware/arm_controller
arduino-cli upload -b arduino:avr:uno -p COM3 firmware/arm_controller
python -m tools.check_reset --port COM3 --out reset.json --servos-unpowered
```

Program nie wysyła `<R>`, `<H>` ani kroków. Otwiera port dwa razy, wysyła impuls DTR, mierzy czas do READY i sprawdza odpowiedzi `JOG STOP`, `ERR arm` oraz `ERR session`. Wynik NIEZGODNE oznacza stary firmware albo błąd, który trzeba wyjaśnić przed podaniem zasilania. POS podaje kąty obliczone, więc próba nie potwierdza położenia wałów.

Ten opis nie zastępuje prób na zabezpieczonym stanowisku bez obciążenia.
