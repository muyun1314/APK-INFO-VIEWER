# -*- coding: utf-8 -*-
"""2.0.3 智能分发关联测试。

覆盖:
  1. 用户列出的 apk 重命名格式全部匹配
  2. .prt.1 / .stp.1 等非 APK 不匹配
  3. 内容不是 ZIP 时不放行
  4. 注册时 .apk -> ApkSee.apk, .0~.9 -> ApkSee.dispatch, .prt 不被碰
  5. 卸载时把原来的默认程序还原回去
  6. 分发器遇到非 APK 时转发给原程序, 而不是打开查看器
  7. 绿色版注册/卸载脚本调用的是同一套逻辑

所有注册表读写都用内存字典模拟, 绝不碰真实注册表。
"""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile

ENTRY = r"F:\WorkSpace\apksee\ApkSee\apksee.pyw"
SAMPLE = r"F:\WorkSpace\apksee\samples\newpipe.apk"

loader = importlib.machinery.SourceFileLoader("apksee_assoc_mod", ENTRY)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

failures = []


def check(label, got, want):
    if got != want:
        failures.append("%s: got=%r want=%r" % (label, got, want))


# ---------- 1/2. 文件名规则 ----------
POSITIVE = [
    "base.apk",
    "base.apk.1",
    "base.apk(1).1",
    "base.apk.1.1",
    "base.apk.0",
    "base.apk(3).1",
    "base.apk(15).1",
    "base.apk.1(3).1",
    "base.apk.1.1.1",
    "base.apk(1)(1).1",
    "MT2.26.11.apk",
    "新.apk(2).9",
]
NEGATIVE = [
    "model.prt.1",
    "model.stp.1",
    "photo.png.1",
    "base.apk.txt",
    "base.txt.1",
    "snapshot.1",
    "note.1",
    "base.apk(1).TXT",
    "x.sapk.1",
]
for name in POSITIVE:
    check("name+ " + name, m._apk_like_name(os.path.join(r"C:\tmp", name)), True)
for name in NEGATIVE:
    check("name- " + name, m._apk_like_name(os.path.join(r"C:\tmp", name)), False)

# ---------- 3. 内容嗅探 ----------
check("sample magic", m._looks_like_apk(SAMPLE), True)
tmpdir = tempfile.mkdtemp(prefix="apksee-assoc-")
fake = os.path.join(tmpdir, "fake.apk.1")
with open(fake, "wb") as f:
    f.write(b"PRC\x00not a zip")
check("fake magic", m._looks_like_apk(fake), False)
check("combo fake", m._is_dispatchable_apk(fake), False)
check("combo real", m._is_dispatchable_apk(SAMPLE), True)

# ---------- 4/5. 注册表模拟 ----------
reg = {}


def fake_get(sub, name="", default=None):
    return reg.get((sub.lower(), name.lower()), default)


def fake_set(sub, name, value):
    reg[(sub.lower(), name.lower())] = value


def fake_del(sub, name=""):
    reg.pop((sub.lower(), name.lower()), None)


def fake_exists(sub):
    return any(k[0] == sub.lower() for k in reg)


def fake_del_tree(sub):
    prefix = sub.lower() + "\\"
    for k in list(reg):
        if k[0] == sub.lower() or k[0].startswith(prefix):
            del reg[k]


m._reg_get = fake_get
m._reg_set = fake_set
m._reg_del_value = fake_del
m._reg_key_exists = fake_exists
m._reg_del_tree = fake_del_tree
m._refresh_shell = lambda: None
m._is_portable = lambda: False

# 用户机器上原本的样子: .apk 有旧 ProgID, .1 指向 Creo, .prt 也有自己的东西
fake_set(r"Software\Classes\.apk", "", "Old.Apk.Handler")
fake_set(r"Software\Classes\.1", "", "PTC.Creo.Prt")
fake_set(r"Software\Classes\.0", "", "Some.Viewer")
fake_set(r"Software\Classes\.9", "", "")

m._write_assoc(r"D:\Program Files\APK-INFO-VIEWER")

check("apk progid", fake_get(r"Software\Classes\.apk"), m.PROGID)
check("one progid", fake_get(r"Software\Classes\.1"), m.PROGID_DISPATCH)
check("zero progid", fake_get(r"Software\Classes\.0"), m.PROGID_DISPATCH)
check("nine progid", fake_get(r"Software\Classes\.9"), m.PROGID_DISPATCH)
check("backup apk", fake_get(m._BACKUPKEY, "apk"), "Old.Apk.Handler")
check("backup 1", fake_get(m._BACKUPKEY, "1"), "PTC.Creo.Prt")
check("backup 0", fake_get(m._BACKUPKEY, "0"), "Some.Viewer")
check("dispatch command", fake_get(r"Software\Classes\%s\shell\open\command" % m.PROGID_DISPATCH),
      '"D:\\Program Files\\APK-INFO-VIEWER\\APK-INFO-VIEWER.exe" --dispatch "%1"')
check("prt untouched", fake_get(r"Software\Classes\.prt"), None)

m._uninstall_registry()
check("restore apk", fake_get(r"Software\Classes\.apk"), "Old.Apk.Handler")
check("restore 1", fake_get(r"Software\Classes\.1"), "PTC.Creo.Prt")
check("restore 0", fake_get(r"Software\Classes\.0"), "Some.Viewer")
check("dispatch removed", fake_exists(r"Software\Classes\%s" % m.PROGID_DISPATCH), False)
check("progid removed", fake_exists(r"Software\Classes\%s" % m.PROGID), False)

# ---------- 6. 分发转发 ----------
# 复原一份 .1 注册状态, 再看非 APK 是否被转给原程序
reg.clear()
fake_set(r"Software\Classes\.1", "", "PTC.Creo.Prt")
fake_set(m._BACKUPKEY, "1", "PTC.Creo.Prt")
m._assoc_command = lambda progid, verb="open": '"C:\\Creo\\creo.exe" "%1" %*'
launched = []
m.subprocess.Popen = lambda cmd: launched.append(cmd)

obj = os.path.join(tmpdir, "model.prt.1")
with open(obj, "wb") as f:
    f.write(b"PRC\x00creo file")
check("dispatch is apk?", m._is_dispatchable_apk(obj), False)
check("ext chain", m._ext_chain(obj), [".prt.1", ".1"])
m._forward_to_original(obj)
check("forwarded count", len(launched), 1)
check("forwarded to creo", "creo.exe" in launched[0].lower(), True)
check("not to viewer", "apk-info-viewer" in launched[0].lower(), False)
check("path substituted", obj in launched[0], True)

# ---------- 7. 绿色版备份键隔离 ----------
reg.clear()
m._is_portable = lambda: True
check("portable backup key", m._assoc_backup_key(), m._PORTABLE_BACKUPKEY)
m._write_assoc(r"D:\green", portable=True)
check("portable backup", fake_get(m._PORTABLE_BACKUPKEY, "1"), None)
check("portable progid", fake_get(r"Software\Classes\.1"), m.PROGID_DISPATCH)
check("portable no uninstall key", fake_get(m._UNINST_KEY, "DisplayName"), None)
m._uninstall_registry(portable=True)
check("portable dispatch gone", fake_exists(r"Software\Classes\%s" % m.PROGID_DISPATCH), False)
check("portable settings kept", fake_exists(m._SETTINGS), False)

if failures:
    print("FAILED %d:" % len(failures))
    for line in failures:
        print("  - " + line)
    sys.exit(1)
print("OK: association dispatch tests passed")
