# -*- coding: utf-8 -*-
"""绿色版冒烟: 不弹安装界面 / 不写注册表 / 标题带版本 / 能拖放 APK。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_200 import APK, DIAG, DROPFILES, drop, windows  # noqa: E402

ROOT = r"F:\WorkSpace\apksee"
PORTABLE = os.path.join(ROOT, "dist", "APK-INFO-VIEWER-绿色版", "APK-INFO-VIEWER",
                        "APK-INFO-VIEWER.exe")
u = ctypes.windll.user32
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def reg(path, name=""):
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        v, _ = winreg.QueryValueEx(k, name)
        winreg.CloseKey(k)
        return v
    except OSError:
        return None


KEYS = [
    (r"Software\Classes\AppUserModelId\ApkSee.ApkInfoViewer.v2", "IconUri"),
    (r"Software\ApkSee", "InstallPath"),
    (r"Software\Classes\.apk", ""),
    (r"Software\Classes\ApkSee.apk\shell\RenameApp", ""),
]


def main():
    assert os.path.isfile(PORTABLE), "绿色版 exe 不存在: " + PORTABLE
    before = [reg(p, n) for p, n in KEYS]
    mark = str(time.time())
    with open(DIAG, "a", encoding="utf-8") as f:
        f.write(mark + " PORTABLE_MARK\n")
    proc = subprocess.Popen([PORTABLE], cwd=os.path.dirname(PORTABLE))
    hwnd, title = 0, ""
    try:
        for _ in range(60):
            ws = windows()
            if ws:
                hwnd, title = ws[0]
                break
            time.sleep(0.2)
        print("title =", repr(title))
        ok_title = title == "APK INFO VIEWER 2.0.4"
        # 安装界面标题是"安装 APK INFO VIEWER 2.0.4", 出现它就说明绿色版误入安装流程
        ok_no_install = not title.startswith("安装 ")
        print("title_has_version:", "PASS" if ok_title else "FAIL")
        print("no_install_dialog:", "PASS" if ok_no_install else "FAIL")

        time.sleep(1.0)
        drop(hwnd, APK)
        time.sleep(4.0)
        with open(DIAG, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        start = max([i for i, x in enumerate(lines) if mark in x] or [0])
        new = lines[start + 1:]
        ok_drop = any("drop.files" in x and APK.lower() in x.lower() for x in new)
        print("drag_drop:", "PASS" if ok_drop else "FAIL")

        after = [reg(p, n) for p, n in KEYS]
        unchanged = before == after
        print("registry_unchanged:", "PASS" if unchanged else "FAIL")
        if not unchanged:
            for (p, n), b, a in zip(KEYS, before, after):
                if b != a:
                    print("  changed:", p, n, repr(b), "->", repr(a))
        ok = ok_title and ok_no_install and ok_drop and unchanged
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
