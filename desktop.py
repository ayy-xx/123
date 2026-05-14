#!/usr/bin/env python3
"""
多模态模型管理器 - 桌面应用
基于 pywebview 的本地桌面窗口，内嵌 Flask Web 服务。
"""

import sys
import os
import threading
import time

# 确保脚本目录在路径中
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import webview

# Flask 应用在 app.py 中定义
from app import app


def start_flask(port=5001):
    """在后台线程启动 Flask"""
    import logging
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


def main():
    port = 5001

    # 启动 Flask 后台线程
    flask_thread = threading.Thread(target=start_flask, args=(port,), daemon=True)
    flask_thread.start()

    # 等待 Flask 启动
    time.sleep(1.5)

    # 创建桌面窗口
    window = webview.create_window(
        title="多模态模型管理器",
        url=f"http://127.0.0.1:{port}",
        width=1000,
        height=750,
        min_size=(800, 600),
        resizable=True,
        text_select=True,
    )

    # 启动窗口（阻塞）
    webview.start(debug=False)


if __name__ == "__main__":
    main()
