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
  ArmController arm;
  arm.begin(0);
  arm.step(0, 0);

  Response r = feedString(arm, "<P>\n", 10);
  assert(r.hasMessage);
  assert(std::string(r.text) == "POS 90,75,110,90,90,90 F=0");
}

void testFrameValidationAndErrorHandling() {
  ArmController arm;
  arm.begin(100);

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

  // Przepełnienie bufora (> 48 znaków)
  r = feedString(arm, "<1111111111111111111111111111111111111111111111111111>\n", 200);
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
  ArmController arm;
  arm.begin(0);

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

  // Przy t = 500 ms uruchamia się watchdog i zadaje powrót do pozycji spoczynkowej (90)
  arm.step(500, 0);
  assert(arm.isWatchdogTriggered());
  assert(near(arm.targetDeg(0), 90.0f));

  // Po kolejnej sekundzie ramię wraca płynnie do 90°
  for (uint32_t t = 510; t <= 1500; t += 10) {
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(0), 90.0f, 0.1f));
}

void testMillisOverflowWatchdog() {
  ArmController arm;
  const uint32_t startMs = 0xFFFFFF00UL;
  arm.begin(startMs);
  feedString(arm, "<120,75,110,90,90,90>", startMs);

  // +300 ms (przechodzi przez wrap-around 32-bit) -> nadal przed 500 ms
  arm.step(startMs + 300U, 0);
  assert(!arm.isWatchdogTriggered());

  // +510 ms -> watchdog się aktywuje mimo wrap-around
  arm.step(startMs + 510U, 0);
  assert(arm.isWatchdogTriggered());
  assert(near(arm.targetDeg(0), 90.0f));
}

void testWatchdogKeepsGripperClosed() {
  ArmController arm;
  arm.begin(0);

  // Zamknij chwytak na 9° (bez nacisku FSR)
  uint32_t t = 0;
  for (int i = 0; i < 100; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<120,75,110,90,90,9>", t);
    arm.step(t, 0);
  }
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));

  // Brak ramek -> watchdog wraca przegubami do spoczynku, ale chwytak zostaje zamknięty
  for (int i = 0; i < 150; ++i) {
    t += 10;
    arm.step(t, 0);
  }
  assert(arm.isWatchdogTriggered());
  assert(near(arm.currentDeg(0), 90.0f, 0.1f));
  assert(near(arm.targetDeg(5), 9.0f));
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));

  // Jawne <H> wraca do spoczynku razem z chwytakiem
  feedString(arm, "<H>", t);
  assert(near(arm.targetDeg(5), 90.0f));
}

void testStopAndResume() {
  ArmController arm;
  arm.begin(0);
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
  ControllerConfig cfg = defaultConfig();
  cfg.gripDirection = 1;  // 171 = otwarty, 9 = zamknięty
  cfg.fsrThreshold = 250;
  cfg.fsrRelease = 150;
  ArmController arm(cfg);
  arm.begin(0);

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
  ControllerConfig cfg = defaultConfig();
  cfg.gripDirection = -1;  // 9 = otwarty, 171 = zamknięty
  cfg.fsrThreshold = 250;
  cfg.fsrRelease = 150;
  ArmController arm(cfg);
  arm.begin(0);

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
  ControllerConfig cfg = defaultConfig();
  cfg.fsrThreshold = 0;
  ArmController arm(cfg);
  arm.begin(0);

  uint32_t t = 0;
  for (int i = 0; i < 80; ++i) {
    t += 10;
    if (i % 10 == 0) feedString(arm, "<90,75,110,90,90,9>", t);
    arm.step(t, 900);
  }
  assert(!arm.isGripForceHeld());
  assert(near(arm.currentDeg(5), 9.0f, 0.5f));
}

}  // namespace

int main() {
  {
    ArmController a;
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
    ArmController arm;
    arm.begin(0);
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
  std::puts("ALL FIRMWARE C++ TESTS PASSED");
  return 0;
}
