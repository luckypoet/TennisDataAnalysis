#!/usr/bin/env python3
"""Read-only probe of the real training video.

Outputs a JSON metadata report and a set of sampled frames under
datasets/probe_frames/. Never writes into the source asset directory.
"""
import json
import os
import sys

import cv2

SOURCE = r"E:\网球\app开发素材\德约科维奇训练.mp4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "datasets", "probe_frames")
REPORT = os.path.join(ROOT, "datasets", "asset_probe.json")


def probe():
    cap = cv2.VideoCapture(SOURCE)
    if not cap.isOpened():
        raise RuntimeError("cannot open video: " + SOURCE)

    fps = cap.get(cv2.CAP_PROP_FPS)
    nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC))
    fourcc = "".join(chr((fourcc_int >> (8 * i)) & 0xFF) for i in range(4))
    duration = nframes / fps if fps > 0 else 0.0
    bitrate = os.path.getsize(SOURCE) * 8.0 / duration if duration else 0.0

    os.makedirs(OUT_DIR, exist_ok=True)
    samples = []
    # sample at 0, 10%, 20% ... 100%, plus dense early segment for ball context
    fractions = [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.98]
    for frac in fractions:
        idx = min(nframes - 1, max(0, int(round(frac * (nframes - 1)))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        name = f"frame_{frac:04.2f}_{idx:06d}.jpg"
        path = os.path.join(OUT_DIR, name)
        cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        samples.append({
            "fraction": frac,
            "frame_index": idx,
            "time_s": round(idx / fps, 2),
            "file": os.path.relpath(path, ROOT).replace("\\", "/"),
        })
    cap.release()

    report = {
        "source": SOURCE,
        "size_bytes": os.path.getsize(SOURCE),
        "size_mb": round(os.path.getsize(SOURCE) / 1024 / 1024, 1),
        "codec": fourcc,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "frame_count": nframes,
        "duration_s": round(duration, 2),
        "duration_min": round(duration / 60.0, 2),
        "bitrate_kbps": round(bitrate / 1000.0, 1),
        "pixels_per_frame": width * height,
        "frames": samples,
    }
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


if __name__ == "__main__":
    r = probe()
    print(json.dumps({k: v for k, v in r.items() if k != "frames"}, ensure_ascii=False, indent=2))
    print("sampled frames:", len(r["frames"]))
    for s in r["frames"]:
        print(" ", s["time_s"], "s ->", s["file"])
