# Studio 3.9 • statyka R2

Otwórz Mechanika → Statyka i mapa obciążeń. Panel zatrzymuje odtwarzanie i analizuje kopię pozycji. Nie steruje ramieniem. Progi i masy startowe są scenariuszem obliczeniowym. Wynik nie wyznacza dopuszczalnego udźwigu sprzętu.

## 189–192 • model i podparcie

189. Ładunek można zmienić w gramach. Model mas elementów ruchomych pochodzi z host/simulation/loads.py dla domyślnej geometrii R2. Masę wydruków przyjęto [z ustawień druku](58_dynamika.md) do czasu zważenia. Wzdłuż osi narzędzia środek masy ładunku leży 6 mm za końcówką.
190. Osobne progi barku, łokcia i nadgarstka startują od 10, 10 i 5 kgf·cm. Wpisz własne zweryfikowane limity. Procent to stosunek bezwzględnego momentu do progu. Znak momentu opisuje kierunek, a bark uwzględnia model dwóch sprężyn. Model pomija przyspieszenie, tarcie, nagrzewanie, obrót podstawy, skręt i siłę zacisku.
191. Środek masy XYZ w mm to średnia ważona środków części, płyty i ładunku. Stalowa płyta 340 × 340 × 7 mm ma nominalnie 6,35 kg. Stały zespół obudowy, elektroniki i napędów w podstawie przyjęto jako 400 g w punkcie (0, 0, 62) mm. Zastąp obie masy pomiarami. Obiekty sceny są przeszkodami, ich ciężar nie obciąża płyty w obliczeniach.
192. Cofnięcie podpór zmniejsza prostokąt podparcia o tę samą odległość z czterech stron. Zero odpowiada podparciu całej płyty. Panel pokazuje najmniejszą odległość rzutu środka masy od krawędzi i moment względem niej. W modelu z klockiem 18 g najmniejszy moment przy krawędzi wynosi 10,3 N·m w bezruchu, a przy zatrzymaniu w 0,05 s 6,8 N·m. Przy zatrzymaniu w 0,03 s z ładunkiem 100 g płyta mogłaby się przechylić. Płyta z aluminium byłaby około trzy razy lżejsza i wymaga ponownego sprawdzenia. Wynik zerowy oznacza granicę, ujemny wskazuje wyjście poza podparcie. Zakładamy poziomy, sztywny stół i brak sił bocznych.

## 193–196 • mapa i raport

193. Zakres statyczny w gramach jest przecięciem przedziałów wynikających z trzech warunków |moment bez ładunku + masa × ramię siły| ≤ próg oraz czterech krawędzi. Na krawędzi podparcia zapas jest zerowy. Z powodu sprężyn dolna granica może przekroczyć zero. Wartości są zaokrąglone.
194. Wybierz Z końcówki w mm i Oblicz mapę. Siatka ma 435 punktów co 25 mm. X rośnie od dołu do góry, Y w lewo. Narzędzie pionowe, rozwarcie 25 mm, skręt serwa 90°. Dla dodatniej masy planer sprawdza również bryłę klocka 75 × 25 × 15 mm ze środkiem 5,5 mm nad końcówką. Dla zera sprawdza pusty chwytak.
195. Kliknięcie próbki pokazuje szczegóły. IK oznacza brak rozwiązania w limitach. Dalej sprawdzane są kolizje w pozycji, podparcie i momenty. Kolor pokazuje pierwszy niespełniony warunek. Kontrole nie potwierdzają drogi dojścia ani możliwości podniesienia elementu. Zmiana parametrów kasuje mapę. Przycisk Bieżąca pozycja przywraca podgląd statyki aktualnych kątów bez kontroli kolizji.
196. Eksport JSON zawiera ustawienia, kąty, wynik dla aktualnej pozycji i obliczone próbki. Bez mapy lista grid jest pusta. Zapis nie zmienia projektu.
