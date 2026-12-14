"""从真实拟合结果导出方格图界面稿所需的 JSON 数据。

包含 9 个收敛段的落点、三口径球速、置信度，以及用于画轨迹的 2D 采样点。
用法: python scripts/export_court_view_data.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from fit_real import ANN_PATH, H_PATH, build_camera, build_segments2, solve_focal  # noqa: E402
from ref_fitter import fit_trajectory, rk4_step  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "datasets", "benchmarks", "court_view_data.json")


def main() -> None:
    ann = json.load(open(ANN_PATH, encoding="utf-8"))
    H = np.load(H_PATH).tolist()
    f = solve_focal(H, 960.0, 540.0)
    cam = build_camera(H, f, 960.0, 540.0)
    segs = build_segments2(ann, ann.get("fps", 30.0), np.linalg.inv(H))

    shots = []
    for seg in segs:
        result = fit_trajectory(cam, seg["obs"])
        if result is None:
            continue
        # 从击球状态积分到落点，每 0.05 s 取一个 2D 点用于方格图轨迹。
        traj = []
        s = list(result.theta)
        steps = int(result.landing_t / 0.001)
        every = max(1, int(0.05 / 0.001))
        for i in range(steps + 1):
            if i % every == 0:
                traj.append([round(s[0], 4), round(s[1], 4)])
            if i < steps:
                s = rk4_step(s, 0.001)
        traj.append([round(result.landing_xy[0], 4),
                     round(result.landing_xy[1], 4)])
        shots.append({
            "id": len(shots) + 1,
            "hit_frame": seg["hit_frame"],
            "hitter": seg["hitter"],
            "type": "backhand" if seg["hitter"] == "far" else "forehand",
            "speed_hit_kmh": round(result.speed_out_kmh, 1),
            "speed_pre_land_kmh": round(result.speed_pre_landing_kmh, 1),
            "speed_avg_kmh": round(result.speed_average_kmh, 1),
            "landing_x": round(result.landing_xy[0], 4),
            "landing_y": round(result.landing_xy[1], 4),
            "rmse_px": round(result.rmse_px, 2),
            "confidence": round(result.confidence, 3),
            "n_obs": len(seg["obs"]),
            "traj": traj,
        })

    payload = {
        "source": "德约科维奇训练2.mp4，单机位 30fps，人工标注",
        "focal_px": round(f, 3),
        "note": "参考值；绝对球速与落点精度未经雷达枪/第二机位验证",
        "shots": shots,
    }
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    print(f"wrote {OUT}: {len(shots)} shots")


if __name__ == "__main__":
    main()
