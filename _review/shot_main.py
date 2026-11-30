# -*- coding: utf-8 -*-
"""启动已装好的程序并加载样例 APK, 截主界面; 输出窗口矩形供后续算标签坐标。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
EXE = r"f:\Program Files\APK-INFO-VIEWER\APK-INFO-VIEWER.exe"
APK = r"F:\WorkSpace\apksee\samples\newpipe.apk"
OUT = r"F:\WorkSpace\apksee\_doc_img"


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


os.makedirs(OUT, exist_ok=True)
p = subprocess.Popen([EXE, APK])
h = None
for _ in range(120):
    time.sleep(0.25)
    hits = find("APK INFO VIEWER")
    if hits:
        h, t = hits[0]
        print("窗口:", t, h)
        break
if not h:
    sys.exit("没等到窗口")

time.sleep(6)                      # 等完整解析(签名/哈希)跑完
u.SetForegroundWindow(h)
time.sleep(0.6)
r = wintypes.RECT()
u.GetWindowRect(h, ctypes.byref(r))
print("rect = (%d, %d, %d, %d)  size = %dx%d"
      % (r.left, r.top, r.right, r.bottom, r.right - r.left, r.bottom - r.top))

img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
img.save(os.path.join(OUT, "_probe_main.png"))
print("saved", img.size)
