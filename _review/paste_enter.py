"""把一段文本粘进当前窗口的输入框并按回车 —— 用剪贴板 + Ctrl+A/Ctrl+V, 避开中文/特殊字符的逐键输入。"""
import ctypes
import subprocess
import sys
import time
from ctypes import wintypes

u = ctypes.windll.user32
text = sys.argv[1]
title = sys.argv[2] if len(sys.argv) > 2 else ""

if title:
    hits = []
    E = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, l):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if b.value == title:
                    hits.append(h)
        return True

    u.EnumWindows(E(cb), 0)
    if not hits:
        print("NO_WINDOW")
        sys.exit(1)
    h = hits[0]
    u.BringWindowToTop(h)
    u.SetForegroundWindow(h)
    time.sleep(0.5)

subprocess.run(["powershell", "-NoProfile", "-Command",
                "Set-Clipboard -Value '%s'" % text.replace("'", "''")],
               creationflags=0x08000000, check=False)
time.sleep(0.6)

VK_CTRL, VK_A, VK_V, VK_RETURN = 0x11, 0x41, 0x56, 0x0D


def tap(vk):
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.03)


u.keybd_event(VK_CTRL, 0, 0, 0)
tap(VK_A)
tap(VK_V)
u.keybd_event(VK_CTRL, 0, 2, 0)
time.sleep(0.4)
tap(VK_RETURN)
print("pasted %r and pressed Enter" % text)
