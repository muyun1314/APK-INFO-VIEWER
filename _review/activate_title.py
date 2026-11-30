"""把指定标题的窗口提到最前并置焦点 —— 供截图/点击前用, 避免被别的窗口挡住抓错像素。"""
import ctypes
import sys
import time
from ctypes import wintypes

u = ctypes.windll.user32
want = sys.argv[1]

hits = []
E = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def cb(h, l):
    if u.IsWindowVisible(h):
        n = u.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, b, n + 1)
            if b.value == want:
                hits.append(h)
    return True


u.EnumWindows(E(cb), 0)
if not hits:
    print("NO_WINDOW")
    sys.exit(1)
h = hits[0]
if u.IsIconic(h):
    u.ShowWindow(h, 9)                 # SW_RESTORE
u.BringWindowToTop(h)
u.SetForegroundWindow(h)
time.sleep(0.4)
fg = u.GetForegroundWindow()
print("hwnd=%s fg=%s ok=%s" % (h, fg, fg == h))
