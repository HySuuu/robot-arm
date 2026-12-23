#pragma once
#include <stdint.h>
#include <string>
#include <vector>
#include <cassert>
#define F(s) s
enum { LOW, HIGH, OUTPUT, A0 };
int oe = -1;
int cleared = 0;
int writes = 0;           // zapisy kanałów do PCA9685
int failAfter = -1;       // zapis o tym numerze i kolejne kończą się błędem, -1 = brak awarii
bool absent = false;      // PCA9685 nie odpowiada
uint8_t prescale = 30;    // wartość rejestru po resecie PCA9685
unsigned long wireTimeout = 0;
unsigned long now = 0;

struct WireMock {
    void setWireTimeout(uint32_t us, bool reset) { assert(reset); wireTimeout = us; }
} Wire;

struct SerialMock {
    std::vector<std::string> lines;
    std::string input;
    void begin(unsigned long) {}
    void println(const char *s) { lines.push_back(s); }
    int available() { return static_cast<int>(input.size()); }
    int read() {
        const char c = input[0];
        input.erase(0, 1);
        return c;
    }
    std::string last() const { return lines.empty() ? "" : lines.back(); }
} Serial;

void digitalWrite(int, int state) {
    if (state == LOW) assert(cleared == 16);
    oe = state;
}
void pinMode(int, int) {}
int analogRead(int) { return 0; }
unsigned long millis() { return now; }
void delay(unsigned long ms) { now += ms; }
