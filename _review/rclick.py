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
sx, sy = r.left + int(sys.argv[1]), r.top + int(sys.argv[2])

class PT(ctypes.Structure):
    _fields_ = [('x', wintypes.LONG), ('y', wintypes.LONG)]
cur = PT(); u.GetCursorPos(ctypes.byref(cur))
u.SetForegroundWindow(hwnd)
time.sleep(0.25)
u.SetCursorPos(sx, sy)
time.sleep(0.08)
u.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
time.sleep(0.06)
u.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
time.sleep(0.15)
u.SetCursorPos(cur.x, cur.y)        # 复原鼠标
print('clicked at', sx, sy, 'cursor restored to', cur.x, cur.y)
