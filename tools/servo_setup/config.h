// ============================================================================
// PLIK GENEROWANY AUTOMATYCZNIE z host/config.yaml — nie edytuj ręcznie.
// Aby zaktualizować po zmianie host/config.yaml, uruchom:
//   python tools/sync_config.py
// ============================================================================
#ifndef ARM_CONTROLLER_CONFIG_H
#define ARM_CONTROLLER_CONFIG_H

#include <stdint.h>

namespace arm_cfg {

static constexpr uint8_t NUM_SERVOS = 6;
static constexpr uint8_t GRIP_CHANNEL = 5;

static constexpr uint32_t SERIAL_BAUDRATE = 115200UL;
static constexpr uint32_t WATCHDOG_MS = 500UL;

static constexpr uint8_t MOTORINO_OE_PIN = 7;
static constexpr uint8_t PCA9685_ADDR = 0x40;
static constexpr uint8_t FSR_ANALOG_CH = 0;

static constexpr uint16_t STARTUP_DELAY_MS = 400;
static constexpr uint16_t LOOP_DT_MS = 10;

static constexpr int8_t GRIP_DIRECTION = 1;
static constexpr uint16_t FSR_THRESHOLD = 250;
static constexpr uint16_t FSR_RELEASE = 150;
static constexpr float FSR_OPEN_MARGIN_DEG = 2.0f;

// Kanały: 0:podstawa, 1:bark, 2:lokiec, 3:nadgarstek, 4:obrot, 5:chwytak
static constexpr float MIN_DEG[NUM_SERVOS] = {0.0f, 15.0f, 0.0f, 0.0f, 0.0f, 9.0f};
static constexpr float MAX_DEG[NUM_SERVOS] = {180.0f, 150.0f, 135.0f, 180.0f, 180.0f, 171.0f};
static constexpr float REST_DEG[NUM_SERVOS] = {90.0f, 75.0f, 110.0f, 90.0f, 90.0f, 90.0f};
static constexpr float MAX_SPEED_DEG_S[NUM_SERVOS] = {120.0f, 90.0f, 100.0f, 140.0f, 180.0f, 180.0f};
static constexpr uint16_t PULSE_MIN_US[NUM_SERVOS] = {500, 500, 500, 500, 500, 500};
static constexpr uint16_t PULSE_MAX_US[NUM_SERVOS] = {2500, 2500, 2500, 2500, 2500, 2500};

}  // namespace arm_cfg

#endif  // ARM_CONTROLLER_CONFIG_H
