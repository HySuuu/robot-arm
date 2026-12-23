#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>

#include "arm_logic.h"

using arm_ctrl::ArmController;
using arm_ctrl::ControllerConfig;
using arm_ctrl::Response;
using arm_ctrl::defaultConfig;
using arm_ctrl::degToPwmTicks;

namespace {

Response feedString(ArmController& arm, const char* s, uint32_t nowMs) {
  Response last;
  for (const char* p = s; *p != '\0'; ++p) {
    Response r = arm.feedChar(*p, nowMs);
    if (r.hasMessage) {
      last = r;
    }
  }
  return last;
}

// Ramka <@SSSSNNNN:polecenie*CRC>. Suma liczona niezależnie od firmware, bajt po bajcie.
std::string frame(unsigned id, unsigned seq, const std::string& inner, unsigned damage = 0) {
  char head[16];
  std::snprintf(head, sizeof(head), "@%04X%04X:", id, seq);
  const std::string body = head + inner;
  unsigned crc = 0xFFFF;
  for (unsigned char c : body) {
    unsigned x = (crc >> 8) ^ c;
    x ^= x >> 4;
    crc = ((crc << 8) ^ (x << 12) ^ (x << 5) ^ x) & 0xFFFF;
  }
  char tail[8];
  std::snprintf(tail, sizeof(tail), "*%04X>", crc ^ damage);
  return "<" + body + tail;
}

std::string send(ArmController& arm, const std::string& text, uint32_t nowMs) {
  const Response r = feedString(arm, text.c_str(), nowMs);
  return r.hasMessage ? r.text : "";
}

// Bez odstępu włączania serw. Kolejność i czas sprawdza testPowerAfterArming.
ControllerConfig quick() {
  ControllerConfig cfg = defaultConfig();
  cfg.startupDelayMs = 0;
  return cfg;
}

// Sterownik po starcie z włączonym ruchem, jak po poleceniu operatora.
void start(ArmController& arm, uint32_t nowMs) {
  arm.begin(nowMs);
  feedString(arm, "<R>", nowMs);
}

bool near(float a, float b, float eps = 0.05f) {
  return fabsf(a - b) <= eps;
}

void testPwmConversion() {
  ControllerConfig cfg = defaultConfig();
  // 500 us -> 102.4 -> 102; 1500 us -> 307.2 -> 307; 2500 us -> 512.0 -> 512
  assert(degToPwmTicks(cfg, 0, 0.0f) == 102);
  assert(degToPwmTicks(cfg, 0, 90.0f) == 307);
  assert(degToPwmTicks(cfg, 0, 180.0f) == 512);
  assert(degToPwmTicks(cfg, 0, -10.0f) == 102);
  assert(degToPwmTicks(cfg, 0, 200.0f) == 512);
}

void testInitialStateAndPositionQuery() {
  ArmController arm(quick());
  arm.begin(0);
  arm.step(0, 0);

  Response r = feedString(arm, "<P>\n", 10);
  assert(r.hasMessage);
  assert(std::string(r.text) == "POS 90,75,110,90,90,90 F=0");
}

void testFrameValidationAndErrorHandling() {
  ArmController arm(quick());
  start(arm, 100);

  // Złe ramki -> ERR i brak zmiany celów
  Response r = feedString(arm, "<>\n", 110);
  assert(r.hasMessage && std::string(r.text) == "ERR empty");

  r = feedString(arm, "<X>\n", 120);
  assert(r.hasMessage && std::string(r.text) == "ERR cmd");

  r = feedString(arm, "<1,2,3>\n", 130);
  assert(r.hasMessage && std::string(r.text) == "ERR count");

  r = feedString(arm, "<1,2,3,4,5,6,7>\n", 140);
  assert(r.hasMessage && std::string(r.text) == "ERR count");

  r = feedString(arm, "<1,2,3,4,5,>\n", 145);
  assert(r.hasMessage && std::string(r.text) == "ERR count");

  r = feedString(arm, "<200,75,110,90,90,90>\n", 150);
  assert(r.hasMessage && std::string(r.text) == "ERR range");

  r = feedString(arm, "<-5,75,110,90,90,90>\n", 160);
  assert(r.hasMessage && std::string(r.text) == "ERR range");

  r = feedString(arm, "<90,abc,110,90,90,90>\n", 170);
  assert(r.hasMessage && std::string(r.text) == "ERR format");

  r = feedString(arm, "<90,75,110\n", 180);
  assert(r.hasMessage && std::string(r.text) == "ERR format");

  r = feedString(arm, "smieci\n", 190);
  assert(r.hasMessage && std::string(r.text) == "ERR format");

  // Przepełnienie bufora (> 55 znaków)
  r = feedString(arm, "<111111111111111111111111111111111111111111111111111111111111>\n", 200);
  assert(r.hasMessage && std::string(r.text) == "ERR overflow");

  // Poprawna ramka z wartościami 0..180 poza limitami stawów -> przycinana do MIN/MAX
  r = feedString(arm, "<0,0,180,180,0,180>\n", 210);
  assert(!r.hasMessage);
  assert(near(arm.targetDeg(0), 0.0f));
  assert(near(arm.targetDeg(1), 15.0f));
  assert(near(arm.targetDeg(2), 135.0f));
  assert(near(arm.targetDeg(3), 180.0f));
  assert(near(arm.targetDeg(4), 0.0f));
  assert(near(arm.targetDeg(5), 171.0f));

  // Odzyskiwanie po urwanej ramce: <1,2<H> wykonuje <H>
  r = feedString(arm, "<1,2<H>\n", 220);
  assert(!r.hasMessage);
  assert(near(arm.targetDeg(0), 90.0f));
  assert(near(arm.targetDeg(1), 75.0f));
}

void testVelocityRampAndWatchdog() {
  ArmController arm(quick());
  start(arm, 0);

  // Podstawa 90 -> 150 przy maxSpeed = 120 deg/s => 1.2 deg na krok 10 ms
  Response r = feedString(arm, "<150,75,110,90,90,90>", 0);
  assert(!r.hasMessage);

  // Po 100 ms (10 kroków): ok. 102 deg (płynny ruch, nie skok)
  for (uint32_t t = 10; t <= 100; t += 10) {
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(0), 102.0f, 0.2f));
  assert(!arm.isWatchdogTriggered());

  // Po 490 ms nadal brak watchdoga (ok. 148.8 deg)
  for (uint32_t t = 110; t <= 490; t += 10) {
    arm.step(t, 0);
  }
  assert(!arm.isWatchdogTriggered());
  assert(arm.currentDeg(0) > 145.0f);

  // Przy t = 500 ms uruchamia się watchdog i zatrzymuje przeguby w miejscu
  const float held = arm.currentDeg(0);
  feedString(arm, "<P>", 490);
  arm.step(500, 0);
  assert(arm.isWatchdogTriggered());
  assert(near(arm.targetDeg(0), held));

  // Kolejne <P> potwierdza łączność, więc ramię wraca płynnie do 90°
  for (uint32_t t = 510; t <= 1500; t += 10) {
    if (t % 100 == 0) feedString(arm, "<P>", t);
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(0), 90.0f, 0.1f));
}

void testMillisOverflowWatchdog() {
  ArmController arm(quick());
  const uint32_t startMs = 0xFFFFFF00UL;
  start(arm, startMs);
  feedString(arm, "<120,75,110,90,90,90>", startMs);

  // +300 ms (przechodzi przez wrap-around 32-bit) -> nadal przed 500 ms
  arm.step(startMs + 300U, 0);
  assert(!arm.isWatchdogTriggered());

  // +510 ms -> watchdog się aktywuje mimo wrap-around
  arm.step(startMs + 510U, 0);
  assert(arm.isWatchdogTriggered() && arm.needsArming() && arm.isStopped());
  const float held = arm.currentDeg(0);
  arm.step(startMs + 2000U, 0);
  assert(held > 90.0f && near(arm.currentDeg(0), held));
}

void testWatchdogKeepsGripperClosed() {
  ArmController arm(quick());
  start(arm, 0);

  // Zamknij chwytak na 9° (bez nacisku FSR)
  uint32_t t = 0;
  for (int i = 0; i < 100; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<120,75,110,90,90,9>", t);
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));

  // Brak celów -> watchdog wraca przegubami do spoczynku, ale chwytak zostaje zamknięty
  for (int i = 0; i < 150; ++i) {
    t += 10;
    if (i % 25 == 0) feedString(arm, "<P>", t);
    arm.step(t, 0);
  }
  assert(arm.isWatchdogTriggered());
  assert(near(arm.currentDeg(0), 90.0f, 0.1f));
  assert(near(arm.targetDeg(5), 9.0f));
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));
  for (int i = 0; i < 60; ++i) arm.step(t += 10, 0);

  // Po utracie łączności ruch wymaga <R>. Potem <H> wraca do spoczynku razem z chwytakiem
  assert(std::string(feedString(arm, "<H>", t).text) == "ERR arm");
  assert(near(arm.targetDeg(5), 9.0f));
  feedString(arm, "<R><H>", t);
  assert(near(arm.targetDeg(5), 90.0f));
}

void testStopAndResume() {
  ArmController arm(quick());
  start(arm, 0);
  feedString(arm, "<180,75,110,90,90,90>", 0);

  for (uint32_t t = 10; t <= 100; t += 10) {
    arm.step(t, 0);
  }
  const float frozenPos = arm.currentDeg(0);
  assert(frozenPos > 95.0f && frozenPos < 180.0f);

  // <S> zatrzymuje natychmiast, ignoruje kąty i watchdog
  feedString(arm, "<S>", 100);
  assert(arm.isStopped());
  assert(near(arm.targetDeg(0), frozenPos));

  feedString(arm, "<0,15,0,0,0,9>", 120);
  for (uint32_t t = 110; t <= 1000; t += 10) {
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(0), frozenPos, 0.01f));
  assert(!arm.isWatchdogTriggered());

  // <P> nadal działa podczas STOP
  Response pos = feedString(arm, "<P>", 1000);
  assert(pos.hasMessage && std::strncmp(pos.text, "POS ", 4) == 0);

  // <R> wznawia i resetuje timer watchdoga
  feedString(arm, "<R>", 1000);
  assert(!arm.isStopped());
  feedString(arm, "<150,75,110,90,90,90>", 1010);
  for (uint32_t t = 1020; t <= 1200; t += 10) {
    arm.step(t, 0);
  }
  assert(arm.currentDeg(0) > frozenPos + 10.0f);
}

void testFsrStopsGripperClosingAndAllowsOpening() {
  ControllerConfig cfg = quick();
  cfg.gripDirection = 1;  // 171 = otwarty, 9 = zamknięty
  cfg.fsrThreshold = 250;
  cfg.fsrRelease = 150;
  ArmController arm(cfg);
  start(arm, 0);

  // Najpierw otwórz chwytak na 171°
  uint32_t t = 0;
  for (int i = 0; i < 60; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<90,75,110,90,90,171>", t);
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(5), 171.0f, 0.5f));

  // Teraz zamknij na 9°; bez nacisku chwytak się zamyka
  for (int i = 0; i < 30; ++i) {
    t += 10;
    if (i % 5 == 0) feedString(arm, "<90,75,110,90,90,9>", t);
    arm.step(t, 20);
  }
  const float beforeContact = arm.currentDeg(5);
  assert(beforeContact < 150.0f && beforeContact > 30.0f);
  assert(!arm.isGripForceHeld());

  // Kontakt z klockiem Jenga: FSR rośnie do 320 -> po uśrednieniu blokuje zamykanie
  for (int i = 0; i < 20; ++i) {
    t += 10;
    feedString(arm, "<90,75,110,90,90,9>", t);  // host nadal wysyła "zamknij"
    arm.step(t, 320);
  }
  assert(arm.isGripForceHeld());
  const float heldPos = arm.currentDeg(5);
  assert(heldPos > 20.0f);  // nie zgniótł do 9°

  // Kolejne ramki <...,9> przy lekkim spadku FSR w strefie histerezy (200 > 150) nie powodują dalszego zaciskania
  for (int i = 0; i < 20; ++i) {
    t += 10;
    feedString(arm, "<90,75,110,90,90,9>", t);
    arm.step(t, 200);
  }
  assert(arm.isGripForceHeld());
  assert(near(arm.currentDeg(5), heldPos, 0.05f));

  // <P> raportuje pozycję i przefiltrowany FSR
  Response pos = feedString(arm, "<P>", t);
  assert(pos.hasMessage);
  assert(std::string(pos.text).find("F=200") != std::string::npos);

  // Otwarcie (<...,171>) natychmiast zwalnia blokadę i otwiera szczęki mimo wysokiego FSR
  feedString(arm, "<90,75,110,90,90,171>", t + 10);
  assert(!arm.isGripForceHeld());
  for (int i = 0; i < 20; ++i) {
    t += 10;
    arm.step(t, 300);
  }
  assert(arm.currentDeg(5) > heldPos + 20.0f);
}

void testFsrReversedGripDirection() {
  ControllerConfig cfg = quick();
  cfg.gripDirection = -1;  // 9 = otwarty, 171 = zamknięty
  cfg.fsrThreshold = 250;
  cfg.fsrRelease = 150;
  ArmController arm(cfg);
  start(arm, 0);

  uint32_t t = 0;
  // Otwórz na 9°
  for (int i = 0; i < 60; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<90,75,110,90,90,9>", t);
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));

  // Zamykaj w kierunku 171° aż FSR przekroczy próg
  for (int i = 0; i < 20; ++i) {
    t += 10;
    feedString(arm, "<90,75,110,90,90,171>", t);
    arm.step(t, 0);
  }
  for (int i = 0; i < 15; ++i) {
    t += 10;
    feedString(arm, "<90,75,110,90,90,171>", t);
    arm.step(t, 350);
  }
  assert(arm.isGripForceHeld());
  const float heldPos = arm.currentDeg(5);
  assert(heldPos < 150.0f);

  // Otwieranie na 9° zwalnia blokadę
  feedString(arm, "<90,75,110,90,90,9>", t + 10);
  assert(!arm.isGripForceHeld());
  for (int i = 0; i < 15; ++i) {
    t += 10;
    arm.step(t, 350);
  }
  assert(arm.currentDeg(5) < heldPos - 15.0f);
}

void testFsrDisabledWhenThresholdZero() {
  ControllerConfig cfg = quick();
  cfg.fsrThreshold = 0;
  ArmController arm(cfg);
  start(arm, 0);

  uint32_t t = 0;
  for (int i = 0; i < 80; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<90,75,110,90,90,9>", t);
    arm.step(t, 900);
  }
  assert(!arm.isGripForceHeld());
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));
}

// Etap 263: reset, także z zaległymi ramkami w buforze, nie uruchamia ruchu.
void testBootWaitsForArming() {
  ArmController arm(quick());
  arm.begin(0);
  assert(arm.isStopped() && arm.needsArming());
  const char* blocked[] = {"<150,75,110,90,90,9>", "<Q15000,7500,11000,9000,9000,900>", "<H>"};
  for (const char* text : blocked) {
    assert(std::string(feedString(arm, text, 5).text) == "ERR arm");
  }
  assert(std::string(feedString(arm, "<J0+>", 5).text) == "ERR jog");
  for (uint32_t t = 10; t <= 3000; t += 10) assert(!arm.step(t, 0));
  assert(!arm.isWatchdogTriggered());
  assert(std::string(feedString(arm, "<P>", 3000).text) == "POS 90,75,110,90,90,90 F=0");
  assert(std::string(feedString(arm, "<V>", 3000).text) == "JOG STOP");

  feedString(arm, "<R>", 3010);
  assert(!arm.isStopped() && !arm.needsArming());
  assert(!feedString(arm, "<150,75,110,90,90,90>", 3020).hasMessage);
  assert(arm.step(3030, 0));
}

// Etapy 266, 272 i 273: ramki poprzedniej sesji i powtórzone numery nie zmieniają stanu,
// a każda ramka z numerem ma jedną odpowiedź z tym samym numerem.
void testSessionAndSequence() {
  const unsigned S = 0x5A3C;
  const std::string goal = "120,75,110,90,90,90", other = "60,75,110,90,90,90";
  ArmController arm(quick());
  start(arm, 0);
  assert(send(arm, frame(S, 1, "R"), 1) == "ERR session #0001");
  for (const char* bad : {"<N0000>", "<N5a3c>", "<N5A>", "<N5A3C1>"}) {
    assert(send(arm, bad, 1) == "ERR format");
  }
  assert(send(arm, "<N5A3C>", 2) == "SESSION 5A3C");
  assert(arm.isStopped() && arm.needsArming());

  // Bez numeru działa tylko STOP i odczyt.
  for (const char* plain : {"<R>", "<H>", "<A>", "<J0+>", "<120,75,110,90,90,90>"}) {
    assert(send(arm, plain, 3) == "ERR session");
  }
  assert(send(arm, "<P>", 3) == "POS 90,75,110,90,90,90 F=0");
  assert(send(arm, "<I>", 3) == "PROTO 2 01BF");

  assert(send(arm, frame(S, 1, goal), 4) == "ERR arm #0001");
  assert(send(arm, frame(S, 2, "R"), 4) == "ACK #0002");
  assert(send(arm, frame(S, 4, goal), 5) == "ACK #0004");
  assert(send(arm, frame(S, 5, "P"), 5) == "POS 90,75,110,90,90,90 F=0 #0005");
  assert(send(arm, frame(S, 6, "200,1,1,1,1,1"), 5) == "ERR range #0006");
  assert(near(arm.targetDeg(0), 120));
  assert(send(arm, frame(S, 6, other), 6) == "ERR stale #0006");
  assert(send(arm, frame(S, 4, other), 6) == "ERR stale #0004");
  assert(send(arm, frame(S, 0, "H"), 6) == "ERR stale #0000");
  assert(send(arm, frame(S, 0x8006, "H"), 6) == "ERR stale #8006");
  assert(send(arm, frame(S + 1, 7, "H"), 6) == "ERR session #0007");
  for (const char* broken : {"<@5A3C07:H*1234>", "<@5A3C0007:*1234>", "<@5A3C000G:H*1234>", "<@>",
                             "<@5A3C0007:H1234>", "<@5A3C0007:H*123>", "<@5A3C0007:H>"}) {
    assert(send(arm, broken, 6) == "ERR format");
  }
  assert(send(arm, frame(S, 7, other, 1), 6) == "ERR crc");
  assert(near(arm.targetDeg(0), 120));

  // Najdłuższa ramka mieści się w buforze.
  assert(send(arm, frame(S, 7, "Q18000,18000,18000,18000,18000,18000"), 7) == "ACK #0007");
  assert(near(arm.targetDeg(0), 180));

  // Licznik przechodzi przez FFFF.
  assert(send(arm, frame(S, 0x7FFF, "H"), 8) == "ACK #7FFF");
  assert(send(arm, frame(S, 0xFFFE, "H"), 8) == "ACK #FFFE");
  assert(send(arm, frame(S, 0, goal), 9) == "ACK #0000");
  assert(near(arm.targetDeg(0), 120));

  // STOP działa mimo obcej sesji, starego numeru i błędnej sumy.
  assert(send(arm, frame(0x1111, 1, "S"), 10) == "ACK #0001" && arm.isStopped());
  assert(send(arm, frame(S, 1, "R"), 11) == "ACK #0001");
  assert(send(arm, frame(S, 1, "S", 7), 12) == "ACK #0001" && arm.isStopped());
  assert(send(arm, frame(S, 2, goal), 12) == "ERR stop #0002");
  assert(send(arm, frame(S, 3, "H"), 12) == "ERR stop #0003");
  // Numer STOP unieważnia wcześniejsze <R>.
  assert(send(arm, frame(S, 9, "S"), 13) == "ACK #0009");
  assert(send(arm, frame(S, 8, "R"), 13) == "ERR stale #0008" && arm.isStopped());

  // Nowa sesja unieważnia ramki poprzedniej.
  send(arm, "<N5A3D>", 14);
  assert(send(arm, frame(S, 10, "R"), 15) == "ERR session #000A");
  assert(arm.isStopped() && arm.session() == 0x5A3D);
}

// Etap 266: odrzucona ramka przerywa krok serwisowy jak każde inne obce polecenie.
void testRejectedFrameStopsJog() {
  ArmController arm(quick());
  arm.begin(0);
  send(arm, "<NA100>", 1);
  assert(send(arm, frame(0xA100, 1, "A"), 1) == "JOG ARMED #0001");
  assert(send(arm, frame(0xA100, 2, "J0+"), 2) == "JOG BUSY #0002");
  assert(send(arm, frame(0xA100, 2, "J0+"), 3) == "ERR stale #0002");
  assert(arm.isStopped() && near(arm.targetDeg(0), 90));
}

// Etap 274: zmiana dowolnego znaku ramki z numerem nie przechodzi jako inny cel.
void testDamagedFrames() {
  const std::string good = frame(0x5A3C, 2, "Q12000,7500,11000,9000,9000,9000");
  for (size_t i = 0; i < good.size(); ++i) {
    for (char c : std::string("0123456789ABCDEFQ@:*,<>SRHPN\n")) {
      if (c == good[i]) continue;
      ArmController arm(quick());
      arm.begin(0);
      send(arm, "<N5A3C>" + frame(0x5A3C, 1, "R"), 0);
      std::string bad = good;
      bad[i] = c;
      send(arm, bad + "\n", 1);
      assert(near(arm.targetDeg(0), 90) && near(arm.targetDeg(1), 75) && near(arm.targetDeg(2), 110));
    }
    // Brak jednego znaku i ramka urwana w tym miejscu.
    for (const std::string& bad : {good.substr(0, i) + good.substr(i + 1), good.substr(0, i)}) {
      ArmController arm(quick());
      arm.begin(0);
      send(arm, "<N5A3C>" + frame(0x5A3C, 1, "R"), 0);
      send(arm, bad + "\n", 1);
      assert(near(arm.targetDeg(0), 90));
      assert(send(arm, frame(0x5A3C, 3, "150,75,110,90,90,90"), 2) == "ACK #0003");
    }
  }
}

// Etap 268: cisza w porcie wymaga <R>, a sam brak celów przy żywym <P> nie.
void testLinkLossNeedsArming() {
  for (int polling = 0; polling < 2; ++polling) {
    ArmController arm(quick());
    start(arm, 0);
    feedString(arm, "<150,75,110,90,90,9>", 0);
    for (uint32_t t = 10; t <= 2000; t += 10) {
      if (polling && t % 250 == 0) feedString(arm, "<P>", t);
      if (t == 480) assert(!arm.needsArming() && !arm.isWatchdogTriggered());
      arm.step(t, 0);
    }
    assert(arm.isWatchdogTriggered());
    assert(near(arm.currentDeg(0), polling ? 90 : 149, 1.5f));  // cisza zatrzymuje w miejscu
    assert(arm.needsArming() == !polling);
    const Response r = feedString(arm, "<150,75,110,90,90,90>", 2010);
    if (polling) {
      assert(!r.hasMessage && near(arm.targetDeg(0), 150));
      continue;
    }
    assert(std::string(r.text) == "ERR arm" && near(arm.targetDeg(0), arm.currentDeg(0)));
    // Odrzucone ramki nie uzbrajają sterownika, także po STOP.
    feedString(arm, "<S>", 2020);
    assert(std::string(feedString(arm, "<150,75,110,90,90,90>", 2030).text) == "ERR arm");
    feedString(arm, "<R><150,75,110,90,90,90>", 2040);
    assert(near(arm.targetDeg(0), 150));
  }
}

// Etap 268: stare ramki nie podtrzymują łączności.
void testStaleFramesDoNotFeedWatchdog() {
  ArmController arm(quick());
  arm.begin(0);
  const std::string repeated = frame(7, 2, "120,75,110,90,90,90");
  send(arm, "<N0007>" + frame(7, 1, "R") + repeated, 0);
  for (uint32_t t = 10; t <= 600; t += 10) {
    assert(send(arm, repeated, t) == "ERR stale #0002");
    arm.step(t, 0);
  }
  assert(arm.isWatchdogTriggered() && arm.needsArming());
}

// Etap 267: awaria blokuje wszystko do resetu, w połowie ruchu i kroku serwisowego.
void testFaultLatches() {
  ArmController arm(quick());
  start(arm, 0);
  feedString(arm, "<150,75,110,90,90,90>", 0);
  arm.step(10, 0);
  arm.fault();
  const char* frames[] = {"<R>", "<S>", "<P>", "<V>", "<A>", "<J0+>", "<H>", "<N5A3C>", "<I>",
                          "<@5A3C0001:R*0000>", "<150,75,110,90,90,90>"};
  for (const char* text : frames) {
    assert(std::string(feedString(arm, text, 20).text) == "ERR PWM");
  }
  for (uint32_t t = 30; t <= 1500; t += 10) assert(!arm.step(t, 0));
  assert(arm.isStopped() && arm.isFault());
}

}  // namespace

int main() {
  {
    ArmController a(quick());
    a.begin(0);
    a.step(0, 0);
    assert(std::string(feedString(a,"<J0+>",1).text)=="ERR jog");
    feedString(a,"<S>",2);
    assert(std::string(feedString(a,"<V>",3).text)=="JOG STOP");
    assert(std::string(feedString(a,"<A>",4).text)=="JOG ARMED");
    assert(std::string(feedString(a,"<J0+>",5).text)=="JOG BUSY");
    a.step(20,0);
    assert(a.isStopped() && near(a.currentDeg(0),91));
    a.step(900,0);
    assert(near(a.targetDeg(0),91));
    feedString(a,"<A><S><J0+>",910);
    assert(a.isStopped() && near(a.targetDeg(0),91));
    feedString(a,"<A>",1000);
    assert(std::string(feedString(a,"<J0+>",1500).text)=="ERR jog");
    feedString(a,"<A><J1->",1600);
    a.step(2200,0);
    assert(a.isStopped() && near(a.targetDeg(1),75));
    feedString(a,"<A><J5->",2300);
    for(int t=2301;t<2305;++t) a.step(t,1023);
    a.step(2320,1023);
    assert(a.isStopped() && near(a.currentDeg(5),90));
    feedString(a,"<A><R>",2400);
    assert(a.isStopped());
  }
  {
    ArmController arm(quick());
    start(arm, 0);
    feedString(arm, "<Q5500,6649,10480,3831,9000,14252>", 10);
    assert(near(arm.targetDeg(1), 66.49f, 0.001f));
    assert(near(arm.targetDeg(5), 142.52f, 0.001f));
    assert(feedString(arm, "<Q0,0,0,0,0,999999>", 20).hasMessage);
    assert(near(arm.targetDeg(0), 55));
    feedString(arm, "<S>", 30);
    const float frozen = arm.targetDeg(0);
    feedString(arm, "<Q18000,18000,18000,18000,18000,18000>", 40);
    assert(arm.targetDeg(0) == frozen);
    feedString(arm, "<R><Q18000,18000,18000,18000,18000,18000>", 50);
    assert(arm.targetDeg(1) == 150);
  }
  testPwmConversion();
  testInitialStateAndPositionQuery();
  testFrameValidationAndErrorHandling();
  testVelocityRampAndWatchdog();
  testMillisOverflowWatchdog();
  testWatchdogKeepsGripperClosed();
  testStopAndResume();
  testFsrStopsGripperClosingAndAllowsOpening();
  testFsrReversedGripDirection();
  testFsrDisabledWhenThresholdZero();
  testBootWaitsForArming();
  testSessionAndSequence();
  testRejectedFrameStopsJog();
  testDamagedFrames();
  testLinkLossNeedsArming();
  testStaleFramesDoNotFeedWatchdog();
  testFaultLatches();
  std::puts("ALL FIRMWARE C++ TESTS PASSED");
  return 0;
}
