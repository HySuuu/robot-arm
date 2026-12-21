# Studio 3.0 • symulator offline

> Ten opis dotyczy wersji 3.0. Zmiany od etapu 109 opisuje [instrukcja Studio 3.1](30_studio31.md).

Z katalogu głównego uruchom STUDIO3.cmd lub zainstaluj requirements-studio3.txt w osobnym środowisku i wywołaj python -m studio3. STUDIO.cmd zachowuje R2 i jego tryby pokazu, diagnostyki, sprzętu i kamery. Nowe okno nie otwiera portu szeregowego.

## 61–68 • audyt statyczny i migracja

W host/studio.py nagłówek, pasek zakładek i suwaki konkurują o szerokość. draw przelicza obraz o stałej proporcji 860/640 według szerokości. Na niskim ekranie wysokość ogranicza widok. W Qt centralny obszar dopasowuje obie osie, panele mają przewijanie, można je odpiąć, zamknąć lub przywrócić w menu Panele. Qt używa jednostek logicznych DPI. Geometria, panele, motyw i sześć ostatnich ścieżek trafiają do QSettings.

Ctrl+H otwiera start, Ctrl+O i Ctrl+S czytają i zapisują pozycję i sekwencję JSON. Dwuklik przywraca wiersz. Ctrl+Z/Y obsługują osie i listę, Esc zatrzymuje odtwarzanie, F11 przełącza ekran, Ctrl+T zmienia motyw. Zapisz zmiany przed wczytaniem kolejnego projektu. Na Windows sprawdź 1366×768 przy 100% oraz 1920×1080 przy 150%, przeniesienie między monitorami i ponowne otwarcie programu.

## Uruchomienie

Pierwszy start STUDIO3.cmd tworzy .venv-qt z Pythonem 3.12 lub 3.11 x64 i pobiera pakiety. Kolejne uruchomienia korzystają z lokalnego środowiska. Aby odświeżyć zależności w PowerShell, wykonaj osobno

```powershell
.\.venv-qt\Scripts\python.exe -m pip install -r requirements-studio3.txt
.\.venv-qt\Scripts\python.exe -m pip check
.\.venv-qt\Scripts\python.exe -m studio3
```

## Praca w Qt

- Start pozwala wrócić do bieżącego projektu. Sterowanie ręczne odsłania panel Osie, edycja odsłania Sekwencję. Panele przeciąga się za nagłówek. W menu Panele można odtworzyć układ fabryczny oraz zmienić czas jednej pozycji od 50 do 5000 ms.
- Przytrzymaj lewy przycisk na modelu i przeciągnij, aby obrócić kamerę. Kółko zmienia zoom STL. W menu Widok możesz zmienić warstwy, wybrać schemat i włączyć IK dla następnego nagrania. Schemat nie pokazuje przeszkód ani ostrzeżeń STL. Bez plików STL program przełącza się na schemat.
- Dodaj pozycję zapisuje kąty sześciu osi na końcu listy. Zaznacz wiersz, aby zmienić kolejność, zastąpić lub usunąć pozycję. Przeciągnięcie suwaka tworzy jeden wpis historii. Limit historii to 120 operacji. Po otwarciu innego projektu historia jest czyszczona.
- JSON Studio 3 przechowuje bieżącą pozycję i listę kątów. Zapisywany jest przez QSaveFile. Pliki R2 z czasami otwieraj przez Symulacja R2. Ich odtwarzanie korzysta z profilu czasowego R2. Przeszkody są tymczasową warstwą widoku i nie wchodzą do JSON Studio 3.
- Kamera na żywo, sterowanie sprzętem, diagnostyka R2, festiwal, sortowanie i pełne edytory scen oraz tras pozostają w STUDIO.cmd. Interfejs Qt działa oddzielnie. Pakiet EXE R2 nadal uruchamia Tkinter.

## Testy Qt w PowerShell

```powershell
.\.venv-qt\Scripts\python.exe -m pip install pytest
.\.venv-qt\Scripts\python.exe -m pytest -q studio3
```

Testy korzystają z lokalnych plików ustawień i platformy offscreen. Obejmują edycję, zapis, błędny plik, odtworzenie układu, pełny ekran, podgląd w trzech rozmiarach, zatrzymanie odtwarzania, anulowanie wyjścia i odtwarzanie R2. Nie sprawdzają sterowników Windows ani fizycznych monitorów.
