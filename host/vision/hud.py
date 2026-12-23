"""Rysowanie punktów dłoni i stanu komunikacji."""
import time

import numpy as np

from host.config import AppConfig
from host.serial_link import SerialLink

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

def _draw_active_zone(frame: np.ndarray, cfg: AppConfig) -> None:
    import cv2

    h, w = frame.shape[:2]
    x0, x1 = sorted(cfg.mapping.base_x.src)
    y0, y1 = sorted(cfg.mapping.shoulder_y.src)
    pt1 = (int(x0 * w), int(y0 * h))
    pt2 = (int(x1 * w), int(y1 * h))
    cv2.rectangle(frame, pt1, pt2, (70, 70, 70), 1)


def _draw_landmarks(frame: np.ndarray, lm: np.ndarray) -> None:
    import cv2

    h, w = frame.shape[:2]
    pts = [(int(float(x) * w), int(float(y) * h)) for x, y, _ in lm]
    for i, j in HAND_CONNECTIONS:
        cv2.line(frame, pts[i], pts[j], (180, 180, 180), 1)
    for px, py in pts:
        cv2.circle(frame, (px, py), 3, (0, 0, 255), -1)


def _draw_serial_hud(
    frame: np.ndarray,
    cfg: AppConfig,
    serial_link: SerialLink | None,
    *,
    dry_run: bool,
    stopped: bool,
) -> None:
    import cv2

    if serial_link is None:
        conn_txt = "SERIAL: DRY-RUN" if dry_run else "SERIAL: BRAK"
        conn_col = (200, 200, 200)
    elif serial_link.connected:
        conn_txt = f"SERIAL: {serial_link.port_name} [OK]"
        if not serial_link.firmware.supported:
            conn_txt += " | NOWSZY FIRMWARE, TYLKO ODCZYT"
        conn_col = (0, 230, 120)
    else:
        conn_txt = f"SERIAL: {serial_link.port_name or '-'} [ROZLACZONO]"
        if serial_link.awaiting_operator is True:
            conn_txt += " | PODEPRZYJ RAMIE, s: POLACZ"
        conn_col = (0, 80, 255)

    if serial_link is not None and serial_link.pwm_fault:
        conn_txt = "ERR PWM | Sprawdz sterownik i uruchom ponownie"
    if stopped:
        conn_txt += " | [STOP]"
        conn_col = (0, 0, 255)

    cv2.putText(
        frame,
        conn_txt,
        (12, 76),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.50,
        conn_col,
        1,
    )

    if serial_link is not None and serial_link.last_status is not None:
        st = serial_link.last_status
        pos_str = ",".join(str(a) for a in st.angles)
        fsr_val = st.fsr if st.fsr is not None else 0
        thr = max(1, cfg.firmware.fsr_threshold)
        age = max(0, time.monotonic() - st.timestamp)
        fsr_txt = f"UNO ZADANE: <{pos_str}> | FSR: {fsr_val}/{cfg.firmware.fsr_threshold} | {age:.1f}s | ERR {serial_link.error_count}"
        cv2.putText(
            frame,
            fsr_txt,
            (12, 98),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (220, 220, 255),
            1,
        )

        # Wizualny pasek nacisku FSR (skala do 1.5 * próg lub min 400)
        bar_x, bar_y, bar_w, bar_h = 12, 106, 180, 10
        bar_max = max(400, int(thr * 1.5))
        fill_w = int(min(1.0, fsr_val / float(bar_max)) * bar_w)
        if cfg.firmware.fsr_threshold > 0 and fsr_val >= cfg.firmware.fsr_threshold:
            bar_col = (0, 0, 255)
        elif cfg.firmware.fsr_threshold > 0 and fsr_val >= int(cfg.firmware.fsr_threshold * 0.7):
            bar_col = (0, 165, 255)
        else:
            bar_col = (0, 220, 0)
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (120, 120, 120), 1)
        if fill_w > 0:
            cv2.rectangle(frame, (bar_x + 1, bar_y + 1), (bar_x + fill_w, bar_y + bar_h - 1), bar_col, -1)
        if cfg.firmware.fsr_threshold > 0:
            thr_x = bar_x + int(min(1.0, cfg.firmware.fsr_threshold / float(bar_max)) * bar_w)
            cv2.line(frame, (thr_x, bar_y - 2), (thr_x, bar_y + bar_h + 2), (255, 255, 255), 1)

    if serial_link is not None and serial_link.last_error:
        cv2.putText(
            frame,
            f"ERR: {serial_link.last_error[:60]}",
            (12, 134),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (0, 80, 255),
            1,
        )
