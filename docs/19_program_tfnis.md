# Studio • etapy 41–44

> **R2** · Do ćwiczeń z własną trasą użyj [eksportu XYZ](21_cel_xyz.md). Pierwsza pozycja pliku określa start, czas sekwencji obejmuje następne wiersze.

## Nauka i edycja trajektorii

1. W Symulatorze ustaw sześć osi. Wybierz **Zapamiętaj pozycję → Program**. Powtórz dla kolejnych ustawień. Czas pochodzi z pola w zakładce Program. Pierwsza pozycja jest startem. Funkcja korzysta z suwaków i wymaga zakończenia sesji USB.
2. W zakładce **Program → Oś czasu** zobaczysz sześć wykresów. Poziomo jest czas jednego cyklu po uwzględnieniu limitów, pionowo zakres każdej osi. Linie łączą klatki. Przeciąganie odtwarza interpolowany ruch. Kliknięcie wybiera najbliższą klatkę. Page Up i Page Down przechodzą do sąsiednich klatek.
3. Zmień czas dojścia i kąty. **Podgląd** wyświetla pozycję. **Wstaw po** lub **Zastąp** aktualizuje roboczą kopię. **Cofnij** odwraca ostatnią zmianę. **Zastosuj** przenosi kopię do listy wspólnej z Pokazem. Anulowanie odrzuca zmiany.
4. W Programie wybierz **Zapisz** i zachowaj JSON. Do zapisu i odtwarzania potrzeba 2–200 pozycji. Odtwarzanie z powtórzeniami również ma limit 200 pozycji. Podgląd podczas przewijania nie sprawdza całej drogi.

## TFNiS • demonstracja bez sprzętu

- Wybierz 1–3 warstwy i **Automat**. Wirtualny podajnik dostarcza 3, 6 albo 9 klocków. Tempo 0,5–2× wpływa na odtwarzanie. Można je zmieniać w trakcie, użyć pauzy i wznowić pokaz.
- Wybierz **Wybieram** i wskaż wolne pole 1–3. Po odłożeniu klocka wybierz następne. Pola odblokowują się na nowej warstwie. Układ obraca się o 90°. Pętla dotyczy tylko automatu.
- Pasek pokazuje postęp. Na końcu pojawia się najmniejszy margines podparcia. Przy ostrzeżeniu modelu, niestabilności lub nieudanym ruchu pokaz zatrzyma się. STOP przywraca wcześniejszą scenę. Escape wyłącza pełny ekran.
- Tryb zdjęcia zachowuje liczbę wykrytych klocków. Przełącznik warstw dotyczy podajnika.

Kontrole są próbkowane. Wynik nie potwierdza bezpieczeństwa fizycznego ruchu. Model dotyczy chwytaka Jenga. Do testu interfejsu na komputerze z pulpitem służy `python -m tools.check_studio`.
