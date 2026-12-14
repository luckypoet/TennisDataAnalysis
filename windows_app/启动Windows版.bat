@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   网球视频解析 - Windows 版
echo ============================================================
echo.
echo 正在启动本地服务，浏览器将自动打开...
echo 若未自动打开，请手动访问: http://127.0.0.1:8765/
echo.
echo 关闭此窗口即停止服务。
echo ============================================================
python server.py
if errorlevel 1 (
  echo.
  echo 启动失败。请确认已安装 Python 3.10+ 及依赖:
  echo   pip install numpy scipy opencv-python pillow imageio-ffmpeg
  pause
)
