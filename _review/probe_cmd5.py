"""对当前残留目录跑一次和程序完全相同的清理命令, 并记录 cmd 输出。"""
import os
import subprocess
import sys
import tempfile

base = sys.argv[1] if len(sys.argv) > 1 else r"F:\WorkSpace\apksee\_t22\APK-INFO-VIEWER"
if not os.path.isdir(base):
    print("目录不存在:", base)
    raise SystemExit(0)

files = [os.path.join(base, "APK-INFO-VIEWER.exe"), os.path.join(base, "uninstall.exe")]
dirs = [os.path.join(base, "_internal")]
trace = os.path.join(tempfile.gettempdir(), "apksee_trace.log")
if os.path.exists(trace):
    os.remove(trace)

steps = ['ping -n 2 127.0.0.1 >nul']
if files:
    steps.append('del /f /q ' + " ".join('"%s"' % f for f in files) + ' >> "%s" 2>&1' % trace)
for d in dirs:
    steps.append('rmdir /s /q "%s" >> "%s" 2>&1' % (d, trace))
steps.append('rmdir "%s" >> "%s" 2>&1' % (base, trace))
steps.append('if not exist "%s" exit' % base)
inner = 'for /L %i in (1,1,4) do @(' + ' & '.join(steps) + ')'
print("CMD:", inner[:200], "...\n")

p = subprocess.Popen("cmd.exe /c " + inner, creationflags=0x08000000,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     cwd=tempfile.gettempdir())
out = p.stdout.read().decode("mbcs", "replace")
p.wait()
print("rc=%s stdout=%r" % (p.returncode, out[:500]))
if os.path.exists(trace):
    with open(trace, "rb") as f:
        print("TRACE:\n" + f.read().decode("mbcs", "replace")[:1500])
print("exists =", os.path.exists(base))
if os.path.isdir(base):
    print("left =", os.listdir(base))
