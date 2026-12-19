#pragma once
#include "config.h"
#include <string.h>

struct Command { char kind; int channel, angle; };

inline bool parseCommand(const char *s, Command &out) {
  if (!s[0]) return false;
  out = {s[0], 0, 0};
  if (strchr("mxo", s[0])) return !s[1];
  if (s[1] != ' ') return false;
  if (s[0] == 't') {
    out.channel = s[2] - '0';
    return out.channel >= 0 && out.channel < arm_cfg::NUM_SERVOS && !s[3];
  }
  out.channel = s[0] - '0';
  if (out.channel < 0 || out.channel >= arm_cfg::NUM_SERVOS || !s[2]) return false;
  for (int i = 2; s[i]; ++i) {
    if (i > 4 || s[i] < '0' || s[i] > '9') return false;
    out.angle = 10 * out.angle + s[i] - '0';
  }
  return out.angle >= arm_cfg::MIN_DEG[out.channel] && out.angle <= arm_cfg::MAX_DEG[out.channel];
}
