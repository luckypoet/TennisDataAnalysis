#!/usr/bin/env python3
"""Build a contact sheet of consecutive frames around a given time.

Usage: python make_strip.py <start_sec> <n_frames> <stride> <out_name>
"""
import os
import sys

import cv2
import numpy as np

SOURCE = r"E:\网球\app开发素材\德约科维奇训练.mp4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "datasets", "probe_frames")


def strip(start_sec, n, stride, out_name, cols=6, cell_w=480):
    os.makedirs(OUT_DIR, exist_ok=True)
    cap = cv2.VideoCapture(SOURCE)
    fps = cap.get(cv2.CAP_PROP_FPS)
    start = int(round(start_sec * fps))
    frames = []
    for i in range(n):
        idx = start + i * stride
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        cell_h = int(frame.shape[0] * cell_w / frame.shape[1])
        small = cv2.resize(frame, (cell_w, cell_h))
        cv2.putText(small, f"t={idx/fps:.2f}s f={idx}",
                    (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 0, 255), 2, cv2.LINE_AA)
        frames.append(small)
    cap.release()
    if not frames:
        raise RuntimeError("no frames read")

    cell_h = frames[0].shape[0]
    rows = (len(frames) + cols - 1) // cols
    sheet = np.full((rows * cell_h, cols * cell_w, 3), 30, dtype=np.uint8)
    for i, fr in enumerate(frames):
        r, c = divmod(i, cols)
        sheet[r * cell_h:(r + 1) * cell_h, c * cell_w:(c + 1) * cell_w] = fr
    out = os.path.join(OUT_DIR, out_name)
    cv2.imwrite(out, sheet)
    print(out, sheet.shape)


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("usage: make_strip.py <start_sec> <n> <stride> <out.jpg>")
        sys.exit(1)
    strip(float(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
