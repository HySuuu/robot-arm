# Kolizje podczas ruchu • etapy 325–332

Kontrola działa w symulacji. Nie steruje ramieniem i nie zastępuje próby na stanowisku.

## Podgląd kolizji

Gdy plan zostanie odrzucony, wybierz **Pokaż kolizję** w oknie planowania albo **Ruch → Pokaż ostatnią kolizję…**. Okno podaje czas i parę części, np. `Kolizja po 1.24 s • szczeka_tylna / Obiekt 1`. Suwak przegląda trasę od początku odrzuconego odcinka, a **Przejdź do kolizji** wraca do konfliktu. Model można w tym czasie obracać. **Zapisz trasę…** tworzy JSON z kątami, czasem i przeszkodami.

Działa to dla planów ruchu, sekwencji sprawdzanych przed odtworzeniem i sortowania z obrazu. Wieża Jenga ma własny suwak kroków, a raport JSON zawiera pole `collision`.

## Co jest sprawdzane

Pozycję odrzuca pierwsza znaleziona para:

1. oś poza limitem,
2. klocek ze stołem, przeszkodą, ramieniem lub przewodem,
3. ramię ze stołem lub z samym sobą,
4. przewody z zapasem 5 mm, serwa, śruby i sprężyny z przeszkodą,
5. ramię z przeszkodą.

Niesiony klocek zachowuje położenie względem szczęk, więc obraca się i przechyla razem z nimi. Do chwili zamknięcia szczęk i po ich otwarciu leży w miejscu. Odsuwanie chwytaka to odwrócone opuszczanie z otwartymi szczękami. **Ruch → Wynik planowania** podaje najmniejszy odstęp od odłożonego klocka. Dla chwytu z otwarciem o 12 mm wynosi on 4 mm.

## Ruch między próbkami

- Próbki leżą najwyżej co 0,5° przy przeszkodach i 1,5° bez nich, a żaden punkt ramienia nie przesuwa się między nimi o więcej niż 12 mm.
- Jeśli odstęp na końcach odcinka jest większy niż możliwe przemieszczenie, kontakt po drodze jest wykluczony.
- W przeciwnym razie odcinek jest dzielony do przemieszczenia 2 mm. Otarcie głębokie na mniej niż około 1 mm może pozostać niewykryte.

Podział dotyczy siatek STL, niesionego klocka i przewodów. Serwa, śruby i sprężyny są sprawdzane tylko w próbkach. W planie wieży próbki leżą co najwyżej co 3° na oś.

Test z przesłoną o grubości 1 mm porównuje wynik z PyBullet.

## Czas obliczeń

Pełna kontrola trwa około dwa razy dłużej przy sortowaniu, a około trzy razy dłużej przy wieży z 9 klocków. Limit planowania z obrazu wynosi teraz 180 s.

## Dla programisty

`studio3/checker.py` zawiera `CollisionChecker`, wspólny dla planerów Studio 3:

```python
from host.config import load_config
from studio3.checker import CollisionChecker

checker = CollisionChecker(load_config(), [])
print(checker.pose([90, 75, 110, 90, 90, 90]))   # None albo para części
```

`link()` sprawdza ruch między dwiema wolnymi pozycjami, `Track` całą trasę, a `CollisionError` niesie `conflict` i `samples`. Starsze okno R2 (`host.studio`) używa nadal własnej kontroli w próbkach.
