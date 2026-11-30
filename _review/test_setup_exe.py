# -*- coding: utf-8 -*-
"""验证: 单 exe 安装包装出来的程序能正常启动(且不是自解压), 再验证卸载与"重复双击安装包"。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

u = ctypes.windll.user32
ROOT = r"F:\WorkSpace\apksee"
SETUP = os.path.join(ROOT, "dist", "APK-INFO-VIEWER-2.0.3-Setup.exe")
DST = os.path.join(ROOT, "_s1", "APK-INFO-VIEWER")
APP = os.path.join(DST, "APK-INFO-VIEWER.exe")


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


def wait_title(contains, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        for h, t in wins():
            if contains in t:
                return h, t
        time.sleep(0.2)
    return None, None


def n_mei():
    t = os.environ.get("TEMP")
    return len([d for d in os.listdir(t) if d.startswith("_MEI")]) if t else -1


print("== 1. 启动装好的程序")
p = subprocess.Popen([APP])
h, t = wait_title("APK INFO VIEWER")
print("   窗口 =", repr(t), "| 进程 pid =", p.pid)
print("   启动后 TEMP 里 _MEI 数量 =", n_mei(), "(0 表示没有自解压)")
time.sleep(1.5)

print("== 2. 关掉它")
u.PostMessageW(h, 0x0010, 0, 0)          # WM_CLOSE
try:
    p.wait(timeout=10)
    print("   已退出, code =", p.returncode)
except subprocess.TimeoutExpired:
    p.kill()
    print("   !! 10 秒没退出")

print("== 3. 已装状态下再双击安装包, 应该直接拉起已装程序而不是弹安装界面")
before = {h for h, _ in wins()}
q = subprocess.Popen([SETUP])
time.sleep(9)
new = [(h, t) for h, t in wins() if h not in before and t.strip()]
print("   新出现的窗口:", new[:4])
print("   安装包进程还活着吗:", "是" if q.poll() is None else "否(已退出, 符合预期)")
print("   TEMP 里 _MEI 数量 =", n_mei())

# 收尾: 关掉被拉起的窗口
for h, t in new:
    if "APK INFO VIEWER" in t:
        u.PostMessageW(h, 0x0010, 0, 0)
time.sleep(1)
