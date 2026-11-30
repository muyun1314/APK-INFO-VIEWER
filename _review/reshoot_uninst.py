# -*- coding: utf-8 -*-
"""重拍卸载截图: 装到正常的 D:\\Program Files\\APK-INFO-VIEWER, 在滚动删除时抓图。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
ROOT = r"F:\WorkSpace\apksee"
SETUP = os.path.join(ROOT, "dist", "APK-INFO-VIEWER-2.0.3-Setup.exe")
OUT = os.path.join(ROOT, "_doc_img")
TARGET = r"D:\Program Files"


def wins():
    out = []

    def cb(h, lp):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                out.append((h, b.value))
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return out


def wait_title(contains, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        for h, t in wins():
            if contains in t:
                return h, t
        time.sleep(0.2)
    return None, None


def grab(h, name):
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    p = os.path.join(OUT, name)
    img.save(p)
    print("   ->", name, img.size)
    return p


# 1) 先卸掉现有安装(可能是 f: 盘那份)
print("== 清掉现有安装")
for p in (r"f:\Program Files\APK-INFO-VIEWER", r"D:\Program Files\APK-INFO-VIEWER"):
    ex = os.path.join(p, "uninstall.exe")
    if os.path.isfile(ex):
        subprocess.run([ex, "--silent"], timeout=120)
        time.sleep(4)
        print("   卸掉", p)

# 2) 装到默认位置
print("== 安装到", TARGET)
subprocess.run([SETUP, "--install-to", TARGET], timeout=180)
time.sleep(2)
dst = os.path.join(TARGET, "APK-INFO-VIEWER")
print("   文件数 =", sum(len(f) for _, _, f in os.walk(dst)) if os.path.isdir(dst) else "?")

# 3) 起卸载界面
print("== 起卸载界面")
subprocess.Popen([os.path.join(dst, "uninstall.exe")])
h, t = wait_title("卸载 APK INFO VIEWER", 30)
print("   窗口 =", repr(t))
if not h:
    sys.exit("没等到卸载窗口")
time.sleep(1.0)
u.SetForegroundWindow(h)
time.sleep(0.6)
grab(h, "uninst_before.png")

# 4) 点卸载
print("== 点卸载, 抓滚动中的画面")
subprocess.run([sys.executable, os.path.join(ROOT, "_review", "click_button.py"),
                t, os.path.join(OUT, "_btn.png")], timeout=60)
time.sleep(2.6)
grab(h, "uninst_rolling_a.png")
time.sleep(1.8)
grab(h, "uninst_rolling_b.png")

# 5) 收尾: 关掉完成提示
for _ in range(90):
    time.sleep(0.5)
    hit = [(x, y) for x, y in wins() if y == "卸载完成"]
    if hit:
        u.SetForegroundWindow(hit[0][0])
        time.sleep(0.3)
        u.keybd_event(0x0D, 0, 0, 0)
        time.sleep(0.05)
        u.keybd_event(0x0D, 0, 2, 0)
        print("   已关掉完成提示")
        break
for i in range(15):
    time.sleep(1)
    if not os.path.isdir(dst):
        print("   目录已清空 T+%ds" % (i + 1))
        break
