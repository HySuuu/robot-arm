"""Przekrój przestrzeni TCP przy pionowych szczękach Jenga, bez ruchu sprzętu."""

from collections import Counter

from host.config import load_config
from host.ik import solve_tip_2d
from host.simulation.assembly import assembly, contacts
from tools.load_budget import budget, shoulder_load


def sweep():
    cfg = load_config()
    moments = budget()[1]
    counts = Counter()
    peak = 0
    for z in range(0, 301, 10):
        for r in range(0, 401, 10):
            ik = solve_tip_2d(r, z, desired_pitch_deg=-90, cfg=cfg)
            if not ik.reachable or not ik.within_limits:
                counts["poza IK"] += 1
                continue
            angles = [90, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, 90, 90]
            parts, tip, _ = assembly(angles, cfg)
            if abs(tip[0] - r) > 0.01 or abs(tip[2] - z) > 0.01:
                raise RuntimeError(f"Niezgodność TCP dla {r}, {z}")
            if pairs := contacts(parts):
                print(f"R={r} Z={z} mm {pairs}")
                counts["ostrzeżenie"] += 1
                continue
            counts["bez ostrzeżeń"] += 1
            p = ik.pose
            pitches = (p.theta1_deg, p.theta1_deg + p.theta2_deg, p.gripper_pitch_deg)
            peak = max(peak, abs(shoulder_load(moments, pitches, cfg.springs)[1]))
    return counts, peak


if __name__ == "__main__":
    counts, peak = sweep()
    print(dict(counts), f"Maksimum barku z parą, masa z ustawień druku: {peak:.2f} kgf·cm")
