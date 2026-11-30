# -*- coding: utf-8 -*-
"""为使用说明批量截取功能截图。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
EXE = r"f:\Program Files\APK-INFO-VIEWER\APK-INFO-VIEWER.exe"
OUT = r"F:\WorkSpace\apksee\_doc_img"
APKS = {
    "newpipe": r"F:\WorkSpace\apksee\samples\newpipe.apk",
    "app": r"F:\WorkSpace\apksee\samples\app-release.apk",
}

# 标签页中心点(窗口内坐标, 由 _probe_main.png 量得)
TABS = [("tab1_basic", 61, 268), ("tab2_packer", 150, 268),
        ("tab3_perm", 266, 268), ("tab4_sign", 366, 268)]


def find(contains):
    hits = []

    def cb(h, lp):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if contains in b.value:
                    hits.append((h, b.value))
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return hits


def kill_all():
    for h, _ in find("APK INFO VIEWER"):
        u.PostMessageW(h, 0x0010, 0, 0)
    time.sleep(1.5)


def click(x, y):
    u.SetCursorPos(x, y)
    time.sleep(0.12)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.08)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.6)


os.makedirs(OUT, exist_ok=True)
kill_all()

for key, apk in APKS.items():
    if not os.path.isfile(apk):
        print("跳过", apk)
        continue
    print("\n=== 加载", os.path.basename(apk))
    subprocess.Popen([EXE, apk])
    h = None
    for _ in range(120):
        time.sleep(0.25)
        hits = find("APK INFO VIEWER")
        if hits:
            h = hits[0][0]
            break
    if not h:
        print("  没等到窗口")
        continue
    time.sleep(7)                              # 等完整解析
    u.SetForegroundWindow(h)
    time.sleep(0.8)
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    print("  rect", (r.left, r.top, r.right, r.bottom))

    for name, tx, ty in TABS:
        click(r.left + tx, r.top + ty)
        time.sleep(0.9)
        img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
        fn = os.path.join(OUT, "%s_%s.png" % (key, name))
        img.save(fn)
        print("  ->", os.path.basename(fn), img.size)
    kill_all()
