# Wieża wielowarstwowa • etapy 429–436

Limit trzech warstw i 9 klocków został usunięty. Liczbę warstw wyznacza teraz model ramienia, a wymiary klocka plik konfiguracji. Wszystko poniżej działa w symulacji, próby z prawdziwą wieżą jeszcze nie wykonano.

## Klocek

W `host/config.yaml` jest sekcja:

```yaml
block:
  length_mm: 75.0
  width_mm: 25.0
  height_mm: 15.0
  mass_g: 18.0
  gap_mm: 0.0
```

To wartości nominalne. Zmierz suwmiarką kilka klocków z własnego kompletu i wpisz średnią. Trzy szerokości z odstępami `gap_mm` muszą dać długość z dokładnością do 3 mm, bo warstwy leżą na krzyż. Klocek jest chwytany za czoła, więc szczęki otwierają się o 12 mm szerzej niż jego długość. Chwytak Jenga ma rozwarcie 90 mm, dlatego najdłuższy klocek ma 78 mm.

Z tych wymiarów korzystają detekcja, wieża, podparcie, kolizje, symulacja chwytu, pomiar podstawy i korekta wysokości. Osobne próby w Fizyce oraz raport głębi nadal zakładają klocek 75 × 25 × 15 mm.

## Liczba warstw

Program sprawdza kolejne warstwy, aż jedno z trzech pól wypadnie poza zasięgiem lub limitem osi. Dla obecnej konfiguracji wychodzi 6 warstw, czyli 18 klocków. Granicą jest przeniesienie klocka nad podajnikiem na wysokości potrzebnej siódmej warstwie. Od czwartej warstwy przejazd odbywa się wyżej, zawsze 12 mm nad układaną warstwą.

`python -m tools.check_tower --layers 6` sprawdza całą wieżę razem z kolizjami. Wynik: 18 klocków, 206,4 s ruchu, 2057 próbek bez ostrzeżeń, najwyższy statyczny moment barku 9,90 kgf·cm, tyle samo co przy trzech warstwach.

To limit zasięgu, a nie obietnica stabilności. Różne masy, wymiary i błędy odłożenia sprawdza [raport stabilności](69_stabilnosc_wiezy.md). Model nie uwzględnia luzów drewna, wygięcia ramienia ani drgań stołu.

## Zajęte pola

**Wizja → Klocki Jenga → Wznów wieżę** otwiera tabelę z jednym wierszem na warstwę. Zaznaczenie pola w wyższej warstwie wypełnia niższe, a odznaczenie usuwa warstwy leżące wyżej. Pole tekstowe pod tabelą zachowuje dotychczasowy zapis, np. `1 2 3 5 @ 2 -1`. OK jest nieaktywne, dopóki zapis ma błąd, a powód widać pod tekstem.

Pola liczy się od 1. Warstwa `n` zajmuje pola od `3n − 2` do `3n`. Wysokość górnej ściany to numer warstwy razy wysokość klocka i dla niej liczona jest korekta położenia z kamery. Od drugiej warstwy trzeba podać [pozycję kamery](42_obserwacja.md).

## Przesunięcie i obrót

Każda warstwa ma własne przesunięcie i kąt. Warstwy bez pomiaru leżą tak jak podstawa.

Obrót podstawy program wyznacza z rogów wszystkich widocznych klocków metodą najmniejszych kwadratów (SVD). Wynik to kąt i przesunięcie środka wieży. Kierunek klocków widocznej wyższej warstwy jest mierzony osobno. Kąt poniżej 0,5° jest pomijany, żeby błąd wykrywania nie zmieniał planu. Ten próg to założenie, nie wynik pomiaru.

Kąt można też wpisać ręcznie jako trzecią liczbę ze znakiem stopnia: `1 2 3 5 @ 2 -1 1.5°`. Limity się nie zmieniły: 8 mm na klocek, 1,5 mm od średniej warstwy, 3° obrotu i 3 mm odchylenia od osi. Większy obrót wymaga poprawienia klocków.

Raport pomiaru podstawy ma dodatkowe pola `angle_deg` i `block_mm`. Starsze raporty nadal się otwierają.

## Zgodność z wieżą z 9 klocków

Plan z podajnika i plan z obrazu demonstracyjnego porównano z wersją sprzed etapu 429. Kolejność, czasy, kąty osi, zapasy i położenia końcowe są identyczne do czterech miejsc po przecinku. Pilnuje tego `studio3/test_layers.py`.

Jedyna celowa różnica dotyczy wznawiania: 9 ułożonych klocków to już nie koniec, program może dołożyć czwartą warstwę.
