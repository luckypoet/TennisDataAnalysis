#!/usr/bin/env python3
"""Detect tennis court white lines on a real frame via color threshold + Hough.

Goal: verify that single-camera calibration is feasible on this footage by
extracting enough line segments to solve a homography. Outputs an annotated
image and a JSON list of segments for inspection.
"""
import argparse
import json
import os

import cv2
import numpy as np

SOURCE = r"E:\网球\app开发素材\德约科维奇训练.mp4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "datasets", "probe_frames")


def load_frame(sec):
    cap = cv2.VideoCapture(SOURCE)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(sec * fps)))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"no frame at {sec}s")
    return frame


def white_mask(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    # white lines: low saturation, high value. Blue court has high saturation.
    mask = ((s < 70) & (v > 150)).astype(np.uint8) * 255
    # restrict to lower region (court), drop stands/ads/sky
    m = np.zeros_like(mask)
    m[int(frame.shape[0] * 0.22):, :] = mask[int(frame.shape[0] * 0.22):, :]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, kernel)
    return m


def segments(mask, min_len=60):
    lines = cv2.HoughLinesP(mask, 1, np.pi / 1800, threshold=60,
                            minLineLength=min_len, maxLineGap=12)
    out = []
    if lines is None:
        return out
    arr = np.asarray(lines).reshape(-1, 4)
    for l in arr:
        x1, y1, x2, y2 = map(int, l)
        length = float(np.hypot(x2 - x1, y2 - y1))
        ang = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        # normalize angle to [-90, 90]
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        out.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2,
                    "len": round(length, 1), "ang": round(ang, 1)})
    out.sort(key=lambda d: -d["len"])
    return out


def draw(frame, segs, path):
    img = frame.copy()
    for s in segs[:40]:
        color = (0, 0, 255) if abs(s["ang"]) < 15 else \
                (0, 255, 0) if abs(abs(s["ang"]) - 90) < 15 else (255, 0, 0)
        cv2.line(img, (s["x1"], s["y1"]), (s["x2"], s["y2"]), color, 2)
    cv2.imwrite(path, img)


def run(sec):
    os.makedirs(OUT_DIR, exist_ok=True)
    frame = load_frame(sec)
    mask = white_mask(frame)
    segs = segments(mask)
    cv2.imwrite(os.path.join(OUT_DIR, f"court_mask_{sec:.0f}s.png"), mask)
    draw(frame, segs, os.path.join(OUT_DIR, f"court_detect_{sec:.0f}s.jpg"))
    report = {
        "sec": sec,
        "frame_size": [frame.shape[1], frame.shape[0]],
        "n_segments": len(segs),
        "horizontal": [s for s in segs if abs(s["ang"]) < 15][:20],
        "vertical": [s for s in segs if abs(abs(s["ang"]) - 90) < 15][:20],
        "diagonal": [s for s in segs if 15 <= abs(s["ang"]) <= 75][:20],
    }
    with open(os.path.join(OUT_DIR, f"court_detect_{sec:.0f}s.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"sec={sec} segments={len(segs)} "
          f"H={len(report['horizontal'])} V={len(report['vertical'])} D={len(report['diagonal'])}")
    for s in report["horizontal"][:8]:
        print("  H", s)
    for s in report["vertical"][:8]:
        print("  V", s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sec", type=float, default=19.5)
    a = ap.parse_args()
    run(a.sec)
