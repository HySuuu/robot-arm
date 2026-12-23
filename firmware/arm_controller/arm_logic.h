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
  static constexpr uint8_t RX_BUF_SIZE = 56;  // najdłuższa ramka ma 51 znaków
  // Wersja i funkcje, wysyłane przed READY oraz po <I>. Nazwy bitów: host/serial_link/protocol.py.
  static constexpr uint8_t PROTOCOL_VERSION = 2;
  static constexpr uint16_t FEATURES = 0x01BF;
  static constexpr uint8_t FSR_AVG_SAMPLES = 4;

  explicit ArmController(const ControllerConfig& cfg = defaultConfig())
      : cfg_(cfg),
        stopped_(true),
        needArm_(true),
        fault_(false),
        armed_(false),
        jog_(false),
        watchdogTriggered_(false),
        homing_(false),
        powered_(0),
        powering_(false),
        lastPowerMs_(0),
        gripForceHold_(false),
        gripHoldPos_(cfg.restDeg[arm_cfg::GRIP_CHANNEL]),
        lastCmdMs_(0),
        lastLinkMs_(0),
        session_(0),
        lastSeq_(0),
        ignored_(false),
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

  // Po starcie sterownik czeka na <R>. Wcześniej żaden kanał nie dostaje impulsów.
  void begin(uint32_t nowMs) {
    lastCmdMs_ = nowMs;
    lastLinkMs_ = nowMs;
    lastStepMs_ = nowMs;
    stepInitialized_ = true;
    watchdogTriggered_ = false;
  }

  // Awaria PWM lub I2C. Blokada trwa do resetu, każda ramka dostaje ERR PWM.
  void fault() {
    freeze_();
    fault_ = true;
  }

  Response identity() const {
    Response resp;
    formatIdentity_(resp);
    return resp;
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
      handleFrame_(rxBuf_, rxLen_, nowMs, resp);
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
      lastLinkMs_ = nowMs;
      stepInitialized_ = true;
      return false;
    }

    // A service step never triggers the normal automatic trip home.
    if ((armed_ || jog_) && static_cast<uint32_t>(nowMs - lastCmdMs_) >= cfg_.watchdogMs) {
      freeze_();
    }
    // Watchdog 500 ms bez celów: przeguby stają (nieaktywny przy <S>). Powrót do spoczynku
    // zaczyna się dopiero, gdy późniejsza ramka, np. <P>, potwierdzi łączność.
    // Chwytak zachowuje cel, żeby chwilowa utrata dłoni w kadrze nie upuściła klocka.
    if (!stopped_ && !watchdogTriggered_ &&
        static_cast<uint32_t>(nowMs - lastCmdMs_) >= cfg_.watchdogMs) {
      watchdogTriggered_ = true;
      for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) {
        if (i != arm_cfg::GRIP_CHANNEL) target_[i] = current_[i];
      }
    }
    if (!stopped_ && watchdogTriggered_ && !homing_ &&
        static_cast<uint32_t>(lastLinkMs_ - lastCmdMs_) >= cfg_.watchdogMs) {
      homing_ = true;
      commandHome_(false);
    }

    // Cisza w porcie, także bez <P>, oznacza utratę łączności: zatrzymanie w miejscu,
    // również w trakcie powrotu. Kolejny ruch wymaga świadomego <R>.
    if (!stopped_ && !jog_ &&
        static_cast<uint32_t>(nowMs - lastLinkMs_) >= cfg_.watchdogMs) {
      freeze_();
      needArm_ = true;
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

    // Pierwsze <R> po resecie włącza impulsy po kolei. Ruch zaczyna się po ostatnim kanale.
    bool moved = powering_ && powerNext_(nowMs);
    if (powering_) {
      return moved;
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

  // Kanał bez impulsów od resetu do pierwszego <R> lub kroku serwisowego tej osi.
  bool isPowered(uint8_t ch) const { return (powered_ >> ch) & 1U; }

  bool isStopped() const { return stopped_; }
  bool needsArming() const { return needArm_; }
  bool isFault() const { return fault_; }
  uint16_t session() const { return session_; }
  bool isWatchdogTriggered() const { return watchdogTriggered_; }
  bool isGripForceHeld() const { return gripForceHold_; }
  uint16_t fsrFiltered() const { return fsrFiltered_; }
  const ControllerConfig& config() const { return cfg_; }

 private:
  static constexpr uint8_t ALL_POWERED = (1U << arm_cfg::NUM_SERVOS) - 1U;

  // Zwraca true po włączeniu kanału. Odstęp obowiązuje także po ostatnim.
  bool powerNext_(uint32_t nowMs) {
    bool changed = false;
    while (static_cast<uint32_t>(nowMs - lastPowerMs_) >= cfg_.startupDelayMs) {
      if (powered_ == ALL_POWERED) {
        powering_ = false;
        break;
      }
      uint8_t ch = 0;
      while (isPowered(ch)) ++ch;
      powered_ = static_cast<uint8_t>(powered_ | (1U << ch));
      lastPowerMs_ = nowMs;
      changed = true;
    }
    return changed;
  }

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
    armed_ = jog_ = gripForceHold_ = powering_ = false;
    for (uint8_t i = 0; i < arm_cfg::NUM_SERVOS; ++i) target_[i] = current_[i];
  }

  // Cztery znaki 0-9 i A-F. Zwraca false dla innego znaku.
  static bool hexWord_(const char* text, uint16_t& value) {
    value = 0;
    for (uint8_t i = 0; i < 4; ++i) {
      const char c = text[i];
      uint8_t digit;
      if (c >= '0' && c <= '9') {
        digit = static_cast<uint8_t>(c - '0');
      } else if (c >= 'A' && c <= 'F') {
        digit = static_cast<uint8_t>(c - 'A' + 10);
      } else {
        return false;
      }
      value = static_cast<uint16_t>((value << 4) | digit);
    }
    return true;
  }

  // CRC-16/CCITT-FALSE, w Pythonie binascii.crc_hqx(dane, 0xFFFF).
  static uint16_t crc16_(const char* text, uint8_t len) {
    uint16_t crc = 0xFFFFU;
    for (uint8_t i = 0; i < len; ++i) {
      crc = static_cast<uint16_t>(crc ^ (static_cast<uint16_t>(static_cast<uint8_t>(text[i])) << 8));
      for (uint8_t bit = 0; bit < 8; ++bit) {
        crc = static_cast<uint16_t>((crc & 0x8000U) ? ((crc << 1) ^ 0x1021U) : (crc << 1));
      }
    }
    return crc;
  }

  void reject_(Response& resp, const char* msg) {
    if (armed_ || jog_) freeze_();
    setMsg_(resp, msg);
  }

  // Dopisuje numer żądania, np. "ACK #0001".
  static void tag_(Response& resp, uint16_t seq) {
    const size_t used = strlen(resp.text);
    snprintf(resp.text + used, sizeof(resp.text) - used, " #%04X", static_cast<unsigned int>(seq));
  }

  void formatIdentity_(Response& resp) const {
    resp.hasMessage = true;
    snprintf(resp.text, sizeof(resp.text), "PROTO %u %04X", static_cast<unsigned int>(PROTOCOL_VERSION),
             static_cast<unsigned int>(FEATURES));
  }

  // Koperta: <N5A3C> otwiera sesję, <@5A3C0001:R*CRC4> to polecenie numer 1 tej sesji.
  // Bez <N....> sterownik przyjmuje ramki w dotychczasowym formacie.
  void handleFrame_(const char* buf, uint8_t len, uint32_t nowMs, Response& resp) {
    if (fault_) {
      setMsg_(resp, "ERR PWM");
      return;
    }
    if (buf[0] == 'N') {
      uint16_t id = 0;
      if (len != 5 || !hexWord_(buf + 1, id) || id == 0) {
        reject_(resp, "ERR format");
        return;
      }
      freeze_();
      needArm_ = true;
      session_ = id;
      lastSeq_ = 0;
      lastLinkMs_ = nowMs;
      resp.hasMessage = true;
      snprintf(resp.text, sizeof(resp.text), "SESSION %04X", static_cast<unsigned int>(session_));
      return;
    }
    if (buf[0] == '@') {
      handleNumbered_(buf, len, nowMs, resp);
      return;
    }
    const bool passive =
        len == 1 && (buf[0] == 'S' || buf[0] == 'P' || buf[0] == 'V' || buf[0] == 'I');
    if (session_ != 0 && !passive) {
      reject_(resp, "ERR session");
      return;
    }
    lastLinkMs_ = nowMs;
    handlePayload_(buf, len, nowMs, resp);
  }

  // @SSSSNNNN:polecenie*CCCC
  void handleNumbered_(const char* buf, uint8_t len, uint32_t nowMs, Response& resp) {
    uint16_t id = 0, seq = 0, crc = 0;
    const bool shape = len > 15 && buf[9] == ':' && buf[len - 5] == '*' && hexWord_(buf + 1, id) &&
                       hexWord_(buf + 5, seq) && hexWord_(buf + len - 4, crc);
    if (!shape) {
      reject_(resp, "ERR format");
      return;
    }
    const char* inner = buf + 10;
    const uint8_t innerLen = static_cast<uint8_t>(len - 15);
    const bool intact = crc16_(buf, static_cast<uint8_t>(len - 5)) == crc;
    const uint16_t ahead = static_cast<uint16_t>(seq - lastSeq_);
    const bool fresh = intact && session_ != 0 && id == session_ && ahead != 0 && ahead < 0x8000U;
    // STOP działa mimo obcej sesji, starego numeru i błędnej sumy.
    if (innerLen == 1 && inner[0] == 'S') {
      if (fresh) lastSeq_ = seq;
      lastLinkMs_ = nowMs;
      freeze_();
      setMsg_(resp, "ACK");
      tag_(resp, seq);
      return;
    }
    if (!intact) {
      reject_(resp, "ERR crc");
      return;
    }
    if (!fresh) {
      reject_(resp, (session_ == 0 || id != session_) ? "ERR session" : "ERR stale");
      tag_(resp, seq);
      return;
    }
    lastSeq_ = seq;
    lastLinkMs_ = nowMs;
    ignored_ = false;
    handlePayload_(inner, innerLen, nowMs, resp);
    if (!resp.hasMessage) setMsg_(resp, ignored_ ? "ERR stop" : "ACK");
    tag_(resp, seq);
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
      armed_ = stopped_ = watchdogTriggered_ = homing_ = false;
      jog_ = true;
      powered_ = static_cast<uint8_t>(powered_ | (1U << axis));  // tylko ta oś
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
        if (needArm_) {
          setMsg_(resp, "ERR arm");
        } else if (stopped_) {
          ignored_ = true;
        } else {
          lastCmdMs_ = nowMs;
          watchdogTriggered_ = homing_ = false;
          commandHome_(true);
        }
        return;
      }
      if (cmd == 'R') {
        stopped_ = needArm_ = false;
        lastCmdMs_ = nowMs;
        watchdogTriggered_ = homing_ = false;
        if (powered_ != ALL_POWERED && !powering_) {
          powering_ = true;
          lastPowerMs_ = nowMs - cfg_.startupDelayMs;  // pierwszy kanał od razu
        }
        return;
      }
      if (cmd == 'P') {
        formatPos_(resp);
        return;
      }
      if (cmd == 'I') {
        formatIdentity_(resp);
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

    if (needArm_) {
      setMsg_(resp, "ERR arm");
      return;
    }
    if (stopped_) {
      // Zgodnie ze specyfikacją: w stanie STOP (<S>) ignorujemy kąty
      ignored_ = true;
      return;
    }

    lastCmdMs_ = nowMs;
    watchdogTriggered_ = homing_ = false;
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
  bool needArm_;  // po starcie, <N..> i utracie łączności, do <R>
  bool fault_;
  bool armed_;
  bool jog_;
  bool watchdogTriggered_;
  bool homing_;       // powrót po watchdogu już zadany
  uint8_t powered_;   // maska kanałów z impulsami
  bool powering_;
  uint32_t lastPowerMs_;
  bool gripForceHold_;
  float gripHoldPos_;
  uint32_t lastCmdMs_;
  uint32_t lastLinkMs_;
  uint16_t session_;  // 0 = brak sesji, ramki bez numerów
  uint16_t lastSeq_;
  bool ignored_;  // ostatnie polecenie pominięte w STOP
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
