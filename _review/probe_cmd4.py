"""对现场残留目录执行一次和程序里完全相同的清理命令, 区分"命令问题"还是"时机问题"。"""
import os
import subprocess

base = r"F:\WorkSpace\apksee\_t20\APK-INFO-VIEWER"
if not os.path.isdir(base):
    print("目录已不存在")
    raise SystemExit(0)

files = [os.path.join(base, "APK-INFO-VIEWER.exe"), os.path.join(base, "uninstall.exe")]
dirs = [os.path.join(base, "_internal")]
steps = ['ping -n 2 127.0.0.1 >nul']
steps.append('del /f /q ' + " ".join('"%s"' % f for f in files) + ' 1>nul 2>nul')
for d in dirs:
    steps.append('rmdir /s /q "%s" 1>nul 2>nul' % d)
steps.append('rmdir "%s" 1>nul 2>nul' % base)
steps.append('if not exist "%s" exit' % base)
inner = 'for /L %i in (1,1,5) do @(' + ' & '.join(steps) + ')'

p = subprocess.Popen("cmd.exe /c " + inner, creationflags=0x08000000,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = p.stdout.read().decode("mbcs", "replace")
p.wait()
print("rc=%s" % p.returncode)
print("OUT:", repr(out[:800]))
print("exists =", os.path.exists(base))
if os.path.isdir(base):
    print("left =", os.listdir(base))
