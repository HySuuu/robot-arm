#pragma once

#include <stdint.h>
#include "config.h"

namespace arm_ctrl {

struct ControllerConfig {
  uint32_t watchdogMs;
  uint16_t loopDtMs;
  uint16_t startupDelayMs;
  int8_t gripDirection;
  uint16_t fsrThreshold;
  uint16_t fsrRelease;
  float fsrOpenMarginDeg;
  float minDeg[arm_cfg::NUM_SERVOS];
  float maxDeg[arm_cfg::NUM_SERVOS];
  float restDeg[arm_cfg::NUM_SERVOS];
  float maxSpeedDegS[arm_cfg::NUM_SERVOS];
  uint16_t pulseMinUs[arm_cfg::NUM_SERVOS];
  uint16_t pulseMaxUs[arm_cfg::NUM_SERVOS];
};

inline ControllerConfig defaultConfig() {
  ControllerConfig c;
  c.watchdogMs = arm_cfg::WATCHDOG_MS;
  c.loopDtMs = arm_cfg::LOOP_DT_MS;
  c.startupDelayMs = arm_cfg::STARTUP_DELAY_MS;
  c.gripDirection = arm_cfg::GRIP_DIRECTION;
  c.fsrThreshold = arm_cfg::FSR_THRESHOLD;
  c.fsrRelease = arm_cfg::FSR_RELEASE;
  c.fsrOpenMarginDeg = arm_cfg::FSR_OPEN_MARGIN_DEG;
  for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
    c.minDeg[i] = arm_cfg::MIN_DEG[i];
    c.maxDeg[i] = arm_cfg::MAX_DEG[i];
    c.restDeg[i] = arm_cfg::REST_DEG[i];
    c.maxSpeedDegS[i] = arm_cfg::MAX_SPEED_DEG_S[i];
    c.pulseMinUs[i] = arm_cfg::PULSE_MIN_US[i];
    c.pulseMaxUs[i] = arm_cfg::PULSE_MAX_US[i];
  }
  return c;
}

inline float clampFloat(float v, float lo, float hi) {
  if (v < lo) return lo;
  if (v > hi) return hi;
  return v;
}

inline uint16_t degToPwmTicks(const ControllerConfig& cfg, uint8_t ch, float deg) {
  if (ch >= arm_cfg::NUM_SERVOS) return 0;
  float d = clampFloat(deg, 0.0f, 180.0f);
  float us = static_cast<float>(cfg.pulseMinUs[ch]) +
             static_cast<float>(cfg.pulseMaxUs[ch] - cfg.pulseMinUs[ch]) * (d / 180.0f);
  return static_cast<uint16_t>(us * 4096.0f / 20000.0f + 0.5f);
}

}  // namespace arm_ctrl
