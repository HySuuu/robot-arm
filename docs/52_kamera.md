# Wydajność i utrata kamery • etapy 293–300

Dotyczy Studio 3 → Wizja oraz sterowania z kamery w `host.main`. Zachowanie sprawdzono na atrapach kamery. Próby z prawdziwą kamerą i Windows są opisane na końcu.

## Tryb kamery

Sterownik może przyjąć ustawienie i go nie zastosować. Dlatego program odczytuje tryb po pierwszej klatce i pokazuje go pod informacją o korekcji obiektywu, np. `640×480 • 30 FPS • MJPG • DSHOW`. Jeśli wartości różnią się od config.yaml, dopisuje je po słowie „odrzucone”. Brak bufora 1 klatki nie przerywa pracy, ale może zwiększyć opóźnienie. FPS w tym wierszu podaje sterownik, nie pomiar.

## Utrata obrazu

| Sytuacja | Działanie |
| --- | --- |
| Brak nowej klatki przez 1 s | wykryte klocki znikają, planowanie jest zablokowane |
| Ta sama klatka przez 1 s | „Zamrożony obraz”, planowanie zablokowane. W `host.main` program wysyła STOP |
| Obraz wraca do 15 s, np. po uśpieniu | kamera otwiera się ponownie bez restartu, a pomiar podstawy i pozycja kamery są kasowane |
| Obraz nie wraca przez 15 s | kamera zostaje wyłączona, można włączyć ją ponownie |
| Przerwa podczas kalibracji lub planowania | wynik jest odrzucany |

Obraz z matrycy ma szum, więc dwie kolejne klatki nie są identyczne. Wyjątkiem może być zasłonięty obiektyw. Program traktuje go wtedy jak zamrożony obraz.

## Opóźnienie

Okno mierzy czas od odczytu klatki do końca jej rysowania. Po zatrzymaniu kamery wybierz **Zapisz opóźnienia…**. Plik CSV ma do 5000 ostatnich klatek. Raport podaje p50, p95, maksimum i liczbę próbek:

```bash
python -m studio3.latency opoznienia.csv
python -m studio3.latency opoznienia.csv --plot opoznienia.png
```

Wykres wymaga matplotlib. Pomiar nie obejmuje naświetlania, przesyłania klatki przez USB ani monitora. Całe opóźnienie zmierz osobno: wyświetl na ekranie stoper z milisekundami, skieruj na niego kamerę i sfotografuj telefonem stoper razem z podglądem. Różnica wskazań to całe opóźnienie. Powtórz 10 razy.

## Próby do wykonania

1. **Sterowniki, Windows.** Zamknij programy używające kamery i uruchom `python -m tools.compare_cameras --json kamera.json`. Narzędzie porównuje DirectShow i MSMF: tryb, zmierzone FPS, odstępy między klatkami i czas do pierwszej klatki. Nie łączy się z Uno. Program nadal używa DirectShow, a zmiana wymaga wyniku tej próby.
2. **Opóźnienie.** Włącz kamerę na minutę, zapisz CSV i wykonaj 10 zdjęć stopera.
3. **Uśpienie, Windows.** Włącz kamerę w Wizji, uśpij komputer na minutę i wybudź go. Obraz powinien wrócić w ciągu 15 s, a pomiar podstawy zniknąć. Ramię ma być odłączone.
