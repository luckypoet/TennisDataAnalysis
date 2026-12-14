@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   网球视频解析 - Windows 原生窗口版
echo ============================================================
echo.
echo 若窗口未出现或报错，请改用「启动Windows版.bat」浏览器方式。
echo.
python desktop.py
if errorlevel 1 (
  echo.
  echo 原生窗口启动失败。请安装依赖:
  echo   pip install pywebview
  echo 或改用「启动Windows版.bat」。
  pause
)
