# -*- coding: utf-8 -*-
"""用真实的 dst 结构测 _spawn_dir_removal 的命令串构造与执行。"""
import ctypes, os, shutil, subprocess, sys, time

DST = r"F:\WorkSpace\apksee\_t_spawn\APK-INFO-VIEWER"
SUB = os.path.join(DST, "_internal")


def build(files, dirs, dst, rounds=12, delay=2):
    def _pings(n):
        return "ping -n " + str(max(2, int(n))) + " 127.0.0.1 >nul"
    head, tail = [], []
    if files:
        head.append('del /f /q ' + " ".join('"' + f + '"' for f in files) + ' >nul 2>nul')
    for d in dirs:
        tail.append('rmdir /s /q "' + d + '" >nul 2>nul')
    tail.append('rmdir "' + dst + '" >nul 2>nul')
    seq = [_pings(3)]
    for i in range(max(1, int(rounds))):
        if i:
            seq.append(_pings(delay))
        if i < 4:
            seq.extend(head)
        seq.extend(tail)
    return " & ".join(seq)


# 造现场
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(SUB)
for i in range(5):
    open(os.path.join(SUB, "d%d.dll" % i), "wb").write(b"x" * 5000)
open(os.path.join(DST, "APK-INFO-VIEWER.exe"), "wb").write(b"x" * 5000)
open(os.path.join(DST, "install.info"), "w").write("meta")
open(os.path.join(DST, "uninstall.exe"), "wb").write(b"x" * 5000)

files = [os.path.join(DST, "APK-INFO-VIEWER.exe"), os.path.join(DST, "uninstall.exe")]
dirs = [SUB]
cmd = build(files, dirs, DST, rounds=8, delay=2)
print("cmd len =", len(cmd))
print("cmd =", cmd)
print()

TMP = os.environ.get("TEMP")
r = ctypes.windll.shell32.ShellExecuteW(None, "open", "cmd.exe", '/c "' + cmd + '"', TMP, 0)
print("ShellExecuteW r =", r)
print("waiting 10s ...")
sys.stdout.flush()
time.sleep(10)
print("dst exists =", os.path.isdir(DST))
if os.path.isdir(DST):
    print("leftovers =", os.listdir(DST))
