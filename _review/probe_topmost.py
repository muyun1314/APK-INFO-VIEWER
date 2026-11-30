# -*- coding: utf-8 -*-
"""复现/验证: 二次双击(文件已打开)是否把窗口永久置顶 WS_EX_TOPMOST=0x8"""
import ctypes, subprocess, sys, time
from ctypes import wintypes
u = ctypes.windll.user32
EXE = sys.argv[1] if len(sys.argv) > 1 else r"C:/Users/D/AppData/Local/Programs/ApkSee/APK-INFO-VIEWER/APK-INFO-VIEWER.exe"
APK = sys.argv[2] if len(sys.argv) > 2 else r"F:/WorkSpace/apksee/samples/newpipe.apk"
GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x00000008
u.GetWindowLongW.restype = ctypes.c_long
u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]

def find():
    hits = []
    P = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, lp):
        if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
            b = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, b, 256)
            if b.value == 'APK INFO VIEWER':
                hits.append(h)
        return True
    u.EnumWindows(P(cb), 0)
    return hits

def tm(h):
    return bool(u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST)

PYW = r"C://Users//D//AppData//Local//Programs//Python//Python312//pythonw.exe"
def cmd():
    return [PYW, EXE, APK] if EXE.lower().endswith('.pyw') else [EXE, APK]
p1 = subprocess.Popen(cmd())
time.sleep(3.0)                      # 等首实例解析完并写入索引
print("1) 首实例: 窗口数=%d topmost=%s" % (len(find()), [tm(h) for h in find()]))

p2 = subprocess.Popen(cmd())    # 等同再次双击同一个 apk
time.sleep(3.5)
hs = find()
print("2) 二次启动: 委托后自身退出=%s exit=%s" % (p2.poll() is not None, p2.poll()))
print("3) 二次启动后: 窗口数=%d topmost=%s" % (len(hs), [tm(h) for h in hs]))
for h in hs:
    print("   hwnd=%d exstyle=0x%08X" % (h, u.GetWindowLongW(h, GWL_EXSTYLE) & 0xFFFFFFFF))
p1.terminate(); time.sleep(1)
try: p1.kill()
except Exception: pass
