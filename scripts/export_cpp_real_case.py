"""导出一个真实标注段给 C++ fit_cli 做端到端交叉验证。

用法:
  python scripts/export_cpp_real_case.py
  core/build/fit_cli.exe datasets/benchmarks/cpp_case_obs.txt \
      datasets/benchmarks/cpp_case_H.txt 1572.529 960 540 1
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from fit_real import ANN_PATH, H_PATH, build_camera, build_segments2, solve_focal  # noqa: E402
from ref_fitter import fit_trajectory  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "datasets", "benchmarks")
TARGET_HIT_FRAME = 229  # 已确认收敛的一段（far, 26 obs）


def main() -> None:
    ann = json.load(open(ANN_PATH, encoding="utf-8"))
    H = np.load(H_PATH)
    segs = build_segments2(ann, ann.get("fps", 30.0), np.linalg.inv(H))
    seg = next((s for s in segs if s["hit_frame"] == TARGET_HIT_FRAME), None)
    if seg is None:
        raise RuntimeError(f"segment {TARGET_HIT_FRAME} not found")

    obs_path = os.path.join(BENCH, "cpp_case_obs.txt")
    h_path = os.path.join(BENCH, "cpp_case_H.txt")
    with open(obs_path, "w", encoding="utf-8") as f:
        for t, u, v in seg["obs"]:
            f.write(f"{t:.6f} {u:.6f} {v:.6f}\n")
    np.savetxt(h_path, H, fmt="%.12g")
    print(f"wrote {obs_path} ({len(seg['obs'])} obs) and {h_path}")

    f = solve_focal(H.tolist(), 960.0, 540.0)
    cam = build_camera(H.tolist(), f, 960.0, 540.0)
    result = fit_trajectory(cam, seg["obs"])
    if result is None:
        raise RuntimeError("python reference fit did not converge")
    print("python reference:")
    print(f"  focal={f:.3f} rmse={result.rmse_px:.3f}")
    print(f"  speed={result.speed_out_kmh:.2f}/"
          f"{result.speed_pre_landing_kmh:.2f}/{result.speed_average_kmh:.2f} km/h")
    print(f"  landing=({result.landing_xy[0]:.4f}, {result.landing_xy[1]:.4f})")


if __name__ == "__main__":
    main()
