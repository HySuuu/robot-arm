#pragma once
#include "Wire.h"
struct Adafruit_PWMServoDriver {
    explicit Adafruit_PWMServoDriver(int) {}
    bool begin() {
        assert(oe == HIGH && wireTimeout > 0);
        return !absent;
    }
    void setOscillatorFrequency(unsigned long) {}
    void setPWMFreq(int) { if (!absent) prescale = 121; }
    // Biblioteka po nieudanym odczycie zwraca adres rejestru.
    uint8_t readPrescale() { return absent ? 0xFE : prescale; }
    int setPWM(int channel, int, int ticks) {
        if (absent || (failAfter >= 0 && writes >= failAfter)) return 1;
        if (ticks == 4096) {
            assert(oe == HIGH && channel == cleared);
            ++cleared;
        }
        ++writes;
        return 0;
    }
};
