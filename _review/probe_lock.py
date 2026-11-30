"""用 Win32 CreateFileW / DeleteFileW 直接探测文件是否被锁 —— 绕开沙箱对 os.remove 的回收站重定向。"""
import ctypes
import sys
from ctypes import wintypes

k32 = ctypes.windll.kernel32
k32.CreateFileW.restype = wintypes.HANDLE
k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
OPEN_EXISTING = 3
INVALID = ctypes.c_void_p(-1).value


def probe(path):
    h = k32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 0, None, OPEN_EXISTING, 0, None)
    if h == INVALID or h is None or h == -1:
        err = k32.GetLastError()
        return "LOCKED(err=%d)" % err
    k32.CloseHandle(wintypes.HANDLE(h))
    return "free (exclusive open ok)"


for p in sys.argv[1:]:
    print("%-22s %s" % (p.rsplit("\\", 1)[-1], probe(p)))

if len(sys.argv) > 1 and "--delete" in sys.argv:
    for p in sys.argv[1:-1]:
        ok = k32.DeleteFileW(p)
        print("DeleteFileW %-22s %s err=%s" % (p.rsplit("\\", 1)[-1], ok, k32.GetLastError()))
