# Studio 3.14 • wznowienie wieży offline

229. W oknie Wizja wybierz Klocki Jenga, zmapuj cztery kolory i zakończ poprzednią obserwację. Kliknij Wznów wieżę i zaznacz pola w [tabeli](68_wieza_wielowarstwowa.md) albo wpisz je w polu tekstowym. Potrzebny jest co najmniej jeden luźny klocek.
230. Wpisz auto tylko dla podstawy z osobno widocznymi klockami. Środek musi być do 4 mm od pola, a oś do 5° względem wzorca z uwzględnieniem obrotu o 180°. Detektor może pominąć połączone kontury.
231. Dla stykających się klocków wpisz wszystkie zajęte pola, np. 1 2 3 5. Pola warstw nieparzystych (1–3, 7–9, 13–15) leżą kolejno w kierunku +X, a parzystych w kierunku +Y. Niższe warstwy muszą być pełne. Dla wyższych warstw ustaw [pozycję kamery](42_obserwacja.md). Wysokość wynika z wpisu operatora.
232. Sprawdź listę wykrytych i ręcznie zadeklarowanych pól oraz liczbę luźnych klocków. Odrzuć wynik przy brakach, przesunięciu lub przechyleniu. Program dopuszcza pola bez potwierdzenia obrazem, nawet całą warstwę. Niezgodny wykryty klocek w obrysie wieży blokuje plan.
233. Planer sprawdza nominalny zapas podparcia 2 mm. Łączną liczbę klocków ogranicza zasięg ramienia, obecnie 18. Zajęte pola są przeszkodami od pierwszego ruchu i nie trafiają do kolejki pobrań.
234. Najpierw uzupełniane są luki bieżącej warstwy. Plan częściowy może skończyć się wcześniej, gdy zabraknie prób lub dopuszczalnej trasy.
235. Dla kamery po obliczeniach wymagana jest świeża klatka. Zmiana wykrytych pól lub [zmiana sceny](51_zmiana_sceny.md) wymaga ponownego potwierdzenia. Niewidocznych klocków nie można tak zweryfikować.
236. Odtwarzanie 3D pokazuje stan początkowy i nowe ruchy. Raport JSON zapisuje initial (field, visible_id lub null dla wpisu bez obserwacji), planned (nowe ruchy), completed (razem z początkowymi) i count (cel). Model zakłada idealne pozycje pól. Nie steruje ramieniem.
