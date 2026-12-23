# Obsługa Studio 3 • 517

Studio 3 pracuje w symulatorze. Port USB otwiera tylko stanowisko serwisowe. Zrzuty pochodzą z działającego programu.

## Główne okno

![Główne okno](img/studio_okno.png)

Po lewej są osie, pośrodku model, po prawej sekwencja. Tytuł okna i Pomoc → O programie pokazują wersję oraz commit.

| Działanie | Jak |
| --- | --- |
| Obrót i zbliżenie modelu | przeciągnij lewym przyciskiem, kółko myszy |
| Stop | Esc |
| Cofnij, ponów | Ctrl+Z, Ctrl+Y |
| Nowy projekt, otwórz, zapisz | Ctrl+N, Ctrl+O, Ctrl+S |
| Start, motyw, pełny ekran | Ctrl+H, Ctrl+T, F11 |
| Rozstrzelenie części | E |

Najkrótsza droga do ruchu: ustaw suwaki → Dodaj pozycję → zmień suwaki → Dodaj pozycję → Odtwórz. Przed startem program sprawdza kolizje całej trasy. Czerwona część wskazuje kontakt.

## Planowanie ruchu

![Formularz planowania](img/studio_ruch.png)
![Obliczona trasa](img/studio_trasa.png)

1. Dodaj przedmioty przez Scena → Szablony stanowisk albo Obiekty i grupy.
2. Otwórz Ruch → Pick & Place. Podaj start, cel i podniesienie. Z = 2 mm oznacza blat.
3. Naciśnij Oblicz i pokaż. Po znalezieniu trasy program ją odtworzy.
4. Ruch → Kopiuj pozycje do sekwencji zachowuje wynik w projekcie.

Gdy trasy nie ma, podgląd ostatniej kolizji pokazuje przeszkadzającą parę części. [Więcej o kolizjach](56_ruch_i_kolizje.md).

## Program z bloków

![Edytor programu](img/studio_program.png)

Programowanie → Edytor graficzny. Przycisk po lewej dodaje blok za zaznaczonym. Kropkę przeciągnij na inny blok, żeby je połączyć. Zakładka Problemy pokazuje błędy przed uruchomieniem. Szczegóły: [edytor](73_program_blokowy.md) i [debugger](74_debugger.md).

## Wieża Jenga

![Wieża Jenga](img/studio_wieza.png)

Mechanika → Jenga • podajnik i wieża. Wybierz liczbę klocków, masę i tarcie, potem Zaplanuj wieżę. Lista po lewej przewija podgląd do kolejnego odłożenia. Wynik opisuje model, nie prawdziwe klocki. [Zakres i ograniczenia](68_wieza_wielowarstwowa.md).

## Obciążenia

![Mapa obciążeń](img/studio_statyka.png)

Mechanika → Statyka i mapa obciążeń. Kolory pokazują, dlaczego pole jest odrzucone: brak rozwiązania kątów, kolizja, moment lub podparcie. Progi momentu są przykładowe, dopóki nie zmierzysz serw.

## Kamera

![Wizja](img/studio_kamera.png)

Wizja → Kolory i figury albo Klocki Jenga. Demonstracja działa bez kamery. Z kamerą najpierw wykonaj [kalibrację](80_kalibracja.md). Przenieś do sceny 3D zamienia wykryte przedmioty w obiekty planowania.

## Chwytaki

Narzędzie → Profile narzędzi. Wybierz profil zgodny z założonym chwytakiem, inaczej kinematyka i kolizje będą błędne. [Opis profili](60_narzedzia.md).

## Stanowisko serwisowe

![Stanowisko serwisowe](img/studio_serwis.png)

Jedyne okno Studio 3, które łączy się z ramieniem. Wykonuje kroki po 1° po zaznaczeniu zgody. Najpierw przejdź [pierwsze uruchomienie](79_pierwsze_uruchomienie.md). STOP programowy zatrzymuje ruch, ale nie odcina zasilania.

## Projekty i kopie

Plik `.robotarm` zawiera pozycję, sekwencję, przeszkody, program, nagrania i profil narzędzia. Co 30 sekund powstaje kopia zmienionego projektu. Po awarii wybierz Studio → Odzyskaj autosave.

## Odświeżenie zrzutów

```bash
python -m tools.manual_screens docs/img
```
