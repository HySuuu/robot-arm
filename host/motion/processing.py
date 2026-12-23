"""Przetwarzanie punktów dłoni i kodowanie kątów serw."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from host.config import AppConfig
from host.ik import IKResult, map_hand_to_angles_ik
from host.motion.filters import STEP_S, AngleFilter, Recovery
from host.motion.mapping import GripperCmd, RollTracker, map_hand_to_angles
from host.serial_link.protocol import format_frame


@dataclass(frozen=True)
class ProcessResult:
    raw_angles: list[float]
    angles: list[float]
    grip_mm: float
    scale: float
    packet: str
    ik: IKResult | None = None


class LandmarkProcessor:
    """Wspólny potok przetwarzania dłoni dla kamery na żywo i odtwarzania .npy/.npz."""

    def __init__(
        self,
        cfg: AppConfig,
        use_filter: bool = True,
        *,
        use_ik: bool = False,
        keep_level: bool | None = None,
    ) -> None:
        self.cfg = cfg
        self.use_filter = use_filter
        self.use_ik = use_ik
        self.keep_level = keep_level
        self.gripper = GripperCmd.from_config(cfg.gripper)
        self.angle_filter = AngleFilter.from_config(cfg) if use_filter else None
        self.roll_tracker = RollTracker()
        self.recovery = Recovery(cfg.filter.recover_deg_s)
        self.last_time: float | None = None

    def set_ik(self, enabled: bool) -> None:
        if self.use_ik != enabled:
            self.use_ik = enabled
            self.reset_filter()

    def reset_filter(self) -> None:
        if self.angle_filter is not None:
            self.angle_filter.reset()

    def reset_tracking(self) -> None:
        """Reset po ponownym wykryciu dłoni: filtr, ciągłość obrotu i licznik gestu."""
        self.reset_filter()
        self.roll_tracker.reset()
        self.gripper.reset_candidate()

    def rejoin(self, reference=None) -> None:
        """Następne polecenia dojeżdżają do dłoni z ograniczoną prędkością. reference to pozycja ramienia."""
        self.recovery.start(reference)

    def change_operator(self) -> None:
        """Nowa dłoń lub profil: nic nie zostaje po poprzedniej osobie, a szczęki zostają w swoim stanie."""
        self.reset_tracking()
        self.rejoin()

    def reset_all(self) -> None:
        self.recovery = Recovery(self.cfg.filter.recover_deg_s)
        self.last_time = None
        self.reset_filter()
        self.roll_tracker.reset()
        self.gripper.reset()

    def process_recorded(
        self, frames: np.ndarray, times: np.ndarray | None, gaps: np.ndarray | None, index: int
    ) -> ProcessResult:
        """Po przerwie wyzeruj gest, a po dłuższej utracie dłoni także filtr i obrót."""
        if gaps is not None and gaps[index]:
            self.gripper.reset_candidate()
            if index:
                self.rejoin()
        if (
            times is not None
            and index
            and times[index] - times[index - 1] >= self.cfg.filter.reset_after_lost_s
        ):
            self.reset_tracking()
        return self.process(frames[index], None if times is None else float(times[index]))

    def process(self, lm: np.ndarray, now: float | None = None) -> ProcessResult:
        """now to czas klatki w sekundach. Bez niego odstępy są stałe."""
        dt = STEP_S
        if now is not None:
            if self.last_time is not None and now > self.last_time:
                dt = now - self.last_time
            self.last_time = now
        ik_res: IKResult | None = None
        if self.use_ik:
            raw_angles, grip_mm, scale, ik_res = map_hand_to_angles_ik(
                lm,
                self.gripper,
                config=self.cfg,
                keep_level=self.keep_level,
                roll_tracker=self.roll_tracker,
            )
        else:
            raw_angles, grip_mm, scale = map_hand_to_angles(
                lm, self.gripper, config=self.cfg, roll_tracker=self.roll_tracker
            )
        if self.angle_filter is not None:
            angles = self.angle_filter.update(raw_angles, dt)
        else:
            angles = self.cfg.clamp_angles(raw_angles)
        angles = self.recovery.update(angles, dt)
        packet = format_frame(angles, limits=self.cfg.joint_limits, precise=self.cfg.serial.precise_angles)
        return ProcessResult(
            raw_angles=raw_angles,
            angles=angles,
            grip_mm=grip_mm,
            scale=scale,
            packet=packet,
            ik=ik_res,
        )
