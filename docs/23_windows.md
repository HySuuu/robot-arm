# Studio R2 na Windows • etap 60

## A. Start z archiwum źródłowego robot-arm-60.zip

1. Rozpakuj cały katalog do własnego folderu, np. Dokumenty. Nie uruchamiaj skryptu wewnątrz ZIP. Użyj nowego katalogu dla każdej wersji.
2. Zainstaluj Python 3.12 x64 z Tk i launcherem py. W terminalu w katalogu z STUDIO.cmd sprawdź `py -3.12 -m tkinter`. Zamknij okno testowe.
3. Kliknij dwukrotnie **STUDIO.cmd**. Pierwsze uruchomienie wymaga internetu. Skrypt tworzy lokalne środowisko .venv-studio i instaluje requirements.txt. Następne uruchomienia korzystają z tego środowiska.
4. W PowerShell tryb pokazowy otwiera polecenie `.\STUDIO.cmd --festival`. W przypadku przerwanej instalacji uruchom skrypt ponownie. Jeśli brakuje launchera, napraw instalację Pythona.

## B. Paczka z RobotArm.exe

Wybierz ten wariant po uzyskaniu zbudowanego wydania. Nie wymaga instalacji Pythona. Z artefaktu Studio-Windows wypakuj obok siebie RobotArm-Windows.zip i RobotArm-Windows.sha256. W ich katalogu wykonaj w PowerShell kolejno

```powershell
$expected = (Get-Content .\RobotArm-Windows.sha256 -Raw).Trim()
if ((Get-FileHash .\RobotArm-Windows.zip -Algorithm SHA256).Hash -ne $expected) { throw "Niezgodna suma ZIP" }
```

W razie błędu przerwij i pobierz paczkę ponownie. Przy zgodnym wyniku rozpakuj ZIP do nowego folderu. Otwórz folder RobotArm i uruchom RobotArm.exe. Zachowaj _internal, docs i models obok programu. TFNIS.cmd otwiera pokaz. Jeśli aplikacja nie startuje, rozpakuj ponownie komplet i sprawdź działanie testu w PowerShell z katalogu RobotArm.

```powershell
$p = Start-Process .\RobotArm.exe -ArgumentList '--check' -PassThru -Wait
$p.ExitCode
```

Kod 0 oznacza zaliczony test okna. Test nie otwiera kamery ani USB.

## Pierwsza próba i aktualizacja

Zacznij bez podłączania robota. Wybierz Cel XYZ, pozostaw 180, 0, 60 mm i −90°. Kliknij Sprawdź, następnie Symuluj i STOP. Sprawdź także Sortuj → Demo. Kamera jest opcjonalna. Pobierz hand_landmarker.task według models/README.md do folderu models obok EXE lub STUDIO.cmd. Do prób sprzętowych przejdź dopiero po wykonaniu procedur 08, 16 i 18.

Przed aktualizacją zachowaj własne sceny, nagrania, programy i profile poza folderem aplikacji. Nie kopiuj starego _internal ani środowiska Pythona. Po zamknięciu programu odinstalowanie polega na usunięciu jego katalogu po zabezpieczeniu danych.

## Budowa paczki EXE ze źródeł

Na Windows x64 z Pythonem 3.12, w katalogu źródeł uruchom `.\STUDIO.cmd build`. Potrzebne są internet i pulpit. Skrypt instaluje narzędzia, sprawdza zależności, audyt, nagłówki i pytest, buduje pakiet PyInstaller, rozpakowuje ZIP do katalogu ze spacją i polskim znakiem i uruchamia EXE z --check. Dopiero po sukcesie zastępuje ZIP i sumę w katalogu głównym. Po nieudanej budowie wcześniejsze pliki mogą tam pozostać.

Alternatywnie po umieszczeniu zmian w repozytorium wybierz Actions → Studio Windows → Run workflow. Pobierz artefakt Studio-Windows z udanego przebiegu. Przed pokazem powtórz próbę na docelowym komputerze.
