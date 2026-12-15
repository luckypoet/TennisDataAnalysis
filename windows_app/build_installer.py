"""生成单文件 Windows 安装器 exe。

把 dist/TennisAnalyzer 整个目录作为数据打进 installer.exe。
用户双击安装器 → 释放应用到 %LOCALAPPDATA%\\TennisAnalyzer → 创建快捷方式/卸载项。

用法: python build_installer.py
产物: release/网球视频解析-安装程序-v1.0.0.exe
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "dist", "TennisAnalyzer")
RELEASE = os.path.join(HERE, "release")
BUILD = os.path.join(HERE, "build_inst")
NAME = "网球视频解析-安装程序-v1.0.0"
VERSION = "1.0.0"


def main() -> None:
    if not os.path.isdir(APP_DIR):
        raise SystemExit("请先运行 python build_app.py")
    if not os.path.isfile(os.path.join(APP_DIR, "TennisAnalyzer.exe")):
        raise SystemExit("dist/TennisAnalyzer/TennisAnalyzer.exe 不存在")

    # 不做批量删除（受安全策略限制）。--noconfirm 会覆盖旧产物；
    # 直接把应用目录作为数据文件，--add-data APP_DIR;app 会释放到 _MEIPASS/app，
    # installer.app_source_dir() 正好指向它，不会多嵌套一层。
    os.makedirs(RELEASE, exist_ok=True)
    total_mb = sum(os.path.getsize(os.path.join(r, f))
                   for r, _, fs in os.walk(APP_DIR) for f in fs) // 1048576
    print(f"  待打包应用: {total_mb} MB")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--noconfirm", "--clean",
        "--name", NAME,
        "--distpath", RELEASE,
        "--workpath", BUILD,
        "--specpath", HERE,
        "--hidden-import", "pythoncom",
        "--hidden-import", "win32com.shell",
        "--add-data", f"{APP_DIR}{os.pathsep}app",
        os.path.join(HERE, "installer.py"),
    ]
    print("  打包安装器...")
    subprocess.run(cmd, check=True, cwd=HERE)

    exe = os.path.join(RELEASE, NAME + ".exe")
    print(f"  安装器完成: {exe}")
    print(f"  大小: {os.path.getsize(exe)//1048576} MB")


if __name__ == "__main__":
    main()
