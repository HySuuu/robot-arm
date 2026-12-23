# Układ okien • etapy 453–460

## Gotowe układy

**Panele → Układ** ustawia panele do zadania:

| Układ | Widoczne panele |
|---|---|
| Sterowanie ręczne | Osie |
| Edycja sekwencji | Sekwencja, szersza |
| Podgląd 3D | Sam model |
| Wszystkie panele | Osie i Sekwencja |

**Zapisz jako własny…** zapamiętuje bieżące ustawienie pod nazwą.

## Monitory

Położenie okna i paneli zapisuje się osobno dla każdego zestawu monitorów, na przykład laptopa i laptopa z ekranem na biurku. Liczą się rozdzielczość, położenie i skala. Program pamięta 8 ostatnich zestawów. Nowy zestaw zaczyna od ostatniego układu.

Po odłączeniu monitora okna, których nie da się złapać za pasek tytułu, wracają na najbliższy ekran. Okna częściowo wysunięte, ale nadal dostępne, zostają na miejscu.

## Małe ekrany i skala Windows

Okno wyższe niż ekran dostaje przewijanie. Przycisk Stop w stanowisku serwisowym i w blokach zostaje wtedy pod przewijaną częścią, zawsze widoczny. Podgląd jest rysowany w pikselach ekranu, więc jest ostry przy 125–200%.

```bash
python -m tools.ui_check raport
python -m tools.ui_check raport --screen 1366x768@125
```

Polecenie otwiera główne okno i 17 pomocniczych w obu motywach, zapisuje zrzuty i wypisuje obcięte elementy. Domyślnie sprawdza 1366×768 przy 100, 125 i 150%, 1280×720 przy 125% oraz 1920×1080 przy 200%. Dla wszystkich nie ma uwag. Monitory są tu udawane, a czcionki inne niż w Windows, więc próba na prawdziwym komputerze nadal jest potrzebna.

## Kontrast

Tekst w obu motywach ma kontrast co najmniej 4,5, a ramki pól i przycisków co najmniej 3, zgodnie z WCAG 2. Pilnuje tego test. Nie obejmuje on napisów rysowanych na obrazie z kamery i na modelu 3D.

## Obrót modelu

Schemat, podgląd CPU i OpenGL korzystają z `host/simulation/camera.py`. Azymut to kierunek, z którego patrzy kamera, liczony od osi X. Dodatnia elewacja oznacza widok z góry. Widoki Przód, Bok i Góra działają teraz także bez OpenGL.

## Reset

**Panele → Przywróć układ** czyści położenie okien dla wszystkich zestawów monitorów i ustawia panele fabrycznie. Zostają projekt, historia zmian, własne układy, profile gestów, narzędzie, kalibracja i motyw.
