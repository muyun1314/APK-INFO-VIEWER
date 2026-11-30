import ctypes, sys, time
from ctypes import wintypes
u = ctypes.windll.user32
found = []
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(h, lp):
    if u.IsWindowVisible(h):
        n = u.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, b, n + 1)
            if 'APK INFO VIEWER' in b.value:
                found.append(h)
    return True
u.EnumWindows(EnumProc(cb), 0)
hwnd = found[0]
r = wintypes.RECT(); u.GetWindowRect(hwnd, ctypes.byref(r))
sx, sy = int(sys.argv[1]), int(sys.argv[2])
pt = wintypes.POINT(r.left + sx, r.top + sy)
u.ScreenToClient(hwnd, ctypes.byref(pt))
lp = (pt.y << 16) | (pt.x & 0xFFFF)
u.PostMessageW(hwnd, 0x0200, 0, lp)              # WM_MOUSEMOVE
time.sleep(0.05)
u.PostMessageW(hwnd, 0x0201, 1, lp)              # WM_LBUTTONDOWN
time.sleep(0.06)
u.PostMessageW(hwnd, 0x0202, 0, lp)              # WM_LBUTTONUP
print('clicked client=(%d,%d) screen=(%d,%d)' % (pt.x, pt.y, r.left+sx, r.top+sy))
