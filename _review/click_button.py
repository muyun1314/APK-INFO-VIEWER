# -*- coding: utf-8 -*-
"""按窗口标题截图, 找到橙色主按钮(#c4712b)的真实像素中心并点击 —— 避免手算坐标点偏。"""
import ctypes
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
TITLE = sys.argv[1]
SAVE = sys.argv[2] if len(sys.argv) > 2 else "_shot/_btn.png"


def find_window(title):
    hits = []

    def cb(h, lp):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if b.value == title:
                    hits.append(h)
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return hits[0] if hits else None


def click_at(x, y):
    class PT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    cur = PT()
    u.GetCursorPos(ctypes.byref(cur))
    u.SetCursorPos(x, y)
    time.sleep(0.1)
    u.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
    time.sleep(0.08)
    u.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
    time.sleep(0.2)
    u.SetCursorPos(cur.x, cur.y)


h = find_window(TITLE)
if not h:
    print("NO_WINDOW")
    sys.exit(1)
u.SetForegroundWindow(h)
time.sleep(0.4)
r = wintypes.RECT()
u.GetWindowRect(h, ctypes.byref(r))
img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
img.save(SAVE)

TARGET = (0xC4, 0x71, 0x2B)
TOL = 26
px = img.convert("RGB").load()
rows = {}
for y in range(img.height):
    for x in range(img.width):
        c = px[x, y]
        if abs(c[0] - TARGET[0]) <= TOL and abs(c[1] - TARGET[1]) <= TOL and abs(c[2] - TARGET[2]) <= TOL:
            rows.setdefault(y, []).append(x)

# 按钮是一整块实心色块: 只认"同一行里连续 >=60 像素"的那一段, 零散的主题色文字全部忽略
best = (0, 0, 0)          # (连续长度, y, 该段中心x)
band_ys = []
for y, xs in rows.items():
    xs.sort()
    start = prev = xs[0]
    for x in xs[1:] + [None]:
        if x is None or x - prev > 1:
            length = prev - start + 1
            if length > best[0]:
                best = (length, y, (start + prev) // 2)
            if length >= 60:
                band_ys.append(y)
            if x is not None:
                start = x
        if x is not None:
            prev = x
if not best[0]:
    print("NO_ORANGE_BUTTON  size=%s" % (img.size,))
    sys.exit(2)
cy = sorted(band_ys)[len(band_ys) // 2] if band_ys else best[1]
cx = best[2]
print("button run_len=%d center_img=(%d,%d) screen=(%d,%d)"
      % (best[0], cx, cy, r.left + cx, r.top + cy))
click_at(r.left + cx, r.top + cy)
print("clicked")
