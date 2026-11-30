# -*- coding: utf-8 -*-
"""GUI: 双击单 exe 安装包 -> 安装界面 -> 点「安装」-> 装出目录形态 -> 自动启动程序"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
ROOT = r"F:\WorkSpace\apksee"
SETUP = os.path.join(ROOT, "dist", "APK-INFO-VIEWER-2.0.2-Setup.exe")
SHOT = os.path.join(ROOT, "_shot")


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


def wait_title(contains, timeout=40):
    end = time.time() + timeout
    while time.time() < end:
        for h, t in wins():
            if contains in t:
                return h, t
        time.sleep(0.2)
    return None, None


def shot(h, name):
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    img.save(os.path.join(SHOT, name))
    print("   截图 ->", name, img.size)


print("== 1. 双击安装包（当前未安装），等安装界面")
p = subprocess.Popen([SETUP])
h, t = wait_title("安装 APK INFO VIEWER")
print("   窗口 =", repr(t))
if not h:
    print("   !! 没等到安装窗口")
    sys.exit(1)
time.sleep(1.2)
u.SetForegroundWindow(h)
time.sleep(0.5)
shot(h, "setup_1_ui.png")

print("== 2. 点「安装」")
subprocess.run([sys.executable, os.path.join(ROOT, "_review", "click_button.py"),
                t, os.path.join(SHOT, "setup_2_clicked.png")], timeout=90)

print("== 3. 等安装窗口关闭")
for i in range(120):
    time.sleep(0.5)
    if not u.IsWindow(h):
        print("   安装窗口已关闭 (%.1fs)" % ((i + 1) * 0.5))
        break
else:
    print("   !! 安装窗口没关")
    shot(h, "setup_4_stuck.png")

print("== 4. 检查安装结果")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import winreg
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\ApkSee") as k:
        dst = winreg.QueryValueEx(k, "InstallPath")[0]
except OSError:
    dst = ""
print("   注册表登记:", dst)
time.sleep(2)
if dst and os.path.isdir(dst):
    n = sum(len(f) for _, _, f in os.walk(dst))
    print("   文件数:", n)
    print("   顶层:", sorted(os.listdir(dst)))
else:
    print("   !! 目录不对")

print("== 5. 装完是否自动启动了程序")
h2, t2 = wait_title("APK INFO VIEWER", 25)
print("   窗口 =", repr(t2))
if h2:
    shot(h2, "setup_5_launched.png")
    u.PostMessageW(h2, 0x0010, 0, 0)
    time.sleep(1.5)

print("== 6. 快捷方式")
for pth in (os.path.join(os.environ["USERPROFILE"], "Desktop", "APK INFO VIEWER.lnk"),
            os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs",
                         "APK INFO VIEWER.lnk")):
    print("   %s  %s" % ("存在 " if os.path.isfile(pth) else "缺失 ", pth))
