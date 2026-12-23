# Scena 3D • etapy 461–468

## Zaznaczanie

Kliknij część lewym przyciskiem. Podgląd pokaże jej nazwę, środek, obrót i osie: X czerwona, Y zielona, Z niebieska. Osie wyłączysz w **3D → Analiza modelu → Osie zaznaczonej części**. Śruby, serwa i przewody nie mają zapisanego własnego układu, więc osi nie pokazują. Bez OpenGL działa samo zaznaczanie, a nazwa pojawia się na pasku stanu.

## Kolizje

Obie części w kolizji są czerwone: część ramienia, płyta, obiekt sceny, przewód lub niesiony klocek. Zaznaczona część pozostaje pomarańczowa. To podgląd bieżącej pozycji. Trasę nadal sprawdza osobna kontrola przed ruchem.

## Przekrój

**3D → Analiza modelu → Przekrój modelu…** otwiera okno z suwakiem. Zakreskowana powierzchnia to przecięty materiał, a puste wnętrza pozostają puste. Przycisk **Przez środek zaznaczonej części** ustawia płaszczyznę sam. Linijka mierzy punkty na płaszczyźnie przekroju. Przekrój wymaga OpenGL.

## Przesuwanie obiektów

Włącz **Scena → Przesuwaj obiekty myszą** i przeciągnij obiekt. Staje na najwyższej powierzchni pod sobą: na blacie, płycie podstawy albo innym obiekcie. Położenie zaokrągla się do 1 mm, a z klawiszem Shift do 5 mm. Przeciąganie poza obiektami nadal obraca kamerę. Ctrl+Z cofa cały ruch.

**Scena → Obiekty i grupy…** przesuwa i obraca o podaną wartość, stawia na stole, usuwa i łączy obiekty. Grupa porusza się jak jedna bryła, także przy przeciąganiu myszą.

Projektu z grupami nie otworzy starsza wersja Studio. Projekt bez grup zapisuje się tak samo jak dotąd.

## Szablony stanowisk

**Scena → Szablony stanowisk** otwiera w nowej karcie klocki na blacie, gotową wieżę, przeniesienie z przeszkodą albo matę z pojemnikami. Bieżące stanowisko można zapisać do pliku JSON i wczytać później.

```bash
python -m studio3 --template "Mata i pojemniki"
python -m studio3 --template moje.stanowisko.json
```

Pojemniki to uproszczone bryły 60 × 60 × 30 mm do planowania, a nie projekt części.

## Skala plików STL

```bash
python -m tools.stl_scale nowy_plik.stl
```

Program porównuje wymiary z częścią o tej samej nazwie z `hardware/stl`. Dla nieznanej części sprawdza, czy największy wymiar mieści się między 5 a 400 mm. Pliku nie zmienia. To samo robi **Scena → Sprawdź skalę STL…**. Wszystkie 26 plików z repozytorium mieści się w tym zakresie.
