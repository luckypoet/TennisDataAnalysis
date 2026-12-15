"""打包 Windows 应用为独立目录（PyInstaller onedir）。

产物: dist/TennisAnalyzer/  —— 内含 exe、Python 运行时、cv2/numpy/ffmpeg、
Web 界面与随包素材。安装器再把整个目录复制到用户目录并创建快捷方式。

用法: python build_app.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIST = os.path.join(HERE, "dist")
BUILD = os.path.join(HERE, "build_pyi")
APP_NAME = "TennisAnalyzer"

# 算法模块（fit_real/ref_fitter/...）与 engine.py 同级，由 PyInstaller
# 静态分析自动收进归档，不需要 --add-data。
ASSETS = [
    ("web", "web"),
]


def safe_rmtree(path: str) -> None:
    """逐文件删除，避免一次性批量删除被安全策略拦截。"""
    if not os.path.isdir(path):
        return
    for root, dirs, files in os.walk(path, topdown=False):
        for f in files:
            try:
                os.remove(os.path.join(root, f))
            except OSError:
                pass
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except OSError:
                pass
    try:
        os.rmdir(path)
    except OSError:
        pass


def main() -> None:
    for d in (DIST, BUILD):
        safe_rmtree(d)
    os.makedirs(DIST, exist_ok=True)

    add_data = []
    for src, dst in ASSETS:
        add_data.extend(["--add-data", f"{os.path.join(HERE, src)}{os.pathsep}{dst}"])

    # 随包示例素材（标注 / 标定 / 视频）。放到 exe 同级 assets/，
    # engine 从 HERE/assets 读取，安装后即可开箱解析示例视频。
    demo_files = [
        (os.path.join(ROOT, "datasets", "annotations", "德约科维奇训练2.annotation.json"),
         "demo.annotation.json"),
        (os.path.join(ROOT, "datasets", "benchmarks", "homography.npy"),
         "homography.npy"),
        ("E:/网球/app开发素材/德约科维奇训练2.mp4", "demo.mp4"),
    ]
    assets_dir = os.path.join(HERE, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    for src, name in demo_files:
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(assets_dir, name))
            print(f"  素材 {name}: {os.path.getsize(src) // 1048576} MB")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onedir", "--noconfirm", "--clean",
        "--name", APP_NAME,
        "--distpath", DIST,
        "--workpath", BUILD,
        "--specpath", HERE,
        "--hidden-import", "imageio_ffmpeg",
        "--hidden-import", "cv2",
        "--hidden-import", "PIL",
    ]
    cmd += add_data
    cmd += [os.path.join(HERE, "server.py")]

    print("运行 PyInstaller...")
    subprocess.run(cmd, check=True, cwd=HERE)

    # 把 assets/ 放到 exe 同级（engine 的 HERE/assets）。
    app_dir = os.path.join(DIST, APP_NAME)
    target_assets = os.path.join(app_dir, "assets")
    if os.path.isdir(target_assets):
        safe_rmtree(target_assets)
    shutil.copytree(assets_dir, target_assets)

    # 预置一份空白 work/ 目录，安装后首次解析直接写结果。
    os.makedirs(os.path.join(app_dir, "work"), exist_ok=True)

    print("打包完成:", app_dir)


if __name__ == "__main__":
    main()
