# Studio 3.5 • stanowisko serwisowe

Otwórz Sprzęt → Stanowisko serwisowe. Panel zatrzymuje odtwarzanie symulacji. Trasy z kamery i symulatora pozostają offline.

**Przed podłączeniem** podeprzyj mechanizm, odłącz zasilanie napędów i zapewnij niezależny wyłącznik ich zasilania. Otwarcie portu USB może zresetować Uno. Po resecie serwa nie dostają impulsów i ramię może opaść. Pierwszy krok włącza impulsy tylko wybranej osi, serwo dojeżdża wtedy do kąta obliczonego bez rampy. Pierwszą próbę komunikacji wykonaj bez zasilania napędów. Pozycja rzeczywista może odbiegać od POS, a po podaniu zasilania serwo może wykonać większy ruch niż zadany krok.

Po READY sterownik czeka na uzbrojenie. Panel serwisowy nie wysyła `<R>`, a pojedynczy krok zatwierdza osobno. Zobacz [stany sterownika](47_stany.md). Pasek stanu podaje wersję protokołu, a kolumna Zmierzone pozostaje pusta bez czujnika na wale.

Do nowego panelu potrzebny jest sterownik z tej wersji projektu. W Arduino IDE wybierz Uno i wgraj szkic firmware/arm_controller/arm_controller.ino wraz z nagłówkami z tego samego katalogu. Studio nie aktualizuje płytki. Samą kompilację można sprawdzić poleceniem `arduino-cli compile -b arduino:avr:uno firmware/arm_controller`. Zamknij monitor portu Arduino IDE przed połączeniem.

## 157–160 • połączenie i diagnostyka

157. Odśwież wykrywa porty. Sprawdź urządzenie i potwierdź Połącz. Panel czeka do 7 s na READY.
158. Po READY panel wysyła `<S>` i `<V>`. Wymaga odpowiedzi JOG STOP oraz poprawnego odczytu `<P>`. Starszy firmware może przerwać sesję.
159. Tabela pokazuje cel, kąty obliczone przez Uno i różnicę POS względem celu. FSR to odczyt przetwornika 0–1023. Położenie wałów wymaga oddzielnego pomiaru.
160. Dziennik przechowuje do 400 wierszy z czasem. Po resecie w trakcie sesji lub przekroczeniu czasu odpowiedzi panel próbuje wysłać STOP i zamyka port. Sprawdź stanowisko przed ręcznym wznowieniem. Przy zerwaniu USB polecenie może nie dotrzeć.

## 161–164 • próby i odbiór

161. STOP programowy lub Esc w aktywnym panelu anuluje oczekującą zgodę i wysyła `<S>`. Sterownik utrzymuje bieżące sterowanie PWM. STOP nie odcina zasilania ani nie cofa wykonanego ruchu.
162. Wybierz oś i potwierdź pojedynczy krok ±1° wartości zadanej. Panel wymaga odczytu młodszego niż 300 ms. Sterownik przyjmuje `<A>` w blokadzie, następnie jedno polecenie, np. `<J0+>`, w ciągu 500 ms. Po kroku wraca do blokady. Sprawdź POS i rzeczywisty wynik przed kolejną zgodą.
163. Wprowadź zweryfikowane wartości spoczynkowe i granice sześciu osi. Eksport tworzy osobny katalog z config.yaml i config.h. Porównaj propozycję z pomiarami przed ręcznym wdrożeniem obu plików. Eksport nie zmienia aktywnej konfiguracji.
164. W zakładce Odbiór zaznacz tylko wykonane próby, wpisz wyniki i zapisz JSON. Raport zawiera deklaracje operatora i końcówkę dziennika. Testy automatyczne obejmują symulowane USB oraz komunikację z logiką C++ i nie potwierdzają działania mechaniki.
