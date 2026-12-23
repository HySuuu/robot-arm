# Trajektorie • etapy 381–388

Obliczenia działają offline i nie sterują ramieniem. Czasy i momenty pochodzą z modelu, bez pomiaru na robocie. Limity osi wynikają z konfiguracji: prędkość z `max_speed_deg_s`, przyspieszenie i szarpnięcie z rampy `simulation_ramp_s`.

## Użycie w Studio

1. Wybierz Ruch → Linia XYZ, Łuk przez punkt albo Naroże zaokrąglone.
2. Ustaw Profil prędkości. Dla linii i łuku domyślny jest dotychczasowy przejazd Między punktami trasy.
3. Podaj tolerancję toru. Przy narożu podaj też tolerancję naroża. Wartość 0 oznacza postój w narożu.
4. Kliknij Oblicz i pokaż. Ruch → Wynik planowania podaje odchyłkę TCP, wykorzystanie limitów i największe momenty.

Kopiowanie do sekwencji zachowuje tylko pozycje i czasy. Profil prędkości działa w podglądzie planu.

## Profile

| Profil | Cechy |
|---|---|
| S-curve | Siedem faz ze stałym szarpnięciem. Najkrótszy ruch na jednym odcinku w limitach prędkości, przyspieszenia i szarpnięcia. |
| Wielomian piątego stopnia | Przyspieszenie zmienia się płynnie i zaczyna od zera. Ruch trwa dłużej, a szczyt szarpnięcia jest zwykle mniejszy. |

Obrót podstawy o 60° trwa 0,87 s z S-curve i 0,94 s z wielomianem. Wszystkie osie mają wspólny postęp ruchu, więc kończą razem z najwolniejszą.

## Dokładność toru

Tor TCP jest dzielony na próbki co 0,04 s. Między próbkami osie poruszają się prosto w kątach, więc TCP lekko zbacza z linii. Program mierzy to w połowie każdego odstępu i zagęszcza próbki do 0,01 s, aż odchyłka mieści się w tolerancji. Jeśli to nie wystarcza, plan jest odrzucany.

Łuk przechodzi przez start, punkt krzywej i cel. Punkty na jednej prostej są odrzucane.

## Naroża

Następny odcinek zaczyna się, zanim poprzedni się skończy. Długość zakładki jest dobierana tak, żeby TCP nie oddalił się od zadanych odcinków bardziej niż o tolerancję. Program porównuje kilka zakładek oraz postój i wybiera najkrótszy ruch, dlatego oddalenie bywa mniejsze niż dozwolone.

Zakładka zastępuje krzywą Béziera przewidzianą w planie. W próbie Béziera z jednym profilem na całej trasie ruch z narożem 10 mm trwał 3,28 s, czyli dłużej niż z postojem (1,52 s). Osobna operacja Krzywa Béziera działa jak wcześniej.

## Wyniki modelu

| Trasa | Między punktami | S-curve | Wielomian |
|---|---:|---:|---:|
| Linia 170 mm | 2,97 s | 0,76 s | 0,80 s |
| Łuk przez trzy punkty | 3,39 s | 1,04 s | 1,00 s |
| Podniesienie i przeniesienie, postój w narożach | – | 1,72 s | 1,92 s |
| Podniesienie i przeniesienie, naroża do 5 mm | – | 1,48 s | 1,48 s |

Odchyłka TCP między próbkami nie przekracza w tych trasach 0,28 mm. Dotychczasowy przejazd jest dokładniejszy (0,01 mm), bo jest wolny i gęsto próbkowany.

Krótszy czas zwiększa momenty. Na łuku szczyt podstawy rośnie z 0,79 do 1,30 kgf·cm, a barku z 9,51 do 9,91 kgf·cm. Bark jest obciążony bardziej niż w poprzednim układzie, bo praca odbywa się na blacie przed płytą, 235–275 mm od osi. Obliczenia bez sprężyn zgadzają się z PyBullet do błędu zaokrągleń. Nie obejmują ugięć, luzów ani opóźnienia serw, więc pierwsze próby na robocie wymagają osobnej kontroli i małej prędkości.

## Raport

```
python -m tools.trajectory_report raport
```

Powstają `raport.md`, `trajektorie.csv` oraz wykresy `profile.png` i `naroza.png`. Wykresy wymagają matplotlib, a porównanie z PyBullet Pythona 3.11. CSV zapisuje moduł standardowy, więc pandas nie jest potrzebny.
