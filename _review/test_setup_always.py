# -*- coding: utf-8 -*-
"""双击 Setup.exe 必须弹安装界面, 即使本机注册表里还留着旧版 InstallPath。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_200 import windows  # noqa: E402

SETUP = r"F:\WorkSpace\apksee\dist\APK-INFO-VIEWER-Setup.exe"
u = ctypes.windll.user32
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def main():
    assert os.path.isfile(SETUP), SETUP
    proc = subprocess.Popen([SETUP], cwd=os.path.dirname(SETUP))
    hwnd, title = 0, ""
    try:
        for _ in range(100):
            ws = windows()                       # 只看以 "APK INFO VIEWER" 开头的窗
            if ws:
                hwnd, title = ws[0]
                break
            time.sleep(0.2)
        # windows() 只收 APK INFO VIEWER 前缀; 安装窗标题是 "安装 APK INFO VIEWER 2.0.0"
        # 所以单独再枚举一次全部窗口确认。
        if not hwnd:
            allw = []

            def cb(h, _lp):
                n = u.GetWindowTextLengthW(h)
                if n and u.IsWindowVisible(h):
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if "APK INFO VIEWER" in b.value.upper():
                        allw.append((h, b.value))
                return True

            proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            u.EnumWindows(proto(cb), 0)
            if allw:
                hwnd, title = allw[0]
        print("window =", repr(title))
        ok = title.startswith("安装 APK INFO VIEWER 2.0.0")
        print("setup_shows_install_ui:", "PASS" if ok else "FAIL")
        print("RESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        if hwnd:
            u.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
        time.sleep(1.0)
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
