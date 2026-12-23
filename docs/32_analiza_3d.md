# Studio 3.3 • analiza modelu

Uruchom STUDIO3.cmd i przejdź do sterowania ręcznego. Włącz Widok → Model STL i wyłącz 3D → Wymuś CPU. Po pierwszej klatce OpenGL otwórz **3D → Analiza modelu**. Tryb CPU pozostaje dostępny bez narzędzi analizy OpenGL.

## 141–143 • materiały, cienie i okluzja

PETG, stal, aluminium i guma mają różne rozproszenie połysku i odbicia zależne od kąta widzenia. To wizualne przypisania według nazwy części, bez zmian mas i BOM. Menu 3D → Cienie kierunkowe steruje mapą głębokości 1536 × 1536 z filtrem dziewięciu próbek. Cienie obejmują model i podłoże. Przy zmianie położenia kamery mapa jest ponownie wykorzystywana.

Okluzja otoczenia (SSAO) przyciemnia zagłębienia na podstawie głębokości widocznych pikseli. Przy krawędziach mogą wystąpić artefakty. Jeśli obrót jest zbyt wolny, wyłącz SSAO oraz cienie i powtórz pomiar FPS w tym samym rozmiarze okna.

## 144–146 • oglądanie wnętrza i pomiary

- Kliknij część i włącz **Przezroczysta zaznaczona część**. Obraz łączy 32% koloru zaznaczenia z widokiem bez tej części. Kliknięcie i pomiar nadal dotyczą najbliższej powierzchni. Kliknij tło, aby usunąć zaznaczenie.
- **Przekrój modelu** pozwala zachować jedną stronę płaszczyzny X, Y lub Z. Przykładowo Y ≥ 0 odsłania wnętrze w widoku z przodu. Pomarańczowa krawędź wskazuje cięcie. Przekrój nie tworzy zaślepek, nie zmienia STL ani kolizji.
- Włącz **Odległość** i kliknij dwie widoczne powierzchnie. Wynik pokazuje odległość w przestrzeni i różnice współrzędnych w mm. Trzeci punkt zaczyna kolejną parę. Kliknięcie tła, zmiana pozycji lub przekroju kasuje pomiar. Między punktami można obracać kamerę. W widoku rozstrzelonym mierzysz położenia rozsunięte. Wynik zależy od rozdzielczości obrazu i bufora głębokości. Liczba wyświetlanych miejsc po przecinku nie określa dokładności mechanicznej.

## 147–148 • obciążenia i zasięg

**Momenty statyczne ogniw** pokazują wartości bezwzględne dla barku, łokcia i nadgarstka. Model R2 przyjmuje [masę z ustawień druku](58_dynamika.md), klocek 18 g i parę sprężyn barku. Zielony odpowiada 0, żółty 10, czerwony 20 lub więcej kgf·cm. Zaznaczenie oraz ostrzeżenia mogą przesłaniać kolory. To skala momentów statycznych. Nie wyznacza naprężeń materiału ani dopuszczalnego udźwigu.

**Przestrzeń robocza • warstwa Z** włącza chmurę końcówki w paśmie ±10 mm wokół zadanej wysokości. Przykład dla Z = 100 mm obejmuje wysokości od 90 do 110 mm. Kolor chmury geometrycznej przechodzi od turkusowego na dole do pomarańczowego na górze. Próbki nie uwzględniają kolizji. Przy aktywnej mapie planera filtr zachowuje jej kolory obciążenia i kolizji. Brak próbek w warstwie nie dowodzi nieosiągalności. **Usuń przekrój i filtr Z** przywraca pełny zakres. Chmurę wyłączysz w Widok → Zasięg R2.

Punkty pomiarowe, przekrój i filtr są tymczasowe. Format .robotarm pozostaje zgodny z wersją 3.2.
