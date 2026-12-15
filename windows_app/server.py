"""Windows 桌面版本地服务。

双击 start.bat 后启动，浏览器访问 http://127.0.0.1:8765 。
只监听本机回环地址，不对外网开放。分析在后台线程执行，前端轮询进度。
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import traceback
import webbrowser

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine import (CSV_PATH, DEFAULT_ANN, DEFAULT_H, DEFAULT_VIDEO,
                    OVERLAY_JSON, OVERLAY_MP4, REPORT_JSON, WORK, analyze)

def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


HERE = _app_dir()
# web 资源：打包后随 _MEIPASS 释放；源码运行时用同级 web/。
_WEB_FROZEN = os.path.join(getattr(sys, "_MEIPASS", HERE), "web")
WEB = _WEB_FROZEN if os.path.isdir(_WEB_FROZEN) else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "web")
PORT = 8765

state = {
    "running": False,
    "pct": 0,
    "message": "",
    "error": None,
    "result": None,
}
state_lock = threading.Lock()


def set_state(**kw) -> None:
    with state_lock:
        state.update(kw)


def progress(pct: int, message: str) -> None:
    set_state(pct=pct, message=message)


def run_analysis(video: str, ann: str, h: str) -> None:
    try:
        set_state(running=True, pct=0, message="开始分析", error=None, result=None)
        summary = analyze(video, ann, h, progress)
        set_state(running=False, pct=100, message="完成", result=summary)
    except Exception as exc:  # noqa: BLE001
        set_state(running=False, error=str(exc),
                  message="分析失败", result=None)
        traceback.print_exc()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 静音访问日志
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: str, content_type: str | None = None):
        if not os.path.isfile(path):
            self.send_error(404, "not found")
            return
        size = os.path.getsize(path)
        ctype = content_type or mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        with open(path, "rb") as fp:
            while chunk := fp.read(1024 * 512):
                self.wfile.write(chunk)

    def _video_range(self, path: str):
        """支持 Range 请求，使浏览器可拖动进度。"""
        if not os.path.isfile(path):
            self.send_error(404, "not found")
            return
        size = os.path.getsize(path)
        ctype = "video/mp4"
        range_header = self.headers.get("Range")
        if not range_header:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            with open(path, "rb") as fp:
                while chunk := fp.read(1024 * 512):
                    self.wfile.write(chunk)
            return
        try:
            spec = range_header.strip().split("=", 1)[1]
            start_s, end_s = spec.split("-", 1)
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            if start > end or start < 0:
                raise ValueError("bad range")
        except (ValueError, IndexError):
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        with open(path, "rb") as fp:
            fp.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fp.read(min(1024 * 512, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._file(os.path.join(WEB, "index.html"), "text/html; charset=utf-8")
        elif path == "/app.js":
            self._file(os.path.join(WEB, "app.js"), "application/javascript; charset=utf-8")
        elif path == "/style.css":
            self._file(os.path.join(WEB, "style.css"), "text/css; charset=utf-8")
        elif path == "/api/status":
            with state_lock:
                self._json(dict(state))
        elif path == "/api/config":
            self._json({"video": DEFAULT_VIDEO, "annotation": DEFAULT_ANN,
                        "homography": DEFAULT_H})
        elif path == "/api/overlay":
            if os.path.isfile(OVERLAY_JSON):
                self._file(OVERLAY_JSON, "application/json; charset=utf-8")
            else:
                self._json({"shots": []})
        elif path == "/api/report":
            if os.path.isfile(REPORT_JSON):
                self._file(REPORT_JSON, "application/json; charset=utf-8")
            else:
                self._json({})
        elif path == "/api/export.csv":
            if os.path.isfile(CSV_PATH):
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition",
                                 'attachment; filename="tennis_shots.csv"')
                self.send_header("Content-Length", str(os.path.getsize(CSV_PATH)))
                self.end_headers()
                with open(CSV_PATH, "rb") as fp:
                    self.wfile.write(fp.read())
            else:
                self.send_error(404, "no csv yet")
        elif path == "/api/video":
            self._video_range(OVERLAY_MP4)
        elif path == "/api/source-video":
            self._video_range(DEFAULT_VIDEO)
        elif path == "/api/health":
            self._json({"ok": True, "work": WORK})
        else:
            self.send_error(404, "not found")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/analyze":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                cfg = json.loads(raw.decode("utf-8"))
            except Exception:  # noqa: BLE001
                cfg = {}
            with state_lock:
                if state["running"]:
                    self._json({"ok": False, "error": "分析正在进行"}, 409)
                    return
            video = cfg.get("video") or DEFAULT_VIDEO
            ann = cfg.get("annotation") or DEFAULT_ANN
            h = cfg.get("homography") or DEFAULT_H
            for label, p in (("视频", video), ("标注", ann), ("标定", h)):
                if not os.path.isfile(p):
                    self._json({"ok": False, "error": f"{label}文件不存在: {p}"}, 400)
                    return
            t = threading.Thread(target=run_analysis, args=(video, ann, h),
                                 daemon=True)
            t.start()
            self._json({"ok": True})
        else:
            self.send_error(404, "not found")


def main() -> None:
    os.makedirs(WORK, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print("=" * 60)
    print("网球视频解析 · Windows 版")
    print(f"打开浏览器访问: {url}")
    print("关闭此窗口即停止服务")
    print("=" * 60)
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
