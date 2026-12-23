# Wizja i automatyzacja w Studio 3.0 • 93–100

Uruchom `STUDIO3.cmd` lub `python -m studio3`. Wybierz **Wizja → Kolory i figury → Demonstracja**. Żółte punkty pokazują miejsca kontaktu szczęk. Tabela zawiera identyfikator, środek XY i wymiary w mm oraz kąt w stopniach. Dla koła kąt nie ma znaczenia.

- Wybierz sortowanie według koloru lub kształtu. Możesz użyć od 1 do 6 figur, najwyżej dwóch na grupę.
- W trybie **Klocki Jenga** wybierz **Demonstracja**, następnie **Ułóż stos**. Od 1 do 3 klocków trafia na X = 160, Y = 95 mm, co 15 mm w pionie.
- **Przenieś do sceny 3D** zastępuje obiekty sceny R2 bez sortowania. Automatyzacja zatrzymuje obraz i sprawdza ruch dla jednej klatki. Jeśli trasa koliduje, zmień rozmieszczenie. Esc przerywa odtwarzanie i przywraca układ początkowy obiektów.

## Kamera i profil

1. Zamocuj kamerę nad stołem. Zamknij podgląd gestów korzystający z tej samej kamery. Wybierz numer i **Włącz kamerę** lub otwórz zdjęcie.
2. Opcjonalnie wybierz **Obiektyw • szachownica**. Wskaż co najmniej 6 różnych zdjęć planszy 10 × 7 pól (9 × 6 narożników wewnętrznych) z różnych kierunków i części kadru. Zachowaj rozdzielczość i ostrość. Program odrzuca kalibrację z błędem RMS ponad 2 px.
3. Po korekcji obiektywu wybierz **Kalibruj matę**. Wskaż kolejno narożniki maty 240 × 300 mm od lewego górnego zgodnie z ruchem wskazówek zegara. W układzie robota odpowiadają im (180, 150), (420, 150), (420, −150), (180, −150) mm. Widok po korekcji ma 2 px/mm.
4. Zapisz profil JSON. Po przesunięciu kamery ponownie skalibruj matę. Sprawdź pomiar na przedmiocie o znanych wymiarach.

## Ograniczenia

Rozsuń obiekty. Stykające się klocki program dzieli tylko wtedy, gdy możliwy jest jeden układ. Niepewny obrys dostaje czerwoną ramkę i blokuje plan do czasu poprawy sceny, a [ocenę detekcji](66_detekcja_klockow.md) liczy osobne narzędzie. Na neutralnym tle używaj czerwonych, zielonych lub niebieskich figur o wymiarach 12–50 mm. Jasne klocki Jenga 75 × 25 mm wymagają ciemnego tła. Śledzenie przewiduje pozycje przez maksymalnie cztery brakujące klatki. Przy zasłonięciu lub przecięciu torów podobnych figur numery mogą się zamienić.

Pomiar zakłada płaszczyznę maty i wysokość 15 mm. Perspektywa wysokich obiektów może zniekształcać wynik. Chwyt w odtwarzaniu jest kinematyczny. Program nie potwierdza siły chwytu ani stabilności stosu w PyBullet i nie wysyła poleceń do serw.
