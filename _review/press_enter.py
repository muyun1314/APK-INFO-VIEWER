"""给当前前台窗口发一次回车 —— 用来关掉 Tk 的 messagebox。"""
import ctypes
import time

u = ctypes.windll.user32
u.keybd_event(0x0D, 0, 0, 0)
time.sleep(0.05)
u.keybd_event(0x0D, 0, 2, 0)
print("enter sent to hwnd=%s" % u.GetForegroundWindow())
