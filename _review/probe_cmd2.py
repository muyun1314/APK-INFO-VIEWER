"""复现新版 _spawn_dir_removal(循环内 ping) 生成的命令行, 抓 cmd 输出。"""
import os
import subprocess

dst = r"F:\WorkSpace\apksee\_t10"
if os.path.isdir(dst):
    for n in os.listdir(dst):
        os.remove(os.path.join(dst, n))
os.makedirs(dst, exist_ok=True)
f1, f2 = (os.path.join(dst, x) for x in ("a.txt", "b.txt"))
for f in (f1, f2):
    with open(f, "w") as fh:
        fh.write("x")

files = [f1, f2]
steps = ['ping -n 2 127.0.0.1 >nul']
steps.append('del /f /q ' + " ".join('"%s"' % f for f in files) + ' 1>nul 2>nul')
steps.append('rmdir "%s" 1>nul 2>nul' % dst)
steps.append('if not exist "%s" exit' % dst)
inner = 'for /L %i in (1,1,3) do @(' + ' & '.join(steps) + ')'
print("CMDLINE:", "cmd.exe /c " + inner)

p = subprocess.Popen("cmd.exe /c " + inner, creationflags=0x08000000,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = p.stdout.read().decode("mbcs", "replace")
p.wait()
print("rc=%s" % p.returncode)
print("OUT:", repr(out[:3000]))
print("dir exists =", os.path.exists(dst))
