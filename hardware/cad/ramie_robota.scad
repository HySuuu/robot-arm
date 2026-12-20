// =====================================================================
//  RAMIĘ ROBOTA STEROWANE GESTAMI – części do druku 3D
//  Projekt parametryczny, OpenSCAD 2021.01 lub nowszy
//  (zalecany 2024+ z silnikiem Manifold – render trwa sekundy)
// =====================================================================
//
//  JAK UŻYWAĆ
//  1. Otwórz plik w OpenSCAD. Domyślnie widać złożenie z serwami (F5).
//  2. Okno > Customizer: wybierz CZESC, potem F6 (render) i F7 (STL).
//     Z linii poleceń, np.:
//       openscad -D 'CZESC="ramie"' -o ramie.stl ramie_robota.scad
//  3. Każda część jest już ustawiona do druku (płaską stroną w dół).
//
//  Wymiary serw pochodzą z rysunków producentów (sekcja „Wymiary serw”).
//  Gniazda mają luz 0,3 mm, otwory w uszach są wydłużone, a wgłębienia
//  na orczyki mają zapas na żywicę. Mimo to po zakupie przyłóżcie
//  suwmiarkę do serw i najpierw wydrukujcie PODSTAWA_POKRYWA (szybki
//  wydruk) – sprawdź obudowę, kołnierz i oś MG946R według docs/09_serwa.md.
//
//  CZĘŚCI DO DRUKU (16 sztuk)
//    podstawa_dol      1×  skrzynka na elektronikę (Maker Uno + Motorino)
//    podstawa_pokrywa  1×  pokrywa z gniazdem serwa podstawy (MG946R)
//    obrotnica         1×  talerz obrotowy z wieżą barku (LF-20MG)
//    ramie             1×  ramię 200 mm, gniazdo łokcia (LF-20MG)
//    przedramie        1×  przedramię 180 mm, gniazdo nadgarstka (MG946R)
//    nadgarstek        1×  widełki nadgarstka + gniazdo obrotu (MG-90S)
//    chwytak_baza      1×  baza chwytaka z prowadnicami obu listew
//    zebatka           1×  zębnik na orczyku serwa chwytaka
//    listwa_przednia   1×  listwa zębata przednia (drukować górą w dół)
//    listwa_tylna      1×  listwa zębata tylna (drukować płasko, jak w STL)
//    szczeka_przednia  1×  szczęka na listwie przedniej
//    szczeka_tylna     1×  szczęka na listwie tylnej
//    czop_lozysko      1×  czop barku (w łożysku 608)
//    czop              2×  czopy łokcia i nadgarstka (ślizgowe)
//
//  CHWYTAK UNIWERSALNY – OBIE SZCZĘKI RUCHOME
//  Jeden zębnik w środku, dwie listwy zębate po jego bokach: obie
//  szczęki rozjeżdżają się symetrycznie, przedmiot zostaje na osi
//  chwytaka. Rozwarcie 5–90 mm (każda szczęka przesuwa się o 42,5 mm,
//  zębnik 20 z, serwo obraca się o 162°). Docisk ok. 7 N (MG-90S, 6 V),
//  z gumą na szczękach to wystarcza na przedmioty do kilkuset gramów.
//  Pole chwytu 12 × 43 mm, w środku pionowy rowek V, który centruje
//  przedmioty okrągłe (ołówek, rurka, wałek 4–30 mm). Za polem chwytu
//  na obu szczękach jest ogranicznik głębokości (2 mm).
//  Przykład – klocek Jenga (15 × 25 × 75 mm, ok. 10 g): chwytany za
//  boczne ścianki 75 × 15 mm przy rozwarciu 25 mm albo za czoła
//  25 × 15 mm przy rozwarciu 75 mm; 3 mm klocka wystaje poza szczęki. Klocki w warstwie układajcie z odstępem ok. 9 mm
//  (szczęka ma 8 mm). Na szczęki przyklejcie cienką gumę (np. taśmę
//  antypoślizgową).
//  Sterowanie: przy 90° serwa rozwarcie = 47,5 mm (tak składamy),
//  W [mm] ≈ 47,5 ± 0,5236 · (kąt − 90°); 5 mm ↔ ok. 9°, 90 mm ↔ ok. 171°
//  (kierunek zależy od serwa – sprawdźcie i ewentualnie odwróćcie znak).
//
//  DRUK: PETG (zalecany) lub PLA, warstwa 0,2 mm, 5 obrysów, wypełnienie
//  40 % (gyroid), góra/dół po 5 warstw. Podpory niepotrzebne.
//  PETG, bo zablokowane serwo nagrzewa się do 50–60 °C, a PLA mięknie
//  w okolicy 55–60 °C i pod stałym obciążeniem z czasem się odkształca.
//
//  WYTRZYMAŁOŚĆ (szacunek dla zablokowanego serwa, PETG):
//  ramiona, wieża, talerz, czopy: zapas ×4–30; zęby, szczęki: ×3–4.
//  Zębnik i listwa mają zarys ewolwentowy (20°) z luzem 0,4 mm.
//  Jedyne słabe miejsce: orczyk przykręcony samymi wkrętami (zapas ~1,4).
//  Dlatego ORCZYKI DUŻYCH SERW WKLEJ żywicą epoksydową we wgłębienia
//  płyt (zapas ~15). Wgłębienia są o 1,5 mm głębsze niż orczyk – żywica
//  wyrówna różnice między orczykami z różnych kompletów.
//
//  ŚRUBY (oprócz wkrętów z kompletów serw)
//    M3×12 + nakrętka  16×  uszy 4 dużych serw
//    M3×25 + nakrętka   3×  czopy przegubów
//    M3×10              4×  szczęki do listew (wkręcane w plastik)
//    M3×10              4×  pokrywa do skrzynki (wkręcane w plastik)
//    M3×6               4×  Maker Uno do dystansów
//    Żywica epoksydowa 2-składnikowa (5-minutowa) do wklejenia orczyków.
//
//  KOLEJNOŚĆ MONTAŻU (skrót)
//    1. Serwa ustaw elektronicznie na 90°, dopiero potem zakładaj orczyki.
//    2. Orczyki dużych serw wklej we wgłębienia (pokrywa obrotnicy, płyty
//       czynne ramion). Wkręty orczyka: przewierć 2 mm przez otwory
//       orczyka w płytę i wkręć wkręty z kompletu.
//    3. MG946R w pokrywę, obrotnicę z orczykiem na wałek, śruba centralna.
//    4. LF-20MG barku wsuń w wieżę od zewnątrz (uszy na zewnętrznej
//       ścianie, nakrętki w gniazdach od środka).
//    5. Łożysko 608 wciśnij w płytę bierną ramienia. Nasuń ramię na wieżę
//       przesunięte o ~3 mm w stronę orczyka, wciśnij orczyk na wałek,
//       przykręć śrubę centralną przez otwór w płycie, a z drugiej strony
//       czop_lozysko + M3×25 (kołnierz czopa wypełnia szczelinę).
//    6. Tak samo łokieć i nadgarstek (czop bez łożyska).
//    7. MG-90S obrotu w nadgarstek; bazę chwytaka nałóż na jego orczyk
//       i przykręć śrubą centralną ZANIM włożysz serwo chwytaka.
//    8. Serwo chwytaka w bazę (wkręty uszu). Listwy wsuń w prowadnice
//       od boku (przednia w płycie, tylna w ścianie tylnej) i ustaw obie
//       tak, żeby rozwarcie wyszło 47,5 mm (po 21,25 mm od położenia
//       minimalnego). Orczyk dwuramienny serwa chwytaka włóż w gniazdo
//       od spodu zębnika i przykręć 2 wkrętami z kompletu. Serwo na 90°,
//       zębnik z orczykiem wsuń z góry
//       między listwy na wałek, śruba centralna. Przykręć obie szczęki.
// =====================================================================

/* [Część do wyświetlenia / eksportu] */
CZESC = "zlozenie"; // [zlozenie, podstawa_dol, podstawa_pokrywa, obrotnica, ramie, przedramie, nadgarstek, chwytak_baza, zebatka, listwa_przednia, listwa_tylna, szczeka_przednia, szczeka_tylna, czop_lozysko, czop]

/* [Podgląd złożenia: kąty przegubów] */
K_PODSTAWA   = 25;   // obrót podstawy
K_BARK       = 40;   // 0 = ramię poziomo
K_LOKIEC     = -55;  // 0 = przedramię w linii ramienia
K_NADGARSTEK = 10;
K_OBROT      = 0;    // obrót chwytaka wokół osi przedramienia
K_CHWYT      = 25;   // rozwarcie szczęk w mm (5–90; 25 lub 75 = klocek Jenga)
POKAZ_SERWA  = true;
POKAZ_KLOCEK = true;

/* [Hidden] */
$fn = 72;
E   = 0.01;
TOL = 0.3;            // luz na gniazda (zwiększ, jeśli drukarka „puchnie”)

// ---------------- Wymiary serw (rysunki producentów) ----------------
// LF-20MG: obudowa Power HD 40,7 × 20,5 × 39,5 mm – rysunek z karty
//   katalogowej Power HD HD-1501MG (ta sama obudowa): otwory w uszach
//   49,0 × 10,0 mm, długość z uszami 54,5 mm, spód uszu 26,0 mm nad
//   dnem, wierzch wałka 39,5 mm, wierzch założonego orczyka 43,5 mm.
// Wymiary odniesienia sprzed zamiany na MG946R, MG945: TowerPro (tabela A–F): A 42,7 (wierzch wałka), B 40,9
//   (długość), C 37 (wierzch obudowy), D 20 (szerokość), E 54 (z uszami),
//   F 26,8 (spód uszu nad dnem).
// MG-90S: TowerPro (ten sam rysunek): A 32,5, B 22,8, C 28,4, D 12,4,
//   E 32,1, F 18,5.
// Rozstawu otworów MG946R i MG-90S producent nie podaje – otwory są
// wydłużone (fasolki). Potwierdź dopasowanie przed montażem.
S_L          = 40.9;  // długość korpusu (wymiar odniesienia sprzed zamiany serwa)
S_W          = 20.5;  // szerokość korpusu (większa: LF-20MG)
S_SHAFT      = 10.2;  // oś wałka od bliższego końca korpusu (z rysunków)
S_FLANGE_L   = 54.5;  // długość z uszami
S_FLANGE_T   = 2.7;   // grubość uszu
S_EAR_X      = 49.2;  // rozstaw otworów wzdłuż (Power HD 49,0)
S_EAR_SLOT   = 1.6;   // skok środka jednej fasolki 1,6 mm (±0,8 mm)
S_EAR_Y      = 10;    // rozstaw otworów w poprzek
S_EAR_D      = 3.4;   // otwór w uszach pod śrubę M3
LF_FLANGE    = 26.0;  LF_SPLINE = 39.5;  LF_CASE = 36.5;   // LF-20MG
MG_FLANGE    = 26.8;  MG_SPLINE = 42.7;  MG_CASE = 37.0;   // geometria odniesienia, sprawdzić MG946R po dostawie
HT_LF        = 43.5 - LF_FLANGE;          // wierzch orczyka nad spodem uszu (rysunek)
HT_MG        = MG_SPLINE + 1 - MG_FLANGE; // orczyk ~1 mm ponad wałek
S_HORN_D     = 24;    // wgłębienie na orczyk okrągły (orczyki 20–24 mm)
S_HORN_TH    = 3;     // grubość orczyka
HORN_EXTRA   = 1.5;   // zapas głębokości wgłębienia (wypełnia żywica)
S_HORN_CENTER_D = 7.5; // dostęp do śruby centralnej orczyka

// Mikroserwo MG-90S (obrót nadgarstka, chwytak)
M_L          = 22.8;
M_W          = 12.4;
M_SHAFT      = 6;     // oś wałka od bliższego końca (z proporcji rysunku)
M_FLANGE     = 18.5;  // F: spód uszu nad dnem
M_CASE       = 28.4;  // C: wierzch obudowy
M_SPLINE     = 32.5;  // A: wierzch wałka
M_FLANGE_L   = 32.1;  // E
M_FLANGE_T   = 2.5;
M_EAR_X      = 27.8;  M_EAR_SLOT = 1.2;    // otwory 27,2 … 28,4 mm
M_EAR_D      = 1.8;   // otwór pilotowy pod wkręty z kompletu serwa
M_HORN_TOP   = M_SPLINE + 0.5 - M_FLANGE; // wierzch orczyka nad spodem uszu
M_HORN_LEN   = 35;    // wgłębienie na orczyk dwuramienny (z zapasem)
M_HORN_HUB   = 7.5;
M_HORN_TIP   = 5;
M_HORN_TH    = 2;
M_HORN_CENTER_D = 5;

// Łożysko 608-2RS (8 × 22 × 7)
B_OD = 22.2; B_W = 7; B_IN_CLEAR = 13;

// Śruby M3
M3 = 3.4; M3_PILOT = 2.8; M3_NUT_H = 2.6;
M3_NUT = 6.8;   // gniazdo sześciokątne (po narożnikach): nakrętka M3 ma 6,0–6,35, wydruk zwęża otwory

// Wyłącznik IRS-201-1A: ramka 25 × 30 mm (Botland); typowe wycięcie
// dla tej wielkości to 22,2 × 28,2 mm, ścianka 2 mm pod zatrzaski.
SW_CUT = [22.2, 28.2];

// ---------------- Geometria przegubów (wspólna) ----------------
// Każdy przegub: oś wzdłuż Y, ogniwo wychodzi wzdłuż +X.
// „Wieża” = dwie ściany: A (serwo, uszy na zewnątrz) i B (czop).
// „Widełki” następnego ogniwa obejmują wieżę z zewnątrz:
// płyta czynna przykręcona do orczyka, płyta bierna na czopie.
YA = 15.5; WALL_A = 5; GAP = 30; WALL_B = 6;
SPACER = 3.5;     // szczelina płyta–ściana B: pozwala nasunąć ramię na orczyk; wypełnia ją czop
PLATE_A = 8; PLATE_P = 9.5;              // dno pod orczykiem 3,5 mm, pod łożyskiem 2,5 mm
R = 17;                       // połowa wysokości ogniw
wA1 = YA - WALL_A;  wA2 = YA;             // ściana A:  10,5 … 15,5
wB2 = wA1 - GAP;    wB1 = wB2 - WALL_B;   // ściana B: −25,5 … −19,5
// płyta czynna zależy od wysokości serwa (ht = HT_LF albo HT_MG)
function pA1f(ht) = YA + ht - S_HORN_TH - HORN_EXTRA/2;   // orczyk w połowie zapasu
function pA2f(ht) = pA1f(ht) + PLATE_A;
pP2 = wB1 - SPACER;                       // płyta bierna: −38,5 … −29
pP1 = pP2 - PLATE_P;

L1 = 200;          // bark → łokieć
L2 = 180;          // łokieć → nadgarstek
Z_S = 30;          // oś barku nad obrotnicą
TT_D = 110; TT_T = 9;                       // 4,5 mm materiału nad orczykiem podstawy

BOX = 140; BOX_H = 52; BOX_WALL = 3; LID_T = 5;   // 52 mm: Maker Uno + Motorino (69 × 24 × 56) na dystansach
RING_OD = 104; RING_ID = 96;
TT_Z  = HT_MG - S_HORN_TH - HORN_EXTRA/2;  // spód obrotnicy nad pokrywą
RING_H = TT_Z - 0.3;                       // pierścień podpierający obrotnicę (0,3 mm luzu)
POSTS = [[62, 62], [62, -62], [-62, -62], [25, 62]];
UNO_HOLES = [[14, 2.5], [15.3, 50.7], [66.1, 7.6], [66.1, 35.5]];
BX = -65; BY = 13;                          // narożnik płytki Maker Uno

ROLL_X = 44; ROLL_T = 4;                    // płyta serwa obrotu w nadgarstku
// ---------------- Chwytak równoległy, dwie szczęki ruchome ----------------
// Zębnik w środku, listwa przednia i tylna po jego obu stronach – szczęki
// rozjeżdżają się symetrycznie względem osi chwytaka.
JENGA  = [75, 25, 15];      // klocek Jenga: długość, szerokość, grubość (mm)
W_MIN = 5;  W_MAX = 90;     // rozwarcie szczęk (odstęp powierzchni chwytu)
S_MAX = (W_MAX - W_MIN) / 2;  // skok każdej listwy (42,5 mm = 162° serwa)
G_M = 1.5; G_Z = 20; G_R = G_M * G_Z / 2;   // zębnik: moduł 1,5; 20 zębów; r = 15
G_X = 32;                   // oś serwa chwytaka
G_T = 8;                    // grubość zębnika i listwy przedniej
PIN_HUB = 4;                // tarcza pod zębami zębnika z gniazdem na cały orczyk
G_Z0 = -3 + M_HORN_TOP - M_HORN_TH - 0.5 + PIN_HUB;   // spód zębów / listew (z = 13)
PIN_DISC = M_HORN_LEN + 2*TOL + 2.4;   // średnica tarczy (orczyk 35 mm + ścianka)
JAW_T = 8;                  // grubość szczęk
JY0 = W_MIN / 2;            // powierzchnia chwytu przy minimalnym rozwarciu
RK_P = G_X + G_R;  RK_TIP = RK_P - 0.75 * G_M;  RK_ROOT = RK_P + 1.25 * G_M;  RK_BACK = 57.5;
RK_BACK_F = 62;             // listwa przednia szersza (do końca prowadnicy): miejsce na 2 śruby szczęki
RK_Y0 = -(JY0 + JAW_T);  RK_Y1 = S_MAX + 8;        // zakres listwy przedniej przy s = 0
RK2_X0 = 2*G_X - RK_BACK;   // tył listwy tylnej (6,5)
RK2_TOP = G_Z0 + G_T + 1;   // listwa tylna o 1 mm wyższa: belka szczęki nad zębnikiem
WALL_X = 6.2;               // przód ściany tylnej (prowadnica listwy tylnej)
GB_Y = 54;                  // połowa szerokości bazy
PLAT_X = [RK_ROOT + 0.2, 62];   // prowadnica listwy przedniej
DT_C = G_X + PIN_DISC/2 + 0.5 + 3.7;         // oś jaskółczego ogona: występ listwy omija tarczę zębnika
JAW_X0 = PLAT_X[1] + 4;     // początek ramienia szczęki
TIP = JAW_X0 + 36;  PAD_D = 12;      // koniec szczęk, głębokość chwytu
JAW_TOP = G_Z0 + G_T + 9;   // wierzch szczęk (z = 26)
JAW_Z0 = -17;               // dół pola chwytu (pole 43 mm)
LEDGE = 2;                  // ogranicznik głębokości na obu szczękach

// =====================================================================
//  Pomocnicze
// =====================================================================
// Kształt 2D (x, z) wyciągnięty w warstwę y1…y2
module yslab(y1, y2) translate([0, y2, 0]) rotate([90, 0, 0]) linear_extrude(y2 - y1) children();
// Kształt 2D (y, z) wyciągnięty w warstwę x1…x2
module xslab(x1, x2) translate([x1, 0, 0]) rotate([90, 0, 90]) linear_extrude(x2 - x1) children();

module std_window_2d()
    translate([-(S_L - S_SHAFT) - TOL, -S_W/2 - TOL]) square([S_L + 2*TOL, S_W + 2*TOL]);
// otwory w uszach – wydłużone wzdłuż osi serwa
module std_ears_2d(d = S_EAR_D, fn = 36) {
    c = S_SHAFT - S_L/2;
    for (sx = [-1, 1], sy = [-1, 1])
        hull() for (k = [-1, 1])
            translate([c + sx*(S_EAR_X/2 + k*S_EAR_SLOT/2), sy*S_EAR_Y/2]) circle(d = d, $fn = fn);
}
module std_ear_nuts_2d() std_ears_2d(M3_NUT, 6);

module micro_window_2d()
    translate([-(M_L - M_SHAFT) - TOL, -M_W/2 - TOL]) square([M_L + 2*TOL, M_W + 2*TOL]);
module micro_ears_2d() {
    c = M_SHAFT - M_L/2;
    for (sx = [-1, 1]) hull() for (k = [-1, 1])
        translate([c + sx*(M_EAR_X/2 + k*M_EAR_SLOT/2), 0]) circle(d = M_EAR_D, $fn = 24);
}

// Otwory na wkręty orczyka wierci się na miejscu przez otwory orczyka,
// bo ich układ zależy od orczyka – tu tylko dostęp do śruby centralnej.
module std_horn_holes_2d() circle(d = S_HORN_CENTER_D);
module micro_horn_2d(len = M_HORN_LEN)
    hull() {
        circle(d = M_HORN_HUB + 2*TOL);
        for (s = [-1, 1]) translate([s*(len/2 - M_HORN_TIP/2), 0]) circle(d = M_HORN_TIP + 2*TOL);
    }
module micro_horn_holes_2d() circle(d = M_HORN_CENTER_D);
module rounded_sq(size, r) offset(r = r) offset(delta = -r) square(size);
// zaokrąglenie narożników wypukłych (r) i wklęsłych (f) kształtu 2D
module round2d(r, f) offset(r = r) offset(delta = -r) offset(r = -f) offset(delta = f) children();

// =====================================================================
//  Elementy przegubu
// =====================================================================
// Obrys płyty widełek (x, z): koniec przy osi zaokrąglony, spód płaski do druku
module fork_profile(xend)
    hull() {
        circle(r = R);
        translate([-R, -R]) square([R, R]);
        translate([0, -R]) square([xend, 2*R]);
    }

// Widełki obejmujące wieżę poprzedniego ogniwa (oś przegubu w początku układu)
module u_fork(xend, ht, bearing = false) {
    pA1 = pA1f(ht); pA2 = pA2f(ht);
    difference() {
        union() {
            yslab(pA1, pA2) fork_profile(xend);
            yslab(pP1, pP2) fork_profile(xend);
        }
        // płyta czynna: wgłębienie na orczyk (z zapasem na żywicę)
        yslab(pA1 - E, pA1 + S_HORN_TH + HORN_EXTRA) circle(d = S_HORN_D + 2*TOL);
        yslab(pA1 - E, pA2 + E) std_horn_holes_2d();
        // płyta bierna: łożysko 608 albo otwór ślizgowy na czop
        if (bearing) {
            yslab(pP1 - E, pP1 + B_W) circle(d = B_OD);
            yslab(pP1 - E, pP2 + E) circle(d = B_IN_CLEAR);
        } else {
            yslab(pP1 - E, pP2 + E) circle(d = 8.3);
        }
    }
}

// Otwory wieży, oś przegubu w (xc, 0, 0)
module tower_cuts(xc) {
    translate([xc, 0, 0]) {
        yslab(wA1 - E, wA2 + E) { std_window_2d(); std_ears_2d(); }
        yslab(wA1 - E, wA1 + M3_NUT_H) std_ear_nuts_2d();          // nakrętki od środka
        yslab(wB1 - E, wB2 + E) circle(d = M3, $fn = 24);           // śruba czopa
        yslab(wB2 - M3_NUT_H, wB2 + E) circle(d = M3_NUT, $fn = 6);  // nakrętka czopa
    }
}

// Czop przegubu (druk: kołnierzem w dół)
module pin(bearing = false) {
    shaft = PLATE_P + 0.3;   // 0,3 mm luzu osiowego
    difference() {
        union() {
            cylinder(d = bearing ? 11.5 : 14, h = 2);
            cylinder(d = 7.9, h = 2 + shaft);
            translate([0, 0, 2 + shaft]) cylinder(d = 10, h = SPACER);
        }
        translate([0, 0, -E]) cylinder(d = M3, h = 20, $fn = 24);
    }
}

// =====================================================================
//  Ogniwo (ramię / przedramię): widełki na początku, wieża na końcu L
// =====================================================================
module wall_profile_dist(a2, L)
    hull() {
        translate([a2, -R]) square([L + 3 - a2, 2*R]);
        translate([L + 3, 0]) circle(r = R);
        translate([L + 3, -R]) square([R, R]);
    }

module link(L) {
    a2 = min(80, L - 42);    // koniec przewężenia
    a1 = a2 - 20;            // początek przewężenia
    pA1 = pA1f(HT_LF); pA2 = pA2f(HT_LF);   // bark i łokieć: LF-20MG
    difference() {
        union() {
            u_fork(a1, HT_LF, bearing = (L == L1));
            // przewężenie z szerokości widełek do szerokości wieży
            hull() {
                yslab(pA1, pA2) translate([a1 - 1, -R]) square([1, 2*R]);
                yslab(wA1, wA2) translate([a2, -R]) square([1, 2*R]);
            }
            hull() {
                yslab(pP1, pP2) translate([a1 - 1, -R]) square([1, 2*R]);
                yslab(wB1, wB2) translate([a2, -R]) square([1, 2*R]);
            }
            // ściany wieży na końcu
            yslab(wA1, wA2) wall_profile_dist(a2, L);
            yslab(wB1, wB2) wall_profile_dist(a2, L);
            // poprzeczka (pusta w środku – kanał na przewody)
            difference() {
                translate([a2, wB1, -R]) cube([L - 32 - a2, wA2 - wB1, 2*R]);
                translate([a2 - 1, wB2, -R + 5]) cube([L - 32 - a2 + 2, wA1 - wB2, 2*R - 10]);
            }
        }
        tower_cuts(L);
    }
}

// =====================================================================
//  Obrotnica z wieżą barku
// =====================================================================
module tower_profile() translate([-47, -Z_S]) square([47 + 22, Z_S + R]);

module turntable() {
    difference() {
        union() {
            cylinder(d = TT_D, h = TT_T);
            translate([0, 0, TT_T + Z_S]) {
                yslab(wA1, wA2) tower_profile();
                yslab(wB1, wB2) tower_profile();
                translate([-47, wB1, -Z_S]) cube([5, wA2 - wB1, Z_S + R]);   // tylna ściana
            }
        }
        // orczyk serwa podstawy od spodu (z zapasem na żywicę)
        translate([0, 0, -E]) cylinder(d = S_HORN_D + 2*TOL, h = S_HORN_TH + HORN_EXTRA + E);
        translate([0, 0, -E]) linear_extrude(TT_T + 2*E) std_horn_holes_2d();
        translate([0, 0, TT_T + Z_S]) tower_cuts(0);
    }
}

// =====================================================================
//  Podstawa: skrzynka + pokrywa
// =====================================================================
module box_2d(inset = 0) offset(r = 6 - inset) square(BOX - 12, center = true);

module lid() {
    difference() {
        union() {
            linear_extrude(LID_T) box_2d();
            translate([0, 0, LID_T]) difference() {
                cylinder(d = RING_OD, h = RING_H);
                translate([0, 0, -E]) cylinder(d = RING_ID, h = RING_H + 2*E);
            }
        }
        translate([0, 0, -E]) linear_extrude(LID_T + 2*E) { std_window_2d(); std_ears_2d(); }
        translate([0, 0, -E]) linear_extrude(M3_NUT_H + E) std_ear_nuts_2d();
        for (p = POSTS) translate([p[0], p[1], -E]) cylinder(d = M3, h = LID_T + 2*E, $fn = 24);
        translate([60, -45, -E]) cylinder(d = 12, h = LID_T + 2*E);              // przewody serw
    }
}

module box() {
    difference() {
        linear_extrude(BOX_H) box_2d();
        translate([0, 0, 3]) linear_extrude(BOX_H) box_2d(BOX_WALL);
        // USB płytki i gniazdo DC Motorino
        translate([-BOX/2 - E, BY + 3, 3 + 6]) cube([BOX_WALL + 2*E, 48, 38]);
        // wyłącznik zasilania serw: wycięcie + ścianka 2 mm pod zatrzaski
        translate([-40, -BOX/2, BOX_H/2]) {
            cube([SW_CUT[0], 2*BOX_WALL + 1, SW_CUT[1]], center = true);
            translate([0, 4, 0]) cube([SW_CUT[0] + 8, 4, SW_CUT[1] + 8], center = true);
        }
        // przykręcenie do stalowej platformy
        for (p = [[45, 55], [45, -55], [-45, -55], [-20, 55]])
            translate([p[0], p[1], -E]) cylinder(d = 4.5, h = 3 + 2*E);
    }
    // słupki pod śruby pokrywy
    for (p = POSTS) translate([p[0], p[1], 0]) difference() {
        translate([-5, -5, 0]) cube([10, 10, BOX_H]);
        translate([0, 0, BOX_H - 14]) cylinder(d = M3_PILOT, h = 15, $fn = 24);
    }
    // dystanse Maker Uno (otwory jak w Arduino Uno R3)
    for (h = UNO_HOLES) translate([BX + h[0], BY + h[1], 0]) difference() {
        cylinder(d = 6.5, h = 3 + 6);
        translate([0, 0, 3]) cylinder(d = M3_PILOT, h = 7, $fn = 24);
    }
}

// =====================================================================
//  Nadgarstek: widełki + płyta mikroserwa obrotu
// =====================================================================
module wrist() {
    difference() {
        union() {
            u_fork(ROLL_X + ROLL_T, HT_MG, bearing = false);   // nadgarstek: MG946R
            xslab(ROLL_X, ROLL_X + ROLL_T) translate([pP1, -R]) square([pA2f(HT_MG) - pP1, 2*R]);
        }
        xslab(ROLL_X - E, ROLL_X + ROLL_T + E) { micro_window_2d(); micro_ears_2d(); }
    }
}

// =====================================================================
//  Chwytak równoległy: zębnik + dwie listwy, obie szczęki ruchome
// =====================================================================
// Układ chwytaka: początek = tylna powierzchnia ściany tylnej (orczyk
// serwa obrotu), X do przodu, oś obrotu nadgarstka w y = z = 0.
// s = przesuw listew (0 … S_MAX): listwa przednia i szczęka po stronie −y
// jadą o −s, listwa tylna i szczęka po stronie +y o +s.
// Rozwarcie W = W_MIN + 2·s.

// rowek jaskółczy w prowadnicy (do odjęcia) / występ listwy
module dovetail(top_w, bot_w, depth, len, up = 0) hull() {
    translate([-top_w/2, 0, -E]) cube([top_w, len, E + up]);
    translate([-bot_w/2, 0, -depth]) cube([bot_w, len, E]);
}
DT2_Z = (G_Z0 + RK2_TOP) / 2;   // oś prowadnicy listwy tylnej
// występ listwy tylnej: spód równo ze spodem listwy (listwa drukuje się płasko),
// górna ścianka pod 45° – rowek w ścianie tylnej drukuje się bez podpór
module dovetail2_2d(gap) offset(delta = gap) polygon([[WALL_X + 0.3 + E, G_Z0], [WALL_X + 0.3 + E, DT2_Z + 2.2],
                                   [WALL_X - 2.7, DT2_Z + 5.2], [WALL_X - 2.7, G_Z0]]);

module gripper_base() {
    difference() {
        union() {
            xslab(0, WALL_X) translate([-GB_Y, -7]) rounded_sq([2*GB_Y, JAW_TOP + 7], 3);   // ściana tylna (do z = 26)
            translate([0, 0, -7]) linear_extrude(4) translate([0, -GB_Y]) rounded_sq([PLAT_X[1] + 2, 2*GB_Y], 6);   // płyta główna
            translate([PLAT_X[0], -GB_Y, -7]) cube([PLAT_X[1] - PLAT_X[0], 2*GB_Y, G_Z0 + 7]);   // prowadnica przednia
            for (y = [-GB_Y, GB_Y - 4]) translate([WALL_X - 1, y, -7]) cube([PLAT_X[0] - WALL_X + 2, 4, 10]);  // ścianki boczne
        }
        // orczyk serwa obrotu w ścianie tylnej (z zapasem 1 mm)
        xslab(-E, M_HORN_TH + 1) micro_horn_2d();
        xslab(-E, WALL_X + E) micro_horn_holes_2d();
        // gniazdo serwa chwytaka
        translate([G_X, 0, -7 - E]) linear_extrude(4 + 2*E) { micro_window_2d(); micro_ears_2d(); }
        // prowadnica listwy przedniej (luz 0,3 mm)
        translate([DT_C, -GB_Y - 1, G_Z0]) dovetail(5, 8, 3.5, 2*GB_Y + 2, 1);
        // prowadnica listwy tylnej w ścianie tylnej (luz 0,2–0,3 mm)
        yslab(-GB_Y - 1, GB_Y + 1) dovetail2_2d(0.2);
        // miejsce na tarczę zębnika w prowadnicy przedniej
        translate([G_X, 0, -3]) cylinder(d = PIN_DISC + 1.5, h = G_Z0 + 3 + E);
        // dostęp śrubokrętem do śruby centralnej serwa obrotu
        xslab(PLAT_X[0] - 1, PLAT_X[1] + 1) circle(d = 6);
    }
}
// śruby szczęk M3×10 (x, y przy s = 0), rozstaw 7 mm – łby się nie stykają
RK_BOLTS_F = [[RK_ROOT + 3.2, -(JY0 + JAW_T/2)], [RK_ROOT + 10.2, -(JY0 + JAW_T/2)]];
RK2_X1 = 2*G_X - RK_ROOT;                          // przód listwy tylnej (stopy zębów)
RK_BOLTS_R = [[(RK2_X0 + RK2_X1)/2, JY0 + JAW_T/2], [(RK2_X0 + RK2_X1)/2, JY0 + JAW_T/2 - 7]];
FOOT_Y = JY0 + JAW_T/2 - 7 - 4;                    // stopka szczęki tylnej nad listwą (do y = −4,5)

// Koło zębate o zarysie ewolwentowym (kąt przyporu 20°), luz 0,2 mm
function invp(rb, t) = [rb*(cos(t*180/PI) + t*sin(t*180/PI)), rb*(sin(t*180/PI) - t*cos(t*180/PI))];
function rotp(p, a) = [p[0]*cos(a) - p[1]*sin(a), p[0]*sin(a) + p[1]*cos(a)];
module gear_2d(z = G_Z, m = G_M, bl = 0.2) {
    r  = m * z / 2;
    rb = r * cos(20);
    ra = r + m;
    rf = r - 1.25 * m;
    psi  = (PI / (2*z) + (tan(20) - 20*PI/180) - bl / (2*r)) * 180 / PI;  // pół-kąt zęba na kole zasadniczym
    tmax = sqrt(pow(ra / rb, 2) - 1);
    fl = [for (i = [0 : 12]) rotp(invp(rb, tmax * i / 12), -psi)];
    fr = [for (i = [12 : -1 : 0]) [fl[i][0], -fl[i][1]]];
    tooth = concat([[rf*cos(psi), -rf*sin(psi)]], fl, fr, [[rf*cos(psi), rf*sin(psi)]]);
    union() {
        circle(r = rf + 0.01);
        for (i = [0 : z - 1]) rotate(i * 360 / z) polygon(tooth);
    }
}
// zębnik (w układzie własnym, oś w 0, spód w z = 0)
// pod zębami tarcza z gniazdem na pełny orczyk dwuramienny (35 mm);
// tarcza jest poniżej listew (0,4 mm luzu), rdzeń r = 12 mieści się między listwami
module pinion() difference() {
    union() {
        linear_extrude(G_T) gear_2d();
        translate([0, 0, -PIN_HUB]) cylinder(d = PIN_DISC, h = PIN_HUB - 0.4);
    translate([0, 0, -0.4 - E]) linear_extrude(0.4 + 2*E) gear_2d();   // zęby do tarczy – bez szczeliny 0,4 mm w powietrzu
        translate([0, 0, -PIN_HUB]) cylinder(r = 12, h = PIN_HUB + E);
    }
    translate([0, 0, -PIN_HUB - E]) linear_extrude(M_HORN_TH + 1 + E) micro_horn_2d();
    translate([0, 0, -PIN_HUB - E]) linear_extrude(G_T + PIN_HUB + 2*E) micro_horn_holes_2d();
}
// listwa przednia 2D (s = 0); tylna = ta sama obrócona o 180° wokół osi zębnika
module rack_2d(back = RK_BACK) {
    // ząb listwy: boki pod 20°, grubość na linii tocznej p/2 − 0,2 mm,
    // skrócona głowa (0,75 m), żeby nie podcinać zębnika 14 z
    p  = PI * G_M;
    s2 = (p / 2 - 0.2) / 2;
    ht = s2 - (RK_P - RK_TIP) * tan(20);
    hr = s2 + (RK_ROOT + 0.2 - RK_P) * tan(20);
    translate([RK_ROOT, RK_Y0]) square([back - RK_ROOT, RK_Y1 - RK_Y0]);
    for (yc = [for (j = [-2 : floor((RK_Y1 - 2) / p - 0.5)]) (j + 0.5) * p])
        polygon([[RK_ROOT + 0.2, yc - hr], [RK_TIP, yc - ht], [RK_TIP, yc + ht], [RK_ROOT + 0.2, yc + hr]]);
}
module rack2_2d() translate([G_X, 0]) rotate(180) translate([-G_X, 0]) rack_2d();
module rack_bolt_holes(rear, z0, h)
    for (b = rear ? RK_BOLTS_R : RK_BOLTS_F) translate([b[0], b[1], z0])
        cylinder(d = M3_PILOT, h = h, $fn = 24);
module rack_front() difference() {
    union() {
        translate([0, 0, G_Z0]) linear_extrude(G_T) rack_2d(RK_BACK_F);
        translate([DT_C, RK_Y0, G_Z0]) dovetail(4.4, 7.4, 3.2, RK_Y1 - RK_Y0);     // występ w prowadnicę
    }
    rack_bolt_holes(false, G_Z0 + G_T - 7.5, 7.5 + E);
}
module rack_rear() difference() {
    union() {
        translate([0, 0, G_Z0]) linear_extrude(RK2_TOP - G_Z0) rack2_2d();
        yslab(-RK_Y1, -RK_Y0) dovetail2_2d(0);                                     // występ w ścianę tylną
    }
    rack_bolt_holes(true, RK2_TOP - 8, 8 + E);
}
// profil szczęki w płaszczyźnie (x, z)
module jaw_profile(rear) round2d(1.5, 3) union() {
    if (rear) translate([RK2_X0, RK2_TOP]) square([JAW_X0 - RK2_X0, JAW_TOP - RK2_TOP]);   // belka nad zębnikiem
    else      translate([RK_ROOT, G_Z0 + G_T]) square([JAW_X0 - RK_ROOT, JAW_TOP - G_Z0 - G_T]);  // nakładka na listwę
    translate([PLAT_X[1] + 2, G_Z0 + 0.5]) square([TIP - PLAT_X[1] - 2, JAW_TOP - G_Z0 - 0.5]);
    translate([JAW_X0, 0]) square([TIP - JAW_X0, JAW_TOP]);                                  // ramię
    translate([TIP - PAD_D - 2, JAW_Z0]) square([PAD_D + 2, JAW_TOP - JAW_Z0]);         // pole chwytu
}
// szczęka w położeniu s = 0; sg = −1 przednia (strona −y), +1 tylna (+y)
module jaw(sg) {
    rear = sg > 0;
    yi = sg * JY0;                         // powierzchnia chwytu
    difference() {
        union() {
            yslab(min(yi, yi + sg*JAW_T), max(yi, yi + sg*JAW_T)) jaw_profile(rear);
            // szczęka tylna: stopka nad listwą (nad zębnikiem, 1 mm luzu) – miejsce na drugą śrubę
            if (rear) translate([RK2_X0, FOOT_Y, RK2_TOP]) cube([RK2_X1 - 0.4 - RK2_X0, yi - FOOT_Y + E, JAW_TOP - RK2_TOP]);
            // ogranicznik głębokości: przedmiot opiera się o niego czołem
            yslab(min(yi, yi - sg*LEDGE), max(yi, yi - sg*LEDGE))
                translate([TIP - PAD_D - 1.5, JAW_Z0 + 3]) rounded_sq([1.5, JAW_TOP - JAW_Z0 - 6], 0.7);
        }
        // pionowy rowek V 90° w polu chwytu: centruje wałki, ołówki, rurki
        translate([TIP - PAD_D/2, yi, JAW_Z0 - 1]) rotate(45) translate([-1.4, -1.4, 0]) cube([2.8, 2.8, JAW_TOP - JAW_Z0 + 2]);
        // śruby M3×10 (łeb przedniej w płytkim wpuście)
        zr = rear ? RK2_TOP : G_Z0 + G_T;
        for (b = rear ? RK_BOLTS_R : RK_BOLTS_F) translate([b[0], b[1], 0]) {
            translate([0, 0, zr - E]) cylinder(d = M3, h = JAW_TOP, $fn = 24);
            translate([0, 0, zr + 4]) cylinder(d = 6, h = JAW_TOP, $fn = 32);
        }
    }
}

// klocek chwycony za boczne ścianki (rozwarcie 25) albo za czoła (75)
module jenga_block(long = false) color("BurlyWood", 0.85)
    if (!long) translate([TIP - PAD_D, -JENGA[1]/2, (JAW_Z0 + JAW_TOP)/2 - JENGA[0]/2]) cube([JENGA[2], JENGA[1], JENGA[0]]);
    else       translate([TIP - PAD_D, -JENGA[0]/2, (JAW_Z0 + JAW_TOP)/2 - JENGA[1]/2]) cube([JENGA[2], JENGA[0], JENGA[1]]);

module gripper_assembly() {
    w = min(max(K_CHWYT, W_MIN), W_MAX);
    s = (w - W_MIN) / 2;
    color("Gold") gripper_base();
    if (POKAZ_SERWA) translate([G_X, 0, -3]) micro_dummy();
    translate([G_X, 0, G_Z0]) rotate(-s / G_R * 180 / PI) color("Orange") pinion();
    translate([0, -s, 0]) { color("DarkOrange") rack_front(); color("Orange") jaw(-1); }
    translate([0,  s, 0]) { color("DarkOrange") rack_rear();  color("Orange") jaw(1); }
    if (POKAZ_KLOCEK && abs(w - JENGA[1]) < 0.5) jenga_block();
    if (POKAZ_KLOCEK && abs(w - JENGA[0]) < 0.5) jenga_block(true);
}

// =====================================================================
//  Atrapy serw (tylko do podglądu). Układ: oś wału = +Z,
//  spód uszu w z = 0, korpus wydłużony w stronę −X.
// =====================================================================
// fl = od dna do spodu uszu, cs = wierzch obudowy, sp = wierzch wałka, ht = wierzch orczyka
module std_dummy(fl, cs, sp, ht) color("DimGray") {
    translate([-(S_L - S_SHAFT), -S_W/2, -fl]) cube([S_L, S_W, cs]);
    translate([S_SHAFT - S_L/2 - S_FLANGE_L/2, -S_W/2, 0]) cube([S_FLANGE_L, S_W, S_FLANGE_T]);
    cylinder(d = 6, h = sp - fl);
    color("Silver") translate([0, 0, ht - S_HORN_TH]) cylinder(d = 22, h = S_HORN_TH);
}
module micro_dummy() color("SteelBlue") {
    translate([-(M_L - M_SHAFT), -M_W/2, -M_FLANGE]) cube([M_L, M_W, M_CASE]);
    translate([M_SHAFT - M_L/2 - M_FLANGE_L/2, -M_W/2, 0]) cube([M_FLANGE_L, M_W, M_FLANGE_T]);
    cylinder(d = 4.8, h = M_SPLINE - M_FLANGE);
    color("White") translate([0, 0, M_HORN_TOP - M_HORN_TH]) linear_extrude(M_HORN_TH)
        hull() { circle(d = 7); for (s = [-1, 1]) translate([s*14.5, 0]) circle(d = 4); }
}
module lf_dummy() std_dummy(LF_FLANGE, LF_CASE, LF_SPLINE, HT_LF);
module mg_dummy() std_dummy(MG_FLANGE, MG_CASE, MG_SPLINE, HT_MG);
module std_in_joint(lf) translate([0, YA, 0]) rotate([-90, 0, 0]) { if (lf) lf_dummy(); else mg_dummy(); }

// położenie chwytaka względem płyty serwa obrotu (orczyk w połowie zapasu)
GRIP_X = 76.85; // R2 z adapterem Jenga

// =====================================================================
//  Złożenie
// =====================================================================
module assembly() {
    color("SlateGray") box();
    translate([0, 0, BOX_H]) {
        color("LightSlateGray") lid();
        if (POKAZ_SERWA) translate([0, 0, LID_T]) mg_dummy();
        translate([0, 0, LID_T + TT_Z]) rotate(K_PODSTAWA) {
            color("Orange") turntable();
            translate([0, 0, TT_T + Z_S]) {
                if (POKAZ_SERWA) std_in_joint(true);
                rotate([0, -K_BARK, 0]) {
                    color("DarkOrange") translate([0,0,-17]) import("../stl/ramie.stl");
                    translate([L1, 0, 0]) {
                        if (POKAZ_SERWA) std_in_joint(true);
                        rotate([0, -K_LOKIEC, 0]) {
                            color("Orange") translate([0,0,-17]) import("../stl/przedramie.stl");
                            translate([L2, 0, 0]) {
                                if (POKAZ_SERWA) std_in_joint(false);
                                rotate([0, -K_NADGARSTEK, 0]) {
                                    color("DarkOrange") wrist();
                                    if (POKAZ_SERWA) translate([ROLL_X + ROLL_T, 0, 0])
                                        rotate([90, 0, 0]) rotate([0, 90, 0]) micro_dummy();
                                    rotate([K_OBROT, 0, 0]) translate([GRIP_X, 0, 0]) gripper_assembly();
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

// =====================================================================
//  Wybór części – każda ustawiona do druku
// =====================================================================
if      (CZESC == "zlozenie")         assembly();
else if (CZESC == "podstawa_dol")     box();
else if (CZESC == "podstawa_pokrywa") lid();
else if (CZESC == "obrotnica")        turntable();
else if (CZESC == "ramie")            import("../stl/ramie.stl");
else if (CZESC == "przedramie")       import("../stl/przedramie.stl");
else if (CZESC == "nadgarstek")       translate([0, 0, R]) wrist();
else if (CZESC == "chwytak_baza")     translate([0, 0, 7]) gripper_base();
else if (CZESC == "zebatka")          translate([0, 0, PIN_HUB]) pinion();
else if (CZESC == "listwa_przednia")  translate([0, 0, G_Z0 + G_T]) rotate([180, 0, 0]) rack_front();
else if (CZESC == "listwa_tylna")     translate([0, 0, -G_Z0]) rack_rear();
else if (CZESC == "szczeka_przednia") translate([0, 0, -RK_Y0]) rotate([90, 0, 0]) jaw(-1);
else if (CZESC == "szczeka_tylna")    translate([0, 0, -RK_Y0]) rotate([-90, 0, 0]) jaw(1);
else if (CZESC == "czop_lozysko")     pin(true);
else if (CZESC == "czop")             pin(false);
