"""在原视频帧上叠加拟合球路、球位置标记与球速文字。

输入: datasets/benchmarks/video_overlay_data.json（由 export_video_overlay.py 生成）
输出: tools/德约科维奇训练2_球路球速叠加.mp4

注意：球速为单目视频拟合的参考值，不是雷达枪测量值。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "datasets", "benchmarks", "video_overlay_data.json")
OUT = os.path.join(ROOT, "tools", "德约科维奇训练2_球路球速叠加.mp4")
FONT_PATH = "C:/Windows/Fonts/msyh.ttc"

CYAN = (0, 230, 230)
YELLOW = (255, 220, 60)
ORANGE = (255, 150, 40)
WHITE = (255, 255, 255)
GREEN = (80, 230, 140)


def load_fonts() -> dict:
    return {
        "sm": ImageFont.truetype(FONT_PATH, 22),
        "md": ImageFont.truetype(FONT_PATH, 28),
        "lg": ImageFont.truetype(FONT_PATH, 36),
        "xl": ImageFont.truetype(FONT_PATH, 52),
    }


def rounded_label(draw: ImageDraw.ImageDraw, xy: tuple, text: str,
                  font: ImageFont.FreeTypeFont, fg=WHITE,
                  bg=(12, 20, 32, 205), pad=10) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    x, y = xy
    draw.rounded_rectangle([x, y, x + w + 2 * pad, y + h + 2 * pad],
                           radius=8, fill=bg)
    draw.text((x + pad, y + pad - box[1]), text, font=font, fill=fg)


def draw_overlay(frame_bgr: np.ndarray, shot: dict, point: dict,
                 fonts: dict) -> np.ndarray:
    img = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(img, "RGBA")

    pts = [(int(round(p["u"])), int(round(p["v"]))) for p in shot["points"]]
    cur_frame = point["frame"]
    done = [p for p in shot["points"] if p["frame"] <= cur_frame]
    done_pts = [(int(round(p["u"])), int(round(p["v"]))) for p in done]

    # 预测路径（虚线）与已飞过路径（实线）
    if len(pts) >= 2:
        for i in range(0, len(pts) - 1, 2):
            j = min(i + 2, len(pts) - 1)
            d.line([pts[i], pts[j]], fill=(*CYAN, 120), width=3)
    if len(done_pts) >= 2:
        d.line(done_pts, fill=(*YELLOW, 235), width=5, joint="curve")

    # 当前球位置：外圈光晕 + 实心球 + 十字
    bx, by = int(round(point["u"])), int(round(point["v"]))
    d.ellipse([bx - 17, by - 17, bx + 17, by + 17],
              outline=(*WHITE, 210), width=3)
    d.ellipse([bx - 7, by - 7, bx + 7, by + 7], fill=(*ORANGE, 255))
    d.line([(bx - 26, by), (bx - 12, by)], fill=(*WHITE, 220), width=2)
    d.line([(bx + 12, by), (bx + 26, by)], fill=(*WHITE, 220), width=2)
    d.line([(bx, by - 26), (bx, by - 12)], fill=(*WHITE, 220), width=2)
    d.line([(bx, by + 12), (bx, by + 26)], fill=(*WHITE, 220), width=2)

    # 跟随球的球速标签
    label = f"出拍 {shot['speed_out_kmh']:.1f} km/h"
    lx = min(max(bx + 24, 12), img.width - 260)
    ly = min(max(by - 70, 12), img.height - 70)
    rounded_label(d, (lx, ly), label, fonts["md"])

    # 落点标记（落地后显示）
    if point["frame"] >= shot["bounce_frame"]:
        gx, gy = shot["landing_px"]
        gx, gy = int(round(gx)), int(round(gy))
        d.ellipse([gx - 20, gy - 20, gx + 20, gy + 20],
                  outline=(*GREEN, 255), width=5)
        d.line([(gx - 30, gy), (gx + 30, gy)], fill=(*GREEN, 220), width=2)
        d.line([(gx, gy - 30), (gx, gy + 30)], fill=(*GREEN, 220), width=2)
        rounded_label(d, (min(max(gx + 26, 12), img.width - 220), gy + 12),
                      "落点", fonts["sm"], fg=GREEN)

    # 左上角信息面板：三口径球速并列，避免"裸数字"
    side = "近端" if shot["hitter"] == "near" else "远端"
    stroke = "正手" if shot["type"] == "forehand" else "反手"
    panel = [
        f"第 {shot['id']} 拍  {side}{stroke}",
        f"出拍 {shot['speed_out_kmh']:.1f} km/h",
        f"落地前 {shot['speed_pre_kmh']:.1f} km/h",
        f"全程平均 {shot['speed_avg_kmh']:.1f} km/h",
        f"拟合 RMSE {shot['rmse_px']:.2f} px",
    ]
    py = 18
    for i, line in enumerate(panel):
        font = fonts["lg"] if i == 0 else fonts["sm"]
        rounded_label(d, (18, py), line, font,
                      fg=YELLOW if i == 1 else WHITE)
        py += (62 if i == 0 else 42)
    rounded_label(d, (18, py + 4), "参考值 · 未经雷达枪验证", fonts["sm"],
                  fg=(190, 200, 215), bg=(12, 20, 32, 170))

    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def main() -> None:
    data = json.load(open(DATA, encoding="utf-8"))
    video = data["video"]
    by_frame: dict[int, tuple] = {}
    for shot in data["shots"]:
        for p in shot["points"]:
            by_frame[p["frame"]] = (shot, p)

    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise RuntimeError(f"cannot open video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"video: {width}x{height}, {fps:.3f} fps, {total} frames")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}", "-r", f"{fps:.6f}", "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p", OUT,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    fonts = load_fonts()
    written = 0
    overlayed = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            idx = written
            if idx in by_frame:
                shot, point = by_frame[idx]
                frame = draw_overlay(frame, shot, point, fonts)
                overlayed += 1
            proc.stdin.write(frame.tobytes())
            written += 1
            if written % 100 == 0:
                print(f"  {written}/{total} frames", flush=True)
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed ({rc}): {err[-2000:]}")
    print(f"wrote {OUT}: {written} frames, overlayed {overlayed}, "
          f"{os.path.getsize(OUT)/1024/1024:.1f} MB")


if __name__ == "__main__":
    main()
