// servo_setup.ino – ustawienie serw na 90° do montażu i test działania
// Maker Uno + Motorino, biblioteka "Adafruit PWM Servo Driver Library"
// Serial Monitor: 115200, zakończenie linii "Nowa linia". Komendy:
//   m          – wszystkie kanały 0–5 na 90° (pozycja montażowa)
//   k a        – kanał k na kąt a, np.  5 120
//   t k        – test kanału k: 90 → 60 → 120 → 90, powoli
//   x          – test wszystkich kanałów po kolei
//   o          – wyłącz impulsy (serwa luźne)
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include "commands.h"

using namespace arm_cfg;
Adafruit_PWMServoDriver pwm(PCA9685_ADDR);
int pos[NUM_SERVOS];
bool cancelled = false;

void fault() {
  digitalWrite(MOTORINO_OE_PIN, HIGH);
  Serial.println(F("ERR PWM"));
  for (;;) delay(100);
}

void off() {
  cancelled = true;
  digitalWrite(MOTORINO_OE_PIN, HIGH);
  for (uint8_t i = 0; i < 16; ++i)
    if (pwm.setPWM(i, 0, 4096)) fault();
}

// Podczas sekwencji przyjmujemy tylko osobną linię o. Odrzuć nadmiarowe znaki.
char line[12];
uint8_t used = 0;
bool invalid = false;
bool nextLine() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (used && line[used-1] == '\r') --used;
      line[invalid ? 0 : used] = 0;
      invalid = false;
      used = 0;
      return true;
    }
    if (!c || used >= sizeof(line)-1) invalid = true;
    else line[used++] = c;
  }
  return false;
}

bool waitOrCancel(uint16_t ms) {
  uint32_t start = millis();
  while (millis() - start < ms) {
    if (nextLine() && !strcmp(line, "o")) {
      off();
      Serial.println(F("OFF"));
      return false;
    }
    delay(1);
  }
  return true;
}

void writeServo(uint8_t ch, int angle) {
  if (angle < MIN_DEG[ch] || angle > MAX_DEG[ch]) fault();
  float us = PULSE_MIN_US[ch] + (PULSE_MAX_US[ch] - PULSE_MIN_US[ch]) * (angle / 180.0f);
  if (pwm.setPWM(ch, 0, uint16_t(us * 4096 / 20000 + 0.5f))) fault();
  pos[ch] = angle;
}

bool moveSlow(uint8_t ch, int target) {
  while (pos[ch] != target) {
    writeServo(ch, pos[ch] + (target > pos[ch] ? 1 : -1));
    if (!waitOrCancel(15)) return false;
  }
  return true;
}

void center() {
  cancelled = false;
  digitalWrite(MOTORINO_OE_PIN, LOW);
  for (uint8_t i = 0; i < NUM_SERVOS; ++i) {
    writeServo(i, 90);
    if (!waitOrCancel(STARTUP_DELAY_MS)) return;
  }
  Serial.println(F("90 OK"));
}

void setup() {
  Serial.begin(SERIAL_BAUDRATE);
  digitalWrite(MOTORINO_OE_PIN, HIGH);
  pinMode(MOTORINO_OE_PIN, OUTPUT);
  Wire.setWireTimeout(25000, true);  // zwarta linia I2C nie zawiesza programu
  if (!pwm.begin()) fault();
  pwm.setOscillatorFrequency(25000000);
  pwm.setPWMFreq(50);
  off();
  center();
}

void loop() {
  if (!nextLine()) return;
  Command cmd;
  if (!parseCommand(line, cmd)) { Serial.println(F("ERR cmd")); return; }
  if (cmd.kind == 'o') { off(); Serial.println(F("OFF")); return; }
  if (cmd.kind == 'm') { center(); return; }
  if (cancelled) { Serial.println(F("OFF: m")); return; }
  if (cmd.kind == 't' || cmd.kind == 'x') {
    const int steps[] = {90, 60, 120, 90};
    for (int i = 0; i < NUM_SERVOS; ++i) {
      if (cmd.kind == 't' && i != cmd.channel) continue;
      for (int a : steps) {
        if (a < MIN_DEG[i] || a > MAX_DEG[i]) { Serial.println(F("ERR limit")); return; }
      }
      for (int a : steps)
        if (!moveSlow(i, a) || !waitOrCancel(300)) return;
    }
  } else if (!moveSlow(cmd.channel, cmd.angle)) return;
  Serial.println(F("OK"));
}
