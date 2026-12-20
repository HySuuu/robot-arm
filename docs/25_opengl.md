# Studio 3.0 • widok 3D

STUDIO3.cmd instaluje dodatkowo requirements-gl.txt w .venv-qt. Zależność jest opcjonalna. Po błędzie instalacji można ponowić próbę przez polecenie PowerShell

```powershell
.\.venv-qt\Scripts\python.exe -m pip install -r requirements-gl.txt
```

Poza Windows użyj tego samego środowiska co dla requirements-studio3.txt. Wymagany jest zgodny sterownik OpenGL 3.3, a na Linuksie również EGL. W razie problemu ze startem wykonaj `python -m studio3 --cpu`. W systemie Windows działa też `.\STUDIO3.cmd --cpu`. Studio nie zmienia firmware ani ustawień portu szeregowego.

## Sterowanie

Wybierz tryb ręczny lub edytor sekwencji. Zostaw zaznaczoną opcję Widok → Model STL. Menu 3D udostępnia narzędzia po pierwszej udanej klatce.

| Czynność | Obsługa |
| --- | --- |
| Obrót | Przeciągnij lewym przyciskiem |
| Przesunięcie | Przeciągnij prawym lub środkowym przyciskiem |
| Zoom | Obróć kółko myszy |
| Zaznaczenie | Kliknij widoczną część. Kliknij tło, aby odznaczyć |
| Widoki | 3D → Kamera → Perspektywa, Izometria, Przód, Bok lub Góra |
| Rozstrzelenie | E lub 3D → Rozstrzelony |
| Powrót | Widok → Przywróć kamerę |
| Zmiana silnika | 3D → Wymuś CPU. Odznacz, aby ponowić próbę OpenGL |

## Implementacja i ograniczenia

- 69–71. ModernGL renderuje do bufora poza ekranem. Qt wyświetla odczytaną klatkę i opisy. Światło kierunkowe i refleksy zależą od normalnej, widoku oraz przybliżonych parametrów PETG, stali, aluminium i gumy. Przypisania są wizualne, bez zmiany BOM i mas. Cień to rzut na płaszczyznę stołu. Nie ma wzajemnego zacieniania części.
- 72–74. Kamera ma rzut perspektywiczny oraz ortograficzny. Kanał alfa bufora przed eksportem zawiera identyfikator widocznej powierzchni po teście głębokości. Zaznaczenie podświetla element i pokazuje jego nazwę.
- 75. Widok rozstrzelony odsuwa 20 siatek STL i ukrywa osprzęt, przewody oraz przeszkody. Położenia i linie opisowe służą do oglądania. Nie wyznaczają kolejności montażu. Ostrzeżenia dotyczą modelu złożonego. Przy małym oknie można odpiąć panele i użyć F11.
- 76. Zmiana kamery wykorzystuje poprzedni bufor geometrii. Zmiana kątów odtwarza siatki na CPU. Dłuższy bok bufora jest ograniczony do 2048 pikseli. W razie problemu z kontekstem lub shaderami program próbuje wyświetlić ten sam model przez OpenCV. Gdy brakuje STL, pozostaje schemat.
- 3D → Informacje o rendererze pokazuje nazwę sterownika. 3D → Pomiar FPS zatrzymuje odtwarzanie i obraca kamerę przez pięć sekund. Wynik obejmuje generowanie obrazu, odczyt bufora i obsługę Qt. Nie mierzy odświeżania monitora ani odtwarzania ruchu. Esc przerywa pomiar. Wynik zależy od rozmiaru okna, DPI, sprzętu i sterownika.

## Testy

`python -m pytest -q tests studio3` uruchamia testy projektu i Qt. Testy OpenGL wymagają moderngl i kontekstu 3.3. W środowisku testowym bez monitora użyto Qt offscreen i Mesa llvmpipe. Sprawdzenie na docelowej karcie i Windows pozostaje do wykonania.
