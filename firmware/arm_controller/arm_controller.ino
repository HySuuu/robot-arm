// ============================================================================
// arm_controller.ino – firmware sterownika ramienia robota (Maker Uno + Motorino)
//
// Specyfikacja protokołu i limitów: docs/06_software.md
// Konfiguracja: config.h (generowana z host/config.yaml przez tools/sync_config.py)
// Wymagana biblioteka: Adafruit PWM Servo Driver Library
//
// Protokół (115200 8N1):
//   <a0,a1,a2,a3,a4,a5>  – kąty kanałów 0–5 (całkowite 0–180, przycinane do limitów)
//   <Q9000,7500,11000,9000,9000,9000> – setne stopnia (0..18000)
//   <H>                  – płynny powrót do pozycji spoczynkowej (z chwytakiem)
//   watchdog 500 ms      – powrót do spoczynku bez ruchu chwytaka (nie upuszcza klocka)
//   <S> / <R>            – stop (zamroź i ignoruj kąty) / wznów
//   <P>                  – odczyt pozycji i czujnika nacisku: POS a0,...,a5 F=123
// ============================================================================

#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

#include "config.h"
#include "arm_logic.h"

namespace {

Adafruit_PWMServoDriver pwm(arm_cfg::PCA9685_ADDR);
arm_ctrl::ArmController arm;
uint16_t lastTicks[arm_cfg::NUM_SERVOS];

void pwmFault() {
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, HIGH);
  Serial.println(F("ERR PWM"));
  // Blokada do resetu. Nie kontynuuj ruchu po częściowym zapisie.
  for (;;) { delay(100); }
}

void writeServo(uint8_t ch, float deg) {
  const uint16_t ticks = arm_ctrl::degToPwmTicks(arm.config(), ch, deg);
  if (ticks != lastTicks[ch]) {
    if (pwm.setPWM(ch, 0, ticks) != 0) pwmFault();
    lastTicks[ch] = ticks;
  }
}

uint16_t readFsr() {
  return static_cast<uint16_t>(analogRead(A0 + arm_cfg::FSR_ANALOG_CH));
}

}  // namespace

void setup() {
  Serial.begin(arm_cfg::SERIAL_BAUDRATE);

  // Motorino: pin D7 włącza wyjścia PCA9685 (stan niski = aktywne)
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, HIGH);
  pinMode(arm_cfg::MOTORINO_OE_PIN, OUTPUT);

  if (!pwm.begin()) pwmFault();
  pwm.setOscillatorFrequency(25000000);
  pwm.setPWMFreq(50);
  // Usuń stare impulsy także po resecie samego Uno.
  for (uint8_t i = 0; i < 16; ++i) {
    if (pwm.setPWM(i, 0, 4096) != 0) pwmFault();
  }
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, LOW);

  for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
    lastTicks[i] = 0xFFFF;
  }

  // Sekwencyjny start serw do pozycji spoczynkowej (ochrona zasilacza 5 V / 4 A)
  for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
    writeServo(i, arm.currentDeg(i));
    delay(arm_cfg::STARTUP_DELAY_MS);
  }

  const uint32_t now = millis();
  arm.begin(now);
  arm.step(now, readFsr());

  Serial.println(F("READY"));
}

void loop() {
  const uint32_t now = millis();

  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    const arm_ctrl::Response resp = arm.feedChar(c, now);
    if (resp.hasMessage) {
      Serial.println(resp.text);
    }
  }

  if (arm.step(now, readFsr())) {
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      writeServo(i, arm.currentDeg(i));
    }
  }
}
