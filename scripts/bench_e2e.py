"""End-to-end synthetic benchmark for calibration + trajectory fitting.

Generates physically simulated shots, projects them through a known camera,
adds pixel noise and outliers, then runs the same calibration/fitting pipeline
that would run on a real video. Reports speed and landing errors.

This is SYNTHETIC validation only. It verifies formula correctness, solver
convergence and noise sensitivity. It does NOT replace real-video PoC: the
detector model and real-world calibration errors are not simulated.

Run:
  python scripts/bench_e2e.py --quick      # 1 sample, sanity check
  python scripts/bench_e2e.py              # full matrix (default)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import time
from typing import Dict, List, Sequence, Tuple

from ref_calibration import (
    Intrinsics, Camera, KEYPOINTS, calibrate, reprojection_residuals,
)
from ref_fitter import (
    RADIUS, INIT_STEP, rk4_step, propagate, analyze_state, fit_trajectory,
)
from ref_linalg import vadd, vsub, vscale, vnorm, vnormalize, vdot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "benchmarks")

INTR = Intrinsics(fx=1400.0, fy=1400.0, cx=960.0, cy=540.0,
                  k1=-0.020, k2=0.004, p1=0.0002, p2=-0.0001)
FPS = 60.0

CAMERAS = {
    "standard": dict(C=(-15.0, 0.0, 1.80), target=(0.0, 0.0, 0.90)),
    "lateral":  dict(C=(-14.0, -3.5, 1.60), target=(0.0, 0.0, 0.90)),
    "high":     dict(C=(-16.0, 1.5, 2.40), target=(0.0, 0.0, 0.80)),
    "low":      dict(C=(-13.0, 2.5, 1.30), target=(2.0, 0.0, 1.00)),
}

NOISE = {
    "clean":   dict(obs=0.3, kp=0.5, outlier=0.00),
    "typical": dict(obs=0.6, kp=1.0, outlier=0.05),
    "noisy":   dict(obs=1.0, kp=2.0, outlier=0.12),
}


# ---------------------------------------------------------------------------
# ground-truth shot generation
# ---------------------------------------------------------------------------

def landing_from_state(theta: Sequence[float], dt: float = INIT_STEP):
    s = list(theta)
    prev = s
    n = int(math.ceil(6.0 / dt))
    for i in range(1, n + 1):
        s = rk4_step(prev, dt)
        if prev[2] > RADIUS >= s[2]:
            alpha = (prev[2] - RADIUS) / max(1e-12, prev[2] - s[2])
            t = (i - 1) * dt + alpha * dt
            st = [prev[k] + alpha * (s[k] - prev[k]) for k in range(6)]
            return t, st
        prev = s
    return None


def aim_at(p0: Sequence[float], target_xy: Tuple[float, float],
           speed: float) -> Tuple[List[float], float, List[float]] | None:
    """Solve launch elevation by bisection so the shot lands at target_xy."""
    dx, dy = target_xy[0] - p0[0], target_xy[1] - p0[1]
    target_dist = math.hypot(dx, dy)
    direction = [dx / target_dist, dy / target_dist]

    def distance(deg: float) -> float:
        a = math.radians(deg)
        vel = [direction[0] * speed * math.cos(a),
               direction[1] * speed * math.cos(a),
               speed * math.sin(a)]
        hit = landing_from_state(list(p0) + vel, dt=0.002)
        if hit is None:
            return 1e6
        pos = hit[1]
        return math.hypot(pos[0] - p0[0], pos[1] - p0[1])

    lo, hi = -25.0, 35.0
    d_lo, d_hi = distance(lo), distance(hi)
    if not (d_lo <= target_dist <= d_hi):
        return None
    for _ in range(28):
        mid = 0.5 * (lo + hi)
        if distance(mid) < target_dist:
            lo = mid
        else:
            hi = mid
    angle = 0.5 * (lo + hi)
    a = math.radians(angle)
    vel = [direction[0] * speed * math.cos(a),
           direction[1] * speed * math.cos(a),
           speed * math.sin(a)]
    theta = list(p0) + vel
    hit = landing_from_state(theta, dt=INIT_STEP)
    if hit is None:
        return None
    return theta, hit[0], hit[1]


def generate_shot(rng: random.Random, kind: str):
    """Return ground-truth theta, landing time/state and derived metrics."""
    for _ in range(12):
        if kind == "serve":
            p0 = [-11.2, rng.uniform(-1.8, 1.8), 2.80]
            speed = rng.uniform(44.0, 54.0)
            target = (rng.uniform(2.0, 5.8), rng.uniform(-3.4, 3.4))
        else:
            p0 = [-10.4, rng.uniform(-2.5, 2.5), 1.00]
            speed = rng.uniform(22.0, 30.0)
            target = (rng.uniform(7.5, 11.2), rng.uniform(-3.8, 3.8))
        aimed = aim_at(p0, target, speed)
        if aimed is not None:
            theta, t_land, _ = aimed
            truth = analyze_state(theta, 1.0 / FPS)
            if truth is not None:
                return theta, t_land, truth
    return None


# ---------------------------------------------------------------------------
# noisy observation generation
# ---------------------------------------------------------------------------

def generate_observations(cam: Camera, theta: Sequence[float], t_land: float,
                          cfg: Dict, rng: random.Random):
    times = [i / FPS for i in range(int(t_land * FPS) + 1)]
    _, states = propagate(theta, t_land, times)
    obs = []
    for t, st in zip(times, states):
        if st[2] < RADIUS:
            continue
        u, v = cam.project(st[:3])
        u += rng.gauss(0.0, cfg["obs"])
        v += rng.gauss(0.0, cfg["obs"])
        if rng.random() < cfg["outlier"]:
            sign = 1.0 if rng.random() < 0.5 else -1.0
            u += sign * rng.uniform(8.0, 15.0)
            v += sign * rng.uniform(8.0, 15.0)
        obs.append((t, u, v))
    return obs


def generate_keypoints(cam: Camera, cfg: Dict, rng: random.Random):
    detected = {}
    for k, (_, Xw) in KEYPOINTS.items():
        u, v = cam.project(Xw)
        u += rng.gauss(0.0, cfg["kp"])
        v += rng.gauss(0.0, cfg["kp"])
        conf = rng.uniform(0.85, 0.99)
        if rng.random() < cfg["outlier"] * 1.5:
            sign = 1.0 if rng.random() < 0.5 else -1.0
            u += sign * rng.uniform(15.0, 25.0)
            v += sign * rng.uniform(15.0, 25.0)
            conf = rng.uniform(0.1, 0.4)   # rejected by confidence threshold
        detected[k] = (u, v, conf)
    return detected


# ---------------------------------------------------------------------------
# single trial
# ---------------------------------------------------------------------------

def run_trial(cam_name: str, noise_name: str, kind: str, seed: int):
    rng = random.Random(seed)
    cfg = CAMERAS[cam_name]
    cam_true = Camera.look_at(cfg["C"], cfg["target"], INTR)
    shot = generate_shot(rng, kind)
    if shot is None:
        return None
    theta_true, t_land_true, truth = shot

    obs = generate_observations(cam_true, theta_true, t_land_true, NOISE[noise_name], rng)
    kps = generate_keypoints(cam_true, NOISE[noise_name], rng)
    if len(obs) < 5:
        return None

    t0 = time.time()
    cam_est, info = calibrate(INTR, kps, seed=seed)
    if cam_est is None:
        return {"scenario": cam_name, "noise": noise_name, "shot": kind,
                "seed": seed, "stage": "calibration", "converged": False}

    result = fit_trajectory(cam_est, obs, info["quality"])
    elapsed = time.time() - t0
    rec = {
        "scenario": cam_name, "noise": noise_name, "shot": kind,
        "seed": seed, "stage": "ok", "elapsed_s": round(elapsed, 3),
        "converged": result is not None,
        "n_obs": len(obs),
        "calib_rmse_px": round(info["reproj_rmse_px"], 3),
        "calib_quality": round(info["quality"], 3),
        "calib_inliers": info["n_inliers"],
        "cam_c_error_m": round(vnorm(vsub(cam_est.C, cam_true.C)), 3),
        "cam_R_error_deg": round(math.degrees(
            2.0 * math.acos(max(-1.0, min(1.0, (
                sum(cam_est.R[i][j] * cam_true.R[i][j]
                    for i in range(3) for j in range(3)) - 1.0) / 2.0)))), 3),
    }
    if result is None:
        return rec
    rec.update({
        "fit_rmse_px": round(result.rmse_px, 3),
        "fit_init_index": result.init_index,
        "fit_iterations": result.iterations,
        "confidence": round(result.confidence, 3),
        "truth_speed_out": round(truth["speed_out_kmh"], 2),
        "est_speed_out": round(result.speed_out_kmh, 2),
        "err_speed_out_kmh": round(result.speed_out_kmh - truth["speed_out_kmh"], 2),
        "err_speed_pre_kmh": round(result.speed_pre_landing_kmh -
                                   truth["speed_pre_landing_kmh"], 2),
        "err_speed_avg_kmh": round(result.speed_average_kmh -
                                   truth["speed_average_kmh"], 2),
        "truth_landing": [round(x, 3) for x in truth["landing_xy"]],
        "est_landing": [round(x, 3) for x in result.landing_xy],
        "err_landing_longitudinal_m": round(
            result.landing_xy[0] - truth["landing_xy"][0], 3),
        "err_landing_lateral_m": round(
            result.landing_xy[1] - truth["landing_xy"][1], 3),
        "err_landing_euclid_m": round(math.hypot(
            result.landing_xy[0] - truth["landing_xy"][0],
            result.landing_xy[1] - truth["landing_xy"][1]), 3),
    })
    return rec


# ---------------------------------------------------------------------------
# statistics and report
# ---------------------------------------------------------------------------

def pct(values: Sequence[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))
    return s[idx]


def summarize(records: List[Dict]) -> Dict:
    groups: Dict[Tuple[str, str], List[Dict]] = {}
    for r in records:
        groups.setdefault((r["scenario"], r["noise"]), []).append(r)
    out = {}
    for key, rows in groups.items():
        ok = [r for r in rows if r.get("converged") and r.get("stage") == "ok"]
        summary = {
            "total": len(rows),
            "converged": len(ok),
            "success_rate": round(len(ok) / len(rows), 3) if rows else 0.0,
        }
        metrics = ["err_speed_out_kmh", "err_speed_pre_kmh", "err_speed_avg_kmh",
                   "err_landing_longitudinal_m", "err_landing_lateral_m",
                   "err_landing_euclid_m", "fit_rmse_px", "calib_rmse_px",
                   "confidence"]
        for m in metrics:
            vals = [abs(r[m]) if m.startswith("err_") else r[m] for r in ok if m in r]
            if vals:
                summary[m] = {
                    "mean": round(sum(vals) / len(vals), 3),
                    "median": round(pct(vals, 0.5), 3),
                    "p90": round(pct(vals, 0.9), 3),
                    "max": round(max(vals), 3),
                }
        by_shot = {}
        for kind in ("serve", "groundstroke"):
            sr = [r for r in ok if r["shot"] == kind]
            if sr:
                by_shot[kind] = {
                    "n": len(sr),
                    "speed_abs_mean_kmh": round(
                        sum(abs(r["err_speed_out_kmh"]) for r in sr) / len(sr), 2),
                    "landing_long_abs_mean_m": round(
                        sum(abs(r["err_landing_longitudinal_m"]) for r in sr) / len(sr), 3),
                    "landing_lat_abs_mean_m": round(
                        sum(abs(r["err_landing_lateral_m"]) for r in sr) / len(sr), 3),
                }
        summary["by_shot"] = by_shot
        out["/".join(key)] = summary
    return out


def markdown_report(stats: Dict, records: List[Dict], elapsed: float) -> str:
    lines = [
        "# 端到端合成数据评测报告",
        "",
        "> **性质**：合成数据验证，不是真实视频 PoC。只验证公式、求解器收敛性与噪声敏感性；",
        "> 真实视频中的球检测误差、遮挡、光照变化未纳入。精度目标是否达标仍需真实素材复核。",
        "",
        "生成时间：{}".format(time.strftime("%Y-%m-%d %H:%M:%S")),
        "",
        "样本数：{}，总耗时：{:.1f}s".format(len(records), elapsed),
        "",
        "## 汇总（按机位 / 噪声）",
        "",
        "| 场景 | 收敛率 | 出拍球速 MAE | 落点纵向 MAE | 落点横向 MAE | 落点欧氏 MAE | 标定 RMSE | 拟合 RMSE | 置信度均值 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, s in stats.items():
        def g(m, f="mean"):
            d = s.get(m)
            return "{:.2f}".format(d[f]) if d else "-"
        lines.append("| {} | {:.0%} ({}|{}) | {} km/h | {} m | {} m | {} m | {} px | {} px | {} |".format(
            key, s["success_rate"], s["converged"], s["total"],
            g("err_speed_out_kmh"), g("err_landing_longitudinal_m"),
            g("err_landing_lateral_m"), g("err_landing_euclid_m"),
            g("calib_rmse_px"), g("fit_rmse_px"), g("confidence")))
    lines += [
        "",
        "## 分球种",
        "",
        "| 场景 | 球种 | 样本 | 出拍球速 MAE | 落点纵向 MAE | 落点横向 MAE |",
        "|---|---|---|---|---|---|",
    ]
    for key, s in stats.items():
        for kind, d in s.get("by_shot", {}).items():
            lines.append("| {} | {} | {} | {} km/h | {} m | {} m |".format(
                key, kind, d["n"], d["speed_abs_mean_kmh"],
                d["landing_long_abs_mean_m"], d["landing_lat_abs_mean_m"]))
    lines += [
        "",
        "## 与 PRD 精度目标的对照",
        "",
        "PRD v0.2 / 开发文档目标：出拍球速误差 ≤ 10 km/h；落点横向 ≤ 8 cm、纵向 ≤ 15 cm。",
        "上表中 `p90` 列在 `e2e_report.json` 中给出；若均值达标而 p90 超标，",
        "说明存在长尾失败样本，需要在产品侧用置信度过滤（低置信度不显示精确数值）。",
        "",
        "## 解读要点",
        "",
        "1. 纵向（X，沿视线方向）误差应大于横向（Y）——单目深度靠物理约束推断，符合开发文档 §5.7.5。",
        "2. 发球球速更高、飞行时间更短，观测帧数更少，误差通常大于底线球。",
        "3. `calib_rmse_px` 反映关键点噪声下的标定稳定性；`fit_rmse_px` 为剔除离群点后的内点 RMSE，",
        "   大于 2 px 或内点占比不足 60% 的样本判为未收敛。",
        "4. 置信度与真实误差的单调性需要在真实素材上复核（风险 R4）。",
        "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="run 1 trial")
    ap.add_argument("--samples", type=int, default=1,
                    help="trials per scenario combination (default 1)")
    ap.add_argument("--seed", type=int, default=20261214)
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    records: List[Dict] = []
    t0 = time.time()
    combos = [(c, n, k) for c in CAMERAS for n in NOISE
              for k in ("serve", "groundstroke")]
    if args.quick:
        combos = combos[:1]
    for ci, (cam, noise, kind) in enumerate(combos):
        for j in range(args.samples):
            rec = run_trial(cam, noise, kind, args.seed + ci * 101 + j)
            if rec:
                records.append(rec)
        print("[{}/{}] {}/{} done ({:.1f}s)".format(
            (ci + 1) * args.samples, len(combos) * args.samples,
            cam, noise, time.time() - t0), flush=True)

    elapsed = time.time() - t0
    stats = summarize(records)
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "synthetic": True,
        "intrinsics": {"fx": INTR.fx, "fy": INTR.fy, "cx": INTR.cx, "cy": INTR.cy,
                       "k1": INTR.k1, "k2": INTR.k2, "p1": INTR.p1, "p2": INTR.p2},
        "fps": FPS,
        "noise_profiles": NOISE,
        "camera_profiles": CAMERAS,
        "elapsed_s": round(elapsed, 2),
        "statistics": stats,
        "records": records,
    }
    with open(os.path.join(OUT_DIR, "e2e_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    md = markdown_report(stats, records, elapsed)
    with open(os.path.join(OUT_DIR, "e2e_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    print("Reports written to", OUT_DIR)


if __name__ == "__main__":
    main()
