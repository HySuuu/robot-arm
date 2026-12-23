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
//   500 ms bez celów     – powrót do spoczynku bez ruchu chwytaka, gdy <P> nadal przychodzi
//   500 ms ciszy w USB   – zatrzymanie w miejscu, serwa trzymają pozycję
//   <S> / <R>            – stop (zamroź i ignoruj kąty) / wznów
//   Po starcie i po utracie łączności ruch wymaga <R>. Do tego czasu: ERR arm.
//   Po resecie serwa nie dostają impulsów aż do pierwszego <R>.
//   <N5A3C>, <@5A3C0001:R*CRC4> – sesja, numer i suma kontrolna, odpowiedź ACK #0001
//   <I>                  – wersja protokołu i funkcje: PROTO 2 01BF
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

// Wzór z Adafruit_PWMServoDriver::setPWMFreq. PCA9685 po własnym resecie ma 30.
constexpr uint32_t PWM_OSC_HZ = 25000000UL;
constexpr uint8_t PWM_FREQ_HZ = 50;
constexpr uint8_t PWM_PRESCALE =
    static_cast<uint8_t>(PWM_OSC_HZ / (PWM_FREQ_HZ * 4096.0f) + 0.5f - 1.0f);
constexpr uint32_t PWM_CHECK_MS = 500;
uint32_t lastPwmCheck = 0;

// Blokada do resetu. Po awarii nie ma dalszych zapisów I2C, a logika odrzuca ramki.
void pwmFault() {
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, HIGH);
  if (!arm.isFault()) {
    arm.fault();
    Serial.println(F("ERR PWM"));
  }
}

bool writeServo(uint8_t ch, float deg) {
  if (arm.isFault()) return false;
  const uint16_t ticks = arm_ctrl::degToPwmTicks(arm.config(), ch, deg);
  if (ticks != lastTicks[ch]) {
    if (pwm.setPWM(ch, 0, ticks) != 0) {
      pwmFault();
      return false;
    }
    lastTicks[ch] = ticks;
  }
  return true;
}

// Wykrywa brak odpowiedzi i reset samego PCA9685, po którym rejestry są domyślne.
bool pwmReady() { return pwm.readPrescale() == PWM_PRESCALE; }

uint16_t readFsr() {
  return static_cast<uint16_t>(analogRead(A0 + arm_cfg::FSR_ANALOG_CH));
}

}  // namespace

void setup() {
  Serial.begin(arm_cfg::SERIAL_BAUDRATE);

  // Motorino: pin D7 włącza wyjścia PCA9685 (stan niski = aktywne)
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, HIGH);
  pinMode(arm_cfg::MOTORINO_OE_PIN, OUTPUT);

  // Bez limitu zwarta linia I2C zawiesza Wire na stałe i STOP przestaje działać.
  Wire.setWireTimeout(25000, true);
  if (!pwm.begin()) {
    pwmFault();
    return;
  }
  pwm.setOscillatorFrequency(PWM_OSC_HZ);
  pwm.setPWMFreq(PWM_FREQ_HZ);
  if (!pwmReady()) {
    pwmFault();
    return;
  }
  // Usuń stare impulsy także po resecie samego Uno. Kanały włącza dopiero <R>,
  // po kolei i bez blokowania STOP (arm_logic.h, docs/46_rozruch.md).
  for (uint8_t i = 0; i < 16; ++i) {
    if (pwm.setPWM(i, 0, 4096) != 0) {
      pwmFault();
      return;
    }
  }
  digitalWrite(arm_cfg::MOTORINO_OE_PIN, LOW);

  for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
    lastTicks[i] = 0xFFFF;
  }

  const uint32_t now = millis();
  arm.begin(now);
  arm.step(now, readFsr());
  lastPwmCheck = now;

  Serial.println(arm.identity().text);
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

  if (arm.isFault()) return;

  if (now - lastPwmCheck >= PWM_CHECK_MS) {
    lastPwmCheck = now;
    if (!pwmReady()) {
      pwmFault();
      return;
    }
  }

  if (arm.step(now, readFsr())) {
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      if (arm.isPowered(i) && !writeServo(i, arm.currentDeg(i))) return;
    }
  }
}
