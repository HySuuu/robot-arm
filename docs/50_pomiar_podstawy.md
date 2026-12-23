# Pomiar podstawy Jengi • etapy 277–284

Wizja → Klocki Jenga → **Zmierz podstawę** otwiera okno z tabelą, podglądem i źródłem danych. Funkcja działa tylko w symulacji i nie wysyła komend.

## Limity

| Wielkość | Limit | Sprawdzana dla |
| --- | --- | --- |
| Przesunięcie od pozycji nominalnej | 8 mm | każdego klocka |
| Odległość od średniego przesunięcia | 1,5 mm | każdego klocka |
| Obrót | 3° | każdego klocka |

Wcześniej limit 8 mm dotyczył tylko średniej. Klocki przesunięte o 7 i 9 mm dawały średnio 8 mm i przechodziły. Teraz pomiar wskazuje pole 9 mm i go odrzuca. Tabela pokazuje błąd każdego klocka, średnią i maksimum, a przekroczenia zaznacza na czerwono. Podgląd rysuje linią przerywaną pozycję nominalną, a ciągłą zmierzoną. Podgląd 3D wieży pokazuje ramkę w miejscu nominalnym. Szare klocki podano ręcznie i kamera ich nie widzi.

## Źródło danych

| Oznaczenie | Znaczenie |
| --- | --- |
| kamera, zdjęcie | wynik obliczony z obrazu |
| demonstracja | obraz wbudowany w program, nie jest pomiarem |
| wpis ręczny, bez pomiaru | liczby po `@` wpisane lub zmienione przez operatora |

## Kiedy pomiar traci ważność

Pomiar należy do jednego włączenia kamery albo jednego pliku, jednej kalibracji obiektywu i jednej pozycji kamery. Zmiana numeru kamery, ponowne włączenie, inny plik, nowa kalibracja, mapowanie lub pozycja kamery kasuje go. Pozycja kamery przechodzi tylko na to samo urządzenie. Po utracie obrazu trzeba podać ją ponownie.

Program rozróżnia kamery po numerze systemowym. Nie wykryje przesunięcia statywu ani innej kamery podłączonej pod tym samym numerem, gdy program jest wyłączony. Po takiej zmianie zmierz pozycję kamery i podstawę od nowa.

## Raport i odtworzenie bez kamery

**Zapisz pomiar…** tworzy JSON i obok niego klatkę PNG. JSON zawiera czas ze strefą, źródło, nazwę urządzenia lub pliku, SHA-256, wiek klatki, pozycję kamery, kalibrację, limity i wynik każdego klocka. Data pliku zdjęcia nie musi być datą jego wykonania.

**Odtwórz pomiar…** liczy wynik od nowa z zapisanej klatki i porównuje go z raportem. To samo robi polecenie:

```bash
python -m studio3.measurement pomiar.json
```

Różnica powyżej 0,1 mm, inne pola lub zmieniona klatka oznaczają niezgodność.

## Status

Ukończone programistycznie i sprawdzone na obrazach generowanych. Dokładność na prawdziwym stole wymaga pomiaru z kamerą i suwmiarką.
