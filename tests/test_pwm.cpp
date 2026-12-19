#include "arm_controller.ino"

int main() {
    failed = true;
    try { setup(); assert(false); } catch (int) {}
    assert(oe == HIGH && Serial.last == "ERR PWM");
    Serial.last.clear();
    failed = false;
    setup();
    assert(oe == LOW && Serial.last == "READY");
    const auto previous = lastTicks[0];
    failed = true;
    try { writeServo(0, 20); assert(false); } catch (int) {}
    assert(lastTicks[0] == previous && oe == HIGH && Serial.last == "ERR PWM");
}
