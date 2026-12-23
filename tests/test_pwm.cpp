#include "arm_controller.ino"

namespace {

void boot() {
    arm = arm_ctrl::ArmController();
    oe = -1;
    cleared = writes = 0;
    failAfter = -1;
    absent = false;
    prescale = 30;
    Serial.lines.clear();
    Serial.input.clear();
    setup();
}

void send(const char *text) {
    Serial.input = text;
    now += 10;
    loop();
}

void run(int ms) {
    for (int t = 0; t < ms; t += 10) send("");
}

void drive(int ms) {
    for (int t = 0; t < ms; t += 100) {
        send("<150,75,110,90,90,90>");
        run(90);
    }
}

// Awaria: wyjścia wyłączone, jeden komunikat, brak zapisów i odmowa każdej ramki.
void checkBlocked() {
    assert(oe == HIGH && arm.isFault());
    const int before = writes;
    absent = false;   // powrót układu nie zdejmuje blokady
    failAfter = -1;
    const size_t lines = Serial.lines.size();
    run(1500);
    assert(Serial.lines.size() == lines);
    for (const char *frame : {"<R>", "<120,75,110,90,90,90>", "<H>", "<A>", "<S>", "<P>"}) {
        send(frame);
        assert(Serial.last() == "ERR PWM");
    }
    run(200);
    assert(writes == before && oe == HIGH);
}

}  // namespace

int main() {
    boot();
    assert(oe == LOW && Serial.last() == "READY" && Serial.lines[0] == "PROTO 2 01BF" && writes == 16);
    // Reset nie włącza impulsów, także bez żadnej ramki i z zaległym celem.
    send("<150,75,110,90,90,90>");
    assert(Serial.last() == "ERR arm");
    run(2000);
    assert(writes == 16);
    // Uzbrojenie włącza kanały co 400 ms. STOP działa między nimi.
    send("<R>");
    assert(writes == 17);
    drive(500);
    assert(writes == 18);
    send("<S>");
    run(3000);
    assert(writes == 18);
    send("<R>");
    drive(2400);
    assert(writes > 16 + 6 && arm.currentDeg(0) > 90 && !arm.isFault());

    // Błąd zapisu w połowie ruchu dwóch osi zatrzymuje także drugą oś.
    failAfter = writes;
    const auto shoulder = lastTicks[1];
    send("<150,60,110,90,90,90>");
    assert(Serial.last() == "ERR PWM" && lastTicks[1] == shoulder);
    checkBlocked();

    // Reset samego PCA9685: zapisy są potwierdzane, ale rejestry mają wartości domyślne.
    boot();
    prescale = 30;
    run(500);
    assert(Serial.last() == "ERR PWM");
    checkBlocked();

    // Zanik układu bez ruchu wykrywa okresowy odczyt.
    boot();
    absent = true;
    run(500);
    assert(Serial.last() == "ERR PWM");
    checkBlocked();

    // Awaria w każdym punkcie rozruchu. READY nie pojawia się nigdy.
    for (int point = 0; point < 16; ++point) {
        arm = arm_ctrl::ArmController();
        cleared = writes = 0;
        failAfter = point;
        Serial.lines.clear();
        setup();
        assert(Serial.lines.size() == 1 && Serial.last() == "ERR PWM");
        checkBlocked();
    }
    // Awaria przy włączaniu kolejnego serwa.
    boot();
    failAfter = 18;
    send("<R>");
    drive(1000);
    assert(writes == 18 && Serial.last() == "ERR PWM");
    checkBlocked();

    arm = arm_ctrl::ArmController();
    cleared = writes = 0;
    absent = true;
    Serial.lines.clear();
    setup();
    assert(Serial.lines.size() == 1 && Serial.last() == "ERR PWM" && writes == 0);
    checkBlocked();
}
