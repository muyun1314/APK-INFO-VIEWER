# -*- coding: utf-8 -*-
"""覆盖安装卸载旧版逻辑: 分别模拟 1.9.9 / 2.0.0 两种旧清单。

不碰真实注册表: 把注册表读写全部替换成空实现, 只验证文件层面的精确卸载与安全保留。
"""
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile

ENTRY = r"F:\WorkSpace\apksee\ApkSee\apksee.pyw"

loader = importlib.machinery.SourceFileLoader("apksee_mod", ENTRY)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

m._uninstall_registry = lambda: None
m._write_assoc = lambda dst: None
m._make_shortcuts = lambda dst: []
m._refresh_shell = lambda: None
# 关键: 不能让探针读到真实注册表的 InstallPath, 否则会把用户机器上真实装的旧版
# 也当成"另一个待清理目录"删掉(已经踩过一次, 必须隔离)。
m._reg_get = lambda key, name, default=None: default
m._reg_set = lambda *a, **k: None
m._reg_set_dword = lambda *a, **k: None
m._reg_del_value = lambda *a, **k: None
m._reg_del_tree = lambda *a, **k: None
m._reg_key_exists = lambda *a, **k: False


def run_case(old_ver):
    base = tempfile.mkdtemp(prefix="apksee-upgrade-")
    src = os.path.join(base, "src")
    os.makedirs(src)
    new_exe = os.path.join(src, "APK-INFO-VIEWER.exe")
    new_dll = os.path.join(src, "_internal")
    os.makedirs(new_dll)
    with open(new_exe, "wb") as f:
        f.write(b"NEW-EXE")
    with open(os.path.join(new_dll, "python.dll"), "wb") as f:
        f.write(b"NEW-DLL")
    m._bundle_files = lambda: [("APK-INFO-VIEWER.exe", new_exe),
                               (os.path.join("_internal", "python.dll"),
                                os.path.join(new_dll, "python.dll"))]

    dst = os.path.join(base, "APK-INFO-VIEWER")
    os.makedirs(os.path.join(dst, "_internal", "PIL"))
    old = {
        "APK-INFO-VIEWER.exe": b"OLD-EXE",
        os.path.join("_internal", "python.dll"): b"OLD-DLL",
        os.path.join("_internal", "PIL", "old.pyd"): b"OLD-PYD",
        "uninstall.exe": b"OLD-UNINST",
    }
    for rel, data in old.items():
        with open(os.path.join(dst, rel), "wb") as f:
            f.write(data)
    foreign = {"我的笔记.txt": b"USER", os.path.join("_internal", "我的文件.txt"): b"USER2"}
    for rel, data in foreign.items():
        with open(os.path.join(dst, rel), "wb") as f:
            f.write(data)
    with open(os.path.join(dst, "install.info"), "w", encoding="utf-8") as f:
        f.write("path=" + dst + "\nversion=" + old_ver + "\n")
        f.write(m._MANIFEST_SEP + "\n")
        for rel in list(old) + ["install.info"]:
            f.write(rel.replace("/", "\\") + "\n")

    ok, msg = m.install_to(dst)
    print("[%s] install_to: %s" % (old_ver, ok))
    assert ok, msg

    checks = []
    # 这几个路径新版也会写, 所以验证的是"旧内容被覆盖"而不是"路径消失"
    replaced = {"APK-INFO-VIEWER.exe", os.path.join("_internal", "python.dll"), "uninstall.exe"}
    for rel in old:
        p = os.path.join(dst, rel)
        if rel not in replaced:
            checks.append(("旧文件已清除: " + rel, not os.path.exists(p)))
    for rel in foreign:
        p = os.path.join(dst, rel)
        checks.append(("外来文件保留: " + rel, os.path.isfile(p)))
        if os.path.isfile(p):
            with open(p, "rb") as f:
                checks.append(("外来文件内容未变: " + rel, f.read() == foreign[rel]))
    checks.append(("新版 exe 已铺好", os.path.isfile(os.path.join(dst, "APK-INFO-VIEWER.exe"))))
    with open(os.path.join(dst, "APK-INFO-VIEWER.exe"), "rb") as f:
        checks.append(("新版 exe 内容是新的", f.read() == b"NEW-EXE"))
    checks.append(("新版清单已写入", os.path.isfile(os.path.join(dst, "install.info"))))
    with open(os.path.join(dst, "install.info"), encoding="utf-8") as f:
        manifest = f.read()
    checks.append(("清单记录版本 2.0.4", "version=2.0.4" in manifest))
    checks.append(("清单没把外来文件算进去", "我的笔记.txt" not in manifest))
    shutil.rmtree(base, ignore_errors=True)
    return checks


def main():
    bad = []
    for old_ver in ("1.9.9", "2.0.0"):
        checks = run_case(old_ver)
        for name, good in checks:
            print(("  PASS " if good else "  FAIL ") + "[%s] %s" % (old_ver, name))
        bad += ["%s: %s" % (old_ver, n) for n, g in checks if not g]

    # 默认安装路径应自动沿用旧版登记的位置
    fake_old = os.path.join(tempfile.gettempdir(), "apksee-fake-old-install", "APK-INFO-VIEWER")
    os.makedirs(fake_old, exist_ok=True)
    with open(os.path.join(fake_old, "APK-INFO-VIEWER.exe"), "wb") as f:
        f.write(b"OLD")
    m._reg_get = lambda key, name, default=None: (
        fake_old if name == "InstallPath" else default)
    checks = [("默认路径自动沿用旧版位置", m._default_install_dir() == fake_old),
              ("旧版位置识别", m._detected_old_install() == fake_old)]
    for name, good in checks:
        print(("  PASS " if good else "  FAIL ") + name)
    bad += [n for n, g in checks if not g]

    print("RESULT:", "PASS" if not bad else "FAIL (%d)" % len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
