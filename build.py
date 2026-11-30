# -*- coding: utf-8 -*-
"""三阶段构建 —— 同时产出安装版和绿色版。

  --onefile 的产物本身就是"自解压包", 里面没有一个"裸的" exe; 直接拿它当
  安装后的主程序, 每次启动仍要往 %TEMP% 解 41MB。所以先构一个目录版(payload)。

  阶段 1  pyinstaller --onedir   -> _payload/APK-INFO-VIEWER/{exe, _internal}
  阶段 2  pyinstaller --onefile  -> dist/APK-INFO-VIEWER-<版本>-Setup.exe  ← 安装版(单 exe)
  阶段 3  复制 payload + portable.txt -> dist/APK-INFO-VIEWER-<版本>-绿色版.zip

用法:
  python build.py              # 三阶段全做
  python build.py payload      # 只做阶段 1
  python build.py setup        # 只做阶段 2
  python build.py portable     # 只做阶段 3(复用已有 payload)

要用装了 PyInstaller 的 Python 3.12 跑。
"""
import os
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_ICON = os.path.join(ROOT, "ApkSee", "assets", "app.ico")
ASSETS = os.path.join(ROOT, "ApkSee", "assets")
ENTRY = os.path.join(ROOT, "ApkSee", "apksee.pyw")

PAYLOAD_DIST = os.path.join(ROOT, "_payload")
PAYLOAD_TREE = os.path.join(PAYLOAD_DIST, "APK-INFO-VIEWER")
FINAL_DIST = os.path.join(ROOT, "dist")
PORTABLE_TREE = os.path.join(FINAL_DIST, "APK-INFO-VIEWER-绿色版")
OLD_ROOT = r"F:\WorkSpace\apksee-old-builds"


def move_aside(path):
    """把上一次的产物挪到项目外留档, 不要 rmtree。

    1000+ 个文件的批量删除会被沙箱的 bulk guard 拦住并超时; 而 os.rename
    只是改目录项, 不受影响。旧产物留在 apksee-old-builds/, 用户可在资源管理器里删。
    """
    if not os.path.isdir(path):
        return
    os.makedirs(OLD_ROOT, exist_ok=True)
    dest = os.path.join(OLD_ROOT, os.path.basename(path) + "_" + time.strftime("%Y%m%d-%H%M%S"))
    os.rename(path, dest)
    print("  旧产物已移至 %s" % dest)

COMMON = [
    "--noconfirm", "--windowed",
    "--icon", APP_ICON,
    "--add-data", ASSETS + ";assets",
    "--exclude-module", "numpy", "--exclude-module", "yaml",
]


def version():
    p = os.path.join(ROOT, "ApkSee", "version.txt")
    try:
        with open(p, encoding="utf-8") as f:
            return f.readline().strip().split()[-1]
    except (OSError, IndexError):
        return "0.0.0"


def run(args):
    print("\n$ " + " ".join(args))
    t0 = time.time()
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode != 0:
        sys.exit("构建失败, 退出码 %d" % r.returncode)
    print("  ok  %.1fs" % (time.time() - t0))


def build_payload():
    move_aside(PAYLOAD_TREE)
    run([sys.executable, "-m", "PyInstaller"] + COMMON + [
        "--onedir", "--name", "APK-INFO-VIEWER",
        "--distpath", PAYLOAD_DIST, "--workpath", os.path.join(ROOT, "build"),
        ENTRY,
    ])
    n = sum(len(f) for _, _, f in os.walk(PAYLOAD_TREE))
    print("  payload: %d 个文件" % n)
    if not os.path.isdir(os.path.join(PAYLOAD_TREE, "_internal")):
        sys.exit("payload 里没有 _internal, 布局不对")


def build_setup():
    if not os.path.isdir(os.path.join(PAYLOAD_TREE, "_internal")):
        sys.exit("先跑一次 `python build.py payload`")
    name = "APK-INFO-VIEWER-%s-Setup" % version()
    run([sys.executable, "-m", "PyInstaller"] + COMMON + [
        "--onefile", "--name", name,
        "--add-data", PAYLOAD_TREE + ";payload",
        "--distpath", FINAL_DIST, "--workpath", os.path.join(ROOT, "build_setup"),
        ENTRY,
    ])
    exe = os.path.join(FINAL_DIST, name + ".exe")
    print("\n安装版: %s  (%.1f MB)" % (exe, os.path.getsize(exe) / 1048576.0))


PORTABLE_NOTE = """这是一个标记文件, 请不要删除。

有它存在时, APK INFO VIEWER 会以「绿色免安装模式」运行:
  - 不写注册表、不建桌面/开始菜单快捷方式
  - 不弹安装界面, 双击 APK-INFO-VIEWER.exe 直接进主界面
  - 可以把 apk 拖到 exe 上打开, 也可以带参数: APK-INFO-VIEWER.exe xxx.apk
  - 也可以把 apk 直接拖到已打开的窗口里, 和点「打开 APK」一样
删掉它则回到安装版行为(双击就弹安装界面)。

想要 apk 双击关联和右键菜单, 运行同目录下的「添加注册表.bat」;
不想用了运行「卸载注册表.bat」, 两个脚本都只动 HKCU, 不需要管理员权限。
"""


# 注册表脚本用 GBK 落盘: 中文菜单名在默认代码页 936 的 cmd 里才不会乱码。
REG_ADD_BAT = """@echo off
chcp 936 >nul
setlocal
set "EXE=%~dp0APK-INFO-VIEWER.exe"
if not exist "%EXE%" (
  echo 找不到主程序: %EXE%
  pause
  exit /b 1
)
echo 正在登记 APK INFO VIEWER 2.0.0 的文件关联...
set "OLD="
for /f "tokens=2,*" %%A in ('reg query "HKCU\\Software\\Classes\\.apk" /ve 2^>nul') do set "OLD=%%B"
reg add "HKCU\\Software\\ApkSeePortableBackup" /v ApkDefault /d "%OLD%" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk" /ve /d "APK INFO VIEWER" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk\\DefaultIcon" /ve /d "\\"%EXE%\\",0" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk\\shell\\open" /ve /d "查看 APK 信息 (APK Info Viewer)" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk\\shell\\open\\command" /ve /d "\\"%EXE%\\" \\"%%1\\"" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk\\shell\\RenameApp" /ve /d "一键改名 (APK Info Viewer)" /f >nul
reg add "HKCU\\Software\\Classes\\ApkSee.apk\\shell\\RenameApp\\command" /ve /d "\\"%EXE%\\" --rename \\"%%1\\"" /f >nul
for %%E in (apk 1 2 3 4 5 6 7 8 9) do (
  reg add "HKCU\\Software\\Classes\\.%%E" /ve /d "ApkSee.apk" /f >nul
  reg add "HKCU\\Software\\Classes\\.%%E\\DefaultIcon" /ve /d "\\"%EXE%\\",0" /f >nul
  reg add "HKCU\\Software\\Classes\\.%%E\\OpenWithProgids" /v ApkSee.apk /d "" /f >nul
)
echo 完成。双击 apk 会用本程序打开；右键 apk 第二项可一键改名。
pause
"""

REG_DEL_BAT = """@echo off
chcp 936 >nul
setlocal EnableDelayedExpansion
echo 正在撤销 APK INFO VIEWER 的文件关联...
set "OLD="
for /f "tokens=2,*" %%A in ('reg query "HKCU\\Software\\ApkSeePortableBackup" /v ApkDefault 2^>nul') do set "OLD=%%B"
reg delete "HKCU\\Software\\Classes\\ApkSee.apk" /f >nul 2>&1
for %%E in (apk 1 2 3 4 5 6 7 8 9) do (
  reg delete "HKCU\\Software\\Classes\\.%%E\\OpenWithProgids" /v ApkSee.apk /f >nul 2>&1
  reg delete "HKCU\\Software\\Classes\\.%%E\\DefaultIcon" /f >nul 2>&1
  if defined OLD (
    reg add "HKCU\\Software\\Classes\\.%%E" /ve /d "!OLD!" /f >nul 2>&1
  ) else (
    reg delete "HKCU\\Software\\Classes\\.%%E" /ve /f >nul 2>&1
  )
)
reg delete "HKCU\\Software\\ApkSeePortableBackup" /f >nul 2>&1
echo 完成。文件关联和右键菜单已撤销，绿色版本身未删除。
pause
"""


def build_portable():
    if not os.path.isdir(os.path.join(PAYLOAD_TREE, "_internal")):
        sys.exit("先跑一次 `python build.py payload`")
    os.makedirs(FINAL_DIST, exist_ok=True)
    move_aside(PORTABLE_TREE)

    target = os.path.join(PORTABLE_TREE, "APK-INFO-VIEWER")
    t0 = time.time()
    shutil.copytree(PAYLOAD_TREE, target)
    with open(os.path.join(target, "portable.txt"), "w", encoding="utf-8") as f:
        f.write(PORTABLE_NOTE)
    for name, text in (("添加注册表.bat", REG_ADD_BAT), ("卸载注册表.bat", REG_DEL_BAT)):
        with open(os.path.join(target, name), "w", encoding="gbk", newline="\r\n") as f:
            f.write(text)
    print("\n  绿色版目录: %s  (%.1fs)" % (target, time.time() - t0))

    zip_path = os.path.join(FINAL_DIST, "APK-INFO-VIEWER-%s-绿色版.zip" % version())
    if os.path.isfile(zip_path):
        os.remove(zip_path)
    n = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dirpath, _dirnames, filenames in os.walk(PORTABLE_TREE):
            for fn in filenames:
                full = os.path.join(dirpath, fn)
                z.write(full, os.path.relpath(full, PORTABLE_TREE).replace("\\", "/"))
                n += 1
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
    if bad:
        sys.exit("绿色版 zip 校验失败: " + str(bad))
    print("  绿色版 zip : %s" % zip_path)
    print("             %d 个文件, %.1f MB, 完整性 OK"
          % (n, os.path.getsize(zip_path) / 1048576.0))


if __name__ == "__main__":
    what = (sys.argv[1] if len(sys.argv) > 1 else "all").lower()
    if what in ("all", "payload"):
        build_payload()
    if what in ("all", "setup"):
        build_setup()
    if what in ("all", "portable"):
        build_portable()
