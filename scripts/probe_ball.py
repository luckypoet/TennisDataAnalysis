#!/usr/bin/env python3
"""Probe ball visibility via yellow-green color segmentation.

Scans a time window frame by frame, reports per-frame candidate count and
pixel radius of the best candidate. This answers two questions:
  1. Is the ball detectable at all at 30fps / this camera?
  2. How many pixels across is the ball (near vs far court)?
"""
import argparse
import os

import cv2
import numpy as np

SOURCE = r"E:\网球\app开发素材\德约科维奇训练.mp4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Tennis ball optic yellow in HSV (OpenCV scale H:0-179).
LOW = np.array([25, 90, 120])
HIGH = np.array([45, 255, 255])


def detect(frame, roi=None):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, LOW, HIGH)
    if roi is not None:
        x0, y0, x1, y1 = roi
        full = np.zeros_like(mask)
        full[y0:y1, x0:x1] = mask[y0:y1, x0:x1]
        mask = full
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
    cands = []
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        w = stats[i, cv2.CC_STAT_WIDTH]
        h = stats[i, cv2.CC_STAT_HEIGHT]
        if 2 <= area <= 400 and 1 <= w <= 30 and 1 <= h <= 30:
            cands.append((area, cents[i][0], cents[i][1], max(w, h)))
    cands.sort(reverse=True)
    return cands


def run(t0, t1, stride, stats_every):
    cap = cv2.VideoCapture(SOURCE)
    fps = cap.get(cv2.CAP_PROP_FPS)
    f0, f1 = int(t0 * fps), int(t1 * fps)
    # court ROI roughly: whole blue court + a bit of run-off
    roi = (120, 180, 1800, 800)
    total = 0
    with_ball = 0
    radii = []
    per_frame = []
    idx = f0
    while idx <= f1:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        cands = detect(frame, roi)
        total += 1
        if cands:
            with_ball += 1
            radii.append(cands[0][3])
        if (idx - f0) % stats_every == 0:
            top = cands[:3]
            per_frame.append({
                "t": round(idx / fps, 2),
                "n": len(cands),
                "top": [(round(a), round(x), round(y), w) for a, x, y, w in top],
            })
        idx += stride
    cap.release()
    print(f"window {t0}-{t1}s stride {stride}: scanned {total} frames")
    print(f"frames with >=1 ball candidate: {with_ball} ({100.0*with_ball/max(1,total):.1f}%)")
    if radii:
        print(f"candidate diameter px: min {min(radii)} median {sorted(radii)[len(radii)//2]} max {max(radii)}")
    for rec in per_frame:
        print(f"  t={rec['t']:6.2f} n={rec['n']:2d} top={rec['top']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--t0", type=float, default=56.0)
    ap.add_argument("--t1", type=float, default=64.0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--every", type=int, default=6)
    a = ap.parse_args()
    run(a.t0, a.t1, a.stride, a.every)
