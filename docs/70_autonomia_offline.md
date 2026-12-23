# Autonomia offline • etapy 445–452

Program potrafi w symulacji sam ułożyć wieżę, sprawdzać każdy krok i reagować na awarie. **Nie steruje prawdziwym ramieniem.** Moduł `studio3/autonomy.py` odrzuca każdy świat, który nie jest oznaczony jako symulowany, i nie zna portu szeregowego.

## Przebieg jednego klocka

| Faza | Warunek przejścia dalej |
|---|---|
| Obserwacja | 3 świeże klatki, scena bez zmian, wieża na miejscu |
| Dojazd | Niski nacisk FSR przy otwartych szczękach |
| Chwyt | 3 kolejne odczyty FSR powyżej progu |
| Podniesienie | Nacisk trwa, a klocek zniknął z miejsca pobrania |
| Transport | Nacisk trwa przez cały ruch |
| Otwarcie | Nacisk spadł |
| Wycofanie | Ruch zakończony, nowa klatka |
| Sprawdzenie | Klocek w celu: do 3 mm w osi X i Y oraz do 3° |

Obraz i nacisk sprzed początku fazy nie liczą się. Powtórzona klatka także nie. Brak obserwacji zatrzymuje pracę, nigdy nie jest uznany za sukces.

## Błędy

- **Nie wiadomo, co się stało:** brak obrazu, zasłonięty klocek, brak odczytu FSR, czujnik nie reaguje. Program zatrzymuje się i niczego nie ponawia.
- **Wiadomo, że się nie udało:** pusty chwyt, zgubiony klocek, klocek w szczękach, zła pozycja, ruszona wieża, zmieniona scena.

Ponowić można tylko pusty chwyt i zgubiony klocek, najwyżej 2 próby na klocek i 6 nieudanych w zadaniu. Licznik idzie za klockiem także po zmianie numeru. Gdy nacisk zanika, ale klocka nie widać na stole, szczęki zostają zamknięte, bo klocek może nadal w nich być.

## Wznawianie

Po każdej fazie zapisuje się plik JSON z zajętymi polami, licznikami prób, luźnymi klockami i powodem zatrzymania. Wznowienie wymaga nowego obrazu oraz potwierdzenia przez człowieka, że pola się zgadzają. Jeśli klocek mógł zostać w szczękach, trzeba też potwierdzić, że są puste. Limit prób nie zeruje się.

## Próby awarii

```bash
python -m tools.autonomy_trials raport
python -m tools.autonomy_trials raport --random 4000 --seed 11
```

Polecenie wstrzykuje 16 rodzajów awarii w każdej fazie, raz i bez końca, a potem losowe zestawy do trzech awarii. Raport programu porównuje z prawdziwym stanem symulowanego stołu. W próbie z 4000 losowych zestawów ukończono 1562 wieże, 2438 zadań zatrzymano i ani jeden raport nie był fałszywy. Niezgodność kończy polecenie kodem 1.

Dodatkowe testy podają regułom nacisk i położenie z PyBullet. Czujnik FSR jest tam przeliczony założonym współczynnikiem.

## Czego brakuje do pracy na sprzęcie

- **Firmware nie wysyła odczytów FSR do komputera.** Używa ich tylko sam przy zamykaniu. Bez rozszerzenia protokołu komputer nie potwierdzi chwytu ani zgubienia klocka.
- Jeden FSR nie rozróżnia zaciśnięcia na klocku i na sobie samych szczęk. Dlatego chwyt potwierdza też obraz.
- Zwykła kamera nie mierzy wysokości. Klocek oparty na krawędzi sąsiada może wyglądać z góry poprawnie. Test z PyBullet pokazuje taki przypadek.
- Zwykłe serwa nie zgłaszają swojego położenia, więc wykonanie ruchu potwierdza dopiero obraz.
- Progi czasu, położenia i liczby prób są założeniami.
