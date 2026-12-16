// ============================================================================
// arm_logic.h – niezależna od sprzętu logika sterownika ramienia robota
// Bez alokacji na stercie (bezpieczne dla ATmega328P / 2 KB SRAM).
// Kompiluje się zarówno pod Arduino AVR-GCC (C++11), jak i pod g++ do testów.
// ============================================================================
#ifndef ARM_CONTROLLER_LOGIC_H
#define ARM_CONTROLLER_LOGIC_H

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "config.h"

namespace arm_ctrl {

struct ControllerConfig {
  uint32_t watchdogMs;
  uint16_t loopDtMs;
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

struct Response {
  bool hasMessage;
  char text[48];

  Response() : hasMessage(false) { text[0] = '\0'; }
};

class ArmController {
 public:
  static constexpr uint8_t RX_BUF_SIZE = 48;
  static constexpr uint8_t FSR_AVG_SAMPLES = 4;

  explicit ArmController(const ControllerConfig& cfg = defaultConfig())
      : cfg_(cfg),
        stopped_(false),
        watchdogTriggered_(false),
        gripForceHold_(false),
        gripHoldPos_(cfg.restDeg[arm_cfg::GRIP_CHANNEL]),
        lastCmdMs_(0),
        lastStepMs_(0),
        stepInitialized_(false),
        rxLen_(0),
        inFrame_(false),
        rxOverflow_(false),
        junkLine_(false),
        fsrIdx_(0),
        fsrInitialized_(false),
        fsrFiltered_(0) {
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      float rest = clampFloat(cfg_.restDeg[i], cfg_.minDeg[i], cfg_.maxDeg[i]);
      current_[i] = rest;
      target_[i] = rest;
    }
    for (uint8_t i = 0; i < FSR_AVG_SAMPLES; ++i) {
      fsrBuf_[i] = 0;
    }
  }

  void begin(uint32_t nowMs) {
    lastCmdMs_ = nowMs;
    lastStepMs_ = nowMs;
    stepInitialized_ = true;
    watchdogTriggered_ = false;
  }

  Response feedChar(char c, uint32_t nowMs) {
    Response resp;

    if (!inFrame_) {
      if (c == '<') {
        inFrame_ = true;
        rxLen_ = 0;
        rxOverflow_ = false;
        junkLine_ = false;
        return resp;
      }
      if (c == '\r' || c == '\n') {
        junkLine_ = false;
        return resp;
      }
      if (c == ' ' || c == '\t') {
        return resp;
      }
      if (!junkLine_) {
        junkLine_ = true;
        setMsg_(resp, "ERR format");
      }
      return resp;
    }

    // Wewnątrz ramki <...>
    if (c == '<') {
      // Poprzednia ramka przerwana – zacznij nową od zera
      rxLen_ = 0;
      rxOverflow_ = false;
      return resp;
    }
    if (c == '\r' || c == '\n') {
      inFrame_ = false;
      rxLen_ = 0;
      rxOverflow_ = false;
      setMsg_(resp, "ERR format");
      return resp;
    }
    if (c == '>') {
      inFrame_ = false;
      if (rxOverflow_) {
        rxLen_ = 0;
        rxOverflow_ = false;
        setMsg_(resp, "ERR overflow");
        return resp;
      }
      if (rxLen_ == 0) {
        setMsg_(resp, "ERR empty");
        return resp;
      }
      rxBuf_[rxLen_] = '\0';
      handlePayload_(rxBuf_, rxLen_, nowMs, resp);
      rxLen_ = 0;
      return resp;
    }

    if (rxLen_ < RX_BUF_SIZE - 1) {
      rxBuf_[rxLen_++] = c;
    } else {
      rxOverflow_ = true;
    }
    return resp;
  }

  bool step(uint32_t nowMs, uint16_t fsrRaw) {
    if (!stepInitialized_) {
      updateFsr_(fsrRaw);
      lastStepMs_ = nowMs;
      lastCmdMs_ = nowMs;
      stepInitialized_ = true;
      return false;
    }

    // Watchdog 500 ms: brak ramek -> płynny powrót do spoczynku (nieaktywny przy <S>).
    // Chwytak zachowuje bieżący stan, żeby chwilowa utrata dłoni w kadrze
    // nie upuściła trzymanego klocka.
    if (!stopped_ && !watchdogTriggered_ &&
        static_cast<uint32_t>(nowMs - lastCmdMs_) >= cfg_.watchdogMs) {
      watchdogTriggered_ = true;
      commandHome_(false);
    }

    uint32_t dtMs = static_cast<uint32_t>(nowMs - lastStepMs_);
    if (dtMs < cfg_.loopDtMs) {
      if (!fsrInitialized_) {
        updateFsr_(fsrRaw);
      }
      return false;
    }
    lastStepMs_ = nowMs;
    if (dtMs > 100UL) {
      dtMs = 100UL;
    }

    updateFsr_(fsrRaw);

    if (stopped_) {
      return false;
    }

    // Zabezpieczenie czujnikiem nacisku FSR podczas zamykania chwytaka
    if (cfg_.fsrThreshold > 0) {
      const float closeSign = closeDirectionSign_();
      const uint8_t gc = arm_cfg::GRIP_CHANNEL;
      const float gripDiff = target_[gc] - current_[gc];
      const bool closingNow = (gripDiff * closeSign) > 0.01f;

      if (closingNow && fsrFiltered_ >= cfg_.fsrThreshold) {
        gripForceHold_ = true;
        gripHoldPos_ = current_[gc];
        target_[gc] = gripHoldPos_;
      } else if (gripForceHold_ && fsrFiltered_ <= cfg_.fsrRelease) {
        gripForceHold_ = false;
      }
    }

    const float dtSec = static_cast<float>(dtMs) * 0.001f;
    bool moved = false;

    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      const float maxDelta = cfg_.maxSpeedDegS[i] * dtSec;
      const float diff = target_[i] - current_[i];
      if (fabsf(diff) <= 1e-4f) {
        continue;
      }
      if (fabsf(diff) <= maxDelta) {
        current_[i] = target_[i];
      } else {
        current_[i] += (diff > 0.0f) ? maxDelta : -maxDelta;
      }
      current_[i] = clampFloat(current_[i], cfg_.minDeg[i], cfg_.maxDeg[i]);
      moved = true;
    }

    return moved;
  }

  float currentDeg(uint8_t ch) const {
    return (ch < arm_cfg::NUM_SERVOS) ? current_[ch] : 0.0f;
  }

  float targetDeg(uint8_t ch) const {
    return (ch < arm_cfg::NUM_SERVOS) ? target_[ch] : 0.0f;
  }

  bool isStopped() const { return stopped_; }
  bool isWatchdogTriggered() const { return watchdogTriggered_; }
  bool isGripForceHeld() const { return gripForceHold_; }
  uint16_t fsrFiltered() const { return fsrFiltered_; }
  const ControllerConfig& config() const { return cfg_; }

 private:
  float closeDirectionSign_() const {
    // GRIP_DIRECTION = +1 => otwarcie 90mm (~171°), zamknięcie 5mm (~9°), więc zamykanie to kierunek -1
    return (cfg_.gripDirection >= 0) ? -1.0f : 1.0f;
  }

  void setMsg_(Response& resp, const char* msg) const {
    resp.hasMessage = true;
    strncpy(resp.text, msg, sizeof(resp.text) - 1);
    resp.text[sizeof(resp.text) - 1] = '\0';
  }

  void updateFsr_(uint16_t fsrRaw) {
    if (fsrRaw > 1023U) {
      fsrRaw = 1023U;
    }
    if (!fsrInitialized_) {
      for (uint8_t i = 0; i < FSR_AVG_SAMPLES; ++i) {
        fsrBuf_[i] = fsrRaw;
      }
      fsrInitialized_ = true;
      fsrFiltered_ = fsrRaw;
      return;
    }
    fsrBuf_[fsrIdx_] = fsrRaw;
    fsrIdx_ = static_cast<uint8_t>((fsrIdx_ + 1U) % FSR_AVG_SAMPLES);
    uint32_t sum = 0;
    for (uint8_t i = 0; i < FSR_AVG_SAMPLES; ++i) {
      sum += fsrBuf_[i];
    }
    fsrFiltered_ = static_cast<uint16_t>((sum + (FSR_AVG_SAMPLES / 2U)) / FSR_AVG_SAMPLES);
  }

  void applyGripTarget_(float clampedDeg) {
    const uint8_t gc = arm_cfg::GRIP_CHANNEL;
    if (!gripForceHold_) {
      target_[gc] = clampedDeg;
      return;
    }
    const float closeSign = closeDirectionSign_();
    const float relFromHold = (clampedDeg - gripHoldPos_) * closeSign;
    if (relFromHold < -cfg_.fsrOpenMarginDeg) {
      // Wyraźne otwieranie natychmiast zwalnia blokadę nacisku
      gripForceHold_ = false;
      target_[gc] = clampedDeg;
    } else if (relFromHold > 0.0f) {
      // Dalsze zamykanie zablokowane na pozycji styku
      target_[gc] = gripHoldPos_;
    } else {
      target_[gc] = clampedDeg;
    }
  }

  void commandHome_(bool includeGripper) {
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      const float rest = clampFloat(cfg_.restDeg[i], cfg_.minDeg[i], cfg_.maxDeg[i]);
      if (i == arm_cfg::GRIP_CHANNEL) {
        if (includeGripper) {
          applyGripTarget_(rest);
        }
      } else {
        target_[i] = rest;
      }
    }
  }

  void formatPos_(Response& resp) const {
    int a[arm_cfg::NUM_SERVOS];
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      a[i] = static_cast<int>(current_[i] + 0.5f);
    }
    resp.hasMessage = true;
    snprintf(resp.text,
             sizeof(resp.text),
             "POS %d,%d,%d,%d,%d,%d F=%u",
             a[0],
             a[1],
             a[2],
             a[3],
             a[4],
             a[5],
             static_cast<unsigned int>(fsrFiltered_));
  }

  void handlePayload_(const char* buf, uint8_t len, uint32_t nowMs, Response& resp) {
    if (len == 1) {
      const char cmd = buf[0];
      if (cmd == 'H') {
        if (!stopped_) {
          lastCmdMs_ = nowMs;
          watchdogTriggered_ = false;
          commandHome_(true);
        }
        return;
      }
      if (cmd == 'S') {
        stopped_ = true;
        gripForceHold_ = false;
        for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
          target_[i] = current_[i];
        }
        return;
      }
      if (cmd == 'R') {
        stopped_ = false;
        lastCmdMs_ = nowMs;
        watchdogTriggered_ = false;
        return;
      }
      if (cmd == 'P') {
        formatPos_(resp);
        return;
      }
      setMsg_(resp, "ERR cmd");
      return;
    }

    // Parsowanie dokładnie 6 całkowitych kątów: a0,a1,a2,a3,a4,a5 (0..180)
    int parsed[arm_cfg::NUM_SERVOS];
    uint8_t fieldIdx = 0;
    uint8_t pos = 0;

    while (pos < len) {
      if (fieldIdx >= arm_cfg::NUM_SERVOS) {
        setMsg_(resp, "ERR count");
        return;
      }

      if (buf[pos] == '-') {
        // Ujemny kąt: sprawdź, czy dalej są cyfry -> ERR range, inaczej ERR format
        ++pos;
        if (pos >= len || buf[pos] < '0' || buf[pos] > '9') {
          setMsg_(resp, "ERR format");
          return;
        }
        setMsg_(resp, "ERR range");
        return;
      }

      if (buf[pos] < '0' || buf[pos] > '9') {
        setMsg_(resp, "ERR format");
        return;
      }

      int val = 0;
      while (pos < len && buf[pos] >= '0' && buf[pos] <= '9') {
        val = val * 10 + (buf[pos] - '0');
        if (val > 1000) {
          val = 1000;
        }
        ++pos;
      }

      if (val > 180) {
        setMsg_(resp, "ERR range");
        return;
      }

      parsed[fieldIdx++] = val;

      if (pos < len) {
        if (buf[pos] != ',') {
          setMsg_(resp, "ERR format");
          return;
        }
        ++pos;
        if (pos == len) {
          // Przecinek na końcu bez wartości
          setMsg_(resp, "ERR count");
          return;
        }
      }
    }

    if (fieldIdx != arm_cfg::NUM_SERVOS) {
      setMsg_(resp, "ERR count");
      return;
    }

    if (stopped_) {
      // Zgodnie ze specyfikacją: w stanie STOP (<S>) ignorujemy kąty
      return;
    }

    lastCmdMs_ = nowMs;
    watchdogTriggered_ = false;
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
      const float clamped =
          clampFloat(static_cast<float>(parsed[i]), cfg_.minDeg[i], cfg_.maxDeg[i]);
      if (i == arm_cfg::GRIP_CHANNEL) {
        applyGripTarget_(clamped);
      } else {
        target_[i] = clamped;
      }
    }
  }

  ControllerConfig cfg_;
  float current_[arm_cfg::NUM_SERVOS];
  float target_[arm_cfg::NUM_SERVOS];
  bool stopped_;
  bool watchdogTriggered_;
  bool gripForceHold_;
  float gripHoldPos_;
  uint32_t lastCmdMs_;
  uint32_t lastStepMs_;
  bool stepInitialized_;

  char rxBuf_[RX_BUF_SIZE];
  uint8_t rxLen_;
  bool inFrame_;
  bool rxOverflow_;
  bool junkLine_;

  uint16_t fsrBuf_[FSR_AVG_SAMPLES];
  uint8_t fsrIdx_;
  bool fsrInitialized_;
  uint16_t fsrFiltered_;
};

}  // namespace arm_ctrl

#endif  // ARM_CONTROLLER_LOGIC_H
