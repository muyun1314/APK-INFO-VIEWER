# -*- coding: utf-8 -*-
"""对照实验: 在 TEMP 里写三种文件, 看谁被拦。
A: 无害内容的 .txt
B: 无害内容的 .bat
C: 带 del /f /q + rmdir /s /q 的 .bat (就是卸载器实际要写的)
"""
import io, os, sys, time

tmp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
print("TEMP =", repr(tmp), "isdir =", os.path.isdir(tmp))

benign = ["@echo off", "echo hello", "exit /b 0"]
evil = ["@echo off", "ping -n 2 127.0.0.1 >nul", "set /a K=0", ":again",
        'del /f /q "C:\\nonexist_a.txt" "C:\\nonexist_b.txt" >nul 2>nul',
        'rmdir /s /q "C:\\nonexist_dir" >nul 2>nul',
        'if %K% GEQ 30 goto done', "(goto) 2>nul & del \"%~f0\""]

cases = [("A_benign.txt", benign), ("B_benign.bat", benign), ("C_evil.bat", evil)]

for name, lines in cases:
    p = os.path.join(tmp, "apksee_probe_" + name)
    data = ("\r\n".join(lines) + "\r\n").encode("mbcs", "replace")
    try:
        with io.open(p, "w", encoding="mbcs", errors="replace", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            os.fsync(f.fileno())
        size = os.path.getsize(p)
        print("%-14s textmode OK  size=%d" % (name, size))
    except OSError as e:
        print("%-14s textmode FAIL %r" % (name, e))

    p2 = p + ".bin"
    try:
        with open(p2, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        print("%-14s binmode  OK  size=%d" % (name, os.path.getsize(p2)))
    except OSError as e:
        print("%-14s binmode  FAIL %r" % (name, e))

time.sleep(1.0)
print("--- after 1s ---")
for name, _ in cases:
    for p in (os.path.join(tmp, "apksee_probe_" + name),
              os.path.join(tmp, "apksee_probe_" + name + ".bin")):
        print("%-42s exists=%s size=%s" % (os.path.basename(p), os.path.exists(p),
                                           os.path.getsize(p) if os.path.exists(p) else "-"))
