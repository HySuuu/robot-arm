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

#include "controller_config.h"

namespace arm_ctrl {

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
        armed_(false),
        jog_(false),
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

    // A service step never triggers the normal automatic trip home.
    if ((armed_ || jog_) && static_cast<uint32_t>(nowMs - lastCmdMs_) >= cfg_.watchdogMs) {
      freeze_();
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

    if (jog_) {
      bool done = true;
      for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
        if (fabsf(current_[i] - target_[i]) > 1e-4f) done = false;
      }
      if (done) freeze_();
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

  void freeze_() {
    stopped_ = true;
    armed_ = jog_ = gripForceHold_ = false;
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) target_[i] = current_[i];
  }

  void handlePayload_(const char* buf, uint8_t len, uint32_t nowMs, Response& resp) {
    if (len == 1 && buf[0] == 'S') {
      freeze_();
      return;
    }
    if (len == 1 && buf[0] == 'V') {
      setMsg_(resp, jog_ ? "JOG BUSY" : armed_ ? "JOG ARMED" :
                    stopped_ ? "JOG STOP" : "JOG RUN");
      return;
    }
    if (len == 1 && buf[0] == 'A' && stopped_ && !armed_) {
      armed_ = true;
      lastCmdMs_ = nowMs;
      setMsg_(resp, "JOG ARMED");
      return;
    }
    if (len == 3 && buf[0] == 'J') {
      const uint8_t axis = static_cast<uint8_t>(buf[1] - '0');
      const bool valid = armed_ && stopped_ && axis < arm_cfg::NUM_SERVOS &&
          (buf[2] == '+' || buf[2] == '-') &&
          static_cast<uint32_t>(nowMs - lastCmdMs_) < cfg_.watchdogMs;
      if (!valid) {
        freeze_();
        setMsg_(resp, "ERR jog");
        return;
      }
      const float goal = current_[axis] + (buf[2] == '+' ? 1.0f : -1.0f);
      if (goal < cfg_.minDeg[axis] || goal > cfg_.maxDeg[axis]) {
        freeze_();
        setMsg_(resp, "ERR limit");
        return;
      }
      armed_ = stopped_ = watchdogTriggered_ = false;
      jog_ = true;
      lastCmdMs_ = nowMs;
      target_[axis] = goal;
      setMsg_(resp, "JOG BUSY");
      return;
    }
    if ((armed_ || jog_) && !(len == 1 && buf[0] == 'P')) {
      freeze_();
      setMsg_(resp, "ERR service");
      return;
    }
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

    // Q: setne stopnia. Obie wersje używają tych samych limitów, STOP i FSR.
    const bool precise = len > 0 && buf[0] == 'Q';
    const int maximum = precise ? 18000 : 180;
    int parsed[arm_cfg::NUM_SERVOS];
    uint8_t fieldIdx = 0;
    uint8_t pos = precise ? 1 : 0;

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
        const int digit = buf[pos] - '0';
        if (val > (maximum - digit) / 10) {  // przed mnożeniem na AVR (int16)
          setMsg_(resp, "ERR range");
          return;
        }
        val = val * 10 + digit;
        ++pos;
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
          clampFloat(parsed[i] / (precise ? 100.0f : 1.0f), cfg_.minDeg[i], cfg_.maxDeg[i]);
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
  bool armed_;
  bool jog_;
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
