"""Windows 安装器（纯 Python，无需管理员权限）。

由 build_installer.py 打包成单个 exe。运行时把随包的应用目录释放到
%LOCALAPPDATA%\\TennisAnalyzer，创建开始菜单项、桌面快捷方式和卸载注册表项。

用法（安装器 exe）：
  Installer.exe            # 图形向导
  Installer.exe /S         # 静默安装
  Installer.exe /U         # 卸载
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys

APP_NAME = "网球视频解析"
APP_ID = "TennisAnalyzer"
VERSION = "1.0.0"


def app_source_dir() -> str:
    """安装器内嵌的应用目录（由 PyInstaller --add-data 释放）。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist",
                        "TennisAnalyzer")


def default_install_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(local, APP_ID)


def create_shortcut(target: str, workdir: str, shortcut_path: str,
                    icon: str | None = None, args: str = "") -> None:
    """用 COM (IShellLink) 创建 .lnk，无需第三方库。"""
    import pythoncom
    from win32com.shell import shell, shellcon  # type: ignore
    link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None,
                                      pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    link.SetPath(target)
    link.SetWorkingDirectory(workdir)
    if args:
        link.SetArguments(args)
    if icon:
        link.SetIconLocation(icon, 0)
    persist = link.QueryInterface(pythoncom.IID_IPersistFile)
    persist.Save(shortcut_path, 0)


def register_uninstall(install_dir: str) -> None:
    """写入用户级卸载注册表项（HKCU，无需管理员）。"""
    import winreg
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                           rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}")
    exe = os.path.join(install_dir, "TennisAnalyzer.exe")
    winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
    winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
    winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "TennisDataAnalysis")
    winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, install_dir)
    # 卸载器放在安装目录同级，卸载时可完整删除安装目录自身。
    uninstaller = os.path.join(os.path.dirname(install_dir), APP_ID + "_卸载.exe")
    winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                      f'"{uninstaller}" /U')
    winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
    winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    winreg.CloseKey(key)


def unregister_uninstall() -> None:
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,
                         rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}")
    except OSError:
        pass


def do_install(install_dir: str, log) -> None:
    src = app_source_dir()
    if not os.path.isdir(src):
        raise RuntimeError(f"找不到应用文件: {src}")
    log(f"安装到: {install_dir}")
    if os.path.abspath(install_dir) == os.path.abspath(os.environ.get("LOCALAPPDATA", "")):
        raise RuntimeError("拒绝安装到系统目录")
    os.makedirs(install_dir, exist_ok=True)

    # 复制整个应用目录（exe + _internal + assets + web + work）
    for item in os.listdir(src):
        s = os.path.join(src, item)
        d = os.path.join(install_dir, item)
        if os.path.isdir(s):
            if os.path.isdir(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    log("应用文件已释放")

    exe = os.path.join(install_dir, "TennisAnalyzer.exe")
    # 卸载器放在安装目录同级，避免卸载时删除自身导致残留。
    uninstaller = os.path.join(os.path.dirname(install_dir), APP_ID + "_卸载.exe")
    if getattr(sys, "frozen", False):
        try:
            shutil.copy2(sys.executable, uninstaller)
        except OSError:
            pass

    # 开始菜单（用户级）
    start_menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft",
                              "Windows", "Start Menu", "Programs", APP_NAME)
    os.makedirs(start_menu, exist_ok=True)
    create_shortcut(exe, install_dir, os.path.join(start_menu, f"{APP_NAME}.lnk"), exe)
    if os.path.isfile(uninstaller):
        create_shortcut(uninstaller, os.path.dirname(install_dir),
                        os.path.join(start_menu, "卸载.lnk"), uninstaller, args="/U")
    # 桌面快捷方式
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if os.path.isdir(desktop):
        create_shortcut(exe, install_dir, os.path.join(desktop, f"{APP_NAME}.lnk"), exe)
    log("快捷方式已创建")

    register_uninstall(install_dir)
    log("卸载信息已注册")


def do_uninstall(log) -> None:
    install_dir = default_install_dir()
    log(f"卸载: {install_dir}")
    for root in [os.path.join(os.environ.get("APPDATA", ""), "Microsoft",
                              "Windows", "Start Menu", "Programs", APP_NAME)]:
        if os.path.isdir(root):
            shutil.rmtree(root, ignore_errors=True)
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    lnk = os.path.join(desktop, f"{APP_NAME}.lnk")
    if os.path.isfile(lnk):
        os.remove(lnk)
    unregister_uninstall()
    if os.path.isdir(install_dir):
        shutil.rmtree(install_dir, ignore_errors=True)
    # 卸载器自身在目录外，可被延迟脚本删除（Windows 不能删除运行中的 exe）。
    if getattr(sys, "frozen", False):
        try:
            myself = os.path.basename(sys.executable)
            bat = os.path.join(os.path.dirname(install_dir), "_tn_cleanup.bat")
            with open(bat, "w", encoding="gbk") as fp:
                fp.write("@echo off\r\n")
                fp.write("cd /d \"%~dp0\"\r\n")
                fp.write("ping -n 3 127.0.0.1 >nul\r\n")
                fp.write(f'del /F "{myself}" 2>nul\r\n')
                fp.write('del /F "%~f0" 2>nul\r\n')
            subprocess.Popen(["cmd", "/c", bat],
                             creationflags=0x08000000)  # CREATE_NO_WINDOW
        except OSError:
            pass
    log("卸载完成")


def msgbox(text: str, title: str, flags: int = 0x40) -> None:
    """ctypes 系统消息框，无第三方 GUI 依赖。"""
    ctypes.windll.user32.MessageBoxW(0, text, title, flags)


def run_console() -> None:
    print("=" * 58)
    print(f"  {APP_NAME} {VERSION} 安装程序")
    print("=" * 58)
    print("  端侧网球视频解析 · 球速 / 轨迹 / 落点叠加到原视频")
    print()
    default = default_install_dir()
    print(f"  默认安装位置: {default}")
    try:
        answer = input("  按回车使用默认位置，或输入新路径: ").strip()
    except EOFError:
        answer = ""
    target = answer or default
    print()
    try:
        do_install(target, lambda m: print(f"  [安装] {m}"))
    except Exception as exc:  # noqa: BLE001
        print(f"  安装失败: {exc}")
        msgbox(f"安装失败:\n{exc}", f"{APP_NAME} 安装", 0x10)
        return
    print()
    print(f"  安装完成: {target}")
    print("  可从开始菜单或桌面快捷方式启动。")
    msgbox(f"安装完成！\n\n位置: {target}\n\n可从开始菜单或桌面快捷方式启动。",
           f"{APP_NAME} 安装", 0x40)


def main() -> None:
    args = sys.argv[1:]
    if "/U" in args or "/u" in args:
        try:
            do_uninstall(lambda m: print(m))
            msgbox(f"{APP_NAME} 已卸载", "卸载完成", 0x40)
        except Exception as exc:  # noqa: BLE001
            msgbox(f"卸载失败:\n{exc}", "卸载失败", 0x10)
        return
    if "/S" in args or "/s" in args:
        do_install(default_install_dir(), lambda m: print(m))
        return
    run_console()


if __name__ == "__main__":
    main()
