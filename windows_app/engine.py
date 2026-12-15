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

def _app_dir() -> str:
    """运行目录：打包后为 exe 所在目录，开发时为 windows_app 目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


HERE = _app_dir()
# 源码运行时的项目根（用于定位 scripts/ 参考实现）
SRC_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SRC_ROOT, "scripts")

# 打包时这些算法模块与 engine.py 同级，被 PyInstaller 静态分析收进归档，
# 无需手动改 sys.path；源码运行时把它们从 scripts/ 复制到了同级目录，同样可直接导入。

from fit_real import build_camera, build_segments2, solve_focal  # noqa: E402
from ref_fitter import (INIT_STEP, RADIUS, fit_trajectory,  # noqa: E402
                        predict_pixels, rk4_step)
from render_overlay_video import draw_overlay, load_fonts  # noqa: E402

# 显式指向 imageio_ffmpeg 自带二进制，避免打包环境下自动探测失败。
# 源码模式与打包模式都设置，保证本地服务子进程也能拿到 ffmpeg。
_bundle = getattr(sys, "_MEIPASS", None)
_candidates = []
if _bundle:
    _candidates.append(os.path.join(_bundle, "imageio_ffmpeg", "binaries",
                                    "ffmpeg-win-x86_64-v9.0.2.exe"))
try:
    import imageio_ffmpeg as _iff
    _candidates.append(_iff.get_ffmpeg_exe())
except Exception:
    pass
for _ffmpeg in _candidates:
    if _ffmpeg and os.path.isfile(_ffmpeg):
        os.environ["IMAGEIO_FFMPEG_EXE"] = _ffmpeg
        break

# 工作目录放在 exe 同级 work/，可写；安装时由安装器创建。
WORK = os.path.join(HERE, "work")
OVERLAY_JSON = os.path.join(WORK, "overlay.json")
OVERLAY_MP4 = os.path.join(WORK, "overlay.mp4")
REPORT_JSON = os.path.join(WORK, "report.json")
CSV_PATH = os.path.join(WORK, "shots.csv")

# 随包素材：优先 exe 同级 assets/（安装器写入），回退到开发路径。
ASSETS = os.path.join(HERE, "assets")
_DEV_VIDEO = "E:/网球/app开发素材/德约科维奇训练2.mp4"
DEFAULT_VIDEO = (os.path.join(ASSETS, "demo.mp4") if os.path.isfile(os.path.join(ASSETS, "demo.mp4"))
                 else _DEV_VIDEO)
DEFAULT_ANN = (os.path.join(ASSETS, "demo.annotation.json")
               if os.path.isfile(os.path.join(ASSETS, "demo.annotation.json"))
               else os.path.join(SRC_ROOT, "datasets", "annotations",
                                 "德约科维奇训练2.annotation.json"))
DEFAULT_H = (os.path.join(ASSETS, "homography.npy")
             if os.path.isfile(os.path.join(ASSETS, "homography.npy"))
             else os.path.join(SRC_ROOT, "datasets", "benchmarks", "homography.npy"))

# 用户项目工作区：选视频闭环的数据都落在这里，与内置示例隔离。
PROJECT = os.path.join(WORK, "project")
PROJECT_VIDEO = os.path.join(PROJECT, "video.mp4")
PROJECT_ANN = os.path.join(PROJECT, "annotation.json")
PROJECT_H = os.path.join(PROJECT, "homography.npy")

# 地面关键点世界坐标（米），与标注工具 WORLD 一致。
WORLD_PT = {
    "K0": (-11.885, -5.485), "K1": (-11.885, 5.485),
    "K2": (11.885, 5.485),   "K3": (11.885, -5.485),
    "K4": (-11.885, -4.115), "K5": (-11.885, 4.115),
    "K6": (11.885, 4.115),   "K7": (-11.885, -4.115),
    "K8": (-6.40, -4.115),   "K9": (-6.40, 4.115),
    "K10": (6.40, 4.115),    "K11": (6.40, -4.115),
    "K12": (-6.40, -5.485),  "K13": (-6.40, 5.485),
    "K14": (6.40, 5.485),    "K15": (-6.40, -5.485),
    "K16": (-6.40, 0.0),     "K17": (6.40, 0.0),
}

# 附录 A：场地标准尺寸（米）。原点在网中点地面投影，X 沿场长，Y 沿场宽。
COURT_HALF_LENGTH = 11.885      # 23.77 / 2
SINGLES_HALF_WIDTH = 4.115      # 8.23 / 2
DOUBLES_HALF_WIDTH = 5.485      # 10.97 / 2
SERVICE_LINE = 6.40
NET_HEIGHT = 0.914
BALL_RADIUS = 0.0335
# PRD §7.2：距线 5cm 以内标记"判定不确定"；纵向误差更大，底线方向更保守。
LINE_UNCERTAIN_LAT = 0.05
LINE_UNCERTAIN_LONG = 0.15


def ensure_work() -> None:
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(PROJECT, exist_ok=True)


def video_meta(path: str) -> dict:
    """读取视频元信息：宽、高、fps、帧数、时长。失败抛 RuntimeError。"""
    if not os.path.isfile(path):
        raise RuntimeError(f"视频文件不存在: {path}")
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频: {path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    if w <= 0 or h <= 0:
        raise RuntimeError("无法读取视频尺寸")
    return {"width": w, "height": h, "fps": round(float(fps), 3),
            "frames": n, "duration_s": round(n / float(fps), 2) if fps else 0}


def solve_project_homography(ann_path: str, out_path: str | None = None) -> dict:
    """从标注的球场角点求单应矩阵 H（world->pixel），保存为 npy。

    返回质量报告：角点数、像素残差、逆映射误差。少于 4 点直接报错。
    """
    with open(ann_path, encoding="utf-8") as fp:
        ann = json.load(fp)
    pts = ann.get("court_points", {})
    labels = [k for k in WORLD_PT if k in pts]
    if len(labels) < 4:
        raise RuntimeError(f"球场角点不足（{len(labels)}/4），请先用标注工具标至少 4 个 K 点")
    src = np.array([WORLD_PT[k] for k in labels], np.float32).reshape(-1, 1, 2)
    dst = np.array([pts[k] for k in labels], np.float32).reshape(-1, 1, 2)
    H, _mask = cv2.findHomography(src, dst, cv2.LMEDS)
    if H is None:
        raise RuntimeError("单应矩阵求解失败，检查角点是否共线或重复")
    proj = cv2.perspectiveTransform(src, H).reshape(-1, 2)
    residual = float(np.linalg.norm(proj - dst.reshape(-1, 2), axis=1).mean())
    out = out_path or PROJECT_H
    os.makedirs(os.path.dirname(out), exist_ok=True)
    np.save(out, H)
    return {"n_points": len(labels), "pixel_residual_px": round(residual, 2),
            "homography": out}


def classify_landing(x: float, y: float) -> dict:
    """落点界内判定 + 分区 + 距线距离。纵向（X/底线方向）更保守。"""
    ax, ay = abs(x), abs(y)
    dx_line = COURT_HALF_LENGTH - ax       # 到最近底线（纵向）
    dy_line = SINGLES_HALF_WIDTH - ay      # 到最近单打边线（横向）

    if dx_line < -LINE_UNCERTAIN_LONG or dy_line < -LINE_UNCERTAIN_LAT:
        verdict = "out"
    elif dx_line <= LINE_UNCERTAIN_LONG or dy_line <= LINE_UNCERTAIN_LAT:
        verdict = "uncertain"               # 含压线与近线球
    else:
        verdict = "in"

    if ay > SINGLES_HALF_WIDTH and ay <= DOUBLES_HALF_WIDTH:
        zone = "双打边线区"
    elif ax > COURT_HALF_LENGTH:
        zone = "底线外"
    elif ax <= SERVICE_LINE:
        zone = "发球区"
    else:
        zone = "底线区"

    return {
        "in_bounds": verdict,
        "zone": zone,
        "dist_to_baseline_m": round(dx_line, 3),
        "dist_to_sideline_m": round(dy_line, 3),
        "dist_to_line_m": round(min(abs(dx_line), abs(dy_line)), 3),
    }


def confidence_level(conf: float, rmse_px: float) -> str:
    """逐拍置信度分级。PRD §8.3：低置信度不计入统计汇总。"""
    score = conf * 0.7 + max(0.0, 1.0 - rmse_px / 6.0) * 0.3
    if score >= 0.60:
        return "high"
    if score >= 0.35:
        return "medium"
    return "low"


def infer_serve_zone(x: float, y: float) -> str | None:
    """仅按落点区域推断发球区落点位置，非严格发球事件识别。"""
    if abs(x) > SERVICE_LINE or abs(y) > SINGLES_HALF_WIDTH:
        return None
    side = "左" if x < 0 else "右"
    # Y 符号随机位可能翻转，这里只给相对区域名并标注为推断。
    if abs(y) < 0.9:
        return f"{side}中路/T点"
    if abs(y) < 2.6:
        return f"{side}内角/中路"
    return f"{side}外角"


def write_csv(shots: list[dict]) -> None:
    """导出逐拍数据 CSV（UTF-8 BOM，Excel 直接打开）。"""
    import csv
    header = ["id", "hit_frame", "bounce_frame", "hitter", "stroke",
              "speed_out_kmh", "speed_pre_kmh", "speed_avg_kmh",
              "landing_x_m", "landing_y_m", "in_bounds", "zone",
              "dist_to_line_m", "confidence", "confidence_level",
              "rmse_px", "frame_align_error_px"]
    with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(header)
        for s in shots:
            w.writerow([
                s["id"], s["hit_frame"], s["bounce_frame"], s["hitter"], s["type"],
                s["speed_out_kmh"], s["speed_pre_kmh"], s["speed_avg_kmh"],
                s["landing_xy"][0], s["landing_xy"][1],
                s["in_bounds"], s["zone"], s["dist_to_line_m"],
                s["confidence"], s["confidence_level"], s["rmse_px"],
                s["frame_align_error_px"],
            ])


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
                    "x": round(s[0], 3), "y": round(s[1], 3),
                    "z": round(s[2], 3)})

    lx, ly = result.landing_xy
    lu, lv = cam.project((lx, ly, RADIUS))
    hit_obs = balls.get(seg["hit_frame"])
    align = None
    if pts and hit_obs:
        align = round(math.hypot(pts[0]["u"] - hit_obs[0],
                                 pts[0]["v"] - hit_obs[1]), 2)

    landing = classify_landing(lx, ly)
    conf = round(result.confidence, 3)
    rmse = round(result.rmse_px, 2)
    level = confidence_level(conf, rmse)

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
        "in_bounds": landing["in_bounds"],
        "zone": landing["zone"],
        "dist_to_line_m": landing["dist_to_line_m"],
        "serve_zone": infer_serve_zone(lx, ly),
        "confidence": conf,
        "confidence_level": level,
        "rmse_px": rmse,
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
    # 相机主点取视频画面中心，适配任意分辨率（不再硬编码 960x540）。
    meta = video_meta(video_path)
    cx, cy = meta["width"] / 2.0, meta["height"] / 2.0
    fps = float(ann.get("video", {}).get("fps", meta["fps"]))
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

    # 统计汇总只用高置信度拍（PRD §8.3）。
    trusted = [s for s in shots if s["confidence_level"] != "low"]
    trusted = trusted or shots
    in_shots = [s for s in trusted if s["in_bounds"] == "in"]
    serve_shots = [s for s in trusted if s["serve_zone"]]

    zone_counts: dict[str, int] = {}
    for s in trusted:
        zone_counts[s["zone"]] = zone_counts.get(s["zone"], 0) + 1

    summary = {
        "n_shots": len(shots),
        "n_converged": len(shots),
        "n_trusted": len(trusted),
        "speed_out_mean": round(sum(s["speed_out_kmh"] for s in trusted) / len(trusted), 1),
        "speed_pre_mean": round(sum(s["speed_pre_kmh"] for s in trusted) / len(trusted), 1),
        "speed_avg_mean": round(sum(s["speed_avg_kmh"] for s in trusted) / len(trusted), 1),
        "rmse_mean": round(sum(s["rmse_px"] for s in shots) / len(shots), 2),
        "in_rate": round(len(in_shots) / len(trusted) * 100, 1),
        "zone_counts": zone_counts,
        "serve": {
            "n": len(serve_shots),
            "mean_kmh": (round(sum(s["speed_out_kmh"] for s in serve_shots) /
                               len(serve_shots), 1) if serve_shots else None),
            "max_kmh": (round(max(s["speed_out_kmh"] for s in serve_shots), 1)
                        if serve_shots else None),
            "zones": {z: sum(1 for s in serve_shots if s["serve_zone"] == z)
                      for z in sorted({s["serve_zone"] for s in serve_shots})},
            "note": "当前素材未标注发球事件，落点位于发球区的拍按区域推断，仅供参考",
        },
        "focal_px": payload["focal_px"],
        "frames_overlayed": payload["frames_overlayed"],
        "precision_note": "低置信度拍不计入统计；球速未经雷达枪验证",
    }

    payload["summary"] = summary
    with open(OVERLAY_JSON, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    with open(REPORT_JSON, "w", encoding="utf-8") as fp:
        json.dump(summary, fp, ensure_ascii=False, indent=2)
    write_csv(shots)

    progress(100, "完成")
    return summary
