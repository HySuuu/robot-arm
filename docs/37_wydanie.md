# Studio 3.8 • uruchamianie wydania przenośnego

## 181–184 • zawartość i uruchamianie

181. W GitHub Actions wybierz Studio 3 → Studio3-Windows. Wypakuj artefakt do pustego katalogu. Zawiera archiwum Studio3 w wersji wskazanej na ekranie startowym, sumę SHA-256 oraz raport z testu wydania.
182. Rozpakuj wewnętrzny ZIP do nowego folderu. Zachowaj cały katalog Studio3 razem z _internal. Uruchom Studio3.exe. Aplikacja nie wymaga osobnego Pythona. PyBullet i MediaPipe są pominięte w tym wydaniu.
183. TRYB-CPU.cmd wybiera renderer CPU. POKAZ.cmd otwiera pełny ekran i rozpoczyna sortowanie kolorów. Esc wraca do Studio. Pierwsze planowanie może zająć chwilę.
184. W docs znajdziesz [opis pokazu](35_pokaz.md), [kalibrację kamery](33_platforma.md), [instrukcję serwisową](34_sprzet.md) i [dokumentację płyty](36_plyta.md). Pliki wykonawcze są w hardware/production. Szkic firmware/arm_controller wymaga osobnego wgrania. Start aplikacji nie otwiera portu USB.

## 185–188 • weryfikacja

185. Przed rozpakowaniem wewnętrznego ZIP uruchom w PowerShell w katalogu artefaktu polecenia

```powershell
$z = Get-Item .\Studio3-3.15.0.zip
$expected = (Get-Content ($z.FullName + '.sha256') -Raw).Trim()
if ((Get-FileHash $z.FullName -Algorithm SHA256).Hash -ne $expected) { throw 'Uszkodzone archiwum' }
```

186. SPRAWDZ.cmd porównuje zawartość wydania z manifest.json. Dodatkowe pliki użytkownika są pomijane. W razie błędu rozpakuj oryginalną paczkę do nowego folderu. Jeśli program nie startuje, sprawdź najpierw sam ZIP. Sumy pomagają wykryć uszkodzenia. Nie zastępują podpisu wydawcy.
187. Budowanie przez `python -m tools.build_studio3` obejmuje próbę uruchomienia z rozpakowanego ZIP, zapis i odczyt projektu oraz rozpoznanie obrazu testowego bez kamery.
188. Raport JSON obok ZIP podaje wersję, commit, czas budowy, system, liczbę sprawdzonych plików i wynik kontroli. Test działa w trybie CPU bez fizycznego robota. Nie sprawdza działania sterownika graficznego ani mechaniki.

## 494–496 • wersja, kontrola i instalacja

Numer wersji i początek commita są w tytule okna i na ekranie startowym. Plus po commicie oznacza zmiany, których w nim nie ma. Pełne dane otwiera Pomoc → O programie, przycisk Kopiuj przenosi je do schowka. Kopia źródeł bez katalogu .git pokazuje „bez commita”.

`python -m tools.release_gate` porównuje BOM, kosztorys i kartę kompletacji z arkuszem R7, sprawdza dokumenty, pliki STL i nagłówek firmware. Obie budowy EXE uruchamiają go na początku i przerywają pracę przy każdej niezgodności.

Po budowie program startuje z rozpakowanego ZIP w katalogu ze spacją i polskimi znakami, bez Pythona w PATH. GitHub Actions powtarza próbę na drugiej maszynie w zadaniu windows-install. Ta maszyna ma już biblioteki systemowe, dlatego przed pokazem wykonaj próbę na zwykłym komputerze lub w Windows Sandbox:

1. Włącz Windows Sandbox w funkcjach systemu. Wymaga Windows Pro lub Enterprise.
2. Skopiuj ZIP do okna Sandbox i rozpakuj.
3. Uruchom SPRAWDZ.cmd, potem Studio3.exe i TRYB-CPU.cmd.
4. Sprawdź w Pomoc → O programie, czy commit zgadza się z wydaniem.
5. Zapisz projekt, zamknij program i otwórz projekt ponownie.

Windows może ostrzec przed nieznanym wydawcą, bo pakiet nie ma podpisu cyfrowego. Sprawdź wtedy sumę SHA-256.

## 497 • długa sesja

```bash
python -m pip install -r requirements-studio3-dev.txt
python -m tools.long_session raport --minutes 60
```

Program sam obsługuje okno Studio: odtwarza nagranie, zmienia motyw, zapisuje i wczytuje projekt oraz otwiera analizy. Co 5 sekund zapisuje pamięć, procesor, wątki, uchwyty i najdłuższą przerwę w pracy okna. Pierwsza ćwiartka sesji służy na rozgrzanie i nie liczy się do trendu. Kod wyjścia 1 oznacza błąd, przybywające uchwyty albo wzrost pamięci ponad `--limit`, domyślnie 30 MB na godzinę. Port USB pozostaje zamknięty.
