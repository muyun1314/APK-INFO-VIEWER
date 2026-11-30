# -*- coding: utf-8 -*-
"""双击 Setup.exe 必须弹安装界面, 即使本机注册表里还留着旧版 InstallPath。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

SETUP = r"F:\WorkSpace\apksee\dist\APK-INFO-VIEWER-2.0.4-Setup.exe"
u = ctypes.windll.user32
u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def install_windows():
    got = []

    def cb(h, _lp):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if "安装 APK INFO VIEWER" in b.value:
                    got.append((h, b.value))
        return True

    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows(proto(cb), 0)
    return got


def main():
    assert os.path.isfile(SETUP), SETUP
    proc = subprocess.Popen([SETUP], cwd=os.path.dirname(SETUP))
    hwnd, title = 0, ""
    try:
        for _ in range(100):
            ws = install_windows()
            if ws:
                hwnd, title = ws[0]
                break
            time.sleep(0.2)
        print("window =", repr(title))
        ok = title.startswith("安装 APK INFO VIEWER 2.0.4")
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
