import ctypes, sys
from ctypes import wintypes
from PIL import ImageGrab

u = ctypes.windll.user32
titles = []
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(hwnd, lp):
    if u.IsWindowVisible(hwnd):
        n = u.GetWindowTextLengthW(hwnd)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, b, n + 1)
            if 'APK INFO VIEWER' in b.value:
                titles.append((hwnd, b.value))
    return True
u.EnumWindows(EnumProc(cb), 0)
if not titles:
    print('NO_WINDOW'); sys.exit(1)
hwnd, title = titles[0]
r = wintypes.RECT()
u.GetWindowRect(hwnd, ctypes.byref(r))
print('hwnd=%s title=%r rect=%s,%s,%s,%s' % (hwnd, title, r.left, r.top, r.right, r.bottom))
out = sys.argv[1] if len(sys.argv) > 1 else '_shot/exe_shot.png'
img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
img.save(out)
print('saved', out, img.size)
