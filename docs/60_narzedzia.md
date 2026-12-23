# Profile narzędzi

> Studio 3 • menu Narzędzie. Wszystkie wartości pochodzą z projektu i modelu. Żadnego narzędzia jeszcze nie zważono ani nie skalibrowano.

## Co zawiera profil

| Pole | Znaczenie |
|---|---|
| `id`, `revision` | Nazwa techniczna i numer wersji |
| `tcp` | Macierz 4×4 od osi nadgarstka do punktu roboczego. Obsługiwane jest przesunięcie, bez obrotu |
| `mass` | Masa, środek masy i tensor po zważeniu, albo `null` i model z plików STL |
| `opening_mm`, `servo_model`, `servo_calibrated` | Rozwarcie i serwo chwytaka |
| `stl` | Pliki STL narzędzia z sumą SHA-256 |
| `boxes` | Dodatkowe bryły kolizyjne, np. wtyczka lub uchwyt czujnika |
| `capabilities`, `max_load_g` | Potwierdzone zadania i dopuszczalny ładunek |
| `calibration` | Data, liczba póz, błędy i niepewność z kreatora TCP |

Układ narzędzia ma początek na osi nadgarstka. Oś X biegnie wzdłuż chwytaka, a masa obejmuje wszystko, co obraca się z osią 5, razem z szybkozłączem.

| | Jenga | Adaptacyjny |
|---|---:|---:|
| TCP X / Y / Z | 178,85 / 0 / 0 mm | 157,65 / 0 / −20,4 mm |
| Osadzenie adaptera w gnieździe | 66,55 mm od osi | 66,55 mm od osi |
| Masa z modelu | 213 g | 127 g |
| Moment barku poziomo, z klockiem 18 g | 21,66 kgf·cm | 17,33 kgf·cm |
| Rozwarcie | 5–90 mm | 8–43,2 mm |
| Ruch bez ładunku | tak | tak |
| Klocek, sortowanie, wieża | tak | zablokowane |
| Stanowisko serwisowe | tak | zablokowane, brak limitów serwa |

Wersja 2 profilu adaptacyjnego ma TCP dalej o 2,15 mm. Wcześniej model osadzał oba chwytaki za głęboko w gnieździe, a adapter Jengi był odwrócony o 180°. TCP Jengi się nie zmienił. Projekty zapisane z wersją 1 zachowują swój profil, więc wybierz narzędzie ponownie.

Parametry chwytaka adaptacyjnego wynikają z położenia części w modelu, a nie z danych Jengi. Liniowa zależność kąta palców od osi 6 jest założeniem do pomiaru w [arkuszu chwytaków](59_pomiary.md).

## Zmiana narzędzia

Narzędzie → Profile narzędzi → Użyj. Od tej chwili kinematyka, kolizje, przewody, statyka i dynamika liczą wybrane narzędzie.

- Obliczony plan i mapa znikają, bo końcówka trafiłaby w inne miejsce.
- Sekwencja i nagrania zostają, ale odtwarzanie jest zablokowane. Popraw je i wybierz Przyjmij sekwencję dla tego narzędzia.
- Projekt zapisuje cały profil. Pliki z domyślną Jengą nie zmieniają się i otworzy je też starsze Studio.
- Nowy projekt zaczyna z Jengą. Plik `host/config.yaml` i program sterujący ramieniem pozostają przy Jendze.

O ważności planu decyduje skrót SHA-256 z TCP, masy, geometrii, rozwarcia i możliwości. Sama zmiana nazwy lub numeru wersji go nie zmienia.

## Kreator TCP

1. Najpierw skalibruj serwa. Błąd zera osi przechodzi częściowo na TCP.
2. Ustaw nieruchomy ostry punkt 27–30 cm od osi podstawy i 10–12 cm nad blatem.
3. Doprowadź środek końcówki do punktu co najmniej 6 razy, najlepiej 8–10. Za każdym razem zmień pochylenie chwytaka i obrót osi 5. Zbliżaj krokami po 1° i trzymaj rękę przy wyłączniku.
4. Zapisz kąty zadane osi 1–5 w kreatorze albo w [arkuszu](punkty_tcp.csv).
5. Sprawdź niepewność i największy błąd, wyeksportuj wynik i w razie potrzeby użyj nowej wersji profilu.

Metoda najmniejszych kwadratów wyznacza jednocześnie TCP i położenie punktu, więc punktu nie trzeba mierzyć. Zadanie jest liniowe i wystarcza NumPy, bez SciPy w programie. Zbyt podobne pozy są odrzucane. Ramię nie ma czujników położenia, dlatego wynik zawiera też luzy i ugięcie.

## Z wiersza poleceń

```
python -m tools.tool_profile lista
python -m tools.tool_profile zapisz adaptacyjny moj_profil.json
python -m tools.tool_profile sprawdz moj_profil.json
python -m tools.tool_profile kalibruj docs/punkty_tcp.csv --profil jenga --folder wyniki
python -m tools.tool_profile schemat profil.schema.json
```

Schemat jest zgodny z JSON Schema 2020-12 i ten sam schemat sprawdza pliki przy wczytywaniu. Eksport PDF korzysta z Qt, bez pakietu ReportLab.

## Ograniczenia

- Profil opisuje jeden z dwóch istniejących chwytaków. Zupełnie nowy rodzaj narzędzia wymaga dopisania jego montażu w `host/simulation/assembly.py`.
- Statyka i model punktowy umieszczają środek masy na osi chwytaka. Model brył uwzględnia położenie boczne.
- Możliwości chwytaka adaptacyjnego można dopisać w profilu dopiero po próbach skuteczności i pomiarze limitów serwa.
