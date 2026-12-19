#pragma once
#include <stdint.h>
#include <string>
#include <cassert>
#define F(s) s
enum { LOW, HIGH, OUTPUT, A0 };
int oe = -1;
int cleared = 0;
bool failed = false;

struct SerialMock {
    std::string last;
    void begin(unsigned long) {}
    void println(const char *s) { last = s; }
    int available() { return 0; }
    int read() { return -1; }
} Serial;

void digitalWrite(int, int state) {
    if (state == LOW) assert(cleared == 16);
    oe = state;
}
void pinMode(int, int) {}
int analogRead(int) { return 0; }
unsigned long millis() { return 2400; }
void delay(unsigned long) {
    // Przerwij nieskończoną pętlę błędu tylko w teście.
    if (Serial.last == "ERR PWM") throw 1;
}
