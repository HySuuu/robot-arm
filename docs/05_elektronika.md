# Elektronika i połączenia

> **R2** · Kanały sterownika pozostają wspólne z poprzednią wersją. Długości przewodów w tabeli to wcześniejsze szacunki. Zmierz trasę z zapasem dla ruchu obu dłuższych ogniw i szybkozłącza.

Pełny schemat: [schemat_polaczen.pdf](schemat_polaczen.pdf)

![Schemat połączeń](img/schemat_polaczen.png)

## Zasady
- Dwa obwody: Maker Uno zasilany z USB laptopa, serwa z zasilacza 5 V / 4 A przez wyłącznik (stop awaryjny). Wspólna masa – przez Motorino.
- Plus zasilacza przez wyłącznik do zacisku V+ Motorino, minus prosto do GND. Gniazda DC na Motorino nie używamy.
- Motorino zajmuje piny SDA, SCL i D7.
- Kolejność włączania: USB → wyłącznik serw. Wyłączanie odwrotnie.

## Kanały
| Kanał | Przegub | Serwo | Przedłużacz |
| --- | --- | --- | --- |
| 0 | Podstawa | MG946R | – |
| 1 | Bark | LF-20MG | sprawdzić |
| 2 | Łokieć | LF-20MG | ok. 30 cm |
| 3 | Nadgarstek (pochylenie) | MG946R | ok. 40 cm |
| 4 | Obrót chwytaka | MG-90S | ok. 50 cm |
| 5 | Chwytak | MG-90S | ok. 50 cm |

Czujnik nacisku FSR: między 5V a A0 (bez biegunowości), rezystor 10 kΩ między A0 a GND.

Wtyk serwa: brązowy = GND, czerwony = V+, pomarańczowy = sygnał. Wpinać według nadruku na Motorino.

## Pomiary kontrolne
| Punkt | Oczekiwane | Zmierzone |
| --- | --- | --- |
| Zacisk V+ – GND, bez obciążenia | 5,0–5,3 V | |
| j.w., wszystkie serwa w ruchu | ≥ 4,8 V | |
