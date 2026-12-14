"""导出视频叠加所需数据：把拟合出的 3D 轨迹反投影回原视频像素坐标。

与方格图不同，这里不使用落点的世界平面投影，而是直接输出相机成像平面上的
轨迹点，用于在原视频帧上画球路、球位置标记和球速文字。

用法: python scripts/export_video_overlay.py
输出: datasets/benchmarks/video_overlay_data.json
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from fit_real import (ANN_PATH, H_PATH, build_camera, build_segments2,  # noqa: E402
                      solve_focal)
from ref_fitter import (INIT_STEP, RADIUS, fit_trajectory,  # noqa: E402
                        predict_pixels, rk4_step)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "datasets", "benchmarks", "video_overlay_data.json")
VIDEO = "E:/网球/app开发素材/德约科维奇训练2.mp4"


def main() -> None:
    ann = json.load(open(ANN_PATH, encoding="utf-8"))
    H = np.load(H_PATH).tolist()
    f = solve_focal(H, 960.0, 540.0)
    cam = build_camera(H, f, 960.0, 540.0)
    fps = float(ann.get("fps", 30.0))
    segs = build_segments2(ann, fps, np.linalg.inv(H))
    balls = {int(k): v["points"][0] for k, v in ann["balls"].items()}

    shots = []
    for seg in segs:
        result = fit_trajectory(cam, seg["obs"])
        if result is None or not result.converged:
            continue

        frames = list(range(seg["hit_frame"], seg["bounce_frame"] + 1))
        times = [(fr - seg["hit_frame"]) / fps for fr in frames]
        pix = predict_pixels(cam, result.theta, times)

        # 同步积分出每个采样时刻的球心高度，用于标注"空中/落地"状态。
        pts = []
        s = list(result.theta)
        prev_t = 0.0
        for fr, t, p in zip(frames, times, pix):
            dt_t = t - prev_t
            if dt_t > 0.0:
                n = max(1, int(math.ceil(dt_t / INIT_STEP)))
                sub = dt_t / n
                for _ in range(n):
                    s = rk4_step(s, sub)
            prev_t = t
            if p[0] > 9000:  # behind camera sentinel
                continue
            pts.append({
                "frame": fr,
                "t": round(t, 4),
                "u": round(p[0], 2),
                "v": round(p[1], 2),
                "z": round(s[2], 3),
            })

        # 落点：球心降到半径高度时的地面接触像素。
        lx, ly = result.landing_xy
        lu, lv = cam.project((lx, ly, RADIUS))

        # 击球帧观测点，用来验证视频帧与标注帧是否对齐。
        hit_obs = balls.get(seg["hit_frame"])
        pred0 = pts[0] if pts else None
        align_px = (math.hypot(pred0["u"] - hit_obs[0], pred0["v"] - hit_obs[1])
                    if pred0 and hit_obs else None)

        shots.append({
            "id": len(shots) + 1,
            "hit_frame": seg["hit_frame"],
            "bounce_frame": seg["bounce_frame"],
            "hitter": seg["hitter"],
            "type": "backhand" if seg["hitter"] == "far" else "forehand",
            "speed_out_kmh": round(result.speed_out_kmh, 1),
            "speed_pre_kmh": round(result.speed_pre_landing_kmh, 1),
            "speed_avg_kmh": round(result.speed_average_kmh, 1),
            "landing_px": [round(lu, 2), round(lv, 2)],
            "landing_xy": [round(lx, 4), round(ly, 4)],
            "rmse_px": round(result.rmse_px, 2),
            "confidence": round(result.confidence, 3),
            "frame_align_error_px": round(align_px, 2) if align_px else None,
            "points": pts,
        })

    payload = {
        "video": VIDEO,
        "video_size": [1920, 1080],
        "fps_annotation": fps,
        "focal_px": round(f, 3),
        "note": "球速为参考值；绝对球速与落点精度未经雷达枪/第二机位验证",
        "shots": shots,
    }
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)

    print(f"wrote {OUT}")
    print(f"shots: {len(shots)}, frames covered: "
          f"{sum(len(s['points']) for s in shots)}")
    for s in shots:
        print(f"  #{s['id']} f{s['hit_frame']}-{s['bounce_frame']} "
              f"{s['hitter']:>4} {s['speed_out_kmh']:5.1f} km/h "
              f"align_err={s['frame_align_error_px']}px")


if __name__ == "__main__":
    main()
