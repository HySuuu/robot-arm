"""Model końcowego impulsu PCA9685 przy nominalnych 50 Hz, bez połączenia USB."""

import numpy as np

from host.serial_link.protocol import format_frame


def command(angles, cfg, precise, pwm=True):
    frame = format_frame(angles, cfg.joint_limits, precise=precise)
    values = frame[2 if precise else 1 : -1]
    result = np.array(values.split(","), dtype=np.float32) / (100 if precise else 1)
    result = np.clip(result, *np.asarray(cfg.joint_limits, dtype=np.float32).T)
    if not pwm:
        return result.tolist()
    return pwm_angles(result, cfg)


def pwm_angles(result, cfg):
    result = np.asarray(result, dtype=np.float32)
    low = np.array(cfg.firmware.pulse_min_us, dtype=np.float32)
    span = np.array(cfg.firmware.pulse_max_us, dtype=np.float32) - low
    us = low + span * (result / 180)
    ticks = np.floor(us * 4096 / 20000 + 0.5)
    return ((ticks * 20000 / 4096 - low) * 180 / span).tolist()


def ramp(rows, cfg, precise, pwm=True):
    """Próbki sterownika od pierwszego węzła. Idealna transmisja, FSR bez nacisku."""
    from host.simulation.show import motion_duration, sample

    duration = motion_duration(rows)
    dt = cfg.firmware.loop_dt_ms / 1000
    delta = np.asarray(cfg.firmware.max_speed_deg_s) * min(dt, 0.1)
    current = np.asarray(command(rows[0][1:], cfg, precise, False))
    for tick in range(int(np.ceil(duration / dt)) + 1):
        t = min(duration, tick * dt)
        sent = np.floor(t * cfg.serial.send_hz + 1e-9) / cfg.serial.send_hz
        target = command(sample(rows, sent)[1], cfg, precise, False)
        current += np.clip(target - current, -delta, delta)
        yield sample(rows, t)[1], pwm_angles(current, cfg) if pwm else current.tolist()
