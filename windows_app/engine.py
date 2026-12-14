"""Windows 桌面版分析引擎。

复用已验证的 Python 参考实现（相机标定 / 轨迹拟合 / 视频叠加渲染），
把三段流程收进一个可调用的函数，输出到 windows_app/work，不覆盖已有结果。
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys

import cv2
import imageio_ffmpeg
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)

from fit_real import build_camera, build_segments2, solve_focal  # noqa: E402
from ref_fitter import (INIT_STEP, RADIUS, fit_trajectory,  # noqa: E402
                        predict_pixels, rk4_step)
from render_overlay_video import draw_overlay, load_fonts  # noqa: E402

WORK = os.path.join(HERE, "work")
OVERLAY_JSON = os.path.join(WORK, "overlay.json")
OVERLAY_MP4 = os.path.join(WORK, "overlay.mp4")
REPORT_JSON = os.path.join(WORK, "report.json")

DEFAULT_VIDEO = "E:/网球/app开发素材/德约科维奇训练2.mp4"
DEFAULT_ANN = os.path.join(ROOT, "datasets", "annotations",
                           "德约科维奇训练2.annotation.json")
DEFAULT_H = os.path.join(ROOT, "datasets", "benchmarks", "homography.npy")


def ensure_work() -> None:
    os.makedirs(WORK, exist_ok=True)


def _project_overlay(cam, seg, result, fps, balls, shot_id):
    """把拟合轨迹反投影到像素坐标，并计算击球帧对齐误差。"""
    frames = list(range(seg["hit_frame"], seg["bounce_frame"] + 1))
    times = [(fr - seg["hit_frame"]) / fps for fr in frames]
    pix = predict_pixels(cam, result.theta, times)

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
        if p[0] > 9000:
            continue
        pts.append({"frame": fr, "t": round(t, 4),
                    "u": round(p[0], 2), "v": round(p[1], 2),
                    "z": round(s[2], 3)})

    lx, ly = result.landing_xy
    lu, lv = cam.project((lx, ly, RADIUS))
    hit_obs = balls.get(seg["hit_frame"])
    align = None
    if pts and hit_obs:
        align = round(math.hypot(pts[0]["u"] - hit_obs[0],
                                 pts[0]["v"] - hit_obs[1]), 2)

    return {
        "id": shot_id,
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
        "frame_align_error_px": align,
        "points": pts,
    }


def _render(video_path: str, payload: dict, progress) -> None:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    payload["video_size"] = [width, height]
    payload["fps_video"] = round(fps, 3)
    payload["frame_count"] = total

    by_frame = {}
    for shot in payload["shots"]:
        for p in shot["points"]:
            by_frame[p["frame"]] = (shot, p)

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ffmpeg, "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{width}x{height}", "-r", f"{fps:.6f}", "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", OVERLAY_MP4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    fonts = load_fonts()
    written = 0
    overlayed = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if written in by_frame:
                shot, point = by_frame[written]
                frame = draw_overlay(frame, shot, point, fonts)
                overlayed += 1
            proc.stdin.write(frame.tobytes())
            written += 1
            if written % 60 == 0:
                progress(60 + int(35 * written / max(total, 1)),
                         f"渲染叠加 {written}/{total}")
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg 失败 ({rc}): {err[-1500:]}")
    payload["frames_overlayed"] = overlayed
    payload["frames_written"] = written


def analyze(video_path: str, ann_path: str, h_path: str, progress) -> dict:
    """执行完整分析，返回 payload。progress(pct, message) 用于上报进度。"""
    ensure_work()
    progress(3, "读取标注与标定")
    ann = json.load(open(ann_path, encoding="utf-8"))
    H = np.load(h_path).tolist()
    cx, cy = 960.0, 540.0
    fps = float(ann.get("video", {}).get("fps", 30.0))
    balls = {int(k): v["points"][0] for k, v in ann["balls"].items()}

    progress(8, "求解相机")
    f = solve_focal(H, cx, cy)
    if f is None:
        raise RuntimeError("无法解出焦距，请检查球场标定")
    cam = build_camera(H, f, cx, cy)
    if cam is None:
        raise RuntimeError("相机分解失败")

    segs = build_segments2(ann, fps, np.linalg.inv(H))
    progress(12, f"拟合 {len(segs)} 段轨迹")
    shots = []
    for i, seg in enumerate(segs):
        result = fit_trajectory(cam, seg["obs"])
        if result is None or not result.converged:
            continue
        shots.append(_project_overlay(cam, seg, result, fps, balls, len(shots) + 1))
        progress(12 + int(45 * (i + 1) / max(len(segs), 1)),
                 f"拟合轨迹 {i + 1}/{len(segs)}")

    if not shots:
        raise RuntimeError("没有收敛的轨迹段，请检查标注与标定")

    payload = {
        "video": video_path,
        "annotation": ann_path,
        "homography": h_path,
        "fps_annotation": fps,
        "focal_px": round(f, 3),
        "note": "球速为单目视频拟合参考值，未经雷达枪/第二机位验证",
        "shots": shots,
    }

    progress(60, "渲染叠加视频")
    _render(video_path, payload, progress)

    with open(OVERLAY_JSON, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)

    summary = {
        "n_shots": len(shots),
        "n_converged": len(shots),
        "speed_out_mean": round(sum(s["speed_out_kmh"] for s in shots) / len(shots), 1),
        "rmse_mean": round(sum(s["rmse_px"] for s in shots) / len(shots), 2),
        "focal_px": payload["focal_px"],
        "frames_overlayed": payload["frames_overlayed"],
    }
    with open(REPORT_JSON, "w", encoding="utf-8") as fp:
        json.dump(summary, fp, ensure_ascii=False, indent=2)

    progress(100, "完成")
    return summary
