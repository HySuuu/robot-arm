# Zestawienie materiałowe (BOM)

> **R2** · Zestawienie dotyczy Jengi. Uwzględnij dodatkowo parę sprężyn, pręt i mocowania według [listy kompensacji](45_kompensacja.md). Koszt i wykonanie tych elementów wymagają potwierdzenia. R7 ich nie obejmuje.

Zakupy według [kosztorysu R7](07_kosztorys.md) z 20.12.2026, źródło [Botland_R7.xlsx](Botland_R7.xlsx).

## Elementy ujęte w kosztorysie
| Poz. | Element | Ilość | Cena jedn. | Razem |
| --- | --- | --- | --- | --- |
| 1 | Serwo PowerHD LF-20MG, 20 kg·cm, 180° (bark, łokieć) | 2 | 99,90 zł | 199,80 zł |
| 2 | Serwo TowerPro MG946R, 13 kg·cm, 200° (podstawa, nadgarstek) | 2 | 69,00 zł | 138,00 zł |
| 3 | Serwo MG-90S • obrót i dwa chwytaki | 3 | 22,90 zł | 68,70 zł |
| 4 | Sterownik serw Joy-IT Motorino ARD-Moto3 (PCA9685) | 1 | 79,00 zł | 79,00 zł |
| 5 | Cytron Maker Uno | 1 | 37,90 zł | 37,90 zł |
| 6 | Mean Well LRS-100-5, 5 V, 18 A, 90 W | 1 | 79,90 zł | 79,90 zł |
| 7 | Wyłącznik roboczy IRS-101-8C/D • 12 V DC, 20 A | 1 | 2,90 zł | 2,90 zł |
| 8 | Czujnik nacisku FSR Ø7,6 mm, 2 g–1,5 kg, długie wyprowadzenia | 2 | 20,00 zł | 40,00 zł |
| 9 | Gniazda 5 × 20 mm z przewodami, 10 szt. | 1 | 10,60 zł | 10,60 zł |
| 10 | Kradex Z2A W, wentylowana 178 × 147 × 90 mm | 1 | 19,90 zł | 19,90 zł |
| | **Razem brutto bez dostawy** | | | **676,70 zł** |

## Do dokupienia (drobne)
| Element | Ilość | Uwagi |
| --- | --- | --- |
| Łożysko 608-2RS 8×22×7 | 1 | bark, poza R7 |
| Kabel micro-USB z transmisją danych | 1 | do Maker Uno |
| Śruba M3×25 + nakrętka | 3 | czopy przegubów |
| Śruba M3×12 + nakrętka | 16 | uszy serw |
| Śruba M3×10 | 4 | szczęki do listew (wkręcane w plastik) |
| Śruba M3×10 | 4 | pokrywa do skrzynki |
| Śruba M3×6 | 4 | Maker Uno do dystansów |
| Śruba M4×10 + podkładka M4 | 4 | skrzynka do platformy |
| Żywica epoksydowa 2-składnikowa | 1 | orczyki dużych serw |
| Przewód 3-żyłowy 0,2–0,35 mm², koszulki termokurczliwe | ok. 2,5 m | przedłużki serw (kanały 2–5), [długości](05_elektronika.md) |
| Przewody zasilania serw (czerwony, czarny) | wg trasy | przekrój dobrać do zabezpieczenia i zacisków, [zasilanie](05_elektronika.md) |
| Wkładki bezpiecznikowe 5 × 20 mm | wg doboru | wartość wymaga decyzji, [zasilanie](05_elektronika.md) |
| Rezystor 10 kΩ | 1 | dzielnik FSR, A0; drugi czujnik z R7 nie ma przypisanego wejścia |
| Platforma: płyta 340 × 340 × 7 mm, 4 gwinty M4 | 1 | stal, bez profili |
| Opaski zaciskowe, guma/taśma antypoślizgowa | – | przewody, szczęki |

## Brakujące w projekcie, do potwierdzenia

Te otwory są w plikach STL, ale śrub do nich nie było w żadnym zestawieniu. Długości policzono z modelu, dlatego przed zakupem sprawdź je na wydrukach. Lista nie zmienia kosztorysu R7.

| Element | Ilość | Miejsce |
| --- | --- | --- |
| Śruba M3×16 + podkładka i nakrętka | 1 | adapter Jengi do bazy chwytaka |
| Śruba M3×18 + nakrętka | 1 | pokrętło szybkozłącza |
| Śruba stożkowa M4×20 + nakrętka | 4 | wsporniki sprężyn, [otwory do wywiercenia](04_montaz.md) |
| Śruby M3 z nakrętkami | 3 | osie palca i stopek chwytaka adaptacyjnego, opcja |

## Części drukowane
| Plik | Ilość |
| --- | --- |
| podstawa_dol | 1 |
| podstawa_pokrywa | 1 |
| obrotnica | 1 |
| ramie | 1 |
| przedramie | 1 |
| nadgarstek | 1 |
| chwytak_baza | 1 |
| zebatka | 1 |
| listwa_przednia | 1 |
| listwa_tylna | 1 |
| szczeka_przednia | 1 |
| szczeka_tylna | 1 |
| czop_lozysko | 1 |
| czop | 2 |
| wspornik_A | 1 |
| wspornik_B | 1 |
| gniazdo_nadgarstka | 1 |
| pokretlo_blokady | 1 |
| adapter_Jenga | 1 |

## Kontrola kompletacji R2

[Lista do odhaczania](kompletacja.csv) zawiera też wkręty do uszu dwóch MG-90S.
Zestaw M3 może pokryć pozycje z tabeli. Nie doliczaj go ponownie.
[Kontrola długości i mocowań](16_odbior.md) poprzedza montaż.
