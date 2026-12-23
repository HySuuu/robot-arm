# Debugger programów • 477–484

Otwórz **Programowanie → Edytor graficzny…** i kartę **Debugger**. Próba dotyczy programu z diagramu i działa tylko w symulatorze. Zaczyna się od bieżącej pozycji ramienia.

## Praca krokowa

| Przycisk | Klawisz | Działanie |
|---|---|---|
| Krok | F10 | Jeden blok, także wewnątrz podprogramu |
| Przejdź | Shift+F10 | Cały podprogram jednym krokiem |
| Wyjdź | Shift+F5 | Do końca bieżącego podprogramu |
| Do punktu | F5 | Do punktu przerwania lub końca programu |
| Przerwanie | F9 | Punkt przerwania przed zaznaczonym blokiem |
| Od początku | — | Koniec próby i powrót do pozycji startowej |

Program staje **przed** blokiem z punktem przerwania, w każdym trybie. Blok, który się wykonuje albo czeka na wykonanie, ma pomarańczową ramkę i znak ▶, a punkt przerwania znak ■. Punkty przerwania nie zapisują się w projekcie.

Esc zatrzymuje ruch. Obliczona instrukcja pozostaje wykonana, więc następne polecenie ustawia model od razu w pozycji po niej. Ruch odrzucony przez kontrolę kolizji cofa próbę przed to polecenie.

Zmiana programu, czujników, nagrań, narzędzia lub ustawień próby kończy ją. Samo przesunięcie bloku na diagramie jej nie przerywa.

## Podgląd

Karta **Zmienne** pod diagramem pokazuje zmienne każdego wywołania, liczniki pętli, wartości, których użyje następny blok, i wynik warunku. Karta **Ślad** zawiera wykonane instrukcje. Kliknięcie wiersza pokazuje blok.

## Stan próby

**Zapisz stan** zapamiętuje miejsce w programie, zmienne, liczniki, kąty i klocki. **Przywróć stan** wraca do tej chwili dowolną liczbę razy. Stany żyją do końca próby lub zamknięcia edytora, najwyżej 50.

## Fizyka klocków

Po zaznaczeniu tej opcji klocki Jenga ze sceny można chwytać, podnosić i potrącać. `@klocek` ma wtedy wartość 1, gdy obie szczęki dotykają tego samego klocka. Opcja wymaga PyBullet i chwytaka Jenga.

- Dłoń idzie dokładnie po zadanych kątach. Ramię się nie ugina, a serwa nie mają opóźnień.
- Siła szczęk, okładzina z gumy i tarcie to założenia z [prób chwytu](64_fizyka.md). Masa klocka wynika z gęstości, przy której klocek 75 × 25 × 15 mm waży 18 g.
- `@nacisk` nadal pochodzi z tabeli, bo czujnik FSR nie jest skalibrowany.
- Klocki nie poruszają się w widoku 3D. Ich położenie podaje karta Zmienne.
- Kontrola trasy pomija klocki Jenga, bo ich kontakt liczy fizyka. Pozostałe obiekty, blat i samo ramię sprawdza jak zwykle.

## Zapis i porównanie

W menu **Przebieg**:

- **Zapisz ślad JSONL** tworzy plik z danymi próby i jednym wierszem na instrukcję.
- **Zapisz ślad CSV** tworzy tabelę dla arkusza.
- **Porównaj z plikiem** wskazuje pierwszą różnicę między bieżącym śladem a zapisem: blok, zmienną, czas, oś lub klocek.
- **Powtórz przebieg z pliku** wykonuje program z pliku od początku, bez ruchu w oknie, i porównuje wynik.

Plik JSONL zawiera program, pozycję startową, użyte nagrania, czujniki, szum, ziarno i klocki. Nie zawiera konfiguracji ramienia ani narzędzia, więc ich zmiana może dać różnicę.

Fizyka ma stały krok 4 ms. Szum zależy od ziarna, czujnika i chwili. Na tym samym komputerze powtórzony i przywrócony przebieg był identyczny co do bitu. Porównanie dopuszcza 0,5 mm i 0,5° dla klocków, bo inny system lub wersja PyBullet mogą liczyć nieco inaczej. Dla kątów i zmiennych próg to 0,000001.

```
python -m pytest studio3/test_debugger.py studio3/test_flow_ui.py studio3/test_flow_world.py
```
