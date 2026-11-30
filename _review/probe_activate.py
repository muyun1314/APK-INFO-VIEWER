# -*- coding: utf-8 -*-
"""验证: 已有窗口时再次双击文件 -> 切到前台(抢到焦点), 但不置顶(WS_EX_TOPMOST=False)"""
import ctypes, subprocess, sys, time
from ctypes import wintypes
u = ctypes.windll.user32
PYW  = r"C:/Users/D/AppData/Local/Programs/Python/Python312/pythonw.exe"
TGT  = sys.argv[1] if len(sys.argv) > 1 else r"F:/WorkSpace/apksee/ApkSee/apksee.pyw"
APK  = sys.argv[2] if len(sys.argv) > 2 else r"F:/WorkSpace/apksee/samples/newpipe.apk"
GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x00000008
u.GetWindowLongW.restype = ctypes.c_long

def title_of(h):
    n = u.GetWindowTextLengthW(h)
    if n <= 0: return ''
    b = ctypes.create_unicode_buffer(n + 1); u.GetWindowTextW(h, b, n + 1)
    return b.value

def find(t):
    hits = []
    P = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, lp):
        if u.IsWindowVisible(h) and title_of(h) == t: hits.append(h)
        return True
    u.EnumWindows(P(cb), 0)
    return hits

def topmost(h): return bool(u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST)

BLOCK = ("import tkinter as tk\n"
         "r=tk.Tk(); r.title('BLOCKER-TEST'); r.geometry('320x120+900+80')\n"
         "r.after(15000, r.destroy); r.mainloop()\n")

p1 = subprocess.Popen([TGT, APK] if TGT.lower().endswith(".exe") else [PYW, TGT, APK])
time.sleep(3.5)
hs = find('APK INFO VIEWER')
print("1) 首实例窗口: %s topmost=%s" % (hs, [topmost(h) for h in hs]))

blk = subprocess.Popen([PYW, "-c", BLOCK])
time.sleep(2.0)
fg = u.GetForegroundWindow()
print("2) 抢焦点的窗口: %r (是 BLOCKER 吗: %s)" % (title_of(fg), title_of(fg) == 'BLOCKER-TEST'))

p2 = subprocess.Popen([TGT, APK] if TGT.lower().endswith(".exe") else [PYW, TGT, APK])   # 等同再次双击同一个 apk
hit = False; hit_at = None
for i in range(30):                          # 2s 内采样, 看是否出现过我们的窗口在前台
    time.sleep(0.1)
    if title_of(u.GetForegroundWindow()) == 'APK INFO VIEWER':
        hit = True; hit_at = round(0.1 * (i + 1), 1); break
time.sleep(1.0)
fg = u.GetForegroundWindow()
hs = find('APK INFO VIEWER')
print("3) 二次双击后: 第二实例退出=%s exit=%s" % (p2.poll() is not None, p2.poll()))
print("   2s内曾切到前台=%s (用时%s)  当前前台=%r" % (hit, hit_at, title_of(fg)))
print("   APK窗口数=%d topmost=%s" % (len(hs), [topmost(h) for h in hs]))

# 再验证: 切到别的程序后, APK 窗口不会压在上面
u.SetForegroundWindow(blk_h := (find('BLOCKER-TEST') or [0])[0]) if find('BLOCKER-TEST') else None
time.sleep(1.0)
print("4) 切回 BLOCKER 后前台=%r, APK窗口仍置顶? %s" % (title_of(u.GetForegroundWindow()), [topmost(h) for h in hs]))

for p in (p1, blk):
    try: p.terminate()
    except Exception: pass
time.sleep(1)
for p in (p1, blk):
    try: p.kill()
    except Exception: pass
