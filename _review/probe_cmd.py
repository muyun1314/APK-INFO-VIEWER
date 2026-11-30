"""复现 _spawn_dir_removal 生成的 cmd 命令行, 把 cmd 的报错打出来。"""
import os
import subprocess

dst = r"F:\WorkSpace\apksee\_t9"
if os.path.isdir(dst):
    for n in os.listdir(dst):
        os.remove(os.path.join(dst, n))
os.makedirs(dst, exist_ok=True)
f1 = os.path.join(dst, "a.txt")
f2 = os.path.join(dst, "b.txt")
for f in (f1, f2):
    with open(f, "w") as fh:
        fh.write("x")

files = [f1, f2]
steps = ['del /f /q ' + " ".join('"%s"' % f for f in files) + ' 1>nul 2>nul',
         'rmdir "%s" 1>nul 2>nul' % dst,
         'if not exist "%s" exit' % dst]
inner = ('ping -n 2 127.0.0.1 >nul & for /L %i in (1,1,' + str(4) +
         ') do @(' + ' & '.join(steps) + ')')
print("CMDLINE:", "cmd.exe /c " + inner)

p = subprocess.Popen("cmd.exe /c " + inner, creationflags=0x08000000,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = p.stdout.read().decode("mbcs", "replace")
print("rc=%s" % p.returncode)
print("OUT:", out[:3000])
print("dir exists =", os.path.exists(dst))
