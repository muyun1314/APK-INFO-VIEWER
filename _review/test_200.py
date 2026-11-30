# -*- coding: utf-8 -*-
"""2.0.4 冒烟: 标题栏版本号 + 拖放 APK 进主窗口。

模拟 Explorer 的 WM_DROPFILES(HDROP), 真跑一遍 hook -> DragQueryFileW -> load()。
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

ROOT = r"F:\WorkSpace\apksee"
PY = r"C:\Users\D\AppData\Local\Programs\Python\Python312\pythonw.exe"
ENTRY = os.path.join(ROOT, "ApkSee", "apksee.pyw")
APK = os.path.abspath(os.path.join(ROOT, "samples", "newpipe.apk"))
DIAG = os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp"), "apksee_diag.log")
TITLE = "APK INFO VIEWER 2.0.4"

u = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
k32.GlobalAlloc.restype = ctypes.c_void_p
k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalLock.argtypes = [ctypes.c_void_p]
k32.GlobalUnlock.argtypes = [ctypes.c_void_p]


def windows():
    got = []

    def cb(h, _lp):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if b.value.startswith("APK INFO VIEWER"):
                    got.append((h, b.value))
        return True

    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows(proto(cb), 0)
    return got


class DROPFILES(ctypes.Structure):
    _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT),
                ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]


def drop(hwnd, path):
    data = (path + "\0").encode("utf-16le") + b"\0\0"
    size = ctypes.sizeof(DROPFILES) + len(data)
    hdrop = k32.GlobalAlloc(0x0002 | 0x0040, size)   # MOVEABLE | ZEROINIT
    p = k32.GlobalLock(hdrop)
    df = DROPFILES(ctypes.sizeof(DROPFILES), wintypes.POINT(0, 0), False, True)
    ctypes.memmove(p, ctypes.byref(df), ctypes.sizeof(df))
    ctypes.memmove(p + ctypes.sizeof(df), data, len(data))
    k32.GlobalUnlock(hdrop)
    r = u.PostMessageW(wintypes.HWND(hwnd), 0x0233, wintypes.WPARAM(hdrop), 0)
    print("  postmessage hwnd=%s hdrop=%s ret=%s" % (hwnd, hdrop, r))


def diag_since(mark):
    try:
        with open(DIAG, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    idx = 0
    for i, ln in enumerate(lines):
        if mark in ln:
            idx = i + 1
    return lines[idx:]


def main():
    print("apk =", APK, os.path.isfile(APK))
    assert os.path.isfile(APK), "样本 apk 不存在"
    mark = str(time.time())
    with open(DIAG, "a", encoding="utf-8") as f:
        f.write(mark + " TEST_MARK title_and_drop\n")
    proc = subprocess.Popen([PY, ENTRY], cwd=ROOT)
    hwnd = 0
    title = ""
    try:
        for _ in range(60):
            ws = windows()
            if ws:
                hwnd, title = ws[0]
                break
            time.sleep(0.2)
        print("title =", repr(title))
        ok_title = title == TITLE
        print("title_has_version:", "PASS" if ok_title else "FAIL")

        time.sleep(1.0)                      # 等 after(120) 把 drop hook 挂上
        drop(hwnd, APK)
        time.sleep(5.0)
        new = diag_since(mark)
        drop_lines = [x for x in new if "drop.files" in x]
        hook_err = [x for x in new if "drop_hook_failed" in x]
        print("  new diag lines:", len(new))
        for ln in new[-20:]:
            print("  diag:", ln[-240:])
        ok_drop = bool(drop_lines) and not hook_err and APK.lower() in " ".join(drop_lines).lower()
        print("drag_drop:", "PASS" if ok_drop else "FAIL")
        print("RESULT:", "PASS" if ok_title and ok_drop else "FAIL")
        return 0 if ok_title and ok_drop else 1
    finally:
        if hwnd:
            u.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)   # WM_CLOSE
        time.sleep(1.0)
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
