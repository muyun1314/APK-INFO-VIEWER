# -*- coding: utf-8 -*-
"""验证: 不写 bat, 直接把命令串交给 ShellExecuteW 启动的 cmd /c。
同时验证子进程能否在父进程退出后继续存活并完成任务。
"""
import ctypes, os, sys, time

TMP = os.environ.get("TEMP") or os.environ.get("TMP") or "C:\\Windows\\Temp"
BASE = r"F:\WorkSpace\apksee\_t_spawn"
probe = os.path.join(BASE, "probe_dir")

# 造一个待删目录
os.makedirs(os.path.join(probe, "sub"), exist_ok=True)
for i in range(3):
    open(os.path.join(probe, "sub", "f%d.txt" % i), "w").write("x" * 2000)
open(os.path.join(probe, "top.txt"), "w").write("x" * 2000)
print("before exists =", os.path.isdir(probe))

cmd = ('ping -n 3 127.0.0.1 >nul'
       ' & rmdir /s /q "%s" >nul 2>nul'
       ' & ping -n 3 127.0.0.1 >nul'
       ' & rmdir "%s" >nul 2>nul' % (probe, probe))
print("cmd len =", len(cmd))
print("cmd =", cmd)

r = ctypes.windll.shell32.ShellExecuteW(None, "open", "cmd.exe", '/c "%s"' % cmd, TMP, 0)
print("ShellExecuteW r =", r, "(>32 才是成功)")

# 父进程立刻退出, 看子进程能否活下来
print("parent exiting now ...")
sys.stdout.flush()
