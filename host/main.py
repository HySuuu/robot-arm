# main.py
import argparse
from pathlib import Path
import time
import cv2
import mediapipe as mp
import numpy as np

from mapping import GripperCmd, map_hand_to_angles


def format_frame(angles):
    clamped = [int(max(0, min(180, round(a)))) for a in angles]
    return "<" + ",".join(str(x) for x in clamped) + ">"


def save_recorded_landmarks(frames: list[np.ndarray], out_path: Path) -> None:
    if not frames:
        print("[REC] Brak nagranych klatek z dłonią — nic nie zapisano.")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.stack(frames, axis=0)
    np.save(out_path, arr)
    print(f"[REC] Zapisano {arr.shape[0]} klatek do {out_path} (kształt {arr.shape}).")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Tylko wypisuj ramki")
    parser.add_argument("--model", default="models/hand_landmarker.task")
    parser.add_argument("--cam", type=int, default=0)
    parser.add_argument("--out", default="tests/recorded_hand.npy", help="Ścieżka zapisu .npy")
    args = parser.parse_args()

    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=args.model),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6,
    )
    landmarker = mp.tasks.vision.HandLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(args.cam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    t0 = time.monotonic()
    last_ts = -1
    last_send = 0.0
    prev_loop = time.monotonic()
    fps = 0.0
    gripper = GripperCmd(hold=5)

    recording = False
    recorded_frames: list[np.ndarray] = []
    out_path = Path(args.out)

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            frame = cv2.flip(frame, 1)
            now_mono = time.monotonic()
            dt = now_mono - prev_loop
            prev_loop = now_mono
            if dt > 0:
                inst_fps = 1.0 / dt
                fps = inst_fps if fps == 0.0 else (0.85 * fps + 0.15 * inst_fps)

            ts = max(int((now_mono - t0) * 1000), last_ts + 1)
            last_ts = ts

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = landmarker.detect_for_video(mp_img, ts)

            status = "BRAK DLONI"
            angles_txt = "-"
            if res.hand_landmarks:
                lm = np.array([[p.x, p.y, p.z] for p in res.hand_landmarks[0]], dtype=np.float32)
                if recording:
                    recorded_frames.append(lm.copy())

                for x, y, _ in lm:
                    cv2.circle(frame, (int(x * 640), int(y * 480)), 3, (0, 0, 255), -1)

                angles, grip_mm, scale = map_hand_to_angles(lm, gripper)
                pkt = format_frame(angles)
                angles_txt = f"{pkt} | grip={grip_mm:.1f}mm | s={scale:.2f}"
                status = "DLON WYKRYTA"

                if (now_mono - last_send) >= 0.033:
                    last_send = now_mono
                    if args.dry_run:
                        print(pkt)

            rec_txt = f" | REC ({len(recorded_frames)})" if recording else ""
            cv2.putText(frame, f"FPS: {fps:.1f} | {status}{rec_txt}", (12, 26),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
            cv2.putText(frame, angles_txt, (12, 52),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 0), 1)

            cv2.imshow("podglad", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("r"):
                recording = not recording
                if recording:
                    recorded_frames.clear()
                    print("[REC] Start nagrywania (wciśnij 'r', aby zatrzymać i zapisać).")
                else:
                    save_recorded_landmarks(recorded_frames, out_path)
            elif key in (ord("q"), 27):
                break
    finally:
        if recording:
            save_recorded_landmarks(recorded_frames, out_path)
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()


if __name__ == "__main__":
    main()