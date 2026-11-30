# -*- coding: utf-8 -*-
"""GUI 卸载全流程自动化:
  装 -> 起主程序 -> 起卸载界面 -> 点「卸载」-> 应弹"正在运行是否关闭"
  -> 回车同意 -> 滚动删除 -> 截图 -> 关掉完成提示 -> 等目录消失
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

u = ctypes.windll.user32
ROOT = r"F:\WorkSpace\apksee"
DST = os.path.join(ROOT, "_tD", "APK-INFO-VIEWER")
DIST = os.path.join(ROOT, "_dist3", "APK-INFO-VIEWER")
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


def find(title_exact=None, contains=None):
    for h, t in wins():
        if title_exact and t == title_exact:
            return h, t
        if contains and contains in t:
            return h, t
    return None, None


def shot(h, name):
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    p = os.path.join(SHOT, name)
    img.save(p)
    print("  截图 -> %s  %s" % (name, img.size))
    return p


def enter():
    u.keybd_event(0x0D, 0, 0, 0)
    time.sleep(0.05)
    u.keybd_event(0x0D, 0, 2, 0)


def wait_title(contains, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        h, t = find(contains=contains)
        if h:
            return h, t
        time.sleep(0.2)
    return None, None


print("== 1. 安装到", DST)
subprocess.run([os.path.join(DIST, "APK-INFO-VIEWER.exe"), "--install-to",
                os.path.join(ROOT, "_tD")], timeout=120)
time.sleep(1.5)
print("   文件数 =", sum(len(f) for _, _, f in os.walk(DST)))

print("== 2. 启动主程序")
main = subprocess.Popen([os.path.join(DST, "APK-INFO-VIEWER.exe")])
h_main, t_main = wait_title("APK INFO VIEWER", 25)
print("   主窗口 =", t_main)

print("== 3. 启动卸载界面")
un = subprocess.Popen([os.path.join(DST, "uninstall.exe")])
h_un, t_un = wait_title("卸载 APK INFO VIEWER", 25)
print("   卸载窗口 =", t_un)
if not h_un:
    print("!! 没等到卸载窗口")
    sys.exit(1)
time.sleep(0.8)
shot(h_un, "u1_before.png")

print("== 4. 点「卸载」")
subprocess.run([sys.executable, os.path.join(ROOT, "_review", "click_button.py"),
                t_un, os.path.join(SHOT, "u2_clicked.png")], timeout=60)

print("== 5. 等「正在运行」询问框")
h_ask, t_ask = wait_title("正在运行", 12)
if h_ask:
    print("   ✓ 弹出询问框:", repr(t_ask))
    u.SetForegroundWindow(h_ask)
    time.sleep(0.4)
    shot(h_ask, "u3_ask.png")
    enter()                                  # 默认按钮就是「是」
    print("   已回车同意关闭")
else:
    print("   ✗ 没有弹出询问框")

print("== 6. 观察滚动删除")
for i in range(6):
    time.sleep(0.9)
    if h_un and u.IsWindow(h_un):
        shot(h_un, "u4_rolling_%d.png" % i)

print("== 7. 等「卸载完成」提示并关掉")
h_done, t_done = wait_title("卸载完成", 60)
if h_done:
    print("   ✓ 提示框:", repr(t_done))
    u.SetForegroundWindow(h_done)
    time.sleep(0.4)
    shot(h_done, "u5_done.png")
    enter()
    time.sleep(0.6)
else:
    print("   ✗ 没等到完成提示")

print("== 8. 等目录消失")
gone_at = None
for i in range(25):
    time.sleep(1)
    if not os.path.isdir(DST):
        gone_at = i + 1
        break
if gone_at:
    print("   ✓ 目录消失于 T+%ss" % gone_at)
else:
    print("   ✗ 目录仍在:", os.listdir(DST) if os.path.isdir(DST) else None)

print("== 9. 主程序是否被关掉")
print("   主程序 poll =", main.poll(), "(None 表示还活着)")
