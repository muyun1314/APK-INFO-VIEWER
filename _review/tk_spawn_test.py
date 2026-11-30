"""对照实验: Tk 窗口销毁后再 spawn cmd, 看子进程能否完成工作。"""
import os
import subprocess
import sys
import tempfile
import tkinter as tk

root = tk.Tk()
root.title("tk-spawn-test")
root.geometry("200x80")
root.after(1200, root.destroy)
root.mainloop()
try:
    root.destroy()
except Exception:
    pass

mark = os.path.join(tempfile.gettempdir(), "tk_spawn_mark.txt")
if os.path.exists(mark):
    os.remove(mark)

p = subprocess.Popen('cmd.exe /c ping -n 3 127.0.0.1 >nul & echo ok>"%s"' % mark,
                     creationflags=0x08000000 | 0x01000000,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=tempfile.gettempdir())
print("spawned pid=%s" % p.pid)
try:
    p.wait(timeout=1.2)
except subprocess.TimeoutExpired:
    pass
sys.exit(0)
