# Audyt dokumentacji • 501 i 520

Porównano instrukcje, kosztorys R7, STL, konfigurację, firmware i program. **Nie sprawdzano prawdziwych części.**

## Znalezione niezgodności

| Obszar | Co się nie zgadzało | Stan |
| --- | --- | --- |
| Model 3D, adapter Jengi | odwrócony o 180° i wsunięty 2,15 mm za głęboko, więc otwory blokady nie leżały na jednej osi | poprawiony model, STL i TCP Jengi bez zmian |
| Model 3D, korpus adaptacyjny | ta sama głębokość, TCP krótszy o 2,15 mm | poprawione, profil ma wersję 2 |
| Wsporniki sprężyn | obrotnica nie ma czterech otworów, choć wsporniki mają | Jenalek wybrał [wiercenie po druku](04_montaz.md) |
| Kolejność montażu | po założeniu serwa barku nie ma dostępu do śruby serwa podstawy, a po obrotnicy do śrub wsporników | poprawiona kolejność |
| Rysunki montażu | starsza rewizja i części, których już nie ma | 15 nowych rysunków z bieżących STL |
| Śruby | brak M3×16, M3×18, M4×20 stożkowych i M3 chwytaka adaptacyjnego | dopisane do [drobnych](02_bom.md) i do arkusza Drobne w kosztorysie |
| Druk | ramię i przedramię nie mieszczą się na stole 220 × 220 mm bez obrotu, dwie części wymagają podpór | dopisane |
| Długości przewodów | za krótkie dla nadgarstka, obrotu i chwytaka | policzone z modelu, schemat zmieniony |
| Szybkozłącze | luz na wysokość tylko 0,05 mm, na boki 0,6 mm na stronę | próba pasowania po druku |
| Wysokość gniazda | ze STL wychodzi 76,5 mm, model przyjmuje 76,85 mm | zmierz po montażu, potem [skalibruj TCP](80_kalibracja.md) |

## Zgodność źródeł

| Porównanie | Jak sprawdzane |
| --- | --- |
| BOM, karta kompletacji i kosztorys z R7 | tools.check_documents, blokuje wydanie |
| Piny, adres, impulsy i limity z firmware | test_manual i tools/sync_config.py |
| Rysunki montażu z krokami instrukcji | test_manual |
| Długości przewodów z modelem | test_manual |
| STL z wymiarami części | testy geometrii i tools.check_prints |
| Komunikaty ERR z firmware | test_manual |
| PDF z rozdziałami źródłowymi | skrót w tytule pliku, test_manual |
| Odsyłacze między dokumentami | tools.audit_r2 |

Opisu nie da się w pełni sprawdzić testem. Pierwsza osoba składająca ramię powinna notować każdy niejasny krok.

## Otwarte

- cztery decyzje z [raportu końcowego](77_raport_koncowy.md)
- zabezpieczenie prętów sprężyn przed wysunięciem, bo projekt go nie określa
- przelotka i mocowanie wiązki przy otworze pokrywy
- [lista otwartych pomiarów](84_otwarte_pomiary.md)
- starsze rozdziały opisują etap, w którym powstały, i mogą mieć wcześniejsze liczby. Przy różnicy obowiązuje [instrukcja techniczna](instrukcja_techniczna.pdf)

## PDF

```bash
python -m tools.manual
```

Potrzebne są pandoc oraz Chrome albo Edge. Po zmianie rozdziału lub rysunku wygeneruj PDF ponownie, bo test porównuje skrót źródeł.
