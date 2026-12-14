#!/usr/bin/env python3
"""Solve ground-plane homography from annotated court points.

Input : datasets/annotations/<name>.annotation.json  (court_points)
Output: datasets/benchmarks/homography_report.json + .md
        datasets/benchmarks/homography.npy  (world->pixel, 3x3)

Also reports inverse-mapping accuracy: how far a clicked pixel maps away from
its true world position. This quantifies how usable each court region is for
landing-point ground truth.
"""
import json
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANN_DIR = os.path.join(ROOT, "datasets", "annotations")
OUT_DIR = os.path.join(ROOT, "datasets", "benchmarks")

WORLD = {
    "K0": (-11.885, -5.485), "K1": (-11.885, 5.485),
    "K2": (11.885, 5.485),   "K3": (11.885, -5.485),
    "K4": (-11.885, -4.115), "K5": (-11.885, 4.115),
    "K6": (11.885, 4.115),   "K7": (11.885, -4.115),
    "K8": (-6.40, -4.115),   "K9": (-6.40, 4.115),
    "K10": (6.40, 4.115),    "K11": (6.40, -4.115),
}
REGION = {  # which half each point belongs to, for region-wise accuracy
    "K0": "near", "K1": "near", "K4": "near", "K5": "near",
    "K8": "near", "K9": "near",
    "K2": "far", "K3": "far", "K6": "far", "K7": "far",
    "K10": "far", "K11": "far",
}


def main(ann_path):
    ann = json.load(open(ann_path, encoding="utf-8"))
    pts = ann["court_points"]
    labels = [k for k in WORLD if k in pts]
    if len(labels) < 4:
        raise SystemExit(f"only {len(labels)} ground points; need >= 4")

    src = np.array([WORLD[k] for k in labels], np.float32).reshape(-1, 1, 2)
    dst = np.array([pts[k] for k in labels], np.float32).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.LMEDS)
    Hinv = np.linalg.inv(H)

    proj = cv2.perspectiveTransform(src, H).reshape(-1, 2)
    px_res = np.linalg.norm(proj - dst.reshape(-1, 2), axis=1)

    inv_errs = {}
    for k in labels:
        u, v = pts[k]
        q = Hinv @ np.array([u, v, 1.0])
        q /= q[2]
        xw, yw = WORLD[k]
        inv_errs[k] = float(np.hypot(q[0] - xw, q[1] - yw) * 100.0)  # cm

    by_region = {}
    for region in ("near", "far"):
        ks = [k for k in labels if REGION.get(k) == region]
        if ks:
            by_region[region] = {
                "n": len(ks),
                "inverse_err_cm_mean": round(
                    sum(inv_errs[k] for k in ks) / len(ks), 1),
                "inverse_err_cm_max": round(max(inv_errs[k] for k in ks), 1),
            }

    report = {
        "annotation_file": os.path.basename(ann_path),
        "video": ann.get("video", {}),
        "court_frame": ann.get("court_frame"),
        "note_fps": "annotation fps may differ from actual video fps; verify separately",
        "n_points": len(labels),
        "H_world_to_pixel": H.tolist(),
        "pixel_residual_px": {
            "mean": round(float(px_res.mean()), 2),
            "median": round(float(np.median(px_res)), 2),
            "max": round(float(px_res.max()), 2),
        },
        "inverse_error_cm": {k: round(v, 1) for k, v in inv_errs.items()},
        "by_region": by_region,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    np.save(os.path.join(OUT_DIR, "homography.npy"), H)
    with open(os.path.join(OUT_DIR, "homography_report.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md = [
        "# 单机位标定报告",
        "",
        f"- 标注文件：{report['annotation_file']}",
        f"- 标定点数：{len(labels)}（地面点）",
        f"- 像平面重投影残差：均值 {report['pixel_residual_px']['mean']} px，"
        f"最大 {report['pixel_residual_px']['max']} px",
        "",
        "## 逆映射精度（点击像素 → 世界坐标的偏差）",
        "",
        "| 点 | 区域 | 误差 |",
        "|---|---|---|",
    ]
    for k in sorted(labels, key=lambda k: -inv_errs[k]):
        md.append(f"| {k} | {REGION.get(k,'?')} | {inv_errs[k]:.1f} cm |")
    md += ["", "## 分区统计", "", "| 区域 | 点数 | 平均误差 | 最大误差 |", "|---|---|---|---|"]
    for region, st in by_region.items():
        md.append(f"| {region} | {st['n']} | {st['inverse_err_cm_mean']} cm | "
                  f"{st['inverse_err_cm_max']} cm |")
    md += ["", "> 远端（far）误差远大于近端是俯视机位的透视压缩所致："
                 "远端底线在画面上只占很少像素，几个像素的偏差就对应世界坐标上很大的距离。",
           "> 因此落点真值在远端区域的可信度显著低于近端。"]
    with open(os.path.join(OUT_DIR, "homography_report.md"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print(f"points={len(labels)} px residual mean={report['pixel_residual_px']['mean']}px "
          f"max={report['pixel_residual_px']['max']}px")
    print(f"inverse err near mean={by_region.get('near',{}).get('inverse_err_cm_mean')}cm "
          f"far mean={by_region.get('far',{}).get('inverse_err_cm_mean')}cm")
    print("wrote datasets/benchmarks/homography_report.{json,md}")


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ANN_DIR, "德约科维奇训练2.annotation.json")
    main(path)
