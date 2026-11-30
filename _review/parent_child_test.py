"""实验: 父进程 spawn 一个 cmd 后立刻退出, 看 cmd 还能不能完成工作。

用法: python parent_child_test.py [breakaway]
结果写在 %TEMP%\cc_test_mark.txt。
"""
import os
import subprocess
import sys
import tempfile

mark = os.path.join(tempfile.gettempdir(), "cc_test_mark.txt")
if os.path.exists(mark):
    os.remove(mark)

flags = 0x08000000
if len(sys.argv) > 1 and sys.argv[1] == "breakaway":
    flags |= 0x01000000
secs = int(sys.argv[2]) if len(sys.argv) > 2 else 4

cmdline = 'cmd.exe /c ping -n %d 127.0.0.1 >nul & echo done>"%s"' % (secs, mark)
try:
    p = subprocess.Popen(cmdline, creationflags=flags, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("spawned pid=%s flags=0x%X -> 立刻退出" % (p.pid, flags))
except OSError as e:
    print("spawn FAILED:", e)
    sys.exit(1)
sys.exit(0)
