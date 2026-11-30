"""复现新版清理命令(files + dirs), 抓到 cmd 的真实报错。"""
import os
import shutil
import subprocess

base = r"F:\WorkSpace\apksee\_t30"
if os.path.isdir(base):
    shutil.rmtree(base, ignore_errors=True)
os.makedirs(os.path.join(base, "_internal", "sub"))
for p in (os.path.join(base, "a.exe"), os.path.join(base, "_internal", "x.dll"),
          os.path.join(base, "_internal", "sub", "y.dll")):
    with open(p, "w") as f:
        f.write("x")

files = [os.path.join(base, "a.exe")]
dirs = [os.path.join(base, "_internal")]
steps = ['ping -n 2 127.0.0.1 >nul']
if files:
    steps.append('del /f /q ' + " ".join('"%s"' % f for f in files) + ' 1>nul 2>nul')
for d in dirs:
    steps.append('rmdir /s /q "%s" 1>nul 2>nul' % d)
steps.append('rmdir "%s" 1>nul 2>nul' % base)
steps.append('if not exist "%s" exit' % base)
inner = 'for /L %i in (1,1,3) do @(' + ' & '.join(steps) + ')'
cmdline = "cmd.exe /c " + inner
print("CMDLINE:\n", cmdline, "\n")

p = subprocess.Popen(cmdline, creationflags=0x08000000, stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = p.stdout.read().decode("mbcs", "replace")
p.wait()
print("rc=%s" % p.returncode)
print("OUT:", repr(out[:2000]))
print("exists =", os.path.exists(base))
