# -*- coding: utf-8 -*-
"""剪贴板: 复制后立即写入系统剪贴板, 进程退出后仍能粘贴。

背景: 原先用 Tk 的 clipboard_clear() + clipboard_append(), Tk 在 Windows 上是
延迟渲染 —— 先清空, 等主循环空闲才真正 SetClipboardData。复制完马上关窗口
(或进程已退出)时, 剪贴板会变空/粘不出来。现在改为直接调 Win32 API。
运行: python tests/test_clipboard.py
"""
import ctypes
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import time
from ctypes import wintypes

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")

FAILS = []


def check(cond, msg, detail=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(msg)


if sys.platform == "win32":
    _u = ctypes.windll.user32
    _k = ctypes.windll.kernel32
    _k.GlobalAlloc.restype = ctypes.c_void_p
    _k.GlobalLock.restype = ctypes.c_void_p
    _k.GlobalLock.argtypes = [ctypes.c_void_p]
    _k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    _u.GetClipboardData.restype = ctypes.c_void_p
    _u.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    _u.SetClipboardData.restype = ctypes.c_void_p


def read_clip():
    for _ in range(20):
        if _u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return None
    try:
        if not _u.IsClipboardFormatAvailable(13):
            return None
        h = _u.GetClipboardData(13)
        if not h:
            return None
        p = _k.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            _k.GlobalUnlock(h)
    finally:
        _u.CloseClipboard()


def write_clip(text):
    data = (text + "\0").encode("utf-16-le")
    h = _k.GlobalAlloc(0x0002, len(data))
    p = _k.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    _k.GlobalUnlock(h)
    _u.OpenClipboard(None)
    _u.EmptyClipboard()
    _u.SetClipboardData(13, h)
    _u.CloseClipboard()


CHILD = r'''
import importlib.machinery, importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
src = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("apksee_c", src)
spec = importlib.util.spec_from_loader("apksee_c", loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
ok = m._clipboard_set("剪贴板持久化测试\n第二行 abc-123")
print("set ok:", ok)
sys.exit(0)
'''


def main():
    if sys.platform != "win32":
        print("  [skip] 非 Windows")
        return 0
    saved = read_clip()
    payload = "剪贴板持久化测试\n第二行 abc-123"
    print("== 1. 写入后立刻退出进程, 剪贴板内容仍在 ==")
    write_clip("SENTINEL-BEFORE")
    r = subprocess.run([sys.executable, "-c", CHILD, SRC], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    check("set ok: True" in (r.stdout or ""), "子进程用 _clipboard_set 写入成功",
          (r.stdout or "").strip() + " " + (r.stderr or "")[-200:])
    check(r.returncode == 0, "子进程正常退出(期间未调用 Tk update)", r.returncode)
    got = read_clip()
    check(got == payload, "进程退出后仍能从系统剪贴板读回全文(含中文/换行)", repr(got))
    print("\n== 2. 连写两次, 后一次覆盖前一次 ==")
    write_clip("first-value")
    r = subprocess.run([sys.executable, "-c", CHILD.replace("剪贴板持久化测试\\n第二行 abc-123", "second-value"), SRC],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    got = read_clip()
    check(got == "second-value", "覆盖生效且退出后仍保留", repr(got))
    if saved is not None:
        try:
            write_clip(saved)
        except Exception:
            pass
    print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())