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

Adafruit_PWMServoDriver pwm(0x40);
const uint8_t N = 6;
const int PULSE_MIN = 500, PULSE_MAX = 2500;   // µs dla 0° i 180°
float pos[N];

void writeServo(uint8_t ch, float deg) {
  deg = constrain(deg, 0.0, 180.0);
  float us = PULSE_MIN + (PULSE_MAX - PULSE_MIN) * deg / 180.0;
  pwm.setPWM(ch, 0, (uint16_t)(us * 4096.0 / 20000.0 + 0.5));
  pos[ch] = deg;
}

void moveSlow(uint8_t ch, float to) {            // 1° co 15 ms
  float from = pos[ch];
  int steps = (int)fabs(to - from);
  for (int i = 1; i <= steps; i++) { writeServo(ch, from + (to - from) * i / steps); delay(15); }
  writeServo(ch, to);
}

void allTo90() {
  for (uint8_t i = 0; i < N; i++) { writeServo(i, 90); delay(400); }   // po kolei: zasilacz 4 A
  Serial.println(F("Wszystkie kanaly 0-5 na 90 st. - mozna zakladac orczyki."));
}

void testChannel(uint8_t ch) {
  Serial.print(F("Test kanalu ")); Serial.println(ch);
  moveSlow(ch, 90); delay(300);
  moveSlow(ch, 60); delay(300);
  moveSlow(ch, 120); delay(300);
  moveSlow(ch, 90);
  Serial.println(F("  OK - jesli serwo ruszylo plynnie w obie strony i wrocilo."));
}

void setup() {
  Serial.begin(115200);
  pinMode(7, OUTPUT); digitalWrite(7, LOW);       // Motorino: D7 = wlaczenie wyjsc
  pwm.begin();
  pwm.setOscillatorFrequency(25000000);
  pwm.setPWMFreq(50);
  for (uint8_t i = 0; i < N; i++) pos[i] = 90;
  allTo90();
  Serial.println(F("Komendy: m | k a | t k | x | o"));
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;
  char c = line.charAt(0);
  if (c == 'm') allTo90();
  else if (c == 'x') { for (uint8_t i = 0; i < N; i++) testChannel(i); }
  else if (c == 'o') { for (uint8_t i = 0; i < 16; i++) pwm.setPWM(i, 0, 0); Serial.println(F("Impulsy wylaczone.")); }
  else if (c == 't') {
    String arg = line.substring(1);
    arg.trim();
    int ch = arg.toInt();
    if (arg.length() == 0 || !isDigit(arg.charAt(0))) Serial.println(F("Uzycie: t k, np. t 3"));
    else if (ch >= 0 && ch < N) testChannel(ch); else Serial.println(F("Zly kanal (0-5)."));
  } else if (c >= '0' && c <= '9') {
    int sp = line.indexOf(' ');
    int ch = line.substring(0, sp).toInt(), a = line.substring(sp + 1).toInt();
    if (sp < 0 || ch < 0 || ch >= N || a < 0 || a > 180) { Serial.println(F("Uzycie: kanal kat, np. 5 120")); return; }
    moveSlow(ch, a);
    Serial.print(F("Kanal ")); Serial.print(ch); Serial.print(F(" -> ")); Serial.println(a);
  } else Serial.println(F("Nieznana komenda. m | k a | t k | x | o"));
}
