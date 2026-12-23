# Pomiary elektroniki i chwytaków • etapy 349–364

Żadnego z tych pomiarów jeszcze nie wykonano. Arkusze są puste, a programy tylko liczą i porównują.

## Zanim zaczniesz

- Instalację 230 V, obudowę zasilacza i zabezpieczenie toru 5 V musi najpierw sprawdzić osoba z odpowiednimi kwalifikacjami. Ten dokument dotyczy wyłącznie strony 5 V.
- Miernik lub bocznik włączaj w obwód przy wyłączonym zasilaniu. Nie mierz prądu po stronie 230 V.
- Podeprzyj ramię przy każdym przepinaniu. Po odcięciu zasilania może opaść.
- Przerwij próbę przy zapachu, dymie, iskrzeniu, spadku poniżej 4,8 V lub szybkim wzroście temperatury. Odłącz zasilanie, nie licz na programowy STOP.

## Elektronika

Wyniki wpisz do [arkusza](pomiary_elektroniki.csv).

1. **Modele.** Przepisz etykiety sześciu serw i zasilacza. Zasilacza nie otwieraj.
2. **Napięcie.** Zmierz na zacisku V+ i GND Motorino oraz na wtykach serw, w spoczynku i w ruchu. Wpisz najmniejszą wartość. Zwykły multimetr nie pokaże krótkich spadków.
3. **Rozruch.** Szczyt trwa milisekundy. Użyj sondy prądowej albo bocznika dobranego do prądu i zapisu co najmniej 1000 próbek na sekundę. Zakres 10 A w multimetrze może nie wystarczyć.
4. **Cykl.** W Studio R2 połącz robota, wyczyść panel Diagnostyka i uruchom rejestrator. Wykonaj na początku trzy wyraźne obroty podstawy z przerwami, potem cały cykl. Zapisz CSV z panelu Diagnostyka i z rejestratora. Panel pamięta 6000 ostatnich próbek.
5. **Temperatura.** Mierz po co najmniej 10 minutach cyklu. Limit wpisz z karty danego elementu. Bez limitu program nie uzna punktu.

Plik rejestratora ma kolumny `czas_s;prad_A;napiecie_V`. Ostatnia jest opcjonalna.

```bash
python -m tools.power_report --prad prad.csv --ruch studio.csv --arkusz moje_pomiary.csv --json ocena.json
```

Program dopasowuje oba zegary przez podobieństwo prądu do prędkości osi i podaje korelację. Poniżej 0,5 przerywa i prosi o `--przesuniecie`. Potem liczy średni, p95 i największy prąd dla postoju, podstawy, ramienia i szczęk. Zakłada równy bieg zegarów, więc nagrania dłuższe niż kilka minut podziel.

## Odbiór zasilania

**Stan: nie dopuszczono.** Zasilanie można dopuścić dopiero po spełnieniu wszystkich punktów.

- [ ] protokół osoby uprawnionej dla strony 230 V, PE i obudowy
- [ ] bezpiecznik toru 5 V dobrany do zacisku Motorino (6 A), przewodów i gniazda
- [ ] zgodne modele serw i zasilacza
- [ ] napięcie na wszystkich punktach co najmniej 4,8 V w ruchu i najwyżej 6 V
- [ ] prąd rozruchu i cyklu poniżej najsłabszego elementu toru
- [ ] temperatury w granicach z kart
- [ ] sprawdzone zachowanie po wyłączeniu zasilania i po odłączeniu USB
- [ ] data, nazwisko i decyzja osoby odbierającej: ____

Komunikat „Komplet pomiarów w podanych limitach” nie jest dopuszczeniem.

## Chwytaki

Ten sam klocek, to samo miejsce i ta sama kolejność prób dla obu chwytaków. Wyniki wpisz do [arkusza](pomiary_chwytaka.csv).

| Pomiar | Jak |
| --- | --- |
| Rozwarcie i histereza | Suwmiarką między szczękami przy tych samych kątach, raz zamykając, raz otwierając. Do każdego kąta dojeżdżaj z jednej strony |
| FSR | Co najmniej 4 znane obciążenia czujnika, np. zważony pojemnik. Odczyt z `python -m tools.diagnostics --port COM3 --samples 25` |
| Siła zatrzymania | 10 zamknięć na siłomierzu lub skalibrowanym FSR |
| Przesunięcie klocka | Położenie klocka z wykrywania w Studio przed i po zamknięciu szczęk, bez podnoszenia |
| Skuteczność | Co najmniej 20 pełnych prób. Udana to chwyt, przeniesienie i odłożenie bez poprawiania |
| Szybkozłącze | 10 razy zdejmij i załóż chwytak, wróć do tej samej pozycji i zmierz X oraz Y końcówki |

```bash
python -m tools.gripper_report moje_pomiary.csv --baza wyniki
```

Program podaje nachylenie i błąd prostej kąt–rozwarcie, histerezę, krzywą FSR, rozrzuty oraz przedział 95% skuteczności. Przy 10 udanych próbach na 10 dolna granica to nadal 72%.

Każdy zapis w folderze `wyniki` dostaje nowy numer, osobno dla chwytaka Jenga i adaptacyjnego. Plik zawiera punkty, wyniki i sumę SHA-256, więc późniejsza zmiana zostanie wykryta. Program nie zmienia konfiguracji. Rozwarcie Jengi porównuje z `config.yaml`, a wartości przenosisz ręcznie po sprawdzeniu.
