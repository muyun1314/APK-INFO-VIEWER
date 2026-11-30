"""读回 .lnk 的目标 / 工作目录 / 图标, 并核对卸载注册项。"""
import ctypes
import os
import winreg
from ctypes import wintypes

CLS = "{00021401-0000-0000-C000-000000000046}"


class GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort),
                ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]


def g(d1, last):
    x = GUID()
    x.d1, x.d2, x.d3 = d1, 0, 0
    for i in range(8):
        x.d4[i] = 0
    x.d4[0], x.d4[7] = 0xC0, last
    return x


CLSID = g(0x00021401, 0x46)
IID_SL = g(0x000214F9, 0x46)
IID_PF = g(0x0000010B, 0x46)


def vt(ptr, idx, *args):
    tbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *args)(tbl[idx])


def read_lnk(path):
    ole = ctypes.windll.ole32
    ole.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, ctypes.c_ulong,
                                     ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    ole.CoCreateInstance.restype = ctypes.HRESULT
    ole.CoInitialize(None)
    p = ctypes.c_void_p()
    ole.CoCreateInstance(ctypes.byref(CLSID), None, 1, ctypes.byref(IID_SL), ctypes.byref(p))
    pf = ctypes.c_void_p()
    vt(p, 0, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
        p, ctypes.byref(IID_PF), ctypes.byref(pf))
    vt(pf, 5, ctypes.c_wchar_p, ctypes.c_ulong)(pf, path, 0)      # IPersistFile::Load
    buf = ctypes.create_unicode_buffer(520)
    vt(p, 3, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong)(
        p, buf, 520, None, 0)                                     # GetPath
    wd = ctypes.create_unicode_buffer(520)
    vt(p, 8, ctypes.c_wchar_p, ctypes.c_int)(p, wd, 520)          # GetWorkingDirectory
    ib = ctypes.create_unicode_buffer(520)
    ii = ctypes.c_int()
    vt(p, 16, ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int))(
        p, ib, 520, ctypes.byref(ii))                             # GetIconLocation
    return buf.value, wd.value, "%s,%d" % (ib.value, ii.value)


for lnk in [os.path.join(os.environ["USERPROFILE"], "Desktop", "APK INFO VIEWER.lnk"),
            os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu",
                         "Programs", "APK INFO VIEWER.lnk")]:
    if os.path.isfile(lnk):
        t, w, i = read_lnk(lnk)
        print("LNK:", os.path.basename(os.path.dirname(lnk)) + "\\" + os.path.basename(lnk))
        print("  target =", t)
        print("  workdir=", w)
        print("  icon   =", i)
    else:
        print("缺失:", lnk)

print("\n--- 卸载注册项 ---")
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Uninstall\APK-INFO-VIEWER") as k:
        for n in ("DisplayName", "DisplayVersion", "InstallLocation", "EstimatedSize",
                  "UninstallString", "QuietUninstallString", "NoModify", "NoRepair"):
            try:
                print("  %-20s %r" % (n, winreg.QueryValueEx(k, n)[0]))
            except OSError:
                print("  %-20s <缺>" % n)
except OSError:
    print("  卸载项不存在")
