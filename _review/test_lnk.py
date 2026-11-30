"""验证快捷方式创建: 用模块里的 _make_lnk 建一个 .lnk, 再从外部读回目标路径。"""
import importlib.util
import os
import subprocess
import sys
import tempfile

spec = importlib.util.spec_from_file_location("apksee", r"F:\WorkSpace\apksee\ApkSee\apksee.pyw")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

out = os.path.join(tempfile.gettempdir(), "apksee_lnk_test.lnk")
if os.path.exists(out):
    os.remove(out)

target = r"C:\Windows\System32\notepad.exe"
ok = m._make_lnk(out, target, r"C:\Windows", target, "测试快捷方式")
print("_make_lnk ->", ok)

if os.path.isfile(out):
    with open(out, "rb") as f:
        head = f.read(4)
    print("size =", os.path.getsize(out), "magic =", head.hex())
else:
    print("!! 没有生成文件")
    sys.exit(1)

ps = ("$s=New-Object -ComObject WScript.Shell;"
      "$l=$s.CreateShortcut('%s');"
      "Write-Output ('TARGET=' + $l.TargetPath);"
      "Write-Output ('WORKDIR=' + $l.WorkingDirectory);"
      "Write-Output ('DESC=' + $l.Description)" % out)
r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                   capture_output=True)
out_s = (r.stdout or b"").decode("mbcs", "replace")
err_s = (r.stderr or b"").decode("mbcs", "replace")
print(out_s.strip())
if err_s.strip():
    print("PS stderr:", err_s.strip()[:300])

print("---- 顺带检查两个纯函数 ----")
print("_resolve_dst('D:\\\\Program Files')      ->", m._resolve_dst(r"D:\Program Files"))
print("_resolve_dst('E:\\\\Tools\\\\APK-INFO-VIEWER') ->", m._resolve_dst(r"E:\Tools\APK-INFO-VIEWER"))
print("_shortcut_paths() ->", m._shortcut_paths())
