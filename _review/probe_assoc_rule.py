# -*- coding: utf-8 -*-
"""实验: Windows 文件关联到底按"最后一段扩展名"还是"复合扩展名"匹配。

用真实存在的文件 + AssocQueryString(flags=0) 查询, 结果即 Explorer 双击时用的关联。
只在 HKCU 下临时写键, finally 全删, 文件也全删, 可回滚。
"""
import ctypes
import os
import tempfile
import winreg
from ctypes import wintypes

sl = ctypes.windll.shlwapi
sl.AssocQueryStringW.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
                                 wintypes.LPCWSTR, wintypes.LPWSTR,
                                 ctypes.POINTER(wintypes.DWORD)]
sl.AssocQueryStringW.restype = ctypes.c_long
ASSOCSTR_COMMAND = 1


def setk(path, val):
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, path)
    k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_WRITE)
    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, val)
    winreg.CloseKey(k)


def query(s):
    n = wintypes.DWORD(1024)
    b = ctypes.create_unicode_buffer(1024)
    hr = sl.AssocQueryStringW(0, ASSOCSTR_COMMAND, s, None, b, ctypes.byref(n))
    return b.value if hr == 0 else "(no assoc)"


BASE = r"Software\Classes"
KEYS = [
    BASE + r"\.apk.1", BASE + r"\.1", BASE + r"\.apk",
    BASE + r"\TestProg.apk1", BASE + r"\TestProg.apk1\shell",
    BASE + r"\TestProg.apk1\shell\open", BASE + r"\TestProg.apk1\shell\open\command",
    BASE + r"\TestProg.one", BASE + r"\TestProg.one\shell",
    BASE + r"\TestProg.one\shell\open", BASE + r"\TestProg.one\shell\open\command",
    BASE + r"\TestProg.apk", BASE + r"\TestProg.apk\shell",
    BASE + r"\TestProg.apk\shell\open", BASE + r"\TestProg.apk\shell\open\command",
]
tmp = tempfile.mkdtemp(prefix="apksee-assoc-probe-")
names = ["x.apk", "x.apk.1", "x.apk(3).1", "x.apk.1.1", "x.apk.0",
         "x.apk(1)(1).1", "x.prt.1", "x.apk.1(3).1", "x.apk.1.1.1"]
paths = []
try:
    setk(BASE + r"\.apk.1", "TestProg.apk1")
    setk(BASE + r"\.1", "TestProg.one")
    setk(BASE + r"\.apk", "TestProg.apk")
    setk(BASE + r"\TestProg.apk1\shell\open\command", '"C:\\marker-COMPOUND.exe" "%1"')
    setk(BASE + r"\TestProg.one\shell\open\command", '"C:\\marker-DOT1.exe" "%1"')
    setk(BASE + r"\TestProg.apk\shell\open\command", '"C:\\marker-APK.exe" "%1"')

    for name in names:
        p = os.path.join(tmp, name)
        with open(p, "wb") as f:
            f.write(b"x")
        paths.append(p)

    print("=== 查询真实文件的关联命令 ===")
    for p in paths:
        print("%-22s -> %s" % (os.path.basename(p), query(p)))
finally:
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass
    try:
        os.rmdir(tmp)
    except OSError:
        pass
    for k in reversed(KEYS):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)
        except OSError:
            pass
    print("cleaned")
