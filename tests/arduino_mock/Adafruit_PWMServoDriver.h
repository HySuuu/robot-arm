#pragma once
#include "Wire.h"
struct Adafruit_PWMServoDriver {
    explicit Adafruit_PWMServoDriver(int) {}
    bool begin() { assert(oe == HIGH); return !failed; }
    void setOscillatorFrequency(unsigned long) {}
    void setPWMFreq(int) {}
    int setPWM(int channel, int, int ticks) {
        if (ticks == 4096) {
            assert(oe == HIGH && channel == cleared);
            ++cleared;
        }
        return failed ? 1 : 0;
    }
};
