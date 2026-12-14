"""原生窗口启动入口（可选）。

用 pywebview 把本地服务包进一个桌面窗口，体验更接近原生 App。
需要 pywebview 与 Edge WebView2 Runtime（Win10/11 通常已内置）。
若不可用，改用「启动Windows版.bat」通过浏览器访问。
"""
from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request

import webview

from server import PORT, Handler, set_state, state  # noqa: F401
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))


def wait_server(url: str, timeout: float = 10.0) -> bool:
    start = time.time()
    while time.time() - start < timeout:
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(0.2)
    return False


def main() -> None:
    os.chdir(HERE)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{PORT}/"
    if not wait_server(url):
        print("本地服务启动失败")
        sys.exit(1)

    webview.create_window(
        "网球视频解析 · Windows 版",
        url,
        width=1440,
        height=900,
        min_size=(1024, 680),
        background_color="#0d1117",
    )
    try:
        webview.start()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
