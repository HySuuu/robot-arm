# Historia zmian

## Drobne części w kosztorysie i lista TODO

[TODO.md](TODO.md) zawiera to, co zostało do zrobienia przed montażem, przy elektronice i po złożeniu ramienia.

Plik [Botland_R7.xlsx](docs/Botland_R7.xlsx) ma drugi arkusz Drobne ze śrubami i osprzętem, razem z M3×16, M3×18 i stożkowymi M4×20, których wcześniej brakowało. Ceny są do wpisania. Arkusz Botland i jego suma 676,70 zł się nie zmieniły.

## Dokumentacja końcowa • etapy 501–520

Powstała [instrukcja techniczna w PDF](docs/instrukcja_techniczna.pdf) z rozdziałów o częściach, druku, montażu, elektronice, instalacji, pierwszym uruchomieniu, kalibracji, obsłudze i awariach. Montaż ma 15 rysunków tworzonych z bieżących STL przez `python -m tools.assembly_pictures`, a obsługa Studio zrzuty z działającego programu. `python -m tools.check_prints` sprawdza, czy części mieszczą się na stole drukarki, a `python -m tools.wire_lengths` liczy długości przewodów. [Audyt](docs/83_audyt_koncowy.md) zawiera listę niezgodności.

W modelu 3D adapter Jengi był odwrócony o 180° i razem z korpusem adaptacyjnym wsunięty 2,15 mm za głęboko. Po poprawce otwory szybkozłącza leżą na jednej osi. TCP Jengi się nie zmienił, TCP chwytaka adaptacyjnego wynosi 157,65 mm.

## Wydanie i odbiór • etapy 493–500

README zaczyna się teraz od uruchomienia, a opisy dawnych etapów są w [osobnym dokumencie](docs/historia_etapow.md). Studio pokazuje commit w tytule i w Pomoc → O programie. Niezgodność z kosztorysem R7 zatrzymuje budowę pakietu, a GitHub Actions uruchamia gotowy EXE na drugiej maszynie. `python -m tools.long_session` mierzy pamięć i płynność podczas długiej pracy. Doszły puste [arkusze odbioru i powtarzalności](docs/76_odbior_koncowy.md) z programem liczącym wynik oraz [raport końcowy](docs/77_raport_koncowy.md).

## Sterowanie dłonią • etapy 485–492

[Sterowanie dłonią](docs/75_gesty.md) śledzi obie dłonie i nie oddaje ramienia drugiej, gdy model pomyli strony. Profil pamięta dłoń operatora, a jego zmiana wymaga STOP i osobnego wznowienia. Po zgubieniu dłoni polecenia dojeżdżają z ograniczoną prędkością zamiast skoku. Do wyboru są filtry EMA, One Euro i Kalman oraz martwa strefa dopasowana do drżenia. `python -m tools.filter_report` porównuje filtry, a `--latency` zapisuje opóźnienie dłoń–model.

Przy wznowieniu po STOP polecenia zaczynały się od bieżącej pozycji dłoni. Teraz zaczynają się od pozycji ramienia.

## Debugger programów • etapy 477–484

[Debugger](docs/74_debugger.md) w edytorze graficznym wykonuje program po jednym bloku, staje przed punktem przerwania i pokazuje zmienne oraz wynik warunku. Stan próby można zapisać i przywrócić, także z klockami w PyBullet. Ślad zapisuje się do JSONL lub CSV. Zapisany przebieg można powtórzyć i zobaczyć pierwszą różnicę.

## Programowanie wizualne • etapy 469–476

[Edytor graficzny](docs/73_program_blokowy.md) łączy bloki strzałkami. Ma warunki na symulowanych czujnikach, pętle z limitem, podprogramy z parametrami i lokalnymi zmiennymi oraz wartości z jednostkami. Niezgodna jednostka, zmienna bez wartości albo brak drogi do końca blokuje start, a nieużywane bloki są oznaczone. Dotychczasową listę bloków można zamienić na diagram, który daje te same klatki ruchu. Dodatkowe pole w projekcie pojawia się tylko wtedy, gdy jest diagram.

## Scena 3D • etapy 461–468

[Menu Scena](docs/72_scena_3d.md) pozwala przesuwać obiekty myszą, stawiać je na stole lub na sobie, łączyć w grupy i wczytywać gotowe stanowiska. Przekrój zmienia się na żywo, a przecięty materiał jest zakreskowany. Zaznaczona część pokazuje swoje osie, środek i obrót. Wskazywanie myszą działa także bez OpenGL. `python -m tools.stl_scale` ostrzega o plikach STL w calach, centymetrach lub metrach i niczego nie zmienia.

Przeszkoda w kolizji nie zmieniała koloru w widoku OpenGL, choć druga część pary tak. Teraz czerwone są obie, także przewody i osprzęt.

## Wygoda interfejsu • etapy 453–460

[Układ okien](docs/71_uklad_okien.md) ma cztery gotowe ustawienia paneli i miejsce na własne. Program pamięta położenie osobno dla każdego zestawu monitorów, a okna spoza ekranu wracają na widoczny. Okna zbyt wysokie dla małego ekranu dostają przewijanie, przycisk Stop zostaje pod ręką. Poprawiono kontrast: ramki pól, strzałki przy liczbach i tekst na kolorowych blokach w jasnym motywie. Reset układu nie rusza projektu ani ustawień robota. `python -m tools.ui_check` sprawdza okna przy skali 100–200%.

Schemat bez STL pokazywał ramię od spodu, choć podpisany był jako widok z góry. Teraz schemat, CPU i OpenGL używają tej samej kamery, a zmiana silnika nie obraca modelu.

## Autonomia offline • etapy 445–452

[Samodzielne układanie](docs/70_autonomia_offline.md) działa w symulacji. Każda faza wymaga nowej obserwacji, chwyt potwierdzają FSR i obraz, a odłożenie jest mierzone. Program odróżnia brak obserwacji od błędu, ogranicza liczbę prób i wznawia zadanie z pliku dopiero po nowym obrazie i potwierdzeniu człowieka. `python -m tools.autonomy_trials` wstrzykuje awarie i porównuje raporty ze stanem stołu. Prawdziwego ramienia to nie dotyczy: firmware nie wysyła jeszcze odczytów FSR do komputera.

## Stabilność wieży • etapy 437–444

[Model wieży](docs/69_stabilnosc_wiezy.md) uwzględnia masę, środek masy i wymiary każdego klocka z pliku kompletu, a raport planu podaje wielokąt podparcia każdej warstwy. `python -m tools.tower_report` losuje błędy odłożenia i komplety klocków, porównuje kolejność budowy oraz symuluje otwarcie i wycofanie szczęk. Główny wynik: bez odstępu w warstwie mały błąd w bok może oprzeć klocek na krawędzi sąsiada. Nowe ustawienie `gap_mm` rozsuwa pola, domyślnie jest wyłączone.

## Wieża wielowarstwowa • etapy 429–436

[Wieża](docs/68_wieza_wielowarstwowa.md) nie jest już ograniczona do trzech warstw i 9 klocków. Limit wynika z zasięgu ramienia i dla obecnej konfiguracji wynosi 6 warstw, czyli 18 klocków. Wymiary i masa klocka są w sekcji `block` pliku `host/config.yaml`. Zajęte pola zaznacza się w tabeli, a zapis tekstowy działa jak dotąd. Program mierzy obrót całej podstawy i osobny kąt widocznej warstwy, a plan je uwzględnia. Plan wieży z 9 klocków daje te same trasy co wcześniej.

## Głębia RGB-D z zapisu • etapy 421–428

[Zapis RGB-D](docs/67_rgbd.md) można teraz odczytać bez kamery i bez nowych zależności. Program łączy obraz z głębią według czasu, przenosi punkty do układu robota, znajduje blat i tworzy przeszkody dla planera. `python -m tools.depth_report` porównuje RGB z RGB-D i zapisuje przeszkody jako scenę Studio. Wyniki dotyczą rysowanej sceny, prawdziwej kamery głębi nie sprawdzono.

## Płyta 340 × 340 mm i praca na blacie

[Płyta podstawy RA-P02](docs/36_plyta.md) ma 340 × 340 × 7 mm, cztery gwinty M4 i nie ma profili. Zastępuje RA-P01 730 × 445 mm. Klocki, wieża, mata i znaczniki kamery leżą teraz na blacie, który ma Z = 0, a ramię stoi 7 mm wyżej. Zmieniły się przez to `z_base_mm`, położenie maty (X od 180 do 420 mm), wieży (235, 115) i podajnika. Zapisane wcześniej profile maty i sekwencje dotyczą starego stanowiska i trzeba je przygotować od nowa. Kontrola kolizji uwzględnia płytę. Praca dalej od osi zwiększa statyczny moment barku w demonstracji wieży z około 6,2 do 9,9 kgf·cm.

Pola wyboru są widoczne w obu motywach, także nieaktywne. Mapa obciążeń mieści się w oknie bez przewijania.

## Detekcja klocków • etapy 413–420

[Wizja](docs/66_detekcja_klockow.md) rozdziela stykające się klocki Jenga, gdy możliwy jest tylko jeden układ. Pozostałe niepewne obrysy dostają czerwoną ramkę i blokują planowanie. Wcześniej program pomijał je bez ostrzeżenia. Pełna warstwa wieży nie jest już mylona z pomarańczowym znacznikiem. `python -m tools.detection_data` sprawdza zdjęcia oznaczone w CVAT lub Label Studio i dzieli je według sesji, a `python -m tools.detection_report` liczy precision, recall, F1, wpływ światła i pomylone numery w nagraniu. Zdjęć prawdziwych klocków jeszcze nie zebrano.

## Kalibracja kamery • etapy 405–412

[Kalibracja planszą ChArUco](docs/65_kalibracja_kamery.md) wskazuje brakujące miejsca kadru, tworzy mapę błędów i zapisuje archiwum, z którego można powtórzyć wynik. Profil jest przypisany do konkretnej kamery i rozdzielczości. `python -m tools.calibrate_camera` podaje też niepewność w mm, sprawdza kalibrację na nowych zdjęciach i liczy błąd na trzech wysokościach. Prób z prawdziwą kamerą jeszcze nie wykonano.

## Fizyka chwytu i serw • etapy 397–404

[Fizyka → Chwyt • ze stołu](docs/64_fizyka.md) liczy siłę ściskania z momentu serwa, podnosi klocek i wykrywa poślizg razem z fazą ruchu. Okładziny mają własne tarcie i sztywność, a serwo opóźnienie, stałą czasową i martwą strefę. `python -m tools.grasp_trials` losuje tolerancje i zapisuje komplet parametrów każdej próby. `python -m tools.servo_response` i `python -m tools.compare_video` są gotowe na pomiary serwa i nagrania prototypu, których jeszcze nie wykonano.

## Optymalizacja tras • etapy 389–396

[Ruch → Objazd RRT-Connect](docs/63_optymalizacja_tras.md) porównuje kilka tras i skraca je z zachowaniem marginesu przeszkód. Wybór może preferować czas, moment barku albo odstęp. Po limicie czasu zostaje najlepsza trasa sprawdzona w całości. To samo ziarno daje te same trasy. `python -m tools.route_benchmark` mierzy skuteczność na 8 trudnych scenach.

## Trajektorie • etapy 381–388

[Ruch → Linia XYZ i Łuk przez punkt](docs/62_trajektorie.md) mają do wyboru dwa profile prędkości: S-curve i wielomian piątego stopnia. Przejazd ma tylko jeden rozbieg i jedno hamowanie, więc linia 170 mm trwa w modelu 0,96 s zamiast 3,42 s. Nowa operacja Naroże zaokrąglone łączy dwa odcinki bez postoju w podanej tolerancji. Wynik planowania podaje odchyłkę TCP, wykorzystanie limitów i momenty. `python -m tools.trajectory_report` tworzy porównanie z CSV i wykresami. Dotychczasowy sposób pozostaje domyślny dla linii i łuku.

## Kinematyka odwrotna • etapy 373–380

[Ruch → Rozwiązania IK](docs/61_kinematyka_odwrotna.md) porównuje orientacje chwytaka według odstępu, zapasu do limitów osi i trudności ruchu. Brak rozwiązania ma teraz konkretną przyczynę: zasięg w mm, oś z przekroczonym limitem albo parę części w kolizji. Widok 3D może pokazać utrudnione kierunki ruchu, planer odrzuca skoki między punktami trasy, a mapa statyki ma drugi widok z szacowanym limitem ładunku.

## Profile narzędzi • etapy 365–372

[Menu Narzędzie](docs/60_narzedzia.md) przełącza chwytak Jenga i adaptacyjny. Każdy profil ma własny punkt roboczy, masę, geometrię kolizyjną i listę zadań. Zmiana narzędzia usuwa plan i blokuje starą sekwencję do czasu jej przyjęcia. Kreator TCP wyznacza przesunięcie końcówki z co najmniej 6 dotknięć jednego punktu, a wynik można zapisać jako JSON, CSV lub PDF. Chwytak adaptacyjny działa tylko w symulacji ruchu bez ładunku, bo nie był jeszcze sprawdzony.

## Pomiary elektroniki i chwytaków • etapy 349–364

[Arkusze i procedury](docs/59_pomiary.md) dla napięć, prądów, temperatur, FSR i skuteczności chwytaków. `python -m tools.power_report` przypisuje prąd do fazy ruchu i ocenia limity, a `python -m tools.gripper_report` prowadzi bazę wyników z wersjami. Pomiarów jeszcze nie wykonano.

Masa wydruków w modelu wynika teraz z ustawień druku, tymczasowo do czasu zważenia części. Moment barku przy poziomym ramieniu wzrósł przez to z 18,85 do 21,66 kgf·cm.

## Dynamika ramienia • etapy 341–348

[Dynamika sekwencji](docs/58_dynamika.md) może liczyć pełne bryły z plików STL, bezwładność przekładni, tarcie i klocek dopiero po chwycie. Model punktowy pozostaje domyślny w tym oknie. Sekcje `masses` i `drives` w konfiguracji przyjmują wyniki pomiarów, `python -m tools.mass_model` liczy masy, a `python -m tools.dynamics_report` porównuje modele z PyBullet i podaje wpływ luzów.

## Sprężyny barku • etapy 333–340

[Osobne parametry sprężyn A i B](docs/57_sprezyny.md) są w sekcji `springs` konfiguracji. Wartości domyślne pozostają założeniem i dają te same wyniki co wcześniej. `python -m tools.measure_springs` liczy siłę i sztywność z arkusza pomiarowego, a `python -m tools.spring_report` tworzy raport z kątem zmiany znaku, porównaniem symulacji i niepewnością.

## Kolizje podczas ruchu • etapy 325–332

[Planery, wieża, sortowanie z obrazu i odtwarzanie](docs/56_ruch_i_kolizje.md) mają wspólną kontrolę kolizji. Przy małym odstępie sprawdza ona też ruch między próbkami, więc cienka przeszkoda nie zostanie pominięta. Niesiony klocek obraca się i przechyla razem z chwytakiem, a odsuwanie szczęk omija odłożony klocek. Ruch → Pokaż ostatnią kolizję otwiera suwak trasy z czasem i parą części. Planowanie trwa dłużej, więc limit wzrósł z 90 do 180 s. STUDIO3.cmd sam doinstaluje nowe pakiety przy pierwszym uruchomieniu.

## Geometria • etapy 317–324

[Odstępy na siatkach STL](docs/55_geometria.md) zamiast samych brył. Z 10 pozycji ostrzegawczych audytu szczęki dotykają obrotnicy w dwóch. Widok 3D pokazuje najmniejszy odstęp części, a planer omija przewody z zapasem 5 mm. Dodano wpis pomiarów suwmiarką i porównanie metod kolizji. Studio 3 wymaga teraz pakietu `python-fcl`.

## Architektura Studio 3 • etapy 309–316

[Porządki w kodzie](docs/54_architektura_studio.md): wspólny rejestr akcji i wynik planowania, typy jednostek, kontrola importów w CI i podział testów okien. Eksport można anulować bez uszkodzenia pliku, zamknięcie programu kończy wszystkie obliczenia, a zmiana rozmiaru widoku 3D nie zostawia już buforów w pamięci karty.

## Sesja wizji • etapy 301–308

[Logika wizji](docs/53_sesja_wizji.md) działa bez okna i bez Qt. Kamera, profile obiektywu, decyzja o wznowieniu i kolejka obliczeń mają osobne moduły, a komunikaty mają kody. Zawieszony sterownik kamery nie blokuje już zamknięcia programu.

## Kamera • etapy 293–300

[Kamera](docs/52_kamera.md) wraca sama po krótkiej przerwie, a zamrożony obraz blokuje planowanie i w trybie na żywo wysyła STOP. Odłączenie podczas kalibracji odrzuca wynik zamiast zgłaszać błąd. Okno pokazuje rzeczywisty tryb kamery i zapisuje opóźnienia do CSV. Narzędzie `tools.compare_cameras` porównuje DirectShow i MSMF.

## Wznawianie wieży • etapy 285–292

[Porównanie sceny](docs/51_zmiana_sceny.md) nazywa zmieniony klocek i odróżnia zabrany od zasłoniętego. Zasłonięty klocek nie znika już po cichu z nowego planu. Tolerancja wynika z geometrii chwytu: 5 mm wzdłuż, 1,5 mm w poprzek i 3° zamiast 5 mm i 8° w każdym kierunku. Plan częściowy jest oznaczony i wymaga potwierdzenia przed odtworzeniem.

## Pomiar podstawy Jengi • etapy 277–284

[Pomiar podstawy](docs/50_pomiar_podstawy.md) sprawdza każdy klocek osobno, więc średnia nie ukrywa błędu. Dodano tabelę odchyleń, podgląd pozycji nominalnej i zmierzonej, oznaczenie danych wpisanych ręcznie oraz raport JSON z klatką, który można odtworzyć bez kamery. Zmiana kamery, zdjęcia lub kalibracji kasuje pomiar.

## Utrata USB i reset Uno

**Wgraj firmware z tej wersji.** Po 0,5 s ciszy w USB ramię [zatrzymuje się w miejscu](docs/48_zatrzymanie.md) zamiast wracać do spoczynku. Po resecie serwa nie dostają impulsów do [uzbrojenia](docs/46_rozruch.md), więc uniesione ramię może opaść. Podeprzyj je przed połączeniem. Po utracie portu program czeka na klawisz `s`, zanim połączy się ponownie.

## Protokół komunikacyjny • etapy 269–276

[Protokół 2](docs/49_protokol.md) podaje wersję i funkcje firmware, numeruje polecenia, dodaje CRC-16 i potwierdza każde polecenie. STOP bez potwierdzenia jest ponawiany. Studio rozdziela kąty zadane przez Uno od zmierzonych. Opcja `--serial-log` zapisuje komunikację w JSONL. Starszy firmware działa bez numerów, a nowszy niż program tylko w trybie odczytu i STOP. W CSV z Studio R2 kolumny `pos_deg` nazywają się `uno_zadane_deg`.

## STOP i bezpieczeństwo • etapy 261–268

**Wgraj firmware z tej wersji.** Po starcie i utracie łączności sterownik czeka na [uzbrojenie](docs/47_stany.md), a po połączeniu naciśnij `s`. Replay bez okna z portem wymaga `--arm`. Polecenia mają sesję i numer, więc stare ramki są odrzucane. Błąd lub reset PCA9685 blokuje ruch do resetu Uno. Dodano [próbę resetu USB](docs/46_rozruch.md) i [symulację zatrzymania z klockiem](docs/48_zatrzymanie.md).

## Konfiguracja sprzętowa • etapy 254–260

[Kosztorys](docs/07_kosztorys.md), BOM, karta kompletacji i [schemat](docs/05_elektronika.md) odpowiadają R7. Sekcja `power` w host/config.yaml zawiera granice toru zasilania serw. Najniższa to 6 A na zacisku Motorino, a nie 18 A zasilacza. Dodano [listę kompensacji](docs/45_kompensacja.md) i [opis rozruchu](docs/46_rozruch.md). Zgodność sprawdza `python -m tools.check_documents`. Uszkodzony program z bloków nie blokuje startu Studio 3.

## Stabilizacja • etapy 245–252

Uszkodzony profil gestów nie blokuje startu Studio 3. Program używa ustawień domyślnych, a oryginalny zapis zachowuje pod kluczem `gestures-damaged`. Korekta wysokości odrzuca kamerę ustawioną na poziomie mierzonej powierzchni lub niżej. [Audyt](docs/22_audyt.md) obejmuje katalog studio3, a CI uruchamia testy Studio 3 również na Windows. Dodano [kosztorys R7](docs/Botland_R7.xlsx).

## Studio 3.15 • etapy 237–244

[Pomiar przesunięcia wieży i korekta planu](docs/44_os_wiezy.md) w symulacji. Wybierz Wizja → Klocki Jenga → Zmierz podstawę.

## Studio 3.14 • etapy 229–236

[Wznawianie wieży](docs/43_wznowienie.md) w symulacji. Wybierz Wizja → Klocki Jenga → Wznów wieżę.

## Studio 3.13 • etapy 221–228

[Obserwacja Jengi](docs/42_obserwacja.md) obejmuje korektę wysokości, kontrolę widoczności i kąta oraz ponowienie planu po nieudanej próbie. Otwórz Wizja → Klocki Jenga → Pozycja kamery.

## Studio 3.12 • etapy 213–220

[Wieża z obrazu](docs/41_wieza.md) łączy mapowanie czterech kolorów i symulację układania do dziewięciu klocków bez podajnika. Wypróbuj Wizja → Klocki Jenga → Demo 9 klocków → Wieża z obrazu.

## Studio 3.11 • etapy 205–212

[Symulator wieży Jenga](docs/40_jenga.md) w menu Mechanika planuje kolejność układania do dziewięciu klocków z podajnika. Panel pokazuje chwyt, poślizg, stabilność i odrzucone próby oraz eksportuje raport JSON.

## Studio 3.10 • etapy 197–204

[Dynamika sekwencji](docs/39_dynamika.md) w menu Mechanika pokazuje rozpędzanie, hamowanie i momenty czterech osi. Porównaj oryginalny przebieg z równomiernym spowolnieniem i wyeksportuj próbki do CSV.

## Studio 3.9 • etapy 189–196

[Statyka i mapa obciążeń](docs/38_statyka.md) w menu Mechanika pozwala porównać obciążenie trzech osi, położenie środka masy i zapas podparcia w 435 pozycjach. Wyniki scenariusza można zapisać jako JSON.

## Studio 3.8 • etapy 181–188

[Wydanie przenośne](docs/37_wydanie.md) zawiera instrukcje, rysunki, szkic Uno i skróty Windows do pokazu, trybu CPU oraz kontroli plików. Proces budowania sprawdza rozpakowaną aplikację, generuje raport JSON i sumę SHA-256 archiwum.

## Studio 3.7 • etapy 173–180

[Płyta podstawy RA-P01](docs/36_plyta.md) • 730 × 445 × 7 mm, cztery gwinty M4, bez profili. Dokumentacja wykonawcza [PDF](hardware/production/RA-P01-A.pdf) i [DXF](hardware/production/RA-P01-A.dxf).

## Studio 3.6 • etapy 165–172

[Platforma 730 × 445 mm i pokaz](docs/35_pokaz.md) • oś przy tylnej krawędzi, model OpenSCAD i mapowanie pola przed ramieniem. Menu Pokaz → Dla publiczności uruchamia trzy scenariusze offline.

## Studio 3.5 • etapy 157–164

[Stanowisko serwisowe](docs/34_sprzet.md) w menu Sprzęt obsługuje diagnostykę USB, pojedyncze kroki, eksport kalibracji i raport odbioru. Przed połączeniem przeczytaj instrukcję. Reset Uno może uruchomić serwa, a STOP programowy utrzymuje PWM.

## Studio 3.4 • etapy 149–156

[Platforma i kamera](docs/33_platforma.md) • mapowanie czterech kolorowych kwadratów, obserwacja celu i przeliczanie tras offline. Wypróbuj Wizja → Kolory i figury → Demo platformy.

## Studio 3.3 • etapy 141–148

[Analiza modelu 3D](docs/32_analiza_3d.md) obejmuje materiały, cienie między częściami, SSAO, przezroczystość, przekroje, pomiary, momenty statyczne i warstwy zasięgu. Uruchom STUDIO3.cmd i otwórz 3D → Analiza modelu.

## Studio 3.2 • etapy 133–140

[Mechanika i fizyka](docs/31_mechanika.md) • kontrola osprzętu i przewodów, luzy, opóźnienia, momenty trzech osi, transport klocka w PyBullet i seria testów Jengi. Uruchom FIZYKA.cmd do prób dynamicznych.

## Studio 3.1 • etapy 109–132

[Instrukcja Studio 3.1](docs/30_studio31.md) opisuje pakiet Windows, kontrolę ruchu, projekty .robotarm, zakładki, nagrania, odzyskiwanie i import R2. Uruchom STUDIO3.cmd.

## Etapy 57–60 • Studio R2

[Audyt](docs/22_audyt.md), wspólny czas trajektorii i start Studio, przeniesienie statyki oraz kalibracji do hosta, dokumentacja 26 STL, [uruchomienie i budowa na Windows](docs/23_windows.md).


## Etapy 21–24 • Pokaz TFNiS

Uruchom `python -m host.studio --festival` albo TFNIS.cmd w pakiecie Windows. [Instrukcja pokazu](docs/14_tfnis.md) opisuje dodatkowe gesty w podglądzie, pomiar klocków na zdjęciu i symulację układania trzech warstw Jengi bez sterowania sprzętem.

## Etapy 17–20 • Studio

[Instrukcja Studio](docs/13_studio.md) obejmuje nowy pasek STOP i widoki, edytor przeszkód, programowanie sekwencji offline, import gestów i diagnostykę CSV/JSON.

## Etapy 15–16 • Kolizje i chwyt Jengi

W zakładce **Pokaz** wybierz zwykły chwyt, słaby chwyt albo upuszczenie i uruchom próbę 25 lub 75 mm. Przycisk **Sprawdź trasę JSON** wyszukuje możliwe kolizje w sekwencji użytkownika. [Zasady i ograniczenia symulacji](docs/12_pokaz.md).

## Etapy 13–14

- Wspólna długość narzędzia 162 mm w widokach i obliczeniach. Cel końcówki w pokazie Jengi.
- Synchronizacja sześciu osi w pokazie offline z ograniczeniem prędkości i przyspieszenia.
- Ślad końcówki obliczany bez ponownego montażu siatek STL.

## Refaktoryzacja po etapach 11–12

- Podział programu na pakiety opisane w README i wydzielenie konfiguracji sterownika Arduino.
- Wspólny format ramek serw oraz wspólna obsługa przerw w nagraniach dla Studio i CLI.
- Osobny bufor zapisu nagrań z testami podziału sesji na pliki.

## Etapy 11–12

- Pokaz TFNiS, dwa chwyty Jengi, sekwencje JSON i statystyki symulacji.
- Pakiet Windows z testem uruchomienia w GitHub Actions.


## [Niewydane]

### Studio 3D

Dodano widok serw, platformy i przewodów oraz kamerę śledzącą chwytak.

### Etapy 8–10

- Zakładki symulacji i kamery, osobny wątek komunikacji, profil, filtry, podgląd FSR i POS, STOP oraz ręczne wznowienie.
- Odtwarzanie z wyborem klatki i tempa, złożenie STL, animacja szczęk, listew i zębatki, obrót oraz zoom.
- Zasięg teoretyczny końcówki, ostrzeżenia o stole i nakładaniu brył ograniczających. Szczegóły w docs/11_studio.md.

### Etap 7

- Wybór strony dłoni, odrzucanie skoków, stabilizacja wykrycia i sygnalizacja limitów XY.
- Kalibracja bez USB, profile JSON i przełączanie precyzji klawiszem F.

### Etapy 4–6

- STOP po resecie i po odzyskaniu połączenia, obsługa błędów PWM, ścisły parser serwisowy i komenda przerwania.
- Zatrzymanie czasu replay, podział nagrań, ochrona poprzednich plików, osobne moduły kamery, nagrań i nakładek.
- Testy awarii i symulacja sterownika, Windows w CI. Porównanie MG945 i MG946R w dokumentacji montażu.

### Poprawione (przegląd kodu 16.12)
- `pytest` działa z katalogu głównego bez `python -m` (`pyproject.toml`: `pythonpath`, konfiguracja ruff).
- Test logiki firmware w C++ kompiluje się także na Linuksie i macOS (64-bitowy `unsigned long`).
- Watchdog firmware nie otwiera chwytaka – utrata dłoni w kadrze nie upuszcza klocka; `<H>` nadal wraca z chwytakiem.
- Łokieć: ten sam kierunek w trybie bezpośrednim i IK (kąt serwa = zgięcie; `mapping.elbow_scale.dst` odwrócone).
- IK: poza limitami serw wybierany jest najbliższy osiągalny punkt nadgarstka (błąd w narożniku strefy 87 → 32 mm).
- Obrót chwytaka bez skoku 30° ↔ 150° przy pionowej linii knykci (`RollTracker`).
- Replay: krok `n` nie pomija klatki, wznowienie nie powtarza klatki, po końcu nagrania okno czeka (`r` – od nowa), napis PAUZA odświeża się od razu.
- Replay `--no-gui` z aktywnym portem zawsze w tempie nagrania.
- Ponowne łączenie z Maker Uno po utracie portu; auto-detekcja nie wybiera wbudowanego COM1 / `/dev/ttyS*`.
- Czytelne komunikaty `[BŁĄD]` zamiast tracebacków (brak portu, READY, kamery, pliku, zła konfiguracja); sprawdzenie, czy kamera się otworzyła.
- Konfiguracja: ścisłe parsowanie `true/false` i liczb całkowitych, czytelne błędy brakujących pól `joints`, walidacja kamery, progów MediaPipe i `gripper.w_center`.
- Nagrywanie nie nadpisuje istniejącego pliku `.npy`; licznik gestu chwytaka zeruje się, gdy dłoń zniknie z kadru.
- STOP pod klawiszem `s` w obu trybach (w podglądzie kamery także `Spacja`).
- `servo_setup`: samo `t` bez numeru kanału nie testuje po cichu kanału 0.
- Stałe chwytaka w `mapping.py` brane z `GripperConfig` (jedno źródło wartości).

### Zmienione (19.12.2026)
- Serwa podstawy i nadgarstka: MG945 (wycofane) → TowerPro MG946R, wymiary mocowania do sprawdzenia po dostawie.
- Kosztorys `docs/07_kosztorys.md`: ceny z 19.12, FSR w kosztorysie, bez drobnicy; suma 590,82 zł.
- BOM i montaż: stalowa platforma i śruby M4 zamiast sklejki i wkrętów.
- BOM i druk: usunięte informacje o zużyciu filamentu, czasie i masie wydruków.
- Plan prac: zaktualizowano wymagania dotyczące oddania projektu.
- Testy replay: symulowany zegar zastąpił oczekiwanie zależne od szybkości komputera.
- STOP pozostaje aktywny po ponownym połączeniu. Pauza w replay i awaria kamery wstrzymują wysyłanie celów.
- Nagrania NPZ przechowują czasy klatek i przerwy w śledzeniu. Replay obsługuje także NPY, sprawdza FPS i ogranicza historię w pętli.
- Dodano dziennik zdarzeń, diagnostykę, eksport ustawień kalibracji, testy regresji i automatyczną kompilację obu szkiców.

### Dodane (16.12)
- Konfiguracja YAML, filtry EMA i martwa strefa, tryb replay `.npy` (PR #1).
- Firmware `arm_controller` (parser ramek, limity, rampa, watchdog, FSR), komunikacja szeregowa, IK 2D z podglądem, generator `config.h` (PR #2).
- Przykładowe syntetyczne nagranie `tests/data/przyklad_dlon.npy` i generator `tools/generate_sample_npy.py`.

### Poprawione (przegląd części przed drukiem)
- Szczęki: dwie śruby każdej szczęki były w odstępie 3,5 mm – łby M3 się nakładały. Teraz rozstaw 7 mm: listwa przednia szersza (do końca prowadnicy), szczęka tylna ma stopkę nad listwą. Śruby szczęk M3×10 zamiast M3×12 (M3×12 opierały się o dno otworów).
- Listwa tylna: drukowana na płasko zamiast na stojąco (61 mm na podstawie 9 × 15 mm, nawisy pod każdym zębem). Występ ma płaski spód, a rowek w ścianie tylnej bazy chwytaka – górną ściankę pod 45° (wcześniej nawis 3 mm pod kątem 18°). Ściana tylna podwyższona do wierzchu szczęk.
- Zębatka: zęby wisiały 0,4 mm nad własną tarczą (pierwsza warstwa zębów w powietrzu) – teraz zęby stoją na tarczy.
- Gniazda nakrętek M3: 6,4 → 6,8 mm po narożnikach (6,4 nie zostawiało luzu na nakrętkę 6,35 mm).

### Dodane
- Model parametryczny ramienia w OpenSCAD i 14 plików STL do druku.
- Chwytak równoległy z dwiema ruchomymi szczękami (zębnik 20 z, dwie listwy), rozwarcie 5–90 mm.
- Czujnik nacisku FSR w szczęce (A0): zamykanie chwytaka do oporu, sterowanie dwoma gestami (otwórz/zamknij).
- Program na laptopie: wizja (MediaPipe), mapowanie dłoni, gesty chwytaka, nagrywanie do `.npy`, testy pytest.
- Program serwisowy `tools/servo_setup` (serwa na 90°, test serw).
- Dokumentacja: opis, BOM, druk, montaż z rysunkami, schemat połączeń, specyfikacja oprogramowania.
