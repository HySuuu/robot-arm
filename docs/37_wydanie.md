# Studio 3.8 • uruchamianie wydania przenośnego

## 181–184 • zawartość i uruchamianie

181. W GitHub Actions wybierz Studio 3 → Studio3-Windows. Wypakuj artefakt do pustego katalogu. Zawiera archiwum Studio3 w wersji wskazanej na ekranie startowym, sumę SHA-256 oraz raport z testu wydania.
182. Rozpakuj wewnętrzny ZIP do nowego folderu. Zachowaj cały katalog Studio3 razem z _internal. Uruchom Studio3.exe. Aplikacja nie wymaga osobnego Pythona. PyBullet i MediaPipe są pominięte w tym wydaniu.
183. TRYB-CPU.cmd wybiera renderer CPU. POKAZ.cmd otwiera pełny ekran i rozpoczyna sortowanie kolorów. Esc wraca do Studio. Pierwsze planowanie może zająć chwilę.
184. W docs znajdziesz [opis pokazu](35_pokaz.md), [kalibrację kamery](33_platforma.md), [instrukcję serwisową](34_sprzet.md) i [dokumentację płyty](36_plyta.md). Pliki wykonawcze są w hardware/production. Szkic firmware/arm_controller wymaga osobnego wgrania. Start aplikacji nie otwiera portu USB.

## 185–188 • weryfikacja

185. Przed rozpakowaniem wewnętrznego ZIP uruchom w PowerShell w katalogu artefaktu polecenia

```powershell
$z = Get-Item .\Studio3-3.12.0.zip
$expected = (Get-Content ($z.FullName + '.sha256') -Raw).Trim()
if ((Get-FileHash $z.FullName -Algorithm SHA256).Hash -ne $expected) { throw 'Uszkodzone archiwum' }
```

186. SPRAWDZ.cmd porównuje zawartość wydania z manifest.json. Dodatkowe pliki użytkownika są pomijane. W razie błędu rozpakuj oryginalną paczkę do nowego folderu. Jeśli program nie startuje, sprawdź najpierw sam ZIP. Sumy pomagają wykryć uszkodzenia. Nie zastępują podpisu wydawcy.
187. Budowanie przez `python -m tools.build_studio3` obejmuje próbę uruchomienia z rozpakowanego ZIP, zapis i odczyt projektu oraz rozpoznanie obrazu testowego bez kamery.
188. Raport JSON obok ZIP podaje wersję, system, liczbę sprawdzonych plików i wynik kontroli. Test działa w trybie CPU bez fizycznego robota. Nie sprawdza działania sterownika graficznego ani mechaniki.
