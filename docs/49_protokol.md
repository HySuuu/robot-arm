# Protokół 2 • etapy 269–276

115200 8N1, jedna ramka `<...>` na polecenie, odpowiedzi w osobnych wierszach. Dotychczasowe ramki bez numerów nadal działają.

## Wersja i funkcje

Przed READY oraz po `<I>` sterownik wysyła `PROTO 2 01BF`: wersję i szesnastkową maskę funkcji. READY pozostaje osobnym wierszem, dlatego starszy program też go rozpozna. Brak PROTO przed READY oznacza protokół 1.

| Bit | Nazwa | Znaczenie |
| --- | --- | --- |
| 0001 | ARMING | ruch po starcie wymaga `<R>` |
| 0002 | SESSION | sesja, numer polecenia i suma kontrolna |
| 0004 | ACK | numer żądania w odpowiedzi |
| 0008 | PRECISE | ramki Q w setnych stopnia |
| 0010 | JOG | kroki serwisowe `<A>` i `<J..>` |
| 0020 | FAULT_LATCH | `ERR PWM` na każdą ramkę do resetu |
| 0040 | MEASURED | zarezerwowany dla czujnika na wale, nieużywany |
| 0080 | PULSES_ON_ARM | po resecie serwa bez impulsów do pierwszego `<R>` |
| 0100 | HOLD_ON_LOSS | po utracie łączności zatrzymanie w miejscu |

Nową funkcję dopisz jako kolejny bit. Wersję zwiększ tylko wtedy, gdy starszy program nie może bezpiecznie sterować.

## Sesja, numer i potwierdzenie

```text
program  <N5A3C>                  sterownik  SESSION 5A3C
program  <@5A3C0001:R*ADFB>       sterownik  ACK #0001
program  <@5A3C0002:120,75,110,90,90,90*5D71>
                                  sterownik  ACK #0002
```

- Sesja to losowa liczba 1–FFFF, inna przy każdym READY. Dziennik dodaje dłuższy identyfikator każdego otwarcia portu.
- Numer rośnie o 1 i po FFFF wraca do 0000. Suma to CRC-16/CCITT-FALSE znaków między `<` i `*`.
- Każda ramka z poprawnym numerem i sumą dostaje jedną odpowiedź z tym numerem: `ACK`, `POS`, `JOG` albo `ERR`.
- ACK oznacza przyjęcie polecenia, nie osiągnięcie pozycji.
- STOP idzie dwa razy: krótkie `<S>` działa w każdym stanie, a ramka z numerem daje potwierdzenie. Bez potwierdzenia przez 0,5 s program ponawia STOP.

| Odpowiedź | Przyczyna |
| --- | --- |
| `ERR stale` | numer już użyty lub starszy |
| `ERR session` | obca sesja albo ramka bez numeru w otwartej sesji |
| `ERR crc` | uszkodzona ramka |
| `ERR arm` | brak uzbrojenia |
| `ERR stop` | sterownik jest w STOP |

Po `ERR arm`, `ERR stop` i `ERR session` program blokuje ruch do decyzji operatora. Sesja i suma chronią przed zaległą lub uszkodzoną ramką, nie przed celowym podszyciem się. Odpowiedzi sterownika nie mają sumy kontrolnej.

## Pozycja zadana i zmierzona

| Pole | Źródło |
| --- | --- |
| Cel | program na laptopie |
| Zadane Uno (`commanded`) | POS, kąt po limicie prędkości wysłany do serw |
| Zmierzone (`measured`) | brak czujnika na wałach, zawsze puste |

Eksport CSV w Studio R2 używa teraz kolumn `uno_zadane_deg_0…5` zamiast `pos_deg_0…5`.

## Zgodność

| Program | Firmware | Działanie |
| --- | --- | --- |
| nowy | protokół 1 | ramki bez numerów, po połączeniu STOP i ręczne uzbrojenie |
| starszy | protokół 2 | odczyt działa, ruch po dwukrotnym `s` |
| nowy | protokół 3 lub wyższy | tylko odczyt i STOP, panel serwisowy odmawia połączenia |
| nowy | protokół 2 bez odpowiedzi SESSION | ruch zablokowany |

Numerowanie wyłącza `serial.numbered_commands: false`. Panel serwisowy odczytuje wersję i funkcje, ale kroki wysyła bez numerów i zatwierdza każdy osobno.

## Dziennik komunikacji

```bash
python -m host.main --port COM3 --serial-log usb.jsonl
```

Każdy wiersz to JSON z czasem, identyfikatorem połączenia i zdarzeniem: `otwarcie`, `gotowy`, `reset`, `timeout`, `utrata`, `zamkniecie`, `tx` lub `rx`. Przy 5 MB plik przechodzi do `usb.jsonl.1`, a poprzednia kopia jest zastępowana. Błąd zapisu wyłącza dziennik, ale nie sterowanie.
