# -*- coding: utf-8 -*-
"""APK INFO VIEWER - Windows 桌面 APK 信息查看器。

只读元数据, 不安装不运行 APK。支持 .apk 与被重命名的衍生格式
（app.apk.1 / xxx.apk(3).1 / base.apk / 任意 APK 内容文件）, 并提供:
导出图标(统一 PNG)、一键改回 .apk 扩展名、一键重命名为应用名(优先中文)。

主题: 跟随 Windows 深浅色模式 — 浅色=米色暖调, 深色=深空蓝科技调。
"""
import base64
import copy
import ctypes
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apkparse import ApkReader
from apkparse.reader import ApkInfo
from apkparse.reader import human_size
from apkparse.reader import split_line
from apkparse.worker import parse_full, _syspath_init

def _res_base():
    _b = getattr(sys, "_MEIPASS", None)
    return _b if _b else os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = _res_base()

def _idx_file():
    return os.path.join(tempfile.gettempdir(), "apkinfoviewer_instances.json")
def _norm(p):
    try:
        return os.path.normcase(os.path.abspath(p))
    except Exception:
        return p
def _idx_read():
    try:
        with io.open(_idx_file(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}
def _idx_write(d):
    """原子写: 先写临时文件再 os.replace, 两个实例同时登记时不会写坏 JSON。"""
    p = _idx_file()
    try:
        tmp = "%s.%d.tmp" % (p, os.getpid())
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, p)
        return
    except Exception:
        pass
    try:
        with io.open(p, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass
APP_VER   = "2.1.20"
APP_NAME  = "APK INFO VIEWER"
APP_TITLE = APP_NAME + " " + APP_VER     # 标题栏带版本号

# ---------- 检查更新 ----------
# 下载页是蓝奏云的「带密码文件夹」。没有自己的服务器, 就直接读这个文件夹的
# 文件列表, 从文件名里找出最新版本号(APK-INFO-VIEWER-<ver>-Setup.exe)。
UPDATE_URL = "https://sharer.lanzouv.com/b02k7g4pqh"
UPDATE_PWD = "h1uz"
UPDATE_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
UPDATE_NAME_RE = re.compile(r"APK-INFO-VIEWER-(\d+(?:\.\d+)+)", re.I)
_UPDATE_CACHE = {"ts": 0.0, "latest": "", "error": ""}


def _ver_key(v):
    """'2.1.13' -> (2,1,13,0), 用于比较大小(不是字符串比较)。"""
    out = []
    for part in str(v or "").split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    while len(out) < 4:
        out.append(0)
    return tuple(out[:4])


def _ver_newer(a, b):
    return _ver_key(a) > _ver_key(b)


def _lanzou_latest(timeout=8):
    """读蓝奏云文件夹列表, 返回 (最新版本号, 错误说明, 最新安装包的直链页面)。

    文件页本身是公开的(即使文件夹设了密码), 所以"前往下载"直接打开
    https://<host>/<文件id> 就行 —— 用户不用再手输提取码。"""
    import urllib.parse
    import urllib.request

    def fetch(url, data=None, referer=None):
        headers = {"User-Agent": UPDATE_UA}
        if referer:
            headers["Referer"] = referer
            headers["X-Requested-With"] = "XMLHttpRequest"
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")

    html = fetch(UPDATE_URL)
    fid = re.search(r"'fid'\s*:\s*(\d+)", html)
    uid = re.search(r"'uid'\s*:\s*'?(\d+)", html)
    puid = re.search(r"'puid'\s*:\s*'([^']+)'", html)
    file_id = re.search(r"filemoreajax\.php\?file=(\d+)", html)
    tv = re.search(r"var\s+\w+\s*=\s*'(\d{6,})'", html)
    kv = re.search(r"var\s+\w+\s*=\s*'([0-9a-fA-F]{24,})'", html)
    if not (fid and uid and puid and file_id and tv and kv):
        return "", "分享页结构变了，暂时无法检查更新", ""
    pages = 1
    pm = re.search(r"pgs\s*=\s*(\d+)", html)
    if pm:
        try:
            pages = max(1, min(5, int(pm.group(1))))
        except ValueError:
            pages = 1
    host = urllib.parse.urlsplit(UPDATE_URL).netloc
    endpoint = "https://%s/filemoreajax.php?file=%s" % (host, file_id.group(1))
    files = []
    for pg in range(1, pages + 1):
        data = urllib.parse.urlencode({
            "lx": 2, "fid": fid.group(1), "uid": uid.group(1), "puid": puid.group(1),
            "pg": pg, "rep": 0, "t": tv.group(1), "k": kv.group(1),
            "up": 1, "ls": 1, "pwd": UPDATE_PWD,
        }).encode()
        raw = fetch(endpoint, data=data, referer=UPDATE_URL)
        try:
            payload = json.loads(raw)
        except Exception:
            return "", "下载页返回的内容无法识别", ""
        if str(payload.get("zt")) != "1":
            return "", "提取码错误或分享已失效", ""
        items = payload.get("text") or []
        if not items:
            break
        for it in items:
            files.append((str(it.get("name_all") or ""), str(it.get("id") or "")))
    cands = []
    for name, fid2 in files:
        m = UPDATE_NAME_RE.search(name)
        if m:
            cands.append((m.group(1), name, fid2))
    if not cands:
        return "", "分享文件夹里还没有安装包", {}
    best_ver = max(cands, key=lambda t: _ver_key(t[0]))[0]
    urls = {}
    for ver, name, fid2 in cands:
        if ver != best_ver or not fid2:
            continue
        low = name.lower()
        url = "https://%s/%s" % (host, fid2)
        if low.endswith(".exe") and "setup" in low:
            urls.setdefault("setup", url)
        elif low.endswith(".zip"):
            urls.setdefault("zip", url)
    return best_ver, "", urls


def check_update(force=False, timeout=8):
    """返回 {ok, latest, error, url, pwd}。5 分钟内重复调用走缓存。"""
    now = time.time()
    if (not force) and _UPDATE_CACHE["latest"] and now - _UPDATE_CACHE["ts"] < 300:
        return {"ok": True, "latest": _UPDATE_CACHE["latest"], "error": "",
                "urls": dict(_UPDATE_CACHE.get("urls") or {}), "pwd": UPDATE_PWD}
    try:
        latest, err, urls = _lanzou_latest(timeout)
    except Exception as e:
        latest, err, urls = "", "%s: %s" % (type(e).__name__, e), {}
    _UPDATE_CACHE.update({"ts": now, "latest": latest, "error": err, "urls": urls})
    return {"ok": not err, "latest": latest, "error": err,
            "urls": urls, "pwd": UPDATE_PWD}


def _title_is_ours(s):
    """兼容旧版本标题(单实例索引/进程枚举里可能还留着无版本号的标题)。"""
    return s == APP_TITLE or s == "APK INFO VIEWER"


# ---------- 拖放: 把资源管理器里的 apk 拖到窗口上打开 ----------
# Tk 本身不支持文件拖放(需要 tkdnd), 这里直接用 Win32 的 WM_DROPFILES, 纯 ctypes、
# 零第三方依赖。回调对象必须一直被引用着, 否则被 GC 后 wndproc 会跳到野地址。
_DROP_KEEP = []


def enable_file_drop(root, on_files):
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u, sh = ctypes.windll.user32, ctypes.windll.shell32
        # Tk 在 Windows 上给每个 toplevel 还套了一层父窗, winfo_id() 是子窗;
        # 拖放消息发给顶层窗, 挂错句柄就永远收不到。
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        top = u.GetParent(wintypes.HWND(int(root.winfo_id())))
        hwnd = int(top) if top else int(root.winfo_id())

        sh.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        sh.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        sh.DragQueryFileW.restype = wintypes.UINT
        sh.DragFinish.argtypes = [ctypes.c_void_p]
        u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                                      wintypes.WPARAM, wintypes.LPARAM]
        u.CallWindowProcW.restype = ctypes.c_ssize_t

        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                     wintypes.WPARAM, wintypes.LPARAM)
        WM_DROPFILES, GWLP_WNDPROC = 0x0233, -4
        st = {"old": 0, "proc": None}

        def hook(h, msg, wp, lp):
            if msg == WM_DROPFILES:
                hd = ctypes.c_void_p(wp)
                try:
                    n = sh.DragQueryFileW(hd, 0xFFFFFFFF, None, 0)
                    files = []
                    if n:
                        buf = ctypes.create_unicode_buffer(32768)
                        for i in range(min(int(n), 32)):
                            sh.DragQueryFileW(hd, i, buf, len(buf))
                            if buf.value:
                                files.append(buf.value)
                    sh.DragFinish(hd)
                    if files:
                        # 回调就在 UI 线程的 wndproc 里, 直接交给 load(), 不再绕 after
                        on_files(files)
                except Exception as e:
                    _diag("drop.err %s: %s" % (type(e).__name__, e))
                    try:
                        sh.DragFinish(hd)
                    except Exception:
                        pass
                return 0
            return u.CallWindowProcW(ctypes.c_void_p(st["old"]), h, msg, wp, lp)

        proc = WNDPROC(hook)
        st["proc"] = proc
        if hasattr(u, "SetWindowLongPtrW"):
            u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            u.SetWindowLongPtrW.restype = ctypes.c_void_p
            old = u.SetWindowLongPtrW(wintypes.HWND(hwnd), GWLP_WNDPROC,
                                      ctypes.cast(proc, ctypes.c_void_p))
        else:
            u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            u.SetWindowLongW.restype = ctypes.c_long
            old = u.SetWindowLongW(wintypes.HWND(hwnd), GWLP_WNDPROC,
                                   ctypes.cast(proc, ctypes.c_long).value)
        st["old"] = int(old or 0)
        sh.DragAcceptFiles(wintypes.HWND(hwnd), True)
        _DROP_KEEP.append(st)
        _diag("drop_hook.ok hwnd=%s old=%s" % (hwnd, st["old"]))
        return st
    except Exception as e:
        _diag("drop_hook_failed %s: %s" % (type(e).__name__, e))
        return None


def _win_alive(hwnd):
    try:
        import ctypes, ctypes.wintypes as wt
        return bool(ctypes.windll.user32.IsWindow(wt.HWND(hwnd)))
    except Exception:
        return False


def _is_our_window(hwnd, pid=0):
    """hwnd 是否真的是本程序的窗口。索引文件是跨会话残留的, hwnd 会被系统重用,
    只判 IsWindow 会把"已经死掉但句柄被别的窗口复用"的条目当成还活着,
    于是新进程委派给一个陌生窗口后直接退出 -> 双击毫无反应。"""
    try:
        import ctypes, ctypes.wintypes as wt
        u = ctypes.windll.user32
        h = wt.HWND(int(hwnd))
        if not hwnd or not u.IsWindow(h):
            return False
        n = u.GetWindowTextLengthW(h)
        if n <= 0:
            return False
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        if not _title_is_ours(b.value):          # 标题必须是本程序的
            return False
        if pid:
            q = wt.DWORD(0)
            u.GetWindowThreadProcessId(h, ctypes.byref(q))
            _diag("is_our_window hwnd=%s owner_pid=%s want=%s" % (hwnd, q.value, pid))
            if int(q.value) != int(pid):
                return False
        return True
    except Exception:
        return False
def _diag(msg):
    try:
        p = os.path.join(tempfile.gettempdir(), "apksee_diag.log")
        try:
            if os.path.getsize(p) > 256 * 1024:      # 日志不无限增长
                os.remove(p)
        except OSError:
            pass
        with io.open(p, "a", encoding="utf-8") as f:
            f.write("%.3f pid=%s %s\n" % (time.time(), os.getpid(), msg))
    except Exception:
        pass


def _activate_hwnd(hwnd):
    """把已有窗口切到前台: 只提升 z 序并抢焦点, 绝不置顶。

    旧实现用 HWND_TOPMOST 提 z 序 (本意是"提到最前"), 结果窗口被永久钉成
    WS_EX_TOPMOST —— 切到别的程序、甚至全屏播放器上都盖在上面, 直到关掉本程序。
    这里改用 HWND_TOP, 并在结束时把任何残留的置顶位摘掉(自愈旧版本留下的状态)。
    """
    import traceback
    try:
        import ctypes, ctypes.wintypes as wt
        u = ctypes.windll.user32
        u.IsWindow.restype = ctypes.c_bool
        u.IsWindow.argtypes = [wt.HWND]
        u.IsIconic.restype = ctypes.c_bool
        u.IsIconic.argtypes = [wt.HWND]
        u.GetWindowTextLengthW.restype = ctypes.c_int
        u.GetWindowTextLengthW.argtypes = [wt.HWND]
        u.GetForegroundWindow.restype = wt.HWND
        u.SetForegroundWindow.restype = ctypes.c_bool
        u.SetForegroundWindow.argtypes = [wt.HWND]
        u.SetActiveWindow.restype = wt.HWND
        u.SetActiveWindow.argtypes = [wt.HWND]
        u.GetWindowThreadProcessId.restype = ctypes.c_uint
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.ShowWindow.restype = ctypes.c_bool
        u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
        u.SetWindowPos.restype = ctypes.c_bool
        u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u.BringWindowToTop.restype = ctypes.c_bool
        u.BringWindowToTop.argtypes = [wt.HWND]
        HWND_TOP, HWND_TOPMOST, HWND_NOTOPMOST = wt.HWND(0), wt.HWND(-1), wt.HWND(-2)
        # SWP_NOMOVE|SWP_NOSIZE; 不带 SWP_NOZORDER, z 序调整才生效
        NOMOVE_SIZE = 0x0002 | 0x0001
        NOMOVE_SIZE_NOACT = NOMOVE_SIZE | 0x0010
        GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x00000008
        h = wt.HWND(int(hwnd))
        _diag("activate.enter hwnd=%d IsWindow=%s title_len=%d iconic=%s" % (
            int(hwnd), u.IsWindow(h), u.GetWindowTextLengthW(h), u.IsIconic(h)))
        if not u.IsWindow(h):
            return
        u.ShowWindow(h, 9 if u.IsIconic(h) else 5)          # SW_RESTORE / SW_SHOW
        swp = u.SetWindowPos(h, HWND_TOP, 0, 0, 0, 0, NOMOVE_SIZE)
        cur = ctypes.windll.kernel32.GetCurrentThreadId()
        fg = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None)
        attached = False
        if fg and fg != cur:
            attached = bool(u.AttachThreadInput(cur, fg, True))
        sfg = bool(u.SetForegroundWindow(h))
        if not sfg or int(u.GetForegroundWindow() or 0) != int(hwnd):
            # 前台锁拒绝了: 只做一次"闪到最前" —— 临时置顶, 立刻撤销,
            # 不留下永久置顶(旧代码缺的就是这句撤销)。
            u.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, NOMOVE_SIZE_NOACT)
            u.SetForegroundWindow(h)
            u.SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, NOMOVE_SIZE_NOACT)
            sfg = int(u.GetForegroundWindow() or 0) == int(hwnd)
        u.BringWindowToTop(h)
        sa = int(u.SetActiveWindow(h) or 0)
        if attached:
            u.AttachThreadInput(cur, fg, False)
        cleared = False
        if u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST:     # 自愈残留置顶
            u.SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, NOMOVE_SIZE_NOACT)
            cleared = True
        nowfg = int(u.GetForegroundWindow() or 0)
        _diag("activate.done SetWindowPos=%s SetFG=%s ActWin=%s topmost_cleared=%s now_fg=%d target=%d match=%s" % (
            swp, sfg, sa, cleared, nowfg, int(hwnd), nowfg == int(hwnd)))
    except Exception:
        _diag("activate.EXCEPTION: " + traceback.format_exc().replace(chr(10), " | "))


def try_activate_existing(path):
    """若该文件路径已有打开的窗口, 激活它并返回 True (调用方应退出)。"""
    norm = _norm(path)
    d = _idx_read()
    ent = d.get(norm)
    if ent:
        hw = int(ent.get("hwnd", 0) or 0)
        pid = int(ent.get("pid", 0) or 0)
        # 必须同时满足: 句柄存在 + 标题是本程序 + 归属进程还是当初登记的那个
        ok = bool(hw) and _is_our_window(hw, pid)
        _diag("try_activate path=%s hwnd=%s pid=%s usable=%s" % (path, hw, pid, ok))
        if ok:
            try:
                ent["hwnd"] = hw
                ent["req"] = time.time()
                d[norm] = ent
                _idx_write(d)
            except Exception:
                pass
            _activate_hwnd(hw)
            return True
        d.pop(norm, None)          # 过期条目: 清掉, 让本次正常开新窗口
        _idx_write(d)
    return False
from apkparse.perms import describe as describe_perm

# ---------- 主题 ----------
# 每套都给出完整语义色: BG2 是顶部按钮栏背景, ACCENT 是主按钮/激活 tab 背景。
THEMES = {
    "light": {
        "LABEL": "经典米色",
        "BG": "#f2ece1", "BG2": "#efe8db", "CARD": "#fbf7ef", "CARD_H": "#f3ecdd",
        "FIELD": "#efe7d8", "STROKE": "#ddd0b8", "ACCENT": "#c4712b", "ACCENT_D": "#a95d1e",
        "ACCENT2": "#9a7b4f", "TEXT": "#33291e", "TEXT2": "#6f6353", "MUTED": "#a3947f",
        "OK": "#3e8f68", "DARK": False,
    },
    "dark": {
        "LABEL": "经典深空蓝",
        "BG": "#0a0e17", "BG2": "#0d1220", "CARD": "#121a2b", "CARD_H": "#182238",
        "FIELD": "#0e1524", "STROKE": "#223052", "ACCENT": "#4f8ef7", "ACCENT_D": "#3a6fd8",
        "ACCENT2": "#8b5cf6", "TEXT": "#e9eef7", "TEXT2": "#9daabd", "MUTED": "#5d6a84",
        "OK": "#38c793", "DARK": True,
    },
    "blue": {
        "LABEL": "清爽工程蓝",
        "BG": "#F6F8FB", "BG2": "#EFF3F9", "CARD": "#FFFFFF", "CARD_H": "#F3F7FD",
        "FIELD": "#EDF2F8", "STROKE": "#CBD5E1", "ACCENT": "#2563EB", "ACCENT_D": "#1D4ED8",
        "ACCENT2": "#3B82F6", "TEXT": "#1E293B", "TEXT2": "#334155", "MUTED": "#64748B",
        "OK": "#059669", "DARK": False,
    },
    "night": {
        "LABEL": "护眼深色",
        # BG2 故意与 CARD 取不同的值: 就地换肤靠"旧颜色->新角色"翻译,
        # 同一套里出现两个角色同色会让翻译产生歧义。
        "BG": "#1A202C", "BG2": "#232B3B", "CARD": "#2D3748", "CARD_H": "#374151",
        "FIELD": "#242C3A", "STROKE": "#4A5568", "ACCENT": "#3182CE", "ACCENT_D": "#2B6CB0",
        "ACCENT2": "#63B3ED", "TEXT": "#F7FAFC", "TEXT2": "#E2E8F0", "MUTED": "#A0AEC0",
        "OK": "#48BB78", "DARK": True,
    },
    "teal": {
        "LABEL": "低饱和青灰",
        "BG": "#F4F7F6", "BG2": "#E8EFED", "CARD": "#FFFFFF", "CARD_H": "#EFF5F3",
        "FIELD": "#EDF3F1", "STROKE": "#C7D8D3", "ACCENT": "#0D9488", "ACCENT_D": "#0B7A70",
        "ACCENT2": "#14B8A6", "TEXT": "#1C3430", "TEXT2": "#334E4A", "MUTED": "#64827D",
        "OK": "#0F766E", "DARK": False,
    },
    "amber": {
        "LABEL": "琥珀暖橙",
        "BG": "#FFF9F2", "BG2": "#F8EFE3", "CARD": "#FFFFFF", "CARD_H": "#FCF4E9",
        "FIELD": "#FAF0E3", "STROKE": "#E6D2B8", "ACCENT": "#D97706", "ACCENT_D": "#B45309",
        "ACCENT2": "#F59E0B", "TEXT": "#3F2C1A", "TEXT2": "#5C422A", "MUTED": "#927454",
        "OK": "#4D7C0F", "DARK": False,
    },
    "purple": {
        "LABEL": "淡紫科技",
        "BG": "#F7F5FC", "BG2": "#EFEAF8", "CARD": "#FFFFFF", "CARD_H": "#F3EFFB",
        "FIELD": "#F0EBF9", "STROKE": "#D9CFF0", "ACCENT": "#7C3AED", "ACCENT_D": "#6D28D9",
        "ACCENT2": "#A78BFA", "TEXT": "#2E1E4E", "TEXT2": "#47336B", "MUTED": "#8370A8",
        "OK": "#0F766E", "DARK": False,
    },
}
THEME_ORDER = ("light", "dark", "blue", "night", "teal", "amber", "purple")

# ---------- 多语言 (界面文案) ----------
# 只翻译界面上的固定文案; 用户数据(包名/路径/权限名等)保持原样。
LANGUAGES = (("zh", "简体中文"), ("en", "English"), ("ja", "日本語"),
             ("ko", "한국어"), ("fr", "Français"), ("de", "Deutsch"),
             ("es", "Español"), ("pt", "Português"), ("ru", "Русский"),
             ("it", "Italiano"), ("nl", "Nederlands"), ("hi", "हिन्दी"),
             ("th", "ไทย"), ("vi", "Tiếng Việt"),
             ("id", "Bahasa Indonesia"), ("tr", "Türkçe"))
_LANG = "zh"
_LANG_NAMES = dict(LANGUAGES)

_I18N = {
    "en": {
        "设置": "Settings",
        "自定义命名": "Custom name",
        "按应用名命名": "Use app name",
        "改回 .apk": "Restore .apk",
        "导出图标": "Export icon",
        "复制全部": "Copy all",
        "打开 APK": "Open APK",
        "导出报告": "Export report",
        "未选择文件": "No file selected",
        "点击「打开 APK」或双击 .apk 文件": 'Click "Open APK" or double-click an .apk file',
        "基本信息": "Basic info",
        "查壳 / 清单": "Packer / Manifest",
        "权限列表": "Permissions",
        "签名 / 校验": "Signature",
        "解析失败": "Parse failed",
        "文件可能不是有效的 APK": "This file may not be a valid APK",
        "还没有加载任何 APK": "No APK loaded yet",
        "拖进来的不是文件": "The dropped item is not a file",
        " 1. 主题颜色 ": " 1. Theme color ",
        " 2. 深浅色自动切换 ": " 2. Auto light/dark ",
        " 3. 关联格式 ": " 3. File association ",
        " 4. 语言 ": " 4. Language ",
        "选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下":
            "Applies immediately. With system following on, your pick is saved "
            "for the current system mode (dark/light).",
        "跟随 Windows 系统自动切换深色 / 浅色":
            "Follow Windows dark / light mode automatically",
        "开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。":
            "When on, the two colors below switch automatically; "
            "when off, the color selected above is used.",
        "深色时使用": "In dark mode",
        "浅色时使用": "In light mode",
        "不关联任何格式（恢复系统默认）":
            "Don't associate any format (restore system default)",
        "只关联 .apk（最保守）": "Only .apk (most conservative)",
        "关联 .apk 和 .1（支持被重命名的 APK）":
            "Associate .apk and .1 (for renamed APKs)",
        "关闭": "Close",
        "关联设置": "File association",
        "说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n"
        "不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n"
        "        没有就让 Windows 双击时问你用哪个程序。\n"
        "只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n"
        "关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\n"
        "model.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。":
            "Note: Windows opens by the last extension, so x.apk.1 actually goes through .1.\n"
            "Don't associate: removes this app's takeover of .apk / .0~.9. If another .apk app "
            "exists it is restored;\n"
            "        otherwise Windows asks which app to use.\n"
            "Only .apk: safest, never touches .1, but xxx.apk.1 cannot be opened by double-click.\n"
            "Associate .1: a dispatcher double-checks; it opens only when the name contains apk "
            "and the content is a real APK.\n"
            "Files like model.prt.1 go to the original default app. "
            "Cost: .0~.9 is taken over temporarily and restored on uninstall.",
        "经典米色": "Classic Beige",
        "经典深空蓝": "Classic Deep Blue",
        "清爽工程蓝": "Fresh Blue",
        "护眼深色": "Eye-care Dark",
        "低饱和青灰": "Muted Teal",
        "琥珀暖橙": "Amber Warm",
        "淡紫科技": "Lilac Tech",
        "应用名称": "App name",
        "默认名称": "Default label",
        "版本名 versionName": "Version name",
        "版本号 versionCode": "Version code",
        "包名": "Package",
        "应用名多语言": "Localized names",
        "入口 Application": "Application class",
        "启动 Activity": "Launcher activity",
        "图标文件": "Icon file",
        "自适应图标": "Adaptive icon",
        "ABI 架构": "ABIs",
        "SDK 版本": "SDK version",
        "屏幕支持 supports-screens": "supports-screens",
        "语言清单 localeList": "localeList",
        "允许备份 allowBackup": "allowBackup",
        "可调试 debuggable": "debuggable",
        "文件大小": "File size",
        "文件 MD5": "File MD5",
        "文件 SHA-1": "File SHA-1",
        "文件 SHA-256": "File SHA-256",
        "签名方案": "Signature scheme",
        "证书主体 Subject": "Certificate subject",
        "颁发者 Issuer": "Issuer",
        "序列号 Serial": "Serial",
        "签名算法": "Signature algorithm",
        "生效时间": "Valid from",
        "到期时间": "Valid until",
        "证书 MD5": "Cert MD5",
        "证书 SHA-1": "Cert SHA-1",
        "证书 SHA-256": "Cert SHA-256",
        "公钥 SHA-256": "Public key SHA-256",
        "查壳结论": "Packer verdict",
        "伪加固警告": "Fake-hardening warning",
        "重签名检测": "Re-sign detection",
        "正在解析…": "Parsing…",
        "正在更新文件关联，请稍候…": "Updating file associations, please wait…",
        "正在更新文件关联…": "Updating file associations…",
        "更新超时：可能被安全软件或外壳卡住了":
            "Update timed out — security software or the shell may be blocking it",
        "正在关闭 APK INFO VIEWER…": "Closing APK INFO VIEWER…",
        "卸载": "Uninstall",
        "取消": "Cancel",
        "确定": "OK",
        "安装": "Install",
        "安装完成": "Installation complete",
        "安装失败": "Installation failed",
        "浏览…": "Browse…",
        "请填写安装位置": "Please enter the install folder",
        "版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "v%s    ·    Read-only view of APK signature / permissions / packing. "
            "It never installs or runs the APK.",
        "共声明 %d 项权限": "%d permissions declared",
        "文件关联设置失败": "Failed to set file association",
        "一键改名失败": "Rename failed",
        "名称为空, 已取消": "The name is empty, cancelled",
        "文件名已经是目标名称，无需修改": "The file already has that name",
        "文件名已经是该名称，无需修改": "The file already has that name",
        "文件扩展名已经是 .apk，无需修改": "The extension is already .apk",
        "当前 APK 没有可导出的图标": "This APK has no exportable icon",
        "自定义文件名": "Custom file name",
        "只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "Read-only view of APK signature / permissions / packing",
    },
    "ja": {
        "设置": "設定",
        "自定义命名": "カスタム名",
        "按应用名命名": "アプリ名で命名",
        "改回 .apk": ".apk に戻す",
        "导出图标": "アイコン出力",
        "复制全部": "すべてコピー",
        "打开 APK": "APK を開く",
        "导出报告": "レポート出力",
        "未选择文件": "ファイル未選択",
        "点击「打开 APK」或双击 .apk 文件":
            "「APK を開く」をクリック、または .apk をダブルクリック",
        "基本信息": "基本情報",
        "查壳 / 清单": "難読化・マニフェスト",
        "权限列表": "権限一覧",
        "签名 / 校验": "署名・検証",
        "解析失败": "解析に失敗",
        "文件可能不是有效的 APK": "有効な APK ではない可能性があります",
        "还没有加载任何 APK": "APK がまだ読み込まれていません",
        "拖进来的不是文件": "ドロップされたのはファイルではありません",
        " 1. 主题颜色 ": " 1. テーマカラー ",
        " 2. 深浅色自动切换 ": " 2. ライト/ダーク自動切替 ",
        " 3. 关联格式 ": " 3. ファイルの関連付け ",
        " 4. 语言 ": " 4. 言語 ",
        "选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下":
            "選ぶとすぐ反映。システム連動がオンのときは、現在のモード"
            "(ダーク/ライト)側に保存されます。",
        "跟随 Windows 系统自动切换深色 / 浅色":
            "Windows のダーク/ライトに自動で合わせる",
        "开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。":
            "オンにすると下の2つの配色を自動で切り替えます。"
            "オフのときは上で選んだ色を使います。",
        "深色时使用": "ダーク時に使用",
        "浅色时使用": "ライト時に使用",
        "不关联任何格式（恢复系统默认）":
            "どの形式にも関連付けない（システム既定に戻す）",
        "只关联 .apk（最保守）": ".apk のみ（最も安全）",
        "关联 .apk 和 .1（支持被重命名的 APK）":
            ".apk と .1 を関連付け（リネームされた APK 対応）",
        "关闭": "閉じる",
        "关联设置": "関連付け",
        "说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n"
        "不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n"
        "        没有就让 Windows 双击时问你用哪个程序。\n"
        "只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n"
        "关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\n"
        "model.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。":
            "説明：Windows は最後の拡張子で開くため、x.apk.1 は実際には .1 を使います。\n"
            "関連付けなし：本アプリの .apk / .0~.9 の引き継ぎを解除します。"
            "他の .apk アプリがあればそちらに戻し、\n"
            "        なければダブルクリック時に Windows が確認します。\n"
            ".apk のみ：最も安全で .1 には触れませんが、xxx.apk.1 は開けません。\n"
            ".1 を関連付け：ディスパッチャが再判定し、名前に apk を含み中身が本物の APK の"
            "ときだけ開きます。\n"
            "model.prt.1 などは元の既定アプリに渡します。"
            "代わりに .0~.9 を一時的に引き継ぎ、削除時に戻します。",
        "经典米色": "クラシックベージュ",
        "经典深空蓝": "クラシックディープブルー",
        "清爽工程蓝": "フレッシュブルー",
        "护眼深色": "アイケアダーク",
        "低饱和青灰": "ミュートティール",
        "琥珀暖橙": "アンバーウォーム",
        "淡紫科技": "ライラックテック",
        "应用名称": "アプリ名",
        "默认名称": "既定の名前",
        "版本名 versionName": "バージョン名",
        "版本号 versionCode": "バージョンコード",
        "包名": "パッケージ名",
        "应用名多语言": "多言語アプリ名",
        "入口 Application": "Application クラス",
        "启动 Activity": "起動 Activity",
        "图标文件": "アイコンファイル",
        "自适应图标": "アダプティブアイコン",
        "ABI 架构": "ABI",
        "SDK 版本": "SDK バージョン",
        "屏幕支持 supports-screens": "supports-screens",
        "语言清单 localeList": "言語リスト",
        "允许备份 allowBackup": "allowBackup",
        "可调试 debuggable": "debuggable",
        "文件大小": "ファイルサイズ",
        "文件 MD5": "ファイル MD5",
        "文件 SHA-1": "ファイル SHA-1",
        "文件 SHA-256": "ファイル SHA-256",
        "签名方案": "署名方式",
        "证书主体 Subject": "証明書サブジェクト",
        "颁发者 Issuer": "発行者",
        "序列号 Serial": "シリアル",
        "签名算法": "署名アルゴリズム",
        "生效时间": "有効開始",
        "到期时间": "有効期限",
        "证书 MD5": "証明書 MD5",
        "证书 SHA-1": "証明書 SHA-1",
        "证书 SHA-256": "証明書 SHA-256",
        "公钥 SHA-256": "公開鍵 SHA-256",
        "查壳结论": "難読化の判定",
        "伪加固警告": "偽の難読化警告",
        "重签名检测": "再署名の検出",
        "正在解析…": "解析中…",
        "正在更新文件关联，请稍候…": "関連付けを更新中、しばらくお待ちください…",
        "正在更新文件关联…": "関連付けを更新中…",
        "更新超时：可能被安全软件或外壳卡住了":
            "更新がタイムアウトしました。セキュリティソフトなどが妨げている可能性があります",
        "正在关闭 APK INFO VIEWER…": "APK INFO VIEWER を終了しています…",
        "卸载": "アンインストール",
        "取消": "キャンセル",
        "确定": "OK",
        "安装": "インストール",
        "安装完成": "インストール完了",
        "安装失败": "インストールに失敗",
        "浏览…": "参照…",
        "请填写安装位置": "インストール先を入力してください",
        "版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "v%s    ·    APK の署名・権限・難読化を閲覧のみ。インストールや実行はしません。",
        "共声明 %d 项权限": "権限 %d 件",
        "文件关联设置失败": "関連付けの設定に失敗",
        "一键改名失败": "名前の変更に失敗",
        "名称为空, 已取消": "名前が空のため中止しました",
        "文件名已经是目标名称，无需修改": "すでにその名前です",
        "文件名已经是该名称，无需修改": "すでにその名前です",
        "文件扩展名已经是 .apk，无需修改": "拡張子はすでに .apk です",
        "当前 APK 没有可导出的图标": "この APK に出力できるアイコンがありません",
        "自定义文件名": "ファイル名を指定",
        "只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "APK の署名・権限・難読化を閲覧のみ",
    },
    "ko": {
        "设置": "설정",
        "自定义命名": "이름 직접 지정",
        "按应用名命名": "앱 이름으로 지정",
        "改回 .apk": ".apk로 되돌리기",
        "导出图标": "아이콘 내보내기",
        "复制全部": "전체 복사",
        "打开 APK": "APK 열기",
        "导出报告": "보고서 내보내기",
        "未选择文件": "선택된 파일 없음",
        "点击「打开 APK」或双击 .apk 文件":
            '"APK 열기"를 누르거나 .apk 파일을 더블클릭',
        "基本信息": "기본 정보",
        "查壳 / 清单": "난독화·매니페스트",
        "权限列表": "권한 목록",
        "签名 / 校验": "서명·검증",
        "解析失败": "분석 실패",
        "文件可能不是有效的 APK": "유효한 APK가 아닐 수 있습니다",
        "还没有加载任何 APK": "아직 불러온 APK가 없습니다",
        "拖进来的不是文件": "끌어온 항목이 파일이 아닙니다",
        " 1. 主题颜色 ": " 1. 테마 색상 ",
        " 2. 深浅色自动切换 ": " 2. 라이트/다크 자동 전환 ",
        " 3. 关联格式 ": " 3. 파일 연결 ",
        " 4. 语言 ": " 4. 언어 ",
        "选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下":
            "선택 즉시 적용. 시스템 연동 중에는 현재 모드(다크/라이트) 쪽에 저장됩니다.",
        "跟随 Windows 系统自动切换深色 / 浅色":
            "Windows 다크/라이트 모드를 자동으로 따름",
        "开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。":
            "켜면 아래 두 색상을 자동 전환하고, 끄면 위에서 고른 색상을 사용합니다.",
        "深色时使用": "다크 모드에서 사용",
        "浅色时使用": "라이트 모드에서 사용",
        "不关联任何格式（恢复系统默认）":
            "어떤 형식도 연결 안 함 (시스템 기본으로 복원)",
        "只关联 .apk（最保守）": ".apk만 연결 (가장 보수적)",
        "关联 .apk 和 .1（支持被重命名的 APK）":
            ".apk와 .1 연결 (이름이 바뀐 APK 지원)",
        "关闭": "닫기",
        "关联设置": "파일 연결",
        "说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n"
        "不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n"
        "        没有就让 Windows 双击时问你用哪个程序。\n"
        "只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n"
        "关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\n"
        "model.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。":
            "설명: Windows는 마지막 확장자로 열기 때문에 x.apk.1은 실제로 .1로 처리됩니다.\n"
            "연결 안 함: 이 앱의 .apk / .0~.9 점유를 해제합니다. 다른 .apk 앱이 있으면 "
            "그쪽으로 복원하고,\n"
            "        없으면 더블클릭 시 Windows가 어떤 앱으로 열지 물어봅니다.\n"
            ".apk만: 가장 안전하고 .1은 건드리지 않지만 xxx.apk.1은 더블클릭으로 열 수 없습니다.\n"
            ".1 연결: 디스패처가 재판정하여 이름에 apk가 있고 내용이 실제 APK일 때만 엽니다.\n"
            "model.prt.1 같은 파일은 원래 기본 앱으로 넘깁니다. "
            "대신 .0~.9를 임시로 점유하고 삭제 시 복원합니다.",
        "经典米色": "클래식 베이지",
        "经典深空蓝": "클래식 딥블루",
        "清爽工程蓝": "프레시 블루",
        "护眼深色": "아이케어 다크",
        "低饱和青灰": "뮤트 틸그레이",
        "琥珀暖橙": "앰버 웜",
        "淡紫科技": "라일락 테크",
        "应用名称": "앱 이름",
        "默认名称": "기본 이름",
        "版本名 versionName": "버전 이름",
        "版本号 versionCode": "버전 코드",
        "包名": "패키지명",
        "应用名多语言": "다국어 앱 이름",
        "入口 Application": "Application 클래스",
        "启动 Activity": "시작 Activity",
        "图标文件": "아이콘 파일",
        "自适应图标": "어댑티브 아이콘",
        "ABI 架构": "ABI",
        "SDK 版本": "SDK 버전",
        "屏幕支持 supports-screens": "supports-screens",
        "语言清单 localeList": "localeList",
        "允许备份 allowBackup": "allowBackup",
        "可调试 debuggable": "debuggable",
        "文件大小": "파일 크기",
        "文件 MD5": "파일 MD5",
        "文件 SHA-1": "파일 SHA-1",
        "文件 SHA-256": "파일 SHA-256",
        "签名方案": "서명 방식",
        "证书主体 Subject": "인증서 주체",
        "颁发者 Issuer": "발급자",
        "序列号 Serial": "시리얼",
        "签名算法": "서명 알고리즘",
        "生效时间": "유효 시작",
        "到期时间": "유효 만료",
        "证书 MD5": "인증서 MD5",
        "证书 SHA-1": "인증서 SHA-1",
        "证书 SHA-256": "인증서 SHA-256",
        "公钥 SHA-256": "공개키 SHA-256",
        "查壳结论": "난독화 판정",
        "伪加固警告": "위장 난독화 경고",
        "重签名检测": "재서명 감지",
        "正在解析…": "분석 중…",
        "正在更新文件关联，请稍候…": "파일 연결을 업데이트하는 중입니다…",
        "正在更新文件关联…": "파일 연결 업데이트 중…",
        "更新超时：可能被安全软件或外壳卡住了":
            "업데이트 시간 초과 — 보안 프로그램이나 셸이 막고 있을 수 있습니다",
        "正在关闭 APK INFO VIEWER…": "APK INFO VIEWER 종료 중…",
        "卸载": "제거",
        "取消": "취소",
        "确定": "확인",
        "安装": "설치",
        "安装完成": "설치 완료",
        "安装失败": "설치 실패",
        "浏览…": "찾아보기…",
        "请填写安装位置": "설치 위치를 입력하세요",
        "版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "v%s    ·    APK 서명·권한·난독화 정보를 보기 전용으로 표시합니다. "
            "설치하거나 실행하지 않습니다.",
        "共声明 %d 项权限": "권한 %d개 선언됨",
        "文件关联设置失败": "파일 연결 설정 실패",
        "一键改名失败": "이름 변경 실패",
        "名称为空, 已取消": "이름이 비어 있어 취소했습니다",
        "文件名已经是目标名称，无需修改": "이미 같은 이름입니다",
        "文件名已经是该名称，无需修改": "이미 같은 이름입니다",
        "文件扩展名已经是 .apk，无需修改": "확장자가 이미 .apk입니다",
        "当前 APK 没有可导出的图标": "이 APK에는 내보낼 아이콘이 없습니다",
        "自定义文件名": "파일 이름 직접 지정",
        "只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK":
            "APK 서명·권한·난독화 정보 보기 전용",
    },
}

_I18N["fr"] = {
    '设置': 'Paramètres',
    '自定义命名': 'Nom personnalisé',
    '按应用名命名': "Utiliser le nom de l'app",
    '改回 .apk': 'Rétablir .apk',
    '导出图标': "Exporter l'icône",
    '复制全部': 'Tout copier',
    '打开 APK': 'Ouvrir un APK',
    '导出报告': 'Exporter le rapport',
    '未选择文件': 'Aucun fichier sélectionné',
    '点击「打开 APK」或双击 .apk 文件': 'Cliquez sur « Ouvrir un APK » ou double-cliquez un fichier .apk',
    '基本信息': 'Informations',
    '查壳 / 清单': 'Packer / Manifeste',
    '权限列表': 'Permissions',
    '签名 / 校验': 'Signature',
    '解析失败': "Échec de l'analyse",
    '文件可能不是有效的 APK': "Ce fichier n'est peut-être pas un APK valide",
    '还没有加载任何 APK': 'Aucun APK chargé',
    '拖进来的不是文件': "L'élément déposé n'est pas un fichier",
    ' 1. 主题颜色 ': ' 1. Couleur du thème ',
    ' 2. 深浅色自动切换 ': ' 2. Clair/sombre auto ',
    ' 3. 关联格式 ': ' 3. Association de fichiers ',
    ' 4. 语言 ': ' 4. Langue ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Appliqué immédiatement. En mode automatique, la couleur choisie est mémorisée pour le mode actuel (sombre/clair).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Suivre le mode sombre / clair de Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': "Activé : les deux couleurs ci-dessous s'appliquent automatiquement ; désactivé : la couleur choisie ci-dessus.",
    '深色时使用': 'En mode sombre',
    '浅色时使用': 'En mode clair',
    '不关联任何格式（恢复系统默认）': 'Ne rien associer (rétablir le défaut Windows)',
    '只关联 .apk（最保守）': 'Uniquement .apk (le plus prudent)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Associer .apk et .1 (APK renommés)',
    '关闭': 'Fermer',
    '关联设置': 'Association de fichiers',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': "Note : Windows se base sur la dernière extension, donc x.apk.1 passe par .1.\nNe rien associer : retire la reprise de .apk / .0~.9 (une autre appli .apk est restaurée, sinon Windows demande).\nUniquement .apk : le plus sûr, ne touche jamais .1, mais xxx.apk.1 ne s'ouvre pas par double-clic.\nAssocier .1 : un répartiteur vérifie le nom et le contenu ; .0~.9 est repris temporairement puis restauré à la désinstallation.",
    '经典米色': 'Beige classique',
    '经典深空蓝': 'Bleu profond classique',
    '清爽工程蓝': 'Bleu clair',
    '护眼深色': 'Sombre reposant',
    '低饱和青灰': 'Sarcelle atténuée',
    '琥珀暖橙': 'Ambre chaud',
    '淡紫科技': 'Lilas tech',
    '应用名称': "Nom de l'app",
    '默认名称': 'Nom par défaut',
    '版本名 versionName': 'Nom de version',
    '版本号 versionCode': 'Code de version',
    '包名': 'Package',
    '应用名多语言': 'Noms localisés',
    '入口 Application': 'Classe Application',
    '启动 Activity': 'Activité de lancement',
    '图标文件': "Fichier d'icône",
    '自适应图标': 'Icône adaptative',
    'ABI 架构': 'ABI',
    'SDK 版本': 'Version du SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Taille du fichier',
    '文件 MD5': 'MD5 du fichier',
    '文件 SHA-1': 'SHA-1 du fichier',
    '文件 SHA-256': 'SHA-256 du fichier',
    '签名方案': 'Schéma de signature',
    '证书主体 Subject': 'Subject du certificat',
    '颁发者 Issuer': 'Émetteur',
    '序列号 Serial': 'Numéro de série',
    '签名算法': 'Algorithme de signature',
    '生效时间': 'Valide depuis',
    '到期时间': "Valide jusqu'à",
    '证书 MD5': 'MD5 du certificat',
    '证书 SHA-1': 'SHA-1 du certificat',
    '证书 SHA-256': 'SHA-256 du certificat',
    '公钥 SHA-256': 'SHA-256 de la clé publique',
    '查壳结论': 'Verdict packer',
    '伪加固警告': 'Alerte faux durcissement',
    '重签名检测': 'Détection de re-signature',
    '正在解析…': 'Analyse…',
    '正在更新文件关联，请稍候…': 'Mise à jour des associations, veuillez patienter…',
    '正在更新文件关联…': 'Mise à jour des associations…',
    '更新超时：可能被安全软件或外壳卡住了': 'Délai dépassé — un logiciel de sécurité bloque peut-être',
    '正在关闭 APK INFO VIEWER…': "Fermeture d'APK INFO VIEWER…",
    '卸载': 'Désinstaller',
    '取消': 'Annuler',
    '确定': 'OK',
    '安装': 'Installer',
    '安装完成': 'Installation terminée',
    '安装失败': "Échec de l'installation",
    '浏览…': 'Parcourir…',
    '请填写安装位置': "Indiquez le dossier d'installation",
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': "v%s    ·    Lecture seule : signature / permissions / packer. N'installe ni n'exécute l'APK.",
    '共声明 %d 项权限': '%d permissions déclarées',
    '文件关联设置失败': "Échec de la définition de l'association",
    '一键改名失败': 'Échec du renommage',
    '名称为空, 已取消': 'Nom vide, annulé',
    '文件名已经是目标名称，无需修改': 'Le fichier porte déjà ce nom',
    '文件名已经是该名称，无需修改': 'Le fichier porte déjà ce nom',
    '文件扩展名已经是 .apk，无需修改': "L'extension est déjà .apk",
    '当前 APK 没有可导出的图标': 'Aucune icône exportable dans cet APK',
    '自定义文件名': 'Nom de fichier personnalisé',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': "Lecture seule : signature / permissions / packer de l'APK",
}
_I18N["de"] = {
    '设置': 'Einstellungen',
    '自定义命名': 'Eigener Name',
    '按应用名命名': 'App-Namen verwenden',
    '改回 .apk': '.apk wiederherstellen',
    '导出图标': 'Symbol exportieren',
    '复制全部': 'Alles kopieren',
    '打开 APK': 'APK öffnen',
    '导出报告': 'Bericht exportieren',
    '未选择文件': 'Keine Datei gewählt',
    '点击「打开 APK」或双击 .apk 文件': '„APK öffnen“ klicken oder eine .apk-Datei doppelklicken',
    '基本信息': 'Basisinfo',
    '查壳 / 清单': 'Packer / Manifest',
    '权限列表': 'Berechtigungen',
    '签名 / 校验': 'Signatur',
    '解析失败': 'Analyse fehlgeschlagen',
    '文件可能不是有效的 APK': 'Diese Datei ist evtl. keine gültige APK',
    '还没有加载任何 APK': 'Noch keine APK geladen',
    '拖进来的不是文件': 'Das Element ist keine Datei',
    ' 1. 主题颜色 ': ' 1. Themenfarbe ',
    ' 2. 深浅色自动切换 ': ' 2. Autom. hell/dunkel ',
    ' 3. 关联格式 ': ' 3. Dateizuordnung ',
    ' 4. 语言 ': ' 4. Sprache ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Sofort wirksam. Bei Systemfolge wird die Farbe für den aktuellen Modus (dunkel/hell) gespeichert.',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Windows-Hell/Dunkel-Modus automatisch folgen',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Ein: die zwei Farben unten wechseln automatisch; aus: die oben gewählte Farbe gilt.',
    '深色时使用': 'Im Dunkelmodus',
    '浅色时使用': 'Im Hellmodus',
    '不关联任何格式（恢复系统默认）': 'Nichts zuordnen (Windows-Standard wiederherstellen)',
    '只关联 .apk（最保守）': 'Nur .apk (am sichersten)',
    '关联 .apk 和 .1（支持被重命名的 APK）': '.apk und .1 zuordnen (umbenannte APKs)',
    '关闭': 'Schließen',
    '关联设置': 'Dateizuordnung',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Hinweis: Windows nutzt die letzte Endung, x.apk.1 läuft also über .1.\nNichts zuordnen: hebt die Übernahme von .apk / .0~.9 auf (eine andere .apk-App wird wiederhergestellt, sonst fragt Windows).\nNur .apk: am sichersten, fasst .1 nie an, aber xxx.apk.1 öffnet nicht per Doppelklick.\n.1 zuordnen: ein Dispatcher prüft Name und Inhalt; .0~.9 wird vorübergehend übernommen und beim Deinstallieren zurückgesetzt.',
    '经典米色': 'Beige klassisch',
    '经典深空蓝': 'Tiefblau klassisch',
    '清爽工程蓝': 'Frisches Blau',
    '护眼深色': 'Augenschonend dunkel',
    '低饱和青灰': 'Gedämpftes Türkis',
    '琥珀暖橙': 'Warmes Amber',
    '淡紫科技': 'Flieder-Tech',
    '应用名称': 'App-Name',
    '默认名称': 'Standardname',
    '版本名 versionName': 'Versionsname',
    '版本号 versionCode': 'Versionscode',
    '包名': 'Paket',
    '应用名多语言': 'Lokalisierte Namen',
    '入口 Application': 'Application-Klasse',
    '启动 Activity': 'Start-Activity',
    '图标文件': 'Symboldatei',
    '自适应图标': 'Adaptives Symbol',
    'ABI 架构': 'ABIs',
    'SDK 版本': 'SDK-Version',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Dateigröße',
    '文件 MD5': 'Datei-MD5',
    '文件 SHA-1': 'Datei-SHA-1',
    '文件 SHA-256': 'Datei-SHA-256',
    '签名方案': 'Signaturschema',
    '证书主体 Subject': 'Zertifikat-Subject',
    '颁发者 Issuer': 'Aussteller',
    '序列号 Serial': 'Seriennummer',
    '签名算法': 'Signaturalgorithmus',
    '生效时间': 'Gültig ab',
    '到期时间': 'Gültig bis',
    '证书 MD5': 'Zertifikat-MD5',
    '证书 SHA-1': 'Zertifikat-SHA-1',
    '证书 SHA-256': 'Zertifikat-SHA-256',
    '公钥 SHA-256': 'Public-Key-SHA-256',
    '查壳结论': 'Packer-Urteil',
    '伪加固警告': 'Falsch-Hardening-Warnung',
    '重签名检测': 'Re-Signatur-Erkennung',
    '正在解析…': 'Analysiere…',
    '正在更新文件关联，请稍候…': 'Dateizuordnungen werden aktualisiert, bitte warten…',
    '正在更新文件关联…': 'Dateizuordnungen werden aktualisiert…',
    '更新超时：可能被安全软件或外壳卡住了': 'Zeitüberschreitung — evtl. blockiert Sicherheitssoftware',
    '正在关闭 APK INFO VIEWER…': 'APK INFO VIEWER wird beendet…',
    '卸载': 'Deinstallieren',
    '取消': 'Abbrechen',
    '确定': 'OK',
    '安装': 'Installieren',
    '安装完成': 'Installation abgeschlossen',
    '安装失败': 'Installation fehlgeschlagen',
    '浏览…': 'Durchsuchen…',
    '请填写安装位置': 'Bitte Installationsordner angeben',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Nur Lesen: Signatur / Berechtigungen / Packer. Installiert oder startet die APK nicht.',
    '共声明 %d 项权限': '%d Berechtigungen deklariert',
    '文件关联设置失败': 'Dateizuordnung fehlgeschlagen',
    '一键改名失败': 'Umbenennen fehlgeschlagen',
    '名称为空, 已取消': 'Name leer, abgebrochen',
    '文件名已经是目标名称，无需修改': 'Die Datei hat bereits diesen Namen',
    '文件名已经是该名称，无需修改': 'Die Datei hat bereits diesen Namen',
    '文件扩展名已经是 .apk，无需修改': 'Die Endung ist bereits .apk',
    '当前 APK 没有可导出的图标': 'Diese APK hat kein exportierbares Symbol',
    '自定义文件名': 'Eigener Dateiname',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Nur Lesen: Signatur / Berechtigungen / Packer',
}
_I18N["es"] = {
    '设置': 'Configuración',
    '自定义命名': 'Nombre personalizado',
    '按应用名命名': 'Usar nombre de la app',
    '改回 .apk': 'Restaurar .apk',
    '导出图标': 'Exportar icono',
    '复制全部': 'Copiar todo',
    '打开 APK': 'Abrir APK',
    '导出报告': 'Exportar informe',
    '未选择文件': 'Ningún archivo seleccionado',
    '点击「打开 APK」或双击 .apk 文件': 'Pulsa «Abrir APK» o haz doble clic en un archivo .apk',
    '基本信息': 'Información básica',
    '查壳 / 清单': 'Packer / Manifiesto',
    '权限列表': 'Permisos',
    '签名 / 校验': 'Firma',
    '解析失败': 'Error al analizar',
    '文件可能不是有效的 APK': 'Puede que este archivo no sea un APK válido',
    '还没有加载任何 APK': 'Aún no hay APK cargado',
    '拖进来的不是文件': 'El elemento no es un archivo',
    ' 1. 主题颜色 ': ' 1. Color del tema ',
    ' 2. 深浅色自动切换 ': ' 2. Claro/oscuro auto ',
    ' 3. 关联格式 ': ' 3. Asociación de archivos ',
    ' 4. 语言 ': ' 4. Idioma ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Se aplica al instante. Con seguimiento del sistema, el color elegido se guarda para el modo actual (oscuro/claro).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Seguir el modo oscuro/claro de Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Activado: los dos colores de abajo cambian solos; desactivado: se usa el color de arriba.',
    '深色时使用': 'En modo oscuro',
    '浅色时使用': 'En modo claro',
    '不关联任何格式（恢复系统默认）': 'No asociar nada (restaurar predeterminado de Windows)',
    '只关联 .apk（最保守）': 'Solo .apk (lo más prudente)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Asociar .apk y .1 (APK renombrados)',
    '关闭': 'Cerrar',
    '关联设置': 'Asociación de archivos',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Nota: Windows usa la última extensión, así que x.apk.1 pasa por .1.\nNo asociar: quita la toma de .apk / .0~.9 (se restaura otra app .apk; si no, Windows pregunta).\nSolo .apk: lo más seguro, nunca toca .1, pero xxx.apk.1 no abre con doble clic.\nAsociar .1: un despachador comprueba nombre y contenido; .0~.9 se toma temporalmente y se restaura al desinstalar.',
    '经典米色': 'Beige clásico',
    '经典深空蓝': 'Azul profundo clásico',
    '清爽工程蓝': 'Azul claro',
    '护眼深色': 'Oscuro descanso',
    '低饱和青灰': 'Turquesa apagado',
    '琥珀暖橙': 'Ámbar cálido',
    '淡紫科技': 'Lila tech',
    '应用名称': 'Nombre de la app',
    '默认名称': 'Nombre predeterminado',
    '版本名 versionName': 'Nombre de versión',
    '版本号 versionCode': 'Código de versión',
    '包名': 'Paquete',
    '应用名多语言': 'Nombres localizados',
    '入口 Application': 'Clase Application',
    '启动 Activity': 'Activity de inicio',
    '图标文件': 'Archivo de icono',
    '自适应图标': 'Icono adaptativo',
    'ABI 架构': 'ABIs',
    'SDK 版本': 'Versión del SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Tamaño del archivo',
    '文件 MD5': 'MD5 del archivo',
    '文件 SHA-1': 'SHA-1 del archivo',
    '文件 SHA-256': 'SHA-256 del archivo',
    '签名方案': 'Esquema de firma',
    '证书主体 Subject': 'Subject del certificado',
    '颁发者 Issuer': 'Emisor',
    '序列号 Serial': 'Número de serie',
    '签名算法': 'Algoritmo de firma',
    '生效时间': 'Válido desde',
    '到期时间': 'Válido hasta',
    '证书 MD5': 'MD5 del certificado',
    '证书 SHA-1': 'SHA-1 del certificado',
    '证书 SHA-256': 'SHA-256 del certificado',
    '公钥 SHA-256': 'SHA-256 de clave pública',
    '查壳结论': 'Veredicto de packer',
    '伪加固警告': 'Aviso de falso hardening',
    '重签名检测': 'Detección de re-firma',
    '正在解析…': 'Analizando…',
    '正在更新文件关联，请稍候…': 'Actualizando asociaciones, espera…',
    '正在更新文件关联…': 'Actualizando asociaciones…',
    '更新超时：可能被安全软件或外壳卡住了': 'Tiempo agotado — puede que un antivirus lo bloquee',
    '正在关闭 APK INFO VIEWER…': 'Cerrando APK INFO VIEWER…',
    '卸载': 'Desinstalar',
    '取消': 'Cancelar',
    '确定': 'Aceptar',
    '安装': 'Instalar',
    '安装完成': 'Instalación completada',
    '安装失败': 'Error de instalación',
    '浏览…': 'Examinar…',
    '请填写安装位置': 'Indica la carpeta de instalación',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Solo lectura: firma / permisos / packer. No instala ni ejecuta el APK.',
    '共声明 %d 项权限': '%d permisos declarados',
    '文件关联设置失败': 'Error al definir la asociación',
    '一键改名失败': 'Error al renombrar',
    '名称为空, 已取消': 'Nombre vacío, cancelado',
    '文件名已经是目标名称，无需修改': 'El archivo ya tiene ese nombre',
    '文件名已经是该名称，无需修改': 'El archivo ya tiene ese nombre',
    '文件扩展名已经是 .apk，无需修改': 'La extensión ya es .apk',
    '当前 APK 没有可导出的图标': 'Este APK no tiene icono exportable',
    '自定义文件名': 'Nombre de archivo personalizado',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Solo lectura: firma / permisos / packer',
}
_I18N["pt"] = {
    '设置': 'Configurações',
    '自定义命名': 'Nome personalizado',
    '按应用名命名': 'Usar nome do app',
    '改回 .apk': 'Restaurar .apk',
    '导出图标': 'Exportar ícone',
    '复制全部': 'Copiar tudo',
    '打开 APK': 'Abrir APK',
    '导出报告': 'Exportar relatório',
    '未选择文件': 'Nenhum arquivo selecionado',
    '点击「打开 APK」或双击 .apk 文件': 'Clique em «Abrir APK» ou dê dois cliques num arquivo .apk',
    '基本信息': 'Informações básicas',
    '查壳 / 清单': 'Packer / Manifesto',
    '权限列表': 'Permissões',
    '签名 / 校验': 'Assinatura',
    '解析失败': 'Falha na análise',
    '文件可能不是有效的 APK': 'Talvez este arquivo não seja um APK válido',
    '还没有加载任何 APK': 'Nenhum APK carregado',
    '拖进来的不是文件': 'O item não é um arquivo',
    ' 1. 主题颜色 ': ' 1. Cor do tema ',
    ' 2. 深浅色自动切换 ': ' 2. Claro/escuro automático ',
    ' 3. 关联格式 ': ' 3. Associação de arquivos ',
    ' 4. 语言 ': ' 4. Idioma ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Aplica na hora. Com o modo automático, a cor escolhida é salva para o modo atual (escuro/claro).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Seguir o modo escuro/claro do Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Ligado: as duas cores abaixo alternam sozinhas; desligado: usa a cor escolhida acima.',
    '深色时使用': 'No modo escuro',
    '浅色时使用': 'No modo claro',
    '不关联任何格式（恢复系统默认）': 'Não associar nada (restaurar o padrão do Windows)',
    '只关联 .apk（最保守）': 'Somente .apk (o mais seguro)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Associar .apk e .1 (APKs renomeados)',
    '关闭': 'Fechar',
    '关联设置': 'Associação de arquivos',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Nota: o Windows usa a última extensão, então x.apk.1 passa por .1.\nNão associar: remove a posse de .apk / .0~.9 (outro app .apk é restaurado; senão o Windows pergunta).\nSomente .apk: o mais seguro, nunca toca .1, mas xxx.apk.1 não abre com duplo clique.\nAssociar .1: um dispatcher confere nome e conteúdo; .0~.9 é tomado temporariamente e restaurado ao desinstalar.',
    '经典米色': 'Bege clássico',
    '经典深空蓝': 'Azul profundo clássico',
    '清爽工程蓝': 'Azul claro',
    '护眼深色': 'Escuro descanso',
    '低饱和青灰': 'Turquesa suave',
    '琥珀暖橙': 'Âmbar quente',
    '淡紫科技': 'Lilás tech',
    '应用名称': 'Nome do app',
    '默认名称': 'Nome padrão',
    '版本名 versionName': 'Nome da versão',
    '版本号 versionCode': 'Código da versão',
    '包名': 'Pacote',
    '应用名多语言': 'Nomes localizados',
    '入口 Application': 'Classe Application',
    '启动 Activity': 'Activity inicial',
    '图标文件': 'Arquivo de ícone',
    '自适应图标': 'Ícone adaptativo',
    'ABI 架构': 'ABIs',
    'SDK 版本': 'Versão do SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Tamanho do arquivo',
    '文件 MD5': 'MD5 do arquivo',
    '文件 SHA-1': 'SHA-1 do arquivo',
    '文件 SHA-256': 'SHA-256 do arquivo',
    '签名方案': 'Esquema de assinatura',
    '证书主体 Subject': 'Subject do certificado',
    '颁发者 Issuer': 'Emissor',
    '序列号 Serial': 'Número de série',
    '签名算法': 'Algoritmo de assinatura',
    '生效时间': 'Válido de',
    '到期时间': 'Válido até',
    '证书 MD5': 'MD5 do certificado',
    '证书 SHA-1': 'SHA-1 do certificado',
    '证书 SHA-256': 'SHA-256 do certificado',
    '公钥 SHA-256': 'SHA-256 da chave pública',
    '查壳结论': 'Veredito de packer',
    '伪加固警告': 'Aviso de falso hardening',
    '重签名检测': 'Detecção de re-assinatura',
    '正在解析…': 'Analisando…',
    '正在更新文件关联，请稍候…': 'Atualizando associações, aguarde…',
    '正在更新文件关联…': 'Atualizando associações…',
    '更新超时：可能被安全软件或外壳卡住了': 'Tempo esgotado — um antivírus pode estar bloqueando',
    '正在关闭 APK INFO VIEWER…': 'Fechando APK INFO VIEWER…',
    '卸载': 'Desinstalar',
    '取消': 'Cancelar',
    '确定': 'OK',
    '安装': 'Instalar',
    '安装完成': 'Instalação concluída',
    '安装失败': 'Falha na instalação',
    '浏览…': 'Procurar…',
    '请填写安装位置': 'Informe a pasta de instalação',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Somente leitura: assinatura / permissões / packer. Não instala nem executa o APK.',
    '共声明 %d 项权限': '%d permissões declaradas',
    '文件关联设置失败': 'Falha ao definir a associação',
    '一键改名失败': 'Falha ao renomear',
    '名称为空, 已取消': 'Nome vazio, cancelado',
    '文件名已经是目标名称，无需修改': 'O arquivo já tem esse nome',
    '文件名已经是该名称，无需修改': 'O arquivo já tem esse nome',
    '文件扩展名已经是 .apk，无需修改': 'A extensão já é .apk',
    '当前 APK 没有可导出的图标': 'Este APK não tem ícone exportável',
    '自定义文件名': 'Nome de arquivo personalizado',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Somente leitura: assinatura / permissões / packer',
}

_I18N["ru"] = {
    '设置': 'Настройки',
    '自定义命名': 'Своё имя',
    '按应用名命名': 'По имени приложения',
    '改回 .apk': 'Вернуть .apk',
    '导出图标': 'Экспорт значка',
    '复制全部': 'Копировать всё',
    '打开 APK': 'Открыть APK',
    '导出报告': 'Экспорт отчёта',
    '未选择文件': 'Файл не выбран',
    '点击「打开 APK」或双击 .apk 文件': 'Нажмите «Открыть APK» или дважды щёлкните файл .apk',
    '基本信息': 'Основное',
    '查壳 / 清单': 'Упаковщик / манифест',
    '权限列表': 'Разрешения',
    '签名 / 校验': 'Подпись',
    '解析失败': 'Ошибка разбора',
    '文件可能不是有效的 APK': 'Возможно, это не настоящий APK',
    '还没有加载任何 APK': 'APK ещё не загружен',
    '拖进来的不是文件': 'Перетащенный объект не является файлом',
    ' 1. 主题颜色 ': ' 1. Цвет темы ',
    ' 2. 深浅色自动切换 ': ' 2. Авто свет/тьма ',
    ' 3. 关联格式 ': ' 3. Сопоставление файлов ',
    ' 4. 语言 ': ' 4. Язык ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Применяется сразу. В режиме следования выбор сохраняется для текущего режима (тёмный/светлый).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Следовать тёмной/светлой теме Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Вкл.: две схемы ниже переключаются сами; выкл.: используется выбранная выше.',
    '深色时使用': 'В тёмном режиме',
    '浅色时使用': 'В светлом режиме',
    '不关联任何格式（恢复系统默认）': 'Не связывать ничего (вернуть по умолчанию Windows)',
    '只关联 .apk（最保守）': 'Только .apk (самый безопасный)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Связать .apk и .1 (переименованные APK)',
    '关闭': 'Закрыть',
    '关联设置': 'Сопоставление файлов',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Примечание: Windows смотрит последнее расширение, поэтому x.apk.1 идёт через .1.\nНе связывать: снимает перехват .apk / .0~.9 (другое приложение .apk восстанавливается, иначе Windows спросит).\nТолько .apk: безопаснее всего, .1 не трогает, но xxx.apk.1 не откроется двойным щелчком.\nСвязать .1: диспетчер проверяет имя и содержимое; .0~.9 перехватывается временно и возвращается при удалении.',
    '经典米色': 'Классический беж',
    '经典深空蓝': 'Классический синий',
    '清爽工程蓝': 'Свежий синий',
    '护眼深色': 'Тёмная для глаз',
    '低饱和青灰': 'Приглушённый бирюзовый',
    '琥珀暖橙': 'Тёплый янтарь',
    '淡紫科技': 'Лиловый тех',
    '应用名称': 'Имя приложения',
    '默认名称': 'Имя по умолчанию',
    '版本名 versionName': 'Имя версии',
    '版本号 versionCode': 'Код версии',
    '包名': 'Пакет',
    '应用名多语言': 'Локализованные имена',
    '入口 Application': 'Класс Application',
    '启动 Activity': 'Стартовая Activity',
    '图标文件': 'Файл значка',
    '自适应图标': 'Адаптивный значок',
    'ABI 架构': 'ABI',
    'SDK 版本': 'Версия SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Размер файла',
    '文件 MD5': 'MD5 файла',
    '文件 SHA-1': 'SHA-1 файла',
    '文件 SHA-256': 'SHA-256 файла',
    '签名方案': 'Схема подписи',
    '证书主体 Subject': 'Subject сертификата',
    '颁发者 Issuer': 'Издатель',
    '序列号 Serial': 'Серийный номер',
    '签名算法': 'Алгоритм подписи',
    '生效时间': 'Действует с',
    '到期时间': 'Действует до',
    '证书 MD5': 'MD5 сертификата',
    '证书 SHA-1': 'SHA-1 сертификата',
    '证书 SHA-256': 'SHA-256 сертификата',
    '公钥 SHA-256': 'SHA-256 открытого ключа',
    '查壳结论': 'Вердикт упаковщика',
    '伪加固警告': 'Признак ложного усиления',
    '重签名检测': 'Обнаружение переподписи',
    '正在解析…': 'Разбор…',
    '正在更新文件关联，请稍候…': 'Обновление сопоставлений, подождите…',
    '正在更新文件关联…': 'Обновление сопоставлений…',
    '更新超时：可能被安全软件或外壳卡住了': 'Тайм-аут — возможно, блокирует антивирус',
    '正在关闭 APK INFO VIEWER…': 'Закрытие APK INFO VIEWER…',
    '卸载': 'Удалить',
    '取消': 'Отмена',
    '确定': 'ОК',
    '安装': 'Установить',
    '安装完成': 'Установка завершена',
    '安装失败': 'Ошибка установки',
    '浏览…': 'Обзор…',
    '请填写安装位置': 'Укажите папку установки',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Только чтение: подпись / разрешения / упаковка. APK не устанавливается и не запускается.',
    '共声明 %d 项权限': 'Объявлено разрешений: %d',
    '文件关联设置失败': 'Не удалось задать сопоставление',
    '一键改名失败': 'Не удалось переименовать',
    '名称为空, 已取消': 'Имя пустое, отменено',
    '文件名已经是目标名称，无需修改': 'У файла уже такое имя',
    '文件名已经是该名称，无需修改': 'У файла уже такое имя',
    '文件扩展名已经是 .apk，无需修改': 'Расширение уже .apk',
    '当前 APK 没有可导出的图标': 'В этом APK нет значка для экспорта',
    '自定义文件名': 'Своё имя файла',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Только чтение: подпись / разрешения / упаковка',
}
_I18N["it"] = {
    '设置': 'Impostazioni',
    '自定义命名': 'Nome personalizzato',
    '按应用名命名': "Usa nome dell'app",
    '改回 .apk': 'Ripristina .apk',
    '导出图标': 'Esporta icona',
    '复制全部': 'Copia tutto',
    '打开 APK': 'Apri APK',
    '导出报告': 'Esporta report',
    '未选择文件': 'Nessun file selezionato',
    '点击「打开 APK」或双击 .apk 文件': 'Premi «Apri APK» o fai doppio clic su un file .apk',
    '基本信息': 'Informazioni di base',
    '查壳 / 清单': 'Packer / Manifesto',
    '权限列表': 'Permessi',
    '签名 / 校验': 'Firma',
    '解析失败': 'Analisi non riuscita',
    '文件可能不是有效的 APK': 'Forse questo file non è un APK valido',
    '还没有加载任何 APK': 'Nessun APK caricato',
    '拖进来的不是文件': "L'elemento trascinato non è un file",
    ' 1. 主题颜色 ': ' 1. Colore del tema ',
    ' 2. 深浅色自动切换 ': ' 2. Chiaro/scuro auto ',
    ' 3. 关联格式 ': ' 3. Associazione file ',
    ' 4. 语言 ': ' 4. Lingua ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Si applica subito. Con il modo automatico il colore scelto viene salvato per il modo attuale (scuro/chiaro).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Segui il modo scuro/chiaro di Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Attivo: i due colori sotto si alternano da soli; disattivo: si usa il colore scelto sopra.',
    '深色时使用': 'In modalità scura',
    '浅色时使用': 'In modalità chiara',
    '不关联任何格式（恢复系统默认）': 'Non associare nulla (ripristina il default di Windows)',
    '只关联 .apk（最保守）': 'Solo .apk (il più prudente)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Associa .apk e .1 (APK rinominati)',
    '关闭': 'Chiudi',
    '关联设置': 'Associazione file',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': "Nota: Windows usa l'ultima estensione, quindi x.apk.1 passa da .1.\nNon associare: rimuove la presa su .apk / .0~.9 (un'altra app .apk viene ripristinata, altrimenti Windows chiede).\nSolo .apk: il più sicuro, non tocca mai .1, ma xxx.apk.1 non si apre col doppio clic.\nAssocia .1: un dispatcher controlla nome e contenuto; .0~.9 viene preso temporaneamente e ripristinato alla disinstallazione.",
    '经典米色': 'Beige classico',
    '经典深空蓝': 'Blu profondo classico',
    '清爽工程蓝': 'Blu fresco',
    '护眼深色': 'Scuro riposante',
    '低饱和青灰': 'Turchese smorzato',
    '琥珀暖橙': 'Ambra calda',
    '淡紫科技': 'Lilla tech',
    '应用名称': 'Nome app',
    '默认名称': 'Nome predefinito',
    '版本名 versionName': 'Nome versione',
    '版本号 versionCode': 'Codice versione',
    '包名': 'Pacchetto',
    '应用名多语言': 'Nomi localizzati',
    '入口 Application': 'Classe Application',
    '启动 Activity': 'Activity di avvio',
    '图标文件': 'File icona',
    '自适应图标': 'Icona adattiva',
    'ABI 架构': 'ABI',
    'SDK 版本': 'Versione SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Dimensione file',
    '文件 MD5': 'MD5 file',
    '文件 SHA-1': 'SHA-1 file',
    '文件 SHA-256': 'SHA-256 file',
    '签名方案': 'Schema di firma',
    '证书主体 Subject': 'Subject certificato',
    '颁发者 Issuer': 'Emittente',
    '序列号 Serial': 'Numero di serie',
    '签名算法': 'Algoritmo di firma',
    '生效时间': 'Valido da',
    '到期时间': 'Valido fino',
    '证书 MD5': 'MD5 certificato',
    '证书 SHA-1': 'SHA-1 certificato',
    '证书 SHA-256': 'SHA-256 certificato',
    '公钥 SHA-256': 'SHA-256 chiave pubblica',
    '查壳结论': 'Verdetto packer',
    '伪加固警告': 'Avviso falso hardening',
    '重签名检测': 'Rilevamento ri-firma',
    '正在解析…': 'Analisi…',
    '正在更新文件关联，请稍候…': 'Aggiornamento associazioni, attendere…',
    '正在更新文件关联…': 'Aggiornamento associazioni…',
    '更新超时：可能被安全软件或外壳卡住了': "Tempo scaduto — forse l'antivirus blocca",
    '正在关闭 APK INFO VIEWER…': 'Chiusura di APK INFO VIEWER…',
    '卸载': 'Disinstalla',
    '取消': 'Annulla',
    '确定': 'OK',
    '安装': 'Installa',
    '安装完成': 'Installazione completata',
    '安装失败': 'Installazione non riuscita',
    '浏览…': 'Sfoglia…',
    '请填写安装位置': 'Indica la cartella di installazione',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': "v%s    ·    Sola lettura: firma / permessi / packer. Non installa né esegue l'APK.",
    '共声明 %d 项权限': '%d permessi dichiarati',
    '文件关联设置失败': 'Impostazione associazione non riuscita',
    '一键改名失败': 'Rinomina non riuscita',
    '名称为空, 已取消': 'Nome vuoto, annullato',
    '文件名已经是目标名称，无需修改': 'Il file ha già quel nome',
    '文件名已经是该名称，无需修改': 'Il file ha già quel nome',
    '文件扩展名已经是 .apk，无需修改': "L'estensione è già .apk",
    '当前 APK 没有可导出的图标': 'Questo APK non ha icone esportabili',
    '自定义文件名': 'Nome file personalizzato',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Sola lettura: firma / permessi / packer',
}
_I18N["nl"] = {
    '设置': 'Instellingen',
    '自定义命名': 'Eigen naam',
    '按应用名命名': 'App-naam gebruiken',
    '改回 .apk': '.apk herstellen',
    '导出图标': 'Pictogram exporteren',
    '复制全部': 'Alles kopiëren',
    '打开 APK': 'APK openen',
    '导出报告': 'Rapport exporteren',
    '未选择文件': 'Geen bestand gekozen',
    '点击「打开 APK」或双击 .apk 文件': "Klik op 'APK openen' of dubbelklik een .apk-bestand",
    '基本信息': 'Basisinfo',
    '查壳 / 清单': 'Packer / Manifest',
    '权限列表': 'Machtigingen',
    '签名 / 校验': 'Handtekening',
    '解析失败': 'Parsen mislukt',
    '文件可能不是有效的 APK': 'Dit bestand is mogelijk geen geldige APK',
    '还没有加载任何 APK': 'Nog geen APK geladen',
    '拖进来的不是文件': 'Het gesleepte item is geen bestand',
    ' 1. 主题颜色 ': ' 1. Themakleur ',
    ' 2. 深浅色自动切换 ': ' 2. Auto licht/donker ',
    ' 3. 关联格式 ': ' 3. Bestandskoppeling ',
    ' 4. 语言 ': ' 4. Taal ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Direct toegepast. Bij systeemvolgen wordt de kleur opgeslagen voor de huidige modus (donker/licht).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Volg de donkere/lichte modus van Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Aan: de twee kleuren hieronder wisselen automatisch; uit: de kleur hierboven geldt.',
    '深色时使用': 'In donkere modus',
    '浅色时使用': 'In lichte modus',
    '不关联任何格式（恢复系统默认）': 'Niets koppelen (Windows-standaard herstellen)',
    '只关联 .apk（最保守）': 'Alleen .apk (veiligst)',
    '关联 .apk 和 .1（支持被重命名的 APK）': ".apk en .1 koppelen (hernoemde APK's)",
    '关闭': 'Sluiten',
    '关联设置': 'Bestandskoppeling',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Let op: Windows kijkt naar de laatste extensie, dus x.apk.1 gaat via .1.\nNiets koppelen: haalt de overname van .apk / .0~.9 weg (een andere .apk-app wordt hersteld, anders vraagt Windows).\nAlleen .apk: veiligst, raakt .1 nooit, maar xxx.apk.1 opent niet met dubbelklik.\n.1 koppelen: een dispatcher controleert naam en inhoud; .0~.9 wordt tijdelijk overgenomen en bij verwijderen teruggezet.',
    '经典米色': 'Klassiek beige',
    '经典深空蓝': 'Klassiek diepblauw',
    '清爽工程蓝': 'Fris blauw',
    '护眼深色': 'Rustgevend donker',
    '低饱和青灰': 'Gedempt teal',
    '琥珀暖橙': 'Warm amber',
    '淡紫科技': 'Lila tech',
    '应用名称': 'App-naam',
    '默认名称': 'Standaardnaam',
    '版本名 versionName': 'Versienaam',
    '版本号 versionCode': 'Versiecode',
    '包名': 'Pakket',
    '应用名多语言': 'Gelokaliseerde namen',
    '入口 Application': 'Application-klasse',
    '启动 Activity': 'Start-Activity',
    '图标文件': 'Pictogrambestand',
    '自适应图标': 'Adaptief pictogram',
    'ABI 架构': "ABI's",
    'SDK 版本': 'SDK-versie',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Bestandsgrootte',
    '文件 MD5': 'Bestands-MD5',
    '文件 SHA-1': 'Bestands-SHA-1',
    '文件 SHA-256': 'Bestands-SHA-256',
    '签名方案': 'Handtekeningenschema',
    '证书主体 Subject': 'Certificaat-Subject',
    '颁发者 Issuer': 'Uitgever',
    '序列号 Serial': 'Serienummer',
    '签名算法': 'Handtekeningalgoritme',
    '生效时间': 'Geldig vanaf',
    '到期时间': 'Geldig tot',
    '证书 MD5': 'Certificaat-MD5',
    '证书 SHA-1': 'Certificaat-SHA-1',
    '证书 SHA-256': 'Certificaat-SHA-256',
    '公钥 SHA-256': 'Publieke-sleutel-SHA-256',
    '查壳结论': 'Packer-oordeel',
    '伪加固警告': 'Valse-hardening-warschuwing',
    '重签名检测': 'Herondertekeningsdetectie',
    '正在解析…': 'Parsen…',
    '正在更新文件关联，请稍候…': 'Koppelingen bijwerken, even geduld…',
    '正在更新文件关联…': 'Koppelingen bijwerken…',
    '更新超时：可能被安全软件或外壳卡住了': 'Time-out — mogelijk blokkeert beveiligingssoftware',
    '正在关闭 APK INFO VIEWER…': 'APK INFO VIEWER wordt gesloten…',
    '卸载': 'Verwijderen',
    '取消': 'Annuleren',
    '确定': 'OK',
    '安装': 'Installeren',
    '安装完成': 'Installatie voltooid',
    '安装失败': 'Installatie mislukt',
    '浏览…': 'Bladeren…',
    '请填写安装位置': 'Geef de installatiemap op',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Alleen-lezen: handtekening / machtigingen / packer. Installeert of start de APK niet.',
    '共声明 %d 项权限': '%d machtigingen gedeclareerd',
    '文件关联设置失败': 'Koppeling instellen mislukt',
    '一键改名失败': 'Naam wijzigen mislukt',
    '名称为空, 已取消': 'Naam leeg, geannuleerd',
    '文件名已经是目标名称，无需修改': 'Het bestand heeft al die naam',
    '文件名已经是该名称，无需修改': 'Het bestand heeft al die naam',
    '文件扩展名已经是 .apk，无需修改': 'De extensie is al .apk',
    '当前 APK 没有可导出的图标': 'Deze APK heeft geen exporteerbaar pictogram',
    '自定义文件名': 'Eigen bestandsnaam',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Alleen-lezen: handtekening / machtigingen / packer',
}
_I18N["hi"] = {
    '设置': 'सेटिंग्स',
    '自定义命名': 'कस्टम नाम',
    '按应用名命名': 'ऐप नाम से रखें',
    '改回 .apk': '.apk पर लौटाएँ',
    '导出图标': 'आइकन निर्यात करें',
    '复制全部': 'सब कॉपी करें',
    '打开 APK': 'APK खोलें',
    '导出报告': 'रिपोर्ट निर्यात करें',
    '未选择文件': 'कोई फ़ाइल नहीं चुनी',
    '点击「打开 APK」或双击 .apk 文件': '"APK खोलें" दबाएँ या .apk फ़ाइल पर डबल क्लिक करें',
    '基本信息': 'मूल जानकारी',
    '查壳 / 清单': 'पैकर / मैनिफ़ेस्ट',
    '权限列表': 'अनुमतियाँ',
    '签名 / 校验': 'हस्ताक्षर',
    '解析失败': 'विश्लेषण विफल',
    '文件可能不是有效的 APK': 'यह फ़ाइल मान्य APK नहीं हो सकती',
    '还没有加载任何 APK': 'अभी कोई APK लोड नहीं हुआ',
    '拖进来的不是文件': 'खींची गई वस्तु फ़ाइल नहीं है',
    ' 1. 主题颜色 ': ' 1. थीम रंग ',
    ' 2. 深浅色自动切换 ': ' 2. ऑटो लाइट/डार्क ',
    ' 3. 关联格式 ': ' 3. फ़ाइल संबद्धता ',
    ' 4. 语言 ': ' 4. भाषा ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'तुरंत लागू। सिस्टम फ़ॉलो के साथ चुना रंग मौजूदा मोड (डार्क/लाइट) में सहेजा जाता है।',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Windows के डार्क/लाइट मोड का पालन करें',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'चालू: नीचे के दो रंग अपने आप बदलते हैं; बंद: ऊपर चुना रंग लागू होता है।',
    '深色时使用': 'डार्क मोड में',
    '浅色时使用': 'लाइट मोड में',
    '不关联任何格式（恢复系统默认）': 'कुछ भी संबद्ध न करें (Windows डिफ़ॉल्ट बहाल करें)',
    '只关联 .apk（最保守）': 'केवल .apk (सबसे सुरक्षित)',
    '关联 .apk 和 .1（支持被重命名的 APK）': '.apk और .1 संबद्ध करें (नाम बदले APK)',
    '关闭': 'बंद करें',
    '关联设置': 'फ़ाइल संबद्धता',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'नोट: Windows अंतिम एक्सटेंशन देखता है, इसलिए x.apk.1 वास्तव में .1 से जाता है।\nसंबद्ध न करें: .apk / .0~.9 पर इस ऐप का कब्ज़ा हटाता है (कोई दूसरा .apk ऐप हो तो वह बहाल होगा, वरना Windows पूछेगा)।\nकेवल .apk: सबसे सुरक्षित, .1 को कभी नहीं छूता, पर xxx.apk.1 डबल क्लिक से नहीं खुलेगा।\n.1 संबद्ध करें: डिस्पैचर नाम और सामग्री जाँचता है; .0~.9 अस्थायी रूप से लिया जाता है और अनइंस्टॉल पर बहाल होता है।',
    '经典米色': 'क्लासिक बेज',
    '经典深空蓝': 'क्लासिक गहरा नीला',
    '清爽工程蓝': 'ताज़ा नीला',
    '护眼深色': 'आँखों के लिए डार्क',
    '低饱和青灰': 'हल्का टील',
    '琥珀暖橙': 'गर्म एम्बर',
    '淡紫科技': 'लीलैक टेक',
    '应用名称': 'ऐप नाम',
    '默认名称': 'डिफ़ॉल्ट नाम',
    '版本名 versionName': 'संस्करण नाम',
    '版本号 versionCode': 'संस्करण कोड',
    '包名': 'पैकेज',
    '应用名多语言': 'स्थानीयकृत नाम',
    '入口 Application': 'Application क्लास',
    '启动 Activity': 'लॉन्च Activity',
    '图标文件': 'आइकन फ़ाइल',
    '自适应图标': 'अडैप्टिव आइकन',
    'ABI 架构': 'ABI',
    'SDK 版本': 'SDK संस्करण',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'फ़ाइल आकार',
    '文件 MD5': 'फ़ाइल MD5',
    '文件 SHA-1': 'फ़ाइल SHA-1',
    '文件 SHA-256': 'फ़ाइल SHA-256',
    '签名方案': 'हस्ताक्षर योजना',
    '证书主体 Subject': 'प्रमाणपत्र Subject',
    '颁发者 Issuer': 'जारीकर्ता',
    '序列号 Serial': 'क्रम संख्या',
    '签名算法': 'हस्ताक्षर एल्गोरिदम',
    '生效时间': 'से मान्य',
    '到期时间': 'तक मान्य',
    '证书 MD5': 'प्रमाणपत्र MD5',
    '证书 SHA-1': 'प्रमाणपत्र SHA-1',
    '证书 SHA-256': 'प्रमाणपत्र SHA-256',
    '公钥 SHA-256': 'सार्वजनिक कुंजी SHA-256',
    '查壳结论': 'पैकर निर्णय',
    '伪加固警告': 'नकली हार्डनिंग चेतावनी',
    '重签名检测': 'पुनः-हस्ताक्षर पहचान',
    '正在解析…': 'विश्लेषण हो रहा है…',
    '正在更新文件关联，请稍候…': 'फ़ाइल संबद्धता अपडेट हो रही है, प्रतीक्षा करें…',
    '正在更新文件关联…': 'फ़ाइल संबद्धता अपडेट हो रही है…',
    '更新超时：可能被安全软件或外壳卡住了': 'समय समाप्त — सुरक्षा सॉफ़्टवेयर रोक रहा हो सकता है',
    '正在关闭 APK INFO VIEWER…': 'APK INFO VIEWER बंद हो रहा है…',
    '卸载': 'अनइंस्टॉल',
    '取消': 'रद्द करें',
    '确定': 'ठीक है',
    '安装': 'इंस्टॉल',
    '安装完成': 'इंस्टॉल पूरा',
    '安装失败': 'इंस्टॉल विफल',
    '浏览…': 'ब्राउज़ करें…',
    '请填写安装位置': 'इंस्टॉल फ़ोल्डर लिखें',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    केवल पढ़ने के लिए: हस्ताक्षर / अनुमतियाँ / पैकर। APK इंस्टॉल या चलाता नहीं।',
    '共声明 %d 项权限': '%d अनुमतियाँ घोषित',
    '文件关联设置失败': 'फ़ाइल संबद्धता सेट नहीं हुई',
    '一键改名失败': 'नाम बदलना विफल',
    '名称为空, 已取消': 'नाम खाली, रद्द',
    '文件名已经是目标名称，无需修改': 'फ़ाइल का नाम पहले से वही है',
    '文件名已经是该名称，无需修改': 'फ़ाइल का नाम पहले से वही है',
    '文件扩展名已经是 .apk，无需修改': 'एक्सटेंशन पहले से .apk है',
    '当前 APK 没有可导出的图标': 'इस APK में निर्यात करने योग्य आइकन नहीं',
    '自定义文件名': 'कस्टम फ़ाइल नाम',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'केवल पढ़ने के लिए: हस्ताक्षर / अनुमतियाँ / पैकर',
}

_I18N["th"] = {
    '设置': 'การตั้งค่า',
    '自定义命名': 'ชื่อกำหนดเอง',
    '按应用名命名': 'ใช้ชื่อแอป',
    '改回 .apk': 'กลับเป็น .apk',
    '导出图标': 'ส่งออกไอคอน',
    '复制全部': 'คัดลอกทั้งหมด',
    '打开 APK': 'เปิด APK',
    '导出报告': 'ส่งออกรายงาน',
    '未选择文件': 'ยังไม่ได้เลือกไฟล์',
    '点击「打开 APK」或双击 .apk 文件': 'กด «เปิด APK» หรือดับเบิลคลิกไฟล์ .apk',
    '基本信息': 'ข้อมูลพื้นฐาน',
    '查壳 / 清单': 'Packer / Manifest',
    '权限列表': 'สิทธิ์',
    '签名 / 校验': 'ลายเซ็น',
    '解析失败': 'วิเคราะห์ไม่สำเร็จ',
    '文件可能不是有效的 APK': 'ไฟล์นี้อาจไม่ใช่ APK ที่ถูกต้อง',
    '还没有加载任何 APK': 'ยังไม่ได้โหลด APK',
    '拖进来的不是文件': 'สิ่งที่ลากมาไม่ใช่ไฟล์',
    ' 1. 主题颜色 ': ' 1. สีธีม ',
    ' 2. 深浅色自动切换 ': ' 2. สว่าง/มืดอัตโนมัติ ',
    ' 3. 关联格式 ': ' 3. การเชื่อมโยงไฟล์ ',
    ' 4. 语言 ': ' 4. ภาษา ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'มีผลทันที เมื่อติดตามระบบ สีที่เลือกจะถูกบันทึกสำหรับโหมดปัจจุบัน (มืด/สว่าง)',
    '跟随 Windows 系统自动切换深色 / 浅色': 'ตามโหมดมืด/สว่างของ Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'เปิด: สองสีด้านล่างสลับเอง ปิด: ใช้สีที่เลือกด้านบน',
    '深色时使用': 'ในโหมดมืด',
    '浅色时使用': 'ในโหมดสว่าง',
    '不关联任何格式（恢复系统默认）': 'ไม่เชื่อมโยงใด ๆ (คืนค่าเริ่มต้นของ Windows)',
    '只关联 .apk（最保守）': 'เฉพาะ .apk (ปลอดภัยที่สุด)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'เชื่อมโยง .apk และ .1 (APK ที่เปลี่ยนชื่อ)',
    '关闭': 'ปิด',
    '关联设置': 'การเชื่อมโยงไฟล์',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'หมายเหตุ: Windows ดูนามสกุลสุดท้าย จึงทำให้ x.apk.1 วิ่งผ่าน .1\nไม่เชื่อมโยง: ถอนการครอบครอง .apk / .0~.9 (ถ้ามีแอป .apk อื่นจะคืนให้ ไม่เช่นนั้น Windows จะถาม)\nเฉพาะ .apk: ปลอดภัยสุด ไม่แตะ .1 เลย แต่ xxx.apk.1 ดับเบิลคลิกเปิดไม่ได้\nเชื่อมโยง .1: ตัวกระจายจะตรวจชื่อและเนื้อหา; .0~.9 ถูกครอบครองชั่วคราวและคืนเมื่อถอนการติดตั้ง',
    '经典米色': 'เบจคลาสสิก',
    '经典深空蓝': 'น้ำเงินเข้มคลาสสิก',
    '清爽工程蓝': 'ฟ้าสด',
    '护眼深色': 'มืดถนอมสายตา',
    '低饱和青灰': 'เขียวหม่น',
    '琥珀暖橙': 'อำพันอุ่น',
    '淡紫科技': 'ม่วงไลแลคเทค',
    '应用名称': 'ชื่อแอป',
    '默认名称': 'ชื่อเริ่มต้น',
    '版本名 versionName': 'ชื่อเวอร์ชัน',
    '版本号 versionCode': 'รหัสเวอร์ชัน',
    '包名': 'แพ็กเกจ',
    '应用名多语言': 'ชื่อหลายภาษา',
    '入口 Application': 'คลาส Application',
    '启动 Activity': 'Activity เริ่มต้น',
    '图标文件': 'ไฟล์ไอคอน',
    '自适应图标': 'ไอคอนปรับเปลี่ยนได้',
    'ABI 架构': 'ABI',
    'SDK 版本': 'เวอร์ชัน SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'ขนาดไฟล์',
    '文件 MD5': 'MD5 ไฟล์',
    '文件 SHA-1': 'SHA-1 ไฟล์',
    '文件 SHA-256': 'SHA-256 ไฟล์',
    '签名方案': 'รูปแบบลายเซ็น',
    '证书主体 Subject': 'Subject ของใบรับรอง',
    '颁发者 Issuer': 'ผู้ออก',
    '序列号 Serial': 'หมายเลขซีเรียล',
    '签名算法': 'อัลกอริทึมลายเซ็น',
    '生效时间': 'ใช้ได้ตั้งแต่',
    '到期时间': 'ใช้ได้ถึง',
    '证书 MD5': 'MD5 ใบรับรอง',
    '证书 SHA-1': 'SHA-1 ใบรับรอง',
    '证书 SHA-256': 'SHA-256 ใบรับรอง',
    '公钥 SHA-256': 'SHA-256 กุญแจสาธารณะ',
    '查壳结论': 'คำตัดสิน Packer',
    '伪加固警告': 'คำเตือน harden ปลอม',
    '重签名检测': 'ตรวจพบการเซ็นใหม่',
    '正在解析…': 'กำลังวิเคราะห์…',
    '正在更新文件关联，请稍候…': 'กำลังอัปเดตการเชื่อมโยง รอสักครู่…',
    '正在更新文件关联…': 'กำลังอัปเดตการเชื่อมโยง…',
    '更新超时：可能被安全软件或外壳卡住了': 'หมดเวลา — อาจมีโปรแกรมความปลอดภัยบล็อก',
    '正在关闭 APK INFO VIEWER…': 'กำลังปิด APK INFO VIEWER…',
    '卸载': 'ถอนการติดตั้ง',
    '取消': 'ยกเลิก',
    '确定': 'ตกลง',
    '安装': 'ติดตั้ง',
    '安装完成': 'ติดตั้งเสร็จ',
    '安装失败': 'ติดตั้งล้มเหลว',
    '浏览…': 'เรียกดู…',
    '请填写安装位置': 'กรอกโฟลเดอร์ติดตั้ง',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    อ่านเท่านั้น: ลายเซ็น / สิทธิ์ / packer ไม่ติดตั้งหรือรัน APK',
    '共声明 %d 项权限': 'ประกาศสิทธิ์ %d รายการ',
    '文件关联设置失败': 'ตั้งค่าการเชื่อมโยงไม่สำเร็จ',
    '一键改名失败': 'เปลี่ยนชื่อไม่สำเร็จ',
    '名称为空, 已取消': 'ชื่อว่าง ยกเลิกแล้ว',
    '文件名已经是目标名称，无需修改': 'ไฟล์มีชื่อนี้อยู่แล้ว',
    '文件名已经是该名称，无需修改': 'ไฟล์มีชื่อนี้อยู่แล้ว',
    '文件扩展名已经是 .apk，无需修改': 'นามสกุลเป็น .apk อยู่แล้ว',
    '当前 APK 没有可导出的图标': 'APK นี้ไม่มีไอคอนให้ส่งออก',
    '自定义文件名': 'ชื่อไฟล์กำหนดเอง',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'อ่านเท่านั้น: ลายเซ็น / สิทธิ์ / packer',
}

_I18N["vi"] = {
    '设置': 'Cài đặt',
    '自定义命名': 'Tên tùy chỉnh',
    '按应用名命名': 'Dùng tên ứng dụng',
    '改回 .apk': 'Khôi phục .apk',
    '导出图标': 'Xuất biểu tượng',
    '复制全部': 'Sao chép tất cả',
    '打开 APK': 'Mở APK',
    '导出报告': 'Xuất báo cáo',
    '未选择文件': 'Chưa chọn tệp',
    '点击「打开 APK」或双击 .apk 文件': 'Nhấn «Mở APK» hoặc nhấp đúp tệp .apk',
    '基本信息': 'Thông tin cơ bản',
    '查壳 / 清单': 'Packer / Manifest',
    '权限列表': 'Quyền',
    '签名 / 校验': 'Chữ ký',
    '解析失败': 'Phân tích thất bại',
    '文件可能不是有效的 APK': 'Tệp này có thể không phải APK hợp lệ',
    '还没有加载任何 APK': 'Chưa tải APK nào',
    '拖进来的不是文件': 'Mục được kéo vào không phải tệp',
    ' 1. 主题颜色 ': ' 1. Màu chủ đề ',
    ' 2. 深浅色自动切换 ': ' 2. Tự động sáng/tối ',
    ' 3. 关联格式 ': ' 3. Liên kết tệp ',
    ' 4. 语言 ': ' 4. Ngôn ngữ ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Áp dụng ngay. Khi theo hệ thống, màu đã chọn được lưu cho chế độ hiện tại (tối/sáng).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Theo chế độ tối/sáng của Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Bật: hai màu bên dưới tự đổi; tắt: dùng màu đã chọn ở trên.',
    '深色时使用': 'Ở chế độ tối',
    '浅色时使用': 'Ở chế độ sáng',
    '不关联任何格式（恢复系统默认）': 'Không liên kết gì (khôi phục mặc định Windows)',
    '只关联 .apk（最保守）': 'Chỉ .apk (an toàn nhất)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Liên kết .apk và .1 (APK đã đổi tên)',
    '关闭': 'Đóng',
    '关联设置': 'Liên kết tệp',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Lưu ý: Windows dựa vào phần mở rộng cuối, nên x.apk.1 đi qua .1.\nKhông liên kết: gỡ việc chiếm .apk / .0~.9 (ứng dụng .apk khác được khôi phục, nếu không Windows sẽ hỏi).\nChỉ .apk: an toàn nhất, không đụng .1, nhưng xxx.apk.1 không mở bằng nhấp đúp.\nLiên kết .1: bộ điều phối kiểm tra tên và nội dung; .0~.9 bị chiếm tạm thời và hoàn trả khi gỡ cài đặt.',
    '经典米色': 'Be cổ điển',
    '经典深空蓝': 'Xanh đêm cổ điển',
    '清爽工程蓝': 'Xanh tươi',
    '护眼深色': 'Tối dịu mắt',
    '低饱和青灰': 'Xanh ngọc dịu',
    '琥珀暖橙': 'Hổ phách ấm',
    '淡紫科技': 'Tím tech',
    '应用名称': 'Tên ứng dụng',
    '默认名称': 'Tên mặc định',
    '版本名 versionName': 'Tên phiên bản',
    '版本号 versionCode': 'Mã phiên bản',
    '包名': 'Gói',
    '应用名多语言': 'Tên bản địa hóa',
    '入口 Application': 'Lớp Application',
    '启动 Activity': 'Activity khởi chạy',
    '图标文件': 'Tệp biểu tượng',
    '自适应图标': 'Biểu tượng thích ứng',
    'ABI 架构': 'ABI',
    'SDK 版本': 'Phiên bản SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Kích thước tệp',
    '文件 MD5': 'MD5 tệp',
    '文件 SHA-1': 'SHA-1 tệp',
    '文件 SHA-256': 'SHA-256 tệp',
    '签名方案': 'Lược đồ chữ ký',
    '证书主体 Subject': 'Subject chứng chỉ',
    '颁发者 Issuer': 'Nhà phát hành',
    '序列号 Serial': 'Số sê-ri',
    '签名算法': 'Thuật toán chữ ký',
    '生效时间': 'Hiệu lực từ',
    '到期时间': 'Hiệu lực đến',
    '证书 MD5': 'MD5 chứng chỉ',
    '证书 SHA-1': 'SHA-1 chứng chỉ',
    '证书 SHA-256': 'SHA-256 chứng chỉ',
    '公钥 SHA-256': 'SHA-256 khóa công khai',
    '查壳结论': 'Kết luận packer',
    '伪加固警告': 'Cảnh báo harden giả',
    '重签名检测': 'Phát hiện ký lại',
    '正在解析…': 'Đang phân tích…',
    '正在更新文件关联，请稍候…': 'Đang cập nhật liên kết, vui lòng đợi…',
    '正在更新文件关联…': 'Đang cập nhật liên kết…',
    '更新超时：可能被安全软件或外壳卡住了': 'Hết thời gian — có thể phần mềm bảo mật đang chặn',
    '正在关闭 APK INFO VIEWER…': 'Đang đóng APK INFO VIEWER…',
    '卸载': 'Gỡ cài đặt',
    '取消': 'Hủy',
    '确定': 'OK',
    '安装': 'Cài đặt',
    '安装完成': 'Cài đặt hoàn tất',
    '安装失败': 'Cài đặt thất bại',
    '浏览…': 'Duyệt…',
    '请填写安装位置': 'Nhập thư mục cài đặt',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Chỉ đọc: chữ ký / quyền / packer. Không cài hay chạy APK.',
    '共声明 %d 项权限': 'Đã khai báo %d quyền',
    '文件关联设置失败': 'Không đặt được liên kết',
    '一键改名失败': 'Đổi tên thất bại',
    '名称为空, 已取消': 'Tên trống, đã hủy',
    '文件名已经是目标名称，无需修改': 'Tệp đã có tên đó',
    '文件名已经是该名称，无需修改': 'Tệp đã có tên đó',
    '文件扩展名已经是 .apk，无需修改': 'Phần mở rộng đã là .apk',
    '当前 APK 没有可导出的图标': 'APK này không có biểu tượng để xuất',
    '自定义文件名': 'Tên tệp tùy chỉnh',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Chỉ đọc: chữ ký / quyền / packer',
}

_I18N["id"] = {
    '设置': 'Pengaturan',
    '自定义命名': 'Nama kustom',
    '按应用名命名': 'Pakai nama aplikasi',
    '改回 .apk': 'Kembalikan .apk',
    '导出图标': 'Ekspor ikon',
    '复制全部': 'Salin semua',
    '打开 APK': 'Buka APK',
    '导出报告': 'Ekspor laporan',
    '未选择文件': 'Belum ada file dipilih',
    '点击「打开 APK」或双击 .apk 文件': 'Klik «Buka APK» atau klik dua kali file .apk',
    '基本信息': 'Info dasar',
    '查壳 / 清单': 'Packer / Manifes',
    '权限列表': 'Izin',
    '签名 / 校验': 'Tanda tangan',
    '解析失败': 'Gagal mengurai',
    '文件可能不是有效的 APK': 'File ini mungkin bukan APK yang valid',
    '还没有加载任何 APK': 'Belum ada APK dimuat',
    '拖进来的不是文件': 'Item yang dilepas bukan file',
    ' 1. 主题颜色 ': ' 1. Warna tema ',
    ' 2. 深浅色自动切换 ': ' 2. Otomatis terang/gelap ',
    ' 3. 关联格式 ': ' 3. Asosiasi file ',
    ' 4. 语言 ': ' 4. Bahasa ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Langsung berlaku. Saat mengikuti sistem, warna pilihan disimpan untuk mode saat ini (gelap/terang).',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Ikuti mode gelap/terang Windows',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Aktif: dua warna di bawah berganti sendiri; nonaktif: warna di atas yang dipakai.',
    '深色时使用': 'Di mode gelap',
    '浅色时使用': 'Di mode terang',
    '不关联任何格式（恢复系统默认）': 'Jangan asosiasikan apa pun (pulihkan default Windows)',
    '只关联 .apk（最保守）': 'Hanya .apk (paling aman)',
    '关联 .apk 和 .1（支持被重命名的 APK）': 'Asosiasikan .apk dan .1 (APK yang diganti nama)',
    '关闭': 'Tutup',
    '关联设置': 'Asosiasi file',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': 'Catatan: Windows memakai ekstensi terakhir, jadi x.apk.1 lewat .1.\nTanpa asosiasi: melepas penguasaan .apk / .0~.9 (aplikasi .apk lain dipulihkan, jika tidak Windows bertanya).\nHanya .apk: paling aman, tidak menyentuh .1, tetapi xxx.apk.1 tidak terbuka dengan klik ganda.\nAsosiasi .1: dispatcher memeriksa nama dan isi; .0~.9 diambil sementara dan dikembalikan saat copot pemasangan.',
    '经典米色': 'Beige klasik',
    '经典深空蓝': 'Biru gelap klasik',
    '清爽工程蓝': 'Biru segar',
    '护眼深色': 'Gelap nyaman mata',
    '低饱和青灰': 'Teal lembut',
    '琥珀暖橙': 'Amber hangat',
    '淡紫科技': 'Ungu tech',
    '应用名称': 'Nama aplikasi',
    '默认名称': 'Nama bawaan',
    '版本名 versionName': 'Nama versi',
    '版本号 versionCode': 'Kode versi',
    '包名': 'Paket',
    '应用名多语言': 'Nama terlokalisasi',
    '入口 Application': 'Kelas Application',
    '启动 Activity': 'Activity peluncur',
    '图标文件': 'File ikon',
    '自适应图标': 'Ikon adaptif',
    'ABI 架构': 'ABI',
    'SDK 版本': 'Versi SDK',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Ukuran file',
    '文件 MD5': 'MD5 file',
    '文件 SHA-1': 'SHA-1 file',
    '文件 SHA-256': 'SHA-256 file',
    '签名方案': 'Skema tanda tangan',
    '证书主体 Subject': 'Subject sertifikat',
    '颁发者 Issuer': 'Penerbit',
    '序列号 Serial': 'Nomor seri',
    '签名算法': 'Algoritme tanda tangan',
    '生效时间': 'Berlaku mulai',
    '到期时间': 'Berlaku sampai',
    '证书 MD5': 'MD5 sertifikat',
    '证书 SHA-1': 'SHA-1 sertifikat',
    '证书 SHA-256': 'SHA-256 sertifikat',
    '公钥 SHA-256': 'SHA-256 kunci publik',
    '查壳结论': 'Putusan packer',
    '伪加固警告': 'Peringatan harden palsu',
    '重签名检测': 'Deteksi tanda tangan ulang',
    '正在解析…': 'Mengurai…',
    '正在更新文件关联，请稍候…': 'Memperbarui asosiasi, mohon tunggu…',
    '正在更新文件关联…': 'Memperbarui asosiasi…',
    '更新超时：可能被安全软件或外壳卡住了': 'Waktu habis — mungkin diblokir antivirus',
    '正在关闭 APK INFO VIEWER…': 'Menutup APK INFO VIEWER…',
    '卸载': 'Copot pemasangan',
    '取消': 'Batal',
    '确定': 'OK',
    '安装': 'Pasang',
    '安装完成': 'Pemasangan selesai',
    '安装失败': 'Pemasangan gagal',
    '浏览…': 'Telusuri…',
    '请填写安装位置': 'Isi folder pemasangan',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'v%s    ·    Hanya baca: tanda tangan / izin / packer. Tidak memasang atau menjalankan APK.',
    '共声明 %d 项权限': '%d izin dideklarasikan',
    '文件关联设置失败': 'Gagal mengatur asosiasi',
    '一键改名失败': 'Gagal mengganti nama',
    '名称为空, 已取消': 'Nama kosong, dibatalkan',
    '文件名已经是目标名称，无需修改': 'File sudah memakai nama itu',
    '文件名已经是该名称，无需修改': 'File sudah memakai nama itu',
    '文件扩展名已经是 .apk，无需修改': 'Ekstensi sudah .apk',
    '当前 APK 没有可导出的图标': 'APK ini tidak punya ikon untuk diekspor',
    '自定义文件名': 'Nama file kustom',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Hanya baca: tanda tangan / izin / packer',
}

_I18N["tr"] = {
    '设置': 'Ayarlar',
    '自定义命名': 'Özel ad',
    '按应用名命名': 'Uygulama adını kullan',
    '改回 .apk': ".apk'ya dön",
    '导出图标': 'Simgeyi dışa aktar',
    '复制全部': 'Tümünü kopyala',
    '打开 APK': 'APK aç',
    '导出报告': 'Raporu dışa aktar',
    '未选择文件': 'Dosya seçilmedi',
    '点击「打开 APK」或双击 .apk 文件': '«APK aç»a basın veya bir .apk dosyasına çift tıklayın',
    '基本信息': 'Temel bilgi',
    '查壳 / 清单': 'Paketleyici / Manifesto',
    '权限列表': 'İzinler',
    '签名 / 校验': 'İmza',
    '解析失败': 'Ayrıştırma başarısız',
    '文件可能不是有效的 APK': 'Bu dosya geçerli bir APK olmayabilir',
    '还没有加载任何 APK': 'Henüz APK yüklenmedi',
    '拖进来的不是文件': 'Sürüklenen öğe dosya değil',
    ' 1. 主题颜色 ': ' 1. Tema rengi ',
    ' 2. 深浅色自动切换 ': ' 2. Otomatik açık/koyu ',
    ' 3. 关联格式 ': ' 3. Dosya ilişkilendirmesi ',
    ' 4. 语言 ': ' 4. Dil ',
    '选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下': 'Hemen uygulanır. Sistem takibinde seçilen renk geçerli mod (koyu/açık) için saklanır.',
    '跟随 Windows 系统自动切换深色 / 浅色': 'Windows koyu/açık modunu izle',
    '开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。': 'Açık: alttaki iki renk kendi kendine değişir; kapalı: yukarıdaki renk kullanılır.',
    '深色时使用': 'Koyu modda',
    '浅色时使用': 'Açık modda',
    '不关联任何格式（恢复系统默认）': 'Hiçbir biçimi ilişkilendirme (Windows varsayılanına dön)',
    '只关联 .apk（最保守）': 'Yalnızca .apk (en güvenli)',
    '关联 .apk 和 .1（支持被重命名的 APK）': ".apk ve .1 ilişkilendir (yeniden adlandırılmış APK'lar)",
    '关闭': 'Kapat',
    '关联设置': 'Dosya ilişkilendirmesi',
    '说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n        没有就让 Windows 双击时问你用哪个程序。\n只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\nmodel.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。': "Not: Windows son uzantıya bakar, bu yüzden x.apk.1 aslında .1 üzerinden gider.\nİlişkilendirme yok: bu uygulamanın .apk / .0~.9 sahipliğini kaldırır (başka bir .apk uygulaması geri yüklenir, yoksa Windows sorar).\nYalnızca .apk: en güvenlisi, .1'e hiç dokunmaz, ama xxx.apk.1 çift tıklamayla açılmaz.\n.1 ilişkilendir: bir dağıtıcı adı ve içeriği denetler; .0~.9 geçici olarak sahiplenilir ve kaldırmada geri verilir.",
    '经典米色': 'Klasik bej',
    '经典深空蓝': 'Klasik derin mavi',
    '清爽工程蓝': 'Ferah mavi',
    '护眼深色': 'Göz dostu koyu',
    '低饱和青灰': 'Soluk deniz yeşili',
    '琥珀暖橙': 'Sıcak amber',
    '淡紫科技': 'Lila teknoloji',
    '应用名称': 'Uygulama adı',
    '默认名称': 'Varsayılan ad',
    '版本名 versionName': 'Sürüm adı',
    '版本号 versionCode': 'Sürüm kodu',
    '包名': 'Paket',
    '应用名多语言': 'Yerelleştirilmiş adlar',
    '入口 Application': 'Application sınıfı',
    '启动 Activity': 'Başlatma Activity',
    '图标文件': 'Simge dosyası',
    '自适应图标': 'Uyarlanabilir simge',
    'ABI 架构': 'ABI',
    'SDK 版本': 'SDK sürümü',
    '屏幕支持 supports-screens': 'supports-screens',
    '语言清单 localeList': 'localeList',
    '允许备份 allowBackup': 'allowBackup',
    '可调试 debuggable': 'debuggable',
    '文件大小': 'Dosya boyutu',
    '文件 MD5': 'Dosya MD5',
    '文件 SHA-1': 'Dosya SHA-1',
    '文件 SHA-256': 'Dosya SHA-256',
    '签名方案': 'İmza şeması',
    '证书主体 Subject': 'Sertifika Subject',
    '颁发者 Issuer': 'Veren',
    '序列号 Serial': 'Seri numarası',
    '签名算法': 'İmza algoritması',
    '生效时间': 'Geçerlilik başlangıcı',
    '到期时间': 'Geçerlilik sonu',
    '证书 MD5': 'Sertifika MD5',
    '证书 SHA-1': 'Sertifika SHA-1',
    '证书 SHA-256': 'Sertifika SHA-256',
    '公钥 SHA-256': 'Ortak anahtar SHA-256',
    '查壳结论': 'Paketleyici kararı',
    '伪加固警告': 'Sahte sertleştirme uyarısı',
    '重签名检测': 'Yeniden imza algılama',
    '正在解析…': 'Ayrıştırılıyor…',
    '正在更新文件关联，请稍候…': 'İlişkilendirmeler güncelleniyor, bekleyin…',
    '正在更新文件关联…': 'İlişkilendirmeler güncelleniyor…',
    '更新超时：可能被安全软件或外壳卡住了': 'Zaman aşımı — güvenlik yazılımı engelliyor olabilir',
    '正在关闭 APK INFO VIEWER…': 'APK INFO VIEWER kapatılıyor…',
    '卸载': 'Kaldır',
    '取消': 'İptal',
    '确定': 'Tamam',
    '安装': 'Yükle',
    '安装完成': 'Yükleme tamamlandı',
    '安装失败': 'Yükleme başarısız',
    '浏览…': 'Gözat…',
    '请填写安装位置': 'Yükleme klasörünü yazın',
    '版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': "v%s    ·    Salt okunur: imza / izinler / paketleyici. APK'yı yüklemez veya çalıştırmaz.",
    '共声明 %d 项权限': '%d izin bildirildi',
    '文件关联设置失败': 'Dosya ilişkilendirmesi ayarlanamadı',
    '一键改名失败': 'Yeniden adlandırma başarısız',
    '名称为空, 已取消': 'Ad boş, iptal edildi',
    '文件名已经是目标名称，无需修改': 'Dosya zaten bu ada sahip',
    '文件名已经是该名称，无需修改': 'Dosya zaten bu ada sahip',
    '文件扩展名已经是 .apk，无需修改': 'Uzantı zaten .apk',
    '当前 APK 没有可导出的图标': "Bu APK'da dışa aktarılabilir simge yok",
    '自定义文件名': 'Özel dosya adı',
    '只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK': 'Salt okunur: imza / izinler / paketleyici',
}

# 2.1.11 新增文案(容器格式)。单独放一张表, 免得在 16 个语言的大字典里翻找插错位置。
_I18N_EXTRA = {
    "en": {"打包格式": "Package format", "主包": "Main APK", "分包": "Splits",
           "OBB 数据包": "OBB data",
           "容器包本身已是标准格式，无需改回": "This bundle is already in its standard format",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Select a package (.apk / .xapk / .apks / .apkm, renamed APKs too)"},
    "ja": {"打包格式": "パッケージ形式", "主包": "メイン APK", "分包": "分割 APK",
           "OBB 数据包": "OBB データ",
           "容器包本身已是标准格式，无需改回": "この形式はすでに標準です",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "パッケージを選択 (.apk / .xapk / .apks / .apkm)"},
    "ko": {"打包格式": "패키지 형식", "主包": "기본 APK", "分包": "분할 APK",
           "OBB 数据包": "OBB 데이터",
           "容器包本身已是标准格式，无需改回": "이 형식은 이미 표준입니다",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "패키지 선택 (.apk / .xapk / .apks / .apkm)"},
    "fr": {"打包格式": "Format du paquet", "主包": "APK principal", "分包": "APK fractionnés",
           "OBB 数据包": "Données OBB",
           "容器包本身已是标准格式，无需改回": "Ce format est déjà standard",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Choisir un paquet (.apk / .xapk / .apks / .apkm)"},
    "de": {"打包格式": "Paketformat", "主包": "Haupt-APK", "分包": "Split-APKs",
           "OBB 数据包": "OBB-Daten",
           "容器包本身已是标准格式，无需改回": "Dieses Format ist bereits Standard",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Paket wählen (.apk / .xapk / .apks / .apkm)"},
    "es": {"打包格式": "Formato del paquete", "主包": "APK principal", "分包": "APK divididos",
           "OBB 数据包": "Datos OBB",
           "容器包本身已是标准格式，无需改回": "Este formato ya es estándar",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Elegir un paquete (.apk / .xapk / .apks / .apkm)"},
    "pt": {"打包格式": "Formato do pacote", "主包": "APK principal", "分包": "APKs divididos",
           "OBB 数据包": "Dados OBB",
           "容器包本身已是标准格式，无需改回": "Este formato já é padrão",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Escolher um pacote (.apk / .xapk / .apks / .apkm)"},
    "ru": {"打包格式": "Формат пакета", "主包": "Основной APK", "分包": "Split-APK",
           "OBB 数据包": "Данные OBB",
           "容器包本身已是标准格式，无需改回": "Этот формат уже стандартный",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Выберите пакет (.apk / .xapk / .apks / .apkm)"},
    "it": {"打包格式": "Formato pacchetto", "主包": "APK principale", "分包": "APK divisi",
           "OBB 数据包": "Dati OBB",
           "容器包本身已是标准格式，无需改回": "Questo formato è già standard",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Scegli un pacchetto (.apk / .xapk / .apks / .apkm)"},
    "nl": {"打包格式": "Pakketindeling", "主包": "Hoofd-APK", "分包": "Split-APK's",
           "OBB 数据包": "OBB-gegevens",
           "容器包本身已是标准格式，无需改回": "Dit formaat is al standaard",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Kies een pakket (.apk / .xapk / .apks / .apkm)"},
    "hi": {"打包格式": "पैकेज प्रारूप", "主包": "मुख्य APK", "分包": "स्प्लिट APK",
           "OBB 数据包": "OBB डेटा",
           "容器包本身已是标准格式，无需改回": "यह प्रारूप पहले से मानक है",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "पैकेज चुनें (.apk / .xapk / .apks / .apkm)"},
    "th": {"打包格式": "รูปแบบแพ็กเกจ", "主包": "APK หลัก", "分包": "APK แยก",
           "OBB 数据包": "ข้อมูล OBB",
           "容器包本身已是标准格式，无需改回": "รูปแบบนี้เป็นมาตรฐานอยู่แล้ว",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "เลือกแพ็กเกจ (.apk / .xapk / .apks / .apkm)"},
    "vi": {"打包格式": "Định dạng gói", "主包": "APK chính", "分包": "APK tách",
           "OBB 数据包": "Dữ liệu OBB",
           "容器包本身已是标准格式，无需改回": "Định dạng này đã là chuẩn",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Chọn gói (.apk / .xapk / .apks / .apkm)"},
    "id": {"打包格式": "Format paket", "主包": "APK utama", "分包": "APK terpisah",
           "OBB 数据包": "Data OBB",
           "容器包本身已是标准格式，无需改回": "Format ini sudah standar",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Pilih paket (.apk / .xapk / .apks / .apkm)"},
    "tr": {"打包格式": "Paket biçimi", "主包": "Ana APK", "分包": "Bölünmüş APK",
           "OBB 数据包": "OBB verisi",
           "容器包本身已是标准格式，无需改回": "Bu biçim zaten standart",
           "选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)":
               "Paket seçin (.apk / .xapk / .apks / .apkm)"},
}
for _lang_code, _extra in _I18N_EXTRA.items():
    _I18N.setdefault(_lang_code, {}).update(_extra)

# 设置页里容器格式接管开关的文案
_BUNDLE_CB_KEY = "同时接管 .xapk / .apks / .apkm（双击查看、右键改名）"
for _c, _v in {
    "en": "Also take over .xapk / .apks / .apkm (double-click to view, rename)",
    "ja": ".xapk / .apks / .apkm も引き継ぐ（ダブルクリックで表示、名前変更）",
    "ko": ".xapk / .apks / .apkm 도 연결 (더블클릭 보기, 이름 변경)",
    "fr": "Prendre aussi en charge .xapk / .apks / .apkm (double-clic, renommage)",
    "de": ".xapk / .apks / .apkm ebenfalls übernehmen (Doppelklick, Umbenennen)",
    "es": "También .xapk / .apks / .apkm (doble clic para ver, renombrar)",
    "pt": "Também .xapk / .apks / .apkm (duplo clique, renomear)",
    "ru": "Также .xapk / .apks / .apkm (двойной щелчок, переименование)",
    "it": "Anche .xapk / .apks / .apkm (doppio clic, rinomina)",
    "nl": "Ook .xapk / .apks / .apkm (dubbelklikken, hernoemen)",
    "hi": ".xapk / .apks / .apkm भी लें (डबल-क्लिक, नाम बदलें)",
    "th": "รับ .xapk / .apks / .apkm ด้วย (ดับเบิลคลิก, เปลี่ยนชื่อ)",
    "vi": "Nhận cả .xapk / .apks / .apkm (nhấp đúp, đổi tên)",
    "id": "Ikut tangani .xapk / .apks / .apkm (klik dua kali, ganti nama)",
    "tr": ".xapk / .apks / .apkm de üstlenilsin (çift tıkla, yeniden adlandır)",
}.items():
    _I18N.setdefault(_c, {})[_BUNDLE_CB_KEY] = _v

# 检查更新相关文案
_UPDATE_I18N = {
    "en": ["Check for updates", "Checking for updates…", "You're up to date (%s)",
           "Update check failed:", "New version available", "Go to the download page?",
           "Access code: %s", "Download", "Ignore this version", "No",
           "Download page opened; access code copied", "Version %s ignored"],
    "ja": ["アップデートを確認", "確認中…", "最新版です (%s)", "更新の確認に失敗しました：",
           "新しいバージョンがあります", "ダウンロードページへ移動しますか？",
           "抽出コード：%s", "ダウンロード", "このバージョンを無視", "いいえ",
           "ダウンロードページを開きました。コードをコピーしました", "バージョン %s を無視しました"],
    "ko": ["업데이트 확인", "확인 중…", "최신 버전입니다 (%s)", "업데이트 확인 실패:",
           "새 버전이 있습니다", "다운로드 페이지로 이동할까요?", "추출 코드: %s",
           "다운로드", "이 버전 무시", "아니요",
           "다운로드 페이지를 열었습니다. 코드가 복사되었습니다", "버전 %s을(를) 무시했습니다"],
    "fr": ["Vérifier les mises à jour", "Vérification…", "Vous êtes à jour (%s)",
           "Échec de la vérification :", "Nouvelle version disponible",
           "Aller à la page de téléchargement ?", "Code d'accès : %s", "Télécharger",
           "Ignorer cette version", "Non", "Page ouverte, code copié", "Version %s ignorée"],
    "de": ["Nach Updates suchen", "Suche…", "Sie sind aktuell (%s)",
           "Update-Prüfung fehlgeschlagen:", "Neue Version verfügbar", "Zur Downloadseite?",
           "Zugangscode: %s", "Herunterladen", "Diese Version ignorieren", "Nein",
           "Downloadseite geöffnet, Code kopiert", "Version %s ignoriert"],
    "es": ["Buscar actualizaciones", "Comprobando…", "Ya tienes la última versión (%s)",
           "Error al comprobar:", "Nueva versión disponible", "¿Ir a la página de descarga?",
           "Código: %s", "Descargar", "Ignorar esta versión", "No",
           "Página abierta, código copiado", "Versión %s ignorada"],
    "pt": ["Verificar atualizações", "Verificando…", "Você está atualizado (%s)",
           "Falha na verificação:", "Nova versão disponível", "Ir para a página de download?",
           "Código: %s", "Baixar", "Ignorar esta versão", "Não",
           "Página aberta, código copiado", "Versão %s ignorada"],
    "ru": ["Проверить обновления", "Проверка…", "У вас последняя версия (%s)",
           "Не удалось проверить:", "Доступна новая версия", "Перейти на страницу загрузки?",
           "Код доступа: %s", "Скачать", "Игнорировать эту версию", "Нет",
           "Страница открыта, код скопирован", "Версия %s игнорируется"],
    "it": ["Controlla aggiornamenti", "Verifica…", "Sei aggiornato (%s)",
           "Controllo non riuscito:", "Nuova versione disponibile",
           "Vai alla pagina di download?", "Codice: %s", "Scarica",
           "Ignora questa versione", "No", "Pagina aperta, codice copiato", "Versione %s ignorata"],
    "nl": ["Controleren op updates", "Controleren…", "Je bent up-to-date (%s)",
           "Controle mislukt:", "Nieuwe versie beschikbaar", "Naar de downloadpagina?",
           "Toegangscode: %s", "Downloaden", "Deze versie negeren", "Nee",
           "Downloadpagina geopend, code gekopieerd", "Versie %s genegeerd"],
    "hi": ["अपडेट जाँचें", "जाँच हो रही है…", "आप नवीनतम हैं (%s)", "अपडेट जाँच विफल:",
           "नया संस्करण उपलब्ध", "डाउनलोड पृष्ठ पर जाएँ?", "एक्सेस कोड: %s", "डाउनलोड",
           "इस संस्करण को अनदेखा करें", "नहीं", "पृष्ठ खुला, कोड कॉपी हुआ",
           "संस्करण %s अनदेखा"],
    "th": ["ตรวจสอบอัปเดต", "กำลังตรวจสอบ…", "เป็นเวอร์ชันล่าสุด (%s)", "ตรวจสอบล้มเหลว:",
           "มีเวอร์ชันใหม่", "ไปที่หน้าดาวน์โหลด?", "รหัส: %s", "ดาวน์โหลด",
           "ไม่สนใจเวอร์ชันนี้", "ไม่", "เปิดหน้าแล้ว คัดลอกรหัสแล้ว", "ไม่สนใจเวอร์ชัน %s"],
    "vi": ["Kiểm tra cập nhật", "Đang kiểm tra…", "Bạn đã là bản mới nhất (%s)",
           "Kiểm tra thất bại:", "Có bản mới", "Mở trang tải xuống?", "Mã: %s",
           "Tải xuống", "Bỏ qua bản này", "Không", "Đã mở trang, đã sao chép mã",
           "Đã bỏ qua bản %s"],
    "id": ["Periksa pembaruan", "Memeriksa…", "Anda sudah versi terbaru (%s)",
           "Gagal memeriksa:", "Versi baru tersedia", "Buka halaman unduhan?", "Kode: %s",
           "Unduh", "Abaikan versi ini", "Tidak", "Halaman dibuka, kode disalin",
           "Versi %s diabaikan"],
    "tr": ["Güncellemeleri denetle", "Denetleniyor…", "Güncelsiniz (%s)",
           "Denetim başarısız:", "Yeni sürüm var", "İndirme sayfasına gidilsin mi?",
           "Erişim kodu: %s", "İndir", "Bu sürümü yoksay", "Hayır",
           "Sayfa açıldı, kod kopyalandı", "%s sürümü yoksayıldı"],
}
_UPDATE_KEYS = ("检查更新", "正在检查更新…", "已是最新版本 %s", "检查更新失败：",
                "发现新版本", "是否前往下载？", "提取码：%s", "前往下载",
                "忽略此版本", "否", "已打开下载页，提取码已复制", "已忽略此版本 %s")
for _c, _vals in _UPDATE_I18N.items():
    for _k, _v in zip(_UPDATE_KEYS, _vals):
        _I18N.setdefault(_c, {})[_k] = _v

# 下载版本二选一
for _c, (_a, _b) in {
    "en": ("Installer", "Portable"),
    "ja": ("インストーラー版", "ポータブル版"),
    "ko": ("설치 버전", "포터블 버전"),
    "fr": ("Version installateur", "Version portable"),
    "de": ("Installer-Version", "Portable-Version"),
    "es": ("Versión instalable", "Versión portable"),
    "pt": ("Versão instalável", "Versão portátil"),
    "ru": ("Установщик", "Портативная версия"),
    "it": ("Versione installer", "Versione portabile"),
    "nl": ("Installerversie", "Draagbare versie"),
    "hi": ("इंस्टॉलर संस्करण", "पोर्टेबल संस्करण"),
    "th": ("เวอร์ชันติดตั้ง", "เวอร์ชันพกพา"),
    "vi": ("Bản cài đặt", "Bản di động"),
    "id": ("Versi installer", "Versi portabel"),
    "tr": ("Kurulum sürümü", "Taşınabilir sürüm"),
}.items():
    _I18N.setdefault(_c, {})["安装版"] = _a
    _I18N.setdefault(_c, {})["绿色版"] = _b

# 反向表: 任意语言下的文案 -> 中文原文(也就是词典 key)。换语言时靠它把控件
# 现有的文字找回来, 再翻成新语言 —— 不需要重建任何控件, 窗口不闪也不跑位。
_REV = {}
for _lang_code, _d in _I18N.items():
    for _k, _v in _d.items():
        _REV.setdefault(_v, _k)
        _REV.setdefault(_k, _k)


def _t(s):
    """把中文原文翻成当前语言; 词典里没有的原样返回。"""
    if not s or _LANG == "zh":
        return s
    return _I18N.get(_LANG, {}).get(s, s)


def _i18n_text(s):
    """把控件上"任意语言"的已知文案翻成当前语言; 未知(用户数据)原样返回。"""
    if not s:
        return s
    key = _REV.get(s)
    lead = ""
    trail = ""
    if key is None:
        core = s.strip()
        if core:
            key = _REV.get(core)
            if key is None:
                return s
            lead = s[:len(s) - len(s.lstrip())]
            trail = s[len(s.rstrip()):]
        else:
            return s
    new = _t(key)
    return lead + new + trail


def _theme_label(name):
    """配色在界面上的显示名(随语言变化); THEMES 里的 LABEL 只当内部中文名用。"""
    try:
        return _t(THEMES[name]["LABEL"])
    except Exception:
        return name


def _lang_display(code):
    return _LANG_NAMES.get(code, code)


def _lang_from_display(text):
    for code, name in LANGUAGES:
        if name == text:
            return code
    return None


def apply_theme(name):
    t = THEMES.get(name) or THEMES["light"]
    for k, v in t.items():
        globals()[k] = v
    globals()["IS_DARK"] = bool(t.get("DARK"))
    globals()["CUR_THEME"] = name if name in THEMES else "light"


def detect_system_theme():
    """读 Windows 个性化设置: AppsUseLightTheme=0 即系统深色。"""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return "dark" if v == 0 else "light"
    except Exception:
        return "light"


# ---------- 用户偏好 (安装版写 HKCU, 绿色版写 exe 旁边的 json) ----------
_PREFS_FILE = "apksee.settings.json"
ASSOC_APK_ONLY = "apk_only"
ASSOC_WITH_NUM = "apk_num"
ASSOC_NONE = "none"


def _is_portable():
    """绿色版: exe 旁边有 portable.txt 标记。"""
    try:
        root = os.path.dirname(os.path.abspath(sys.executable))
        return os.path.isfile(os.path.join(root, PORTABLE_MARK))
    except Exception:
        return False


def _prefs_path():
    return os.path.join(os.path.dirname(os.path.abspath(sys.executable)), _PREFS_FILE)


def _pref_get(name, default=None):
    """读一项偏好。

    注意: _reg_get 只接受 (sub, name) 两个参数 —— 这里曾经多传了一个 default,
    导致每次读取都抛 TypeError 并被 except 吞掉, 于是【所有设置读出来都是默认值】:
    勾选状态取消不掉、主题每次启动都被重置, 根因就在这里。
    """
    try:
        if _is_portable():
            p = _prefs_path()
            if not os.path.isfile(p):
                return default
            with io.open(p, "r", encoding="utf-8") as f:
                v = json.load(f).get(name, default)
        else:
            v = _reg_get(_SETTINGS, name)
        # 空字符串等同于"没设过"(旧版可能写进过空值), 一律回退到默认
        if v is None or (isinstance(v, str) and v == ""):
            return default
        return v
    except Exception:
        return default


def _pref_write_raw(name, value):
    if _is_portable():
        p = _prefs_path()
        data = {}
        if os.path.isfile(p):
            with io.open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
        data[name] = value
        tmp = p + ".tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, p)
    else:
        _reg_set(_SETTINGS, name, str(value))


def _pref_set(name, value):
    """写一项偏好, 并打一个"设置版本"时间戳。

    多窗口/多进程靠这个时间戳发现"别的窗口改了设置", 从而一起换肤。
    写失败(绿色版放在只读目录、注册表被策略锁住)以前是静默吞掉, 用户看着
    选项变了其实没存下来; 现在返回 False 并弹一次提示。
    """
    ok = True
    try:
        _pref_write_raw(name, value)
    except Exception as e:
        ok = False
        _pref_write_failed("%s: %s" % (type(e).__name__, e))
    try:
        _pref_write_raw("SettingsRev", "%d.%d" % (time.time_ns(), os.getpid()))
    except Exception:
        pass
    return ok


_PREF_ERRORS = []          # 后台线程只往这里记, 由主线程轮询后弹窗
_PREF_ERR_SHOWN = [False]


def _pref_on(name, default=True):
    """布尔偏好。注册表里存的是字符串, bool("0") 是 True —— 必须显式判。"""
    v = _pref_get(name, "1" if default else "0")
    return str(v).strip().lower() not in ("0", "false", "no", "off", "")


def _pref_write_failed(msg):
    """记下"设置没写进去"。只记账不弹窗 —— 调用方可能是关联设置的后台线程,
    Tkinter 不是线程安全的, 在 worker 里 messagebox 会不显示/卡住甚至炸。"""
    try:
        _PREF_ERRORS.append(msg)
    except Exception:
        pass


def _flush_pref_errors():
    """主线程调用(每秒轮询里): 把后台攒下的写入失败提示弹一次。"""
    if not _PREF_ERRORS or _PREF_ERR_SHOWN[0]:
        _PREF_ERRORS.clear()
        return
    msg = _PREF_ERRORS[0]
    _PREF_ERRORS.clear()
    _PREF_ERR_SHOWN[0] = True
    try:
        where = _prefs_path() if _is_portable() else "注册表 HKCU\\Software\\APKSEE"
        messagebox.showwarning(APP_TITLE, _t("设置没能保存到 %s\n%s\n\n本次改动只在当前窗口生效，"
                                            "重启后会恢复原样。") % (where, msg))
    except Exception:
        pass


def _desired_theme():
    """当前设置下"应该"用的配色。启动、以及每秒的轮询都走这一条判定。"""
    follow = str(_pref_get("FollowSystem", "1")) != "0"
    if follow:
        return _theme_for_mode(detect_system_theme())
    t = str(_pref_get("Theme", "light") or "light")
    return t if t in THEMES else "light"


def _initial_theme():
    return _desired_theme()


def _theme_for_mode(mode):
    """跟随系统时按系统深浅色取对应配色: dark->ThemeDark, light->ThemeLight。

    取到的值必须是"同深浅"的配色, 否则(比如深色里存了个浅色主题)回退到该模式的
    默认配色 —— 旧版会把 ThemeDark 里的浅色主题直接用上, 出现"越跟随越不对"。
    """
    dark_mode = (mode == "dark")
    if dark_mode:
        v = str(_pref_get("ThemeDark", "") or "")
        if v in THEMES and THEMES[v]["DARK"]:
            return v
        return "dark"
    v = str(_pref_get("ThemeLight", "") or "")
    if v in THEMES and not THEMES[v]["DARK"]:
        return v
    return "light"


def _theme_thumb(name):
    """设置窗口里的配色预览缩略图(由 gen_theme_previews.py 生成)。

    高分屏时按界面倍率重新缩放到 160*S × 84*S, 否则字放大了、预览图还是 96 DPI
    的小图, 整张卡片看起来比例失调。"""
    p = os.path.join(_BASE_DIR, "assets", "themes", name + ".png")
    if not os.path.isfile(p):
        return None
    s = float(globals().get("_UI_SCALE") or 1.0)
    if s > 1.05 and HAVE_PIL:
        try:
            im = Image.open(p)
            im = im.resize((int(160 * s), int(84 * s)), Image.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            pass
    try:
        img = tk.PhotoImage(file=p)
        return img.subsample(4)          # 640x336 -> 160x84, 设置窗口里放得下
    except Exception:
        try:
            img = ImageTk.PhotoImage(Image.open(p))
            return img.subsample(4, 4)
        except Exception:
            return None


# 设置窗口单实例标记: 跨进程也能找到已经开着的那个设置窗口。
_SETTINGS_MARK = os.path.join(tempfile.gettempdir(), "apksee_settings_window.json")


def _settings_mark_read():
    try:
        with io.open(_SETTINGS_MARK, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _settings_mark_write(hwnd):
    try:
        tmp = _SETTINGS_MARK + ".%d.tmp" % os.getpid()
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump({"hwnd": int(hwnd), "pid": os.getpid(), "ts": time.time()}, f)
        os.replace(tmp, _SETTINGS_MARK)
    except Exception:
        pass


def _settings_mark_clear(hwnd=0):
    try:
        d = _settings_mark_read()
        if not hwnd or int(d.get("hwnd", 0) or 0) == int(hwnd):
            os.remove(_SETTINGS_MARK)
    except OSError:
        pass


def _settings_window_hwnd():
    """返回还活着的设置窗口 HWND; 标记失效则顺手清掉。"""
    d = _settings_mark_read()
    hw = int(d.get("hwnd", 0) or 0)
    if not hw:
        return 0
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.IsWindow.argtypes = [wintypes.HWND]
        u.IsWindow.restype = ctypes.c_bool
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.restype = ctypes.c_int
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        if not u.IsWindow(wintypes.HWND(hw)):
            _settings_mark_clear()
            return 0
        n = u.GetWindowTextLengthW(wintypes.HWND(hw))
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(wintypes.HWND(hw), buf, n + 1)
        # 设置窗口标题是 "<本地化的设置> - APK INFO VIEWER x.y.z", 前半段随语言变,
        # 所以只认后缀: 用 APP_TITLE 判, 不能硬编码中文「设置 - APK INFO」,
        # 否则切到英文( Settings - APK INFO 2.1.6 )后单实例就失效了。
        if APP_TITLE not in buf.value:
            _settings_mark_clear()
            return 0
        return hw
    except Exception:
        _settings_mark_clear()
        return 0


def _top_hwnd_of(win):
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetAncestor.restype = wintypes.HWND
        u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        t = int(u.GetAncestor(wintypes.HWND(int(win.winfo_id())), 2) or 0)
        return t or int(win.winfo_id())
    except Exception:
        try:
            return int(win.winfo_id())
        except Exception:
            return 0


apply_theme("light")  # import 时的安全默认值; main() 会按用户设置重新选择

FONT = "Microsoft YaHei UI"
MONO = "Consolas"

CONTAINER_EXTS = (".xapk", ".apks", ".apkm")
FILETYPES = [
    ("Android 安装包 (含被重命名的 APK)", "*.apk *.apk.1 *.apk.2 *.apk.3 *.apk.4 *.apk.5 *.apk.6 *.apk.7 *.apk.8 *.apk.9 *.1 *.2 *.3 *.4 *.5 *.6 *.7 *.8 *.9 *.apks *.xapk *.apkm"),
    ("Android 安装包", "*.apk"),
    ("安装包集合 (XAPK / APKS / APKM)", "*.xapk *.apks *.apkm"),
    ("所有文件", "*.*"),
]

try:
    from PIL import Image, ImageTk, ImageChops
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False


# ---------- 工具函数 ----------
def _clipboard_set(text, widget=None):
    """把文本写入系统剪贴板。Windows 上直接调 Win32 API 立即写入, 不依赖本进程存活。

    原来用 Tk 的 clipboard_clear() + clipboard_append(): Tk 在 Windows 上是延迟渲染的
    —— clipboard_clear() 立刻把剪贴板清空, 真正的 SetClipboardData 要等主循环空闲时才做。
    如果复制后马上关窗口/进程退出, 或者 Tk 还没来得及渲染, 剪贴板就是空的/粘不出来。
    这里按 Win32 的标准做法 GlobalAlloc + SetClipboardData(CF_UNICODETEXT), 数据交给系统
    剪贴板保管, 程序退出后照样能粘贴。
    """
    text = str(text)
    if sys.platform == "win32":
        try:
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            u32 = ctypes.windll.user32
            k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
            k32.GlobalAlloc.restype = ctypes.c_void_p
            k32.GlobalLock.argtypes = [ctypes.c_void_p]
            k32.GlobalLock.restype = ctypes.c_void_p
            k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            k32.GlobalUnlock.restype = wintypes.BOOL
            k32.GlobalFree.argtypes = [ctypes.c_void_p]
            k32.GlobalFree.restype = ctypes.c_void_p
            u32.OpenClipboard.argtypes = [wintypes.HWND]
            u32.OpenClipboard.restype = wintypes.BOOL
            u32.EmptyClipboard.restype = wintypes.BOOL
            u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
            u32.SetClipboardData.restype = ctypes.c_void_p
            u32.CloseClipboard.restype = wintypes.BOOL
            data = (text + "\0").encode("utf-16-le")
            hmem = k32.GlobalAlloc(0x0002, len(data))     # GMEM_MOVEABLE
            if not hmem:
                raise OSError("GlobalAlloc failed")
            ptr = k32.GlobalLock(hmem)
            if not ptr:
                k32.GlobalFree(hmem)
                raise OSError("GlobalLock failed")
            ctypes.memmove(ptr, data, len(data))
            k32.GlobalUnlock(hmem)
            opened = False
            for _ in range(25):                            # 剪贴板可能被别的程序短暂占用
                if u32.OpenClipboard(None):
                    opened = True
                    break
                time.sleep(0.02)
            if not opened:
                k32.GlobalFree(hmem)
                raise OSError("OpenClipboard failed")
            try:
                u32.EmptyClipboard()
                if not u32.SetClipboardData(13, hmem):      # CF_UNICODETEXT
                    k32.GlobalFree(hmem)                    # 失败时内存仍归我们, 不能泄漏
                    raise OSError("SetClipboardData failed")
                # 成功: hmem 的所有权已交给系统, 不能再 GlobalFree
            finally:
                u32.CloseClipboard()
            return True
        except Exception:
            pass
    # 非 Windows 或 Win32 失败: 退回 Tk, 并立刻刷新一次让 Tk 马上渲染出去
    if widget is not None:
        try:
            widget.clipboard_clear()
            widget.clipboard_append(text)
            widget.update_idletasks()
            return True
        except Exception:
            pass
    return False


def _sanitize(name):
    # 文件名的非法字符 + 全部 C0/C1 控制字符(不能只清 \r\n\t, 其余控制字符同样
    # 会让 os.rename 抛 "文件名无效" 或生成看不见的名字)
    s = re.sub(r'[\\/:*?"<>|]', "_", name)
    s = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", s)
    return s.strip() or "app"


def _strip_renamed_suffix(path):
    """base.apk.1 / base.apk.1.1.1 / base.apk(3).1 -> base.apk

    末尾的「.数字」和「(数字)」要一层层剥, 只剥一层会得到 base.apk.1.1.1.apk
    这种错名字。和分发判定 _apk_like_name() 用同一套剥法, 两边不许分叉。
    """
    stem = _strip_apk_tail(path)
    if stem.lower().endswith(".apk"):
        return stem
    if stem != path and stem.lower().endswith("apk"):
        return stem
    return path + ".apk"


def _unique(dst, exclude=None):
    def busy(p):
        return os.path.exists(p) and (exclude is None or os.path.abspath(p) != os.path.abspath(exclude))
    if not busy(dst):
        return dst
    root, ext = os.path.splitext(dst)
    n = 2
    while busy(f"{root} ({n}){ext}"):
        n += 1
    return f"{root} ({n}){ext}"


def _rename_ext(path):
    """改名时要保留的扩展名: 容器包保留自己的, 普通 APK 统一 .apk。

    被浏览器/网盘改过名的 app.xapk.1 也要认 —— 用和分发判定同一套剥法。"""
    stem = _strip_apk_tail(path or "")
    low = stem.lower()
    for ext in CONTAINER_EXTS:
        if low.endswith(ext):
            return stem[-len(ext):].lower()
    return ".apk"


def rename_by_app_cli(path):
    """右键菜单/命令行的一键改名: 按应用名静默重命名, 返回 (ok, 说明)。

    规则和界面上的「按应用名命名」一致: `应用名_版本名.apk`, 取中文名优先,
    重名自动加 (2)/(3)。源可以是 app.apk.1 / app.xapk.1 这类衍生扩展名,
    容器包保留原扩展名(改成 .apk 就打不开了)。
    """
    src = os.path.abspath(path or "")
    if not src or not os.path.isfile(src):
        return False, "文件不存在:\n%s" % src
    try:
        info = ApkReader(src).read()
    except Exception as e:
        return False, "解析失败: %s: %s" % (type(e).__name__, e)
    if getattr(info, "error", ""):
        return False, info.error
    stem_src = os.path.splitext(os.path.basename(_strip_renamed_suffix(src)))[0]
    app = _sanitize(info.app_name or info.package or stem_src)
    ver = _sanitize(info.version_name or "")
    stem = (app + "_" + ver) if ver else app
    target = os.path.join(os.path.dirname(src), stem + _rename_ext(src))
    if os.path.normcase(os.path.abspath(target)) == os.path.normcase(src):
        return True, "文件名已经是目标名称，无需修改"
    dst = _unique(target, exclude=src)
    try:
        os.rename(src, dst)
    except OSError as e:
        return False, "重命名失败: %s\n\n%s" % (e, dst)
    return True, dst


def _rpts(x0, y0, x1, y1, r):
    return [x0+r, y0, x1-r, y0, x1, y0, x1, y0+r, x1, y1-r, x1, y1,
            x1-r, y1, x0+r, y1, x0, y1, x0, y1-r, x0, y0+r, x0, y0]


# ---------- 就地换肤: 颜色翻译 ----------
# 换主题不重建窗口(重建会闪、会丢窗口位置、会把设置里的勾选状态刷掉), 而是把
# 现有控件里"属于旧配色"的颜色, 按角色翻译成新配色的同角色颜色。
# 只翻译调色板里出现过的颜色; #ffffff 这类语义固定的颜色原样保留。
_COLOR_OPTS = ("background", "foreground", "activebackground", "activeforeground",
               "selectbackground", "selectforeground", "selectcolor",
               "highlightbackground", "highlightcolor", "troughcolor",
               "insertbackground", "disabledforeground", "inactiveselectbackground",
               "bordercolor", "lightcolor", "darkcolor", "fieldbackground",
               "arrowcolor")
_CANVAS_ITEM_OPTS = ("fill", "outline", "activefill", "activeoutline")


def _palette_lookup(theme_name):
    """旧配色: 颜色值 -> 角色名(如 #f2ece1 -> BG)。大小写不敏感。"""
    t = THEMES.get(theme_name) or {}
    return {str(v).strip().lower(): k for k, v in t.items()
            if isinstance(v, str) and v.startswith("#")}


def _map_color(color, lookup, new_theme):
    if not isinstance(color, str) or not color:
        return None
    role = lookup.get(color.strip().lower())
    if role is None:
        return None
    v = new_theme.get(role)
    return v if isinstance(v, str) and v.startswith("#") else None


def _reskin_widget(w, lookup, new_theme):
    """把一个普通 tk 控件的颜色项翻译成新配色。ttk 控件由样式负责, 自动跳过。"""
    try:
        keys = w.keys()
    except Exception:
        return
    for opt in _COLOR_OPTS:
        if opt not in keys:
            continue
        try:
            cur = w.cget(opt)
        except Exception:
            continue
        new = _map_color(cur, lookup, new_theme)
        if new is None or str(cur).strip().lower() == str(new).strip().lower():
            continue
        try:
            w.configure(**{opt: new})
        except Exception:
            pass
    if isinstance(w, tk.Canvas):
        _reskin_canvas(w, lookup, new_theme)


def _reskin_canvas(cv, lookup, new_theme):
    """canvas 上的文字/图形(fill、outline)也一起翻译, 免得文字颜色留在旧配色。"""
    try:
        items = cv.find_all()
    except Exception:
        return
    for item in items:
        for opt in _CANVAS_ITEM_OPTS:
            try:
                cur = cv.itemcget(item, opt)
            except Exception:
                continue
            new = _map_color(cur, lookup, new_theme)
            if new is None or str(cur).strip().lower() == str(new).strip().lower():
                continue
            try:
                cv.itemconfigure(item, **{opt: new})
            except Exception:
                pass




# ---------- 组件: 圆角卡片 ----------
class RCard(tk.Canvas):
    """圆角卡片。fill_both=True 时 window 占满卡片(内容卡片, 随窗口伸缩);
    False 时高度自适应内容(英雄卡, 不产生多余留白)。"""
    def __init__(self, master, radius=14, pad=12, fill=None, border=None, fill_both=False, **kw):
        self._r = max(1, _sp(radius))
        pad = _sp(pad)
        self._fill_role = None if fill else "CARD"
        self._border_role = None if border else "STROKE"
        self._fill = fill or CARD
        self._border = border or STROKE
        self._pad = pad
        self._fill_both = fill_both
        super().__init__(master, highlightthickness=0, bd=0, bg=kw.pop("canvasbg", BG), **kw)
        self.inner = tk.Frame(self, bg=self._fill)
        self._win = None
        if fill_both:
            # 填充型卡片: 低请求高度, 实际高度由 pack 分配
            self.configure(height=100)
        else:
            # 自适应型卡片: 高度严格跟随内容 (Tk canvas 的请求高度不含 window item, 必须手动同步)
            self.inner.bind("<Configure>", self._sync_height)
        self.bind("<Configure>", self._layout)

    def _sync_height(self, ev):
        h = ev.height + 2 * self._pad
        if abs(self.winfo_reqheight() - h) >= 1:
            self.configure(height=h)

    def restyle(self):
        """就地换肤: 只更新自己的颜色和背景, 不重建 inner frame(不闪)。"""
        if self._fill_role:
            self._fill = globals().get(self._fill_role, self._fill)
        if self._border_role:
            self._border = globals().get(self._border_role, self._border)
        try:
            self.configure(bg=BG)
            self.inner.configure(bg=self._fill)
            self._layout(None)
        except Exception:
            pass

    def _layout(self, ev):
        if ev is None:
            w, h = self.winfo_width(), self.winfo_height()
        else:
            w, h = ev.width, ev.height
        # 只重画背景; 绝不能 delete("all") —— 那会把 window item 一起删掉,
        # 导致内部 frame 脱离 canvas, 窗口一 resize 内容就全部消失
        self.delete("bg")
        r = min(self._r, max(1, w) // 2, max(1, h) // 2)
        self.create_polygon(_rpts(1, 1, w-2, h-2, r), fill=self._fill,
                            outline=self._border, smooth=True, width=1, tags=("bg",))
        if self._win is None:
            self._win = self.create_window(self._pad, self._pad, anchor="nw", window=self.inner)
        self.coords(self._win, self._pad, self._pad)
        self.itemconfigure(self._win, width=max(1, w - 2 * self._pad))
        if self._fill_both:
            self.itemconfigure(self._win, height=max(1, h - 2 * self._pad))


def _sp(v):
    """设计稿像素值 → 当前界面倍率下的像素值(高分屏按 DPI 放大布局尺寸)。

    字号走 Tk 的点数(自动随 DPI 缩放), 而高度/圆角/内边距这些写死的像素值不会,
    不一起乘倍率的话 150%/200% 下字比按钮大、各处松紧不一。"""
    try:
        s = float(globals().get("_UI_SCALE") or 1.0)
    except Exception:
        s = 1.0
    return int(round(v * s))


# ---------- 组件: 圆角按钮 ----------
class RButton(tk.Canvas):
    def __init__(self, master, text, command=None, kind="primary", height=28,
                 radius=14, padx=13, bg=None, fs=10):
        # 菜单栏 / 标签页 / 弹窗按钮统一 10pt 粗体: 以前按钮是 9pt、旁边标签页是 10pt,
        # 高分屏上两者挨着放, 按钮的字明显小一圈。
        height = max(1, _sp(height))
        radius = max(1, _sp(radius))
        padx = _sp(padx)
        self._fs = fs
        self._font = (FONT, fs, "bold")
        self._f = tkfont.Font(font=self._font)
        self._padx = padx
        width = self._f.measure(text) + padx * 2
        super().__init__(master, width=width, height=height, bg=bg or BG,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._kind = kind
        self._text = text
        self._command = command
        self._h = height
        self._r = radius
        self._enabled = True
        self._hover = False
        self.after_idle(self._redraw)
        self.bind("<Enter>", lambda e: (setattr(self, "_hover", True), self._redraw()))
        self.bind("<Leave>", lambda e: (setattr(self, "_hover", False), self._redraw()))
        self.bind("<Button-1>", self._click)

    def _colors(self):
        if not self._enabled:
            return (FIELD, STROKE, MUTED)
        if self._kind == "primary":
            return (ACCENT_D if self._hover else ACCENT, ACCENT_D if self._hover else ACCENT, "#ffffff")
        return (CARD_H if self._hover else CARD, STROKE if not self._hover else ACCENT, TEXT)

    def _redraw(self):
        w, h = int(self["width"]), self._h
        fill, outline, tcol = self._colors()
        self.delete("all")
        self.create_polygon(_rpts(1, 1, w-2, h-2, min(self._r, h // 2 - 1)), fill=fill,
                            outline=outline, smooth=True)
        self.create_text(w / 2, h / 2, text=self._text, fill=tcol, font=self._font)

    def restyle(self):
        """就地换肤: 背景与文字按当前配色重画, 控件本身不重建。"""
        try:
            self.configure(bg=BG)
            self._redraw()
        except Exception:
            pass

    def set_text(self, text):
        """换语言时只改文字: 重新量宽 + 重画, 不重建控件。"""
        if not text or text == self._text:
            return
        try:
            w = self._f.measure(text) + self._padx * 2
            self._text = text
            self.configure(width=w)
            self._redraw()
        except Exception:
            self._text = text

    def _click(self, _e):
        if self._enabled and self._command:
            self._redraw()
            self._command()

    def set_state(self, enabled):
        if enabled != self._enabled:
            self._enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
            self._redraw()


# ---------- 组件: 徽章 (chip) ----------
def make_chip(parent, text, fill=None, fg=None, border=None):
    return tk.Label(parent, text=text, bg=fill or CARD_H, fg=fg or TEXT2, bd=0,
                    highlightthickness=1, highlightbackground=border or STROKE,
                    font=(FONT, 9), padx=_sp(9), pady=_sp(3))


# ---------- 主窗口 ----------
# ---------- 就地重译(换语言不重建控件) ----------
def _iter_widgets(root):
    stack = [root]
    while stack:
        cur = stack.pop()
        yield cur
        try:
            stack.extend(cur.winfo_children())
        except Exception:
            pass


def _retranslate_tree(root):
    """遍历控件树, 把已知文案翻成当前语言; 动态/用户数据不动。"""
    for w in _iter_widgets(root):
        if isinstance(w, RButton):
            try:
                w.set_text(_i18n_text(w._text))
            except Exception:
                pass
            continue
        for opt in ("text", "label"):
            try:
                v = w.cget(opt)
            except Exception:
                continue
            if not isinstance(v, str) or not v:
                continue
            nv = _i18n_text(v)
            if nv != v:
                try:
                    w.configure(**{opt: nv})
                except Exception:
                    pass


def crack_label(sc, long=False):
    """把签名/注入结论翻成界面文案。kind: resign 重签名 / inject 运行时注入 / both 都有。"""
    if not sc or sc.get("status") not in ("mismatch", "suspicious"):
        return ""
    kind = sc.get("kind")
    if sc.get("status") == "mismatch":
        return "签名证书不一致 · 疑似重签名/破解版"
    if kind == "inject":
        return "疑似破解版 · 运行时注入 (Frida/Xposed 类)" if long else "疑似破解版 · 运行时注入"
    if kind == "both":
        return "疑似破解版 · 重签名 + 运行时注入" if long else "疑似破解版 · 重签名+注入"
    return "签名证书不一致 · 疑似重签名/破解版" if long else "疑似破解版 · 重签名"


def _set_dpi_aware():
    """告诉 Windows: 本进程自己按真实 DPI 出图, 别再整张位图拉伸。

    不声明感知时, 125%/150% 缩放下 Tk 仍按 96 DPI 画, 系统把窗口放大 -> 字体和
    图标边缘发虚。三级降级覆盖 Win10 1703+ / Win8.1+ / Vista+。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            # PER_MONITOR_AWARE_V2 = -4
            if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return
        except Exception:
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)      # PROCESS_PER_MONITOR_DPI_AWARE
            return
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    except Exception:
        pass


_UI_SCALE = None


def _ui_scale(root=None):
    """界面尺寸倍率: 跟随系统 DPI; 可用 APKSEE_UI_SCALE 覆盖(截图/调试用)。"""
    global _UI_SCALE
    if _UI_SCALE is not None:
        return _UI_SCALE
    s = 1.0
    try:
        env = os.environ.get("APKSEE_UI_SCALE", "").strip()
        if env:
            s = float(env)
    except ValueError:
        s = 1.0
    if s == 1.0 and root is not None:
        try:
            s = root.winfo_fpixels("1i") / 96.0
        except Exception:
            s = 1.0
    _UI_SCALE = max(1.0, min(2.5, s))
    return _UI_SCALE


class ApkViewer(tk.Tk):
    def __init__(self, path=None, theme=None):
        apply_theme(theme or _initial_theme())
        super().__init__()
        self.withdraw()                 # 先别显示, 等算好居中位置再 deiconify, 否则会先在左上角闪一下
        try:
            # 进程已声明 DPI 感知, 这里再按真实 DPI 校正一次 Tk 的缩放基准
            _px = self.winfo_fpixels("1i")
            if _px > 0:
                self.tk.call("tk", "scaling", _px / 72.0)
        except Exception:
            pass
        self._s = _ui_scale(self)
        self.title(APP_TITLE)
        self.geometry("%dx%d" % (int(670 * self._s), int(650 * self._s)))
        self.configure(bg=BG)
        self._applied_theme = globals().get("CUR_THEME", "light")
        # 语言偏好: 必须在建控件之前定好, 建完统一重译一遍(不重建控件)
        global _LANG
        _LANG = str(_pref_get("Lang", "zh") or "zh")
        if _LANG not in _LANG_NAMES:
            _LANG = "zh"
        self.info = None
        self.current_path = None
        self._photo = None
        self._pending = None
        self._busy = False
        self._full_future = None
        self._pool = None
        self._toast_lbl = None
        self._toast_after = None
        self._after_ids = []            # 所有 self.after 的 id, 关窗时统一取消
        self._quick_cache = {}          # (路径,大小,mtime) -> ApkInfo, 同一个文件再打开直接命中
        self._build_ui()
        self._retranslate_all()
        self._drop_hook = None
        self._later(120, self._enable_drop)      # 等窗口句柄真正建好再挂拖放
        self._later(2000, self._auto_check_update)   # 每天第一次启动检查一次更新
        self._set_window_icon()
        try:
            self._pool = ProcessPoolExecutor(max_workers=1, initializer=_syspath_init, initargs=(_BASE_DIR,))
        except Exception:
            self._pool = None
        if self._pool is not None:
            try:
                from apkparse.worker import _noop as _wp_noop
                self._pool.submit(_wp_noop)   # 预热: 提前把子进程拉起来, 之后 load 的提交只入队不阻塞
            except Exception:
                pass
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._fit_width()
        self._later(150, self._titlebar_mode)
        self._last_req = 0.0
        self._later(500, self._activation_poll)
        self._sys_theme = detect_system_theme() if str(_pref_get("FollowSystem", "1")) != "0" else None
        self._settings_rev = _pref_get("SettingsRev")
        self._later(900, self._poll_settings)
        if path:
            self.load(path)
        self.deiconify()                # 位置已经摆好, 现在才真正显示
        self.update_idletasks()

    def _fit_width(self):
        """默认窗口 670x650 (含标题栏); 最小宽度按按钮行收紧。

        所有尺寸乘 _s(系统 DPI 倍率): 不乘的话 150% 下按钮变高变长、窗口还是
        670 宽, 按钮会被挤到看不见。"""
        self.update_idletasks()
        S = getattr(self, "_s", 1.0)
        need = 0
        for b in (self.btn_open, self.btn_copy, self.btn_icon, self.btn_fixext,
                  self.btn_rename, self.btn_custom, self.btn_update,
                  self.btn_settings, self.btn_report):
            need += b.winfo_reqwidth()
        need += int((8 * 7 + 14 * 2 + 30) * S)   # 按钮间隙 + 左右 padx + 余量
        self.minsize(need, int(430 * S))
        h = min(int(650 * S), self.winfo_screenheight() - 80)   # 小屏 + 高缩放别顶出屏幕
        _center(self, max(int(670 * S), need), h)

    # ---- 基础 ----
    _AUMID = "ApkSee.ApkInfoViewer.v2"
    def _set_window_icon(self):
        ico = os.path.join(_BASE_DIR, "assets", "app.ico")
        self._ico_path = ico if os.path.isfile(ico) else ""
        if self._ico_path:
            try: self.iconbitmap(self._ico_path)
            except Exception: pass
            try: self.iconbitmap(default=self._ico_path)
            except Exception: pass
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(self._AUMID)
        except Exception: pass
        self._register_aumid_icon()
        # 任务栏/标题栏图标须在窗口真正映射到顶层 HWND 后再用 WM_SETICON 强制设置;
        # Tk 建窗初期 GetParent 拿到的句柄可能还不是任务栏跟踪的那个, 故 Map + 延时各设一次
        self.bind("<Map>", lambda e: self._apply_taskbar_icon(), add="+")
        self._later(120, self._apply_taskbar_icon)
        self._later(600, self._apply_taskbar_icon)
        self._later(1500, self._apply_taskbar_icon)

    def _register_aumid_icon(self):
        # 给 AppUserModelID 绑定图标来源, 让任务栏按"应用"显示我们的图标而非 pythonw.exe
        # 绿色版承诺不写注册表, 这一条也跳过(代价只是任务栏图标可能回退成默认)。
        if _is_portable() or not getattr(self, "_ico_path", ""):
            return
        try:
            import winreg
            k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId" + "\\" + self._AUMID)
            try:
                winreg.SetValueEx(k, "ApplicationName", 0, winreg.REG_SZ, "APK INFO VIEWER")
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, self._ico_path)
            finally:
                winreg.CloseKey(k)
        except Exception:
            pass

    def _apply_taskbar_icon(self):
        if not getattr(self, "_ico_path", ""):
            return
        try:
            import ctypes, ctypes.wintypes as wt
            u = ctypes.windll.user32
            u.GetParent.restype = wt.HWND
            u.GetParent.argtypes = [wt.HWND]
            u.LoadImageW.restype = wt.HICON
            u.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, ctypes.c_uint,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            LR_LOADFROMFILE = 0x00000010; LR_DEFAULTSIZE = 0x00000040; IMAGE_ICON = 1
            hbig = u.LoadImageW(0, self._ico_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            hsml = u.LoadImageW(0, self._ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            top = u.GetParent(wt.HWND(self.winfo_id())) or wt.HWND(self.winfo_id())
            top = int(top) & 0xFFFFFFFF
            WM_SETICON = 0x0080
            if hbig:
                u.SendMessageW(wt.HWND(top), WM_SETICON, 1, wt.HWND(int(hbig) & 0xFFFFFFFF))  # ICON_BIG
            if hsml:
                u.SendMessageW(wt.HWND(top), WM_SETICON, 0, wt.HWND(int(hsml) & 0xFFFFFFFF))  # ICON_SMALL
            self._icon_hwnd = top
            self._hicon_keep = (hbig, hsml)
            # 关键: pythonw 任务栏取的是 Tk 窗口"类"的默认图标, 须用 SetClassLongPtr 覆盖类图标
            try:
                import struct
                ptr = ctypes.c_ssize_t
                u.SetClassLongPtrW.restype = ctypes.c_ulonglong
                u.SetClassLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
                GCLP_HICON = -14; GCLP_HICONSM = -34
                if hbig:
                    u.SetClassLongPtrW(wt.HWND(top), GCLP_HICON, int(hbig) & 0xFFFFFFFF)
                if hsml:
                    u.SetClassLongPtrW(wt.HWND(top), GCLP_HICONSM, int(hsml) & 0xFFFFFFFF)
            except Exception:
                pass
        except Exception:
            pass

    def _titlebar_mode(self):
        # 深色主题时让标题栏也变深; 浅色(米色)时恢复系统亮色
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            for attr in (20, 19):
                v = ctypes.c_int(1 if IS_DARK else 0)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4) == 0:
                    break
        except Exception:
            pass

    # ---- UI 骨架 ----
    def _build_ui(self):
        self._style_ttk()

        # 顶栏: 打开 + 操作按钮一行; 设置固定在最右侧。
        # 导出报告移到「签名 / 校验」tab 之后, 不再占这里的位置。
        top = tk.Frame(self, bg=BG2)
        top.pack(fill="x", padx=_sp(14), pady=(_sp(10), _sp(6)))
        self.btn_settings = RButton(top, "设置", command=self._open_settings, kind="ghost")
        self.btn_settings.pack(side="right")
        self.btn_update = RButton(top, "检查更新", command=self.on_check_update, kind="ghost")
        self.btn_update.pack(side="right", padx=(0, _sp(8)))
        self.btn_custom = RButton(top, "自定义命名", command=self.on_rename_custom, kind="ghost")
        self.btn_custom.pack(side="left")
        self.btn_rename = RButton(top, "按应用名命名", command=self.on_rename_app, kind="ghost")
        self.btn_rename.pack(side="left", padx=(_sp(8), 0))
        self.btn_fixext = RButton(top, "改回 .apk", command=self.on_fix_extension, kind="ghost")
        self.btn_fixext.pack(side="left", padx=(_sp(8), 0))
        self.btn_icon = RButton(top, "导出图标", command=self.on_export_icon, kind="ghost")
        self.btn_icon.pack(side="left", padx=(_sp(8), 0))
        self.btn_copy = RButton(top, "复制全部", command=self.on_copy, kind="ghost")
        self.btn_copy.pack(side="left", padx=(_sp(8), 0))
        self.btn_open = RButton(top, "打开 APK", command=self.on_open, kind="primary")
        self.btn_open.pack(side="left", padx=(_sp(8), 0))

        # 英雄卡: logo(左) + 名称/默认名称/包名(右); 下方整行放路径, 再下是徽章
        # 高度自适应内容, 不留多余空白
        self.hero = RCard(self, radius=14, pad=12)
        self.hero.pack(fill="x", padx=_sp(14), pady=(0, _sp(8)))
        hero = self.hero.inner
        self.icon_canvas = tk.Canvas(hero, width=int(72 * self._s), height=int(72 * self._s),
                                     bg=CARD, highlightthickness=0)
        self.icon_canvas.grid(row=0, column=0, rowspan=3, padx=(_sp(2), _sp(14)), pady=_sp(2))
        self.title_lbl = tk.Label(hero, text="未选择文件", bg=CARD, fg=TEXT,
                                  anchor="w", font=(FONT, 16, "bold"))
        self.title_lbl.grid(row=0, column=1, sticky="w")
        self.sub_lbl = tk.Label(hero, text="点击「打开 APK」或双击 .apk 文件", bg=CARD,
                                fg=MUTED, anchor="w", font=(FONT, 10))
        self.sub_lbl.grid(row=1, column=1, sticky="w", pady=(_sp(2), 0))
        self.pkg_lbl = tk.Label(hero, text="", bg=CARD, fg=ACCENT, anchor="w",
                                cursor="hand2", font=(MONO, 10))
        self.pkg_lbl.grid(row=2, column=1, sticky="w", pady=(_sp(4), 0))
        # 路径: logo 与名称信息下方, 整行单行显示
        self.path_label = tk.Label(hero, text="", bg=CARD, fg=MUTED, anchor="w",
                                   font=(MONO, 9), cursor="hand2")
        self.path_label.grid(row=3, column=0, columnspan=2, sticky="w", pady=(_sp(8), 0))
        self.chip_row = tk.Frame(hero, bg=CARD)
        self.chip_row.grid(row=4, column=0, columnspan=2, sticky="w", pady=(_sp(6), 0))
        # 签名异常警示单独占一行: 与徽章同行时窗口一窄就被挤成几十像素宽 (只露出半句)
        self.badge_row = tk.Frame(hero, bg=CARD)
        self.badge_row.grid(row=5, column=0, columnspan=2, sticky="we", pady=(_sp(6), 0))
        self.badge_row.grid_remove()        # 没有警示时不占高度
        hero.columnconfigure(1, weight=1)
        # 双击复制: 应用名 / 默认名称 / 包名 / 路径
        for lbl, getter in ((self.title_lbl, lambda: self.info.app_name if self.info else ""),
                            (self.sub_lbl, lambda: self.info.app_name_default if self.info else ""),
                            (self.pkg_lbl, lambda: self.info.package if self.info else ""),
                            (self.path_label, lambda: self.current_path or "")):
            lbl.bind("<Double-Button-1>",
                     lambda e, g=getter, lab=lbl: self._copy_text(g(), lab))

        # 分段标签页: 激活项为蓝底白字; 导出报告紧跟在「签名 / 校验」之后。
        tabbar = tk.Frame(self, bg=BG2)
        tabbar.pack(fill="x", padx=_sp(14), pady=(0, _sp(6)))
        self._tabs = []
        for i, name in enumerate(("基本信息", "查壳 / 清单", "权限列表", "签名 / 校验")):
            b = tk.Label(tabbar, text=name, bg=ACCENT if i == 0 else CARD_H,
                         fg="#ffffff" if i == 0 else TEXT2,
                         font=(FONT, 10, "bold"), padx=_sp(14), pady=_sp(6), cursor="hand2")
            b.pack(side="left", padx=(0, _sp(4)))
            b.bind("<Button-1>", lambda e, idx=i: self._select_tab(idx))
            b.bind("<Enter>", lambda e, idx=i: self._tab_hover(idx, True))
            b.bind("<Leave>", lambda e, idx=i: self._tab_hover(idx, False))
            self._tabs.append(b)
        self.btn_report = RButton(tabbar, "导出报告", command=self.on_export_report,
                                  kind="ghost")
        self.btn_report.pack(side="left", padx=(_sp(10), 0))
        self._cur = 0

        # 内容卡片: 占据剩余全部高度
        self.content = RCard(self, radius=14, pad=4, fill_both=True)
        self.content.pack(fill="both", expand=True, padx=_sp(14), pady=(0, _sp(12)))
        cw = self.content.inner
        cw.pack_propagate(False)
        self._hs_sync = []          # 各页横向滚动条的同步函数

        def _page():
            """页面 = [row0 头部条区(可空)] + [row1 内容 canvas + 纵向滚动条(右)]
            + [row2 横向滚动条(下, 仅内容比视口宽时出现)]。内容宽度按自身需求计算。"""
            page = tk.Frame(cw, bg=CARD)
            wrap = tk.Frame(page, bg=CARD)
            canvas = tk.Canvas(wrap, bg=CARD, highlightthickness=0)
            vs = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview,
                               style="DarkS.Vertical.TScrollbar")
            hs = ttk.Scrollbar(page, orient="horizontal", command=canvas.xview,
                               style="DarkS.Horizontal.TScrollbar")
            canvas.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
            wrap.grid(row=1, column=0, sticky="nsew")
            canvas.pack(side="left", fill="both", expand=True)
            vs.pack(side="right", fill="y")
            hs.grid(row=2, column=0, sticky="ew")
            hs.grid_remove()            # 默认不占高度
            page.rowconfigure(1, weight=1)
            page.columnconfigure(0, weight=1)
            return page, canvas, hs

        def _page_bind(canvas, grid_holder_name, hs=None):
            """绑定滚动区/内容宽。内容宽度取「视口宽, 内容需求宽」较大者。"""
            win = canvas.create_window(0, 0, window=getattr(self, grid_holder_name), anchor="nw")
            grid = getattr(self, grid_holder_name)
            state = {"shown": False}

            def _sync_hs():
                if hs is None:
                    return
                try:
                    need, have = grid.winfo_reqwidth(), canvas.winfo_width()
                    if have <= 1:
                        return
                    wide = need > have + 2
                    if wide and not state["shown"]:
                        hs.grid(); state["shown"] = True
                    elif not wide and state["shown"]:
                        hs.grid_remove(); state["shown"] = False
                except Exception:
                    pass

            def _on_content(ev):
                canvas.configure(scrollregion=canvas.bbox("all"))
                canvas.itemconfigure(win, width=max(ev.width, canvas.winfo_width()))
                _sync_hs()

            def _on_canvas(e):
                canvas.itemconfigure(win, width=max(grid.winfo_reqwidth(), e.width))
                _sync_hs()

            grid.bind("<Configure>", _on_content)
            canvas.bind("<Configure>", _on_canvas)
            # 内容变短时 grid 宽度不变(仍等于视口宽), 不会有 Configure 事件,
            # 所以把同步函数登记起来, 由 _grid_rows 等内容变更点主动调用
            self._hs_sync.append(_sync_hs)
            return win

        # 页1: 基本信息
        self.page_info, self._info_scroll, self._info_hs = _page()
        self.info_grid = tk.Frame(self._info_scroll, bg=CARD)
        self._info_win = _page_bind(self._info_scroll, "info_grid", self._info_hs)

        # 页2: 查壳 / 清单 (顶部结论条 + 明细)
        self.page_pack, self._pack_scroll, self._pack_hs = _page()
        self.pack_head = tk.Frame(self.page_pack, bg=CARD)
        self.pack_head.grid(row=0, column=0, sticky="ew", padx=_sp(12), pady=(_sp(8), 0))
        self.pack_grid = tk.Frame(self._pack_scroll, bg=CARD)
        self._pack_win = _page_bind(self._pack_scroll, "pack_grid", self._pack_hs)

        # 页3: 权限列表
        self.page_perm, self._perm_scroll, self._perm_hs = _page()
        self.perm_count = tk.Label(self.page_perm, text="", bg=CARD, fg=TEXT2,
                                   anchor="w", font=(FONT, 10))
        self.perm_count.grid(row=0, column=0, sticky="ew", padx=_sp(12), pady=(_sp(8), _sp(4)))
        self.perm_grid = tk.Frame(self._perm_scroll, bg=CARD)
        self._perm_win = _page_bind(self._perm_scroll, "perm_grid", self._perm_hs)

        # 页3: 签名 / 校验
        self.page_sig, self._sig_scroll, self._sig_hs = _page()
        # 警示条占页面顶部 (row 0), 滚动区在 row 1
        self.sig_warn = tk.Frame(self.page_sig, bg=CARD)
        self.sig_warn.grid(row=0, column=0, sticky="ew", padx=_sp(12), pady=(_sp(8), 0))
        self.sig_grid = tk.Frame(self._sig_scroll, bg=CARD)
        self._sig_win = _page_bind(self._sig_scroll, "sig_grid", self._sig_hs)

        self.bind_all("<MouseWheel>", self._on_wheel)
        self.page_info.pack(fill="both", expand=True)

    def _sync_hscrolls(self):
        """内容变更后主动同步四个页面的横向滚动条显隐。"""
        for fn in getattr(self, "_hs_sync", ()):
            try:
                fn()
            except Exception:
                pass

    def _on_wheel(self, e):
        for pg, cv in ((self.page_info, self._info_scroll),
                       (self.page_pack, self._pack_scroll),
                       (self.page_perm, self._perm_scroll),
                       (self.page_sig, self._sig_scroll)):
            if pg.winfo_ismapped():
                if e.state & 0x0001:  # Shift 按下 -> 横向滚动
                    cv.xview_scroll(-1 * int(e.delta / 120), "units")
                else:
                    cv.yview_scroll(-1 * int(e.delta / 120), "units")
                return

    # ---- 主题: 就地换肤 ----
    def _reskin_widgets(self, lookup, new_theme, w=None):
        """递归把整棵控件树的颜色翻译到新配色。只改颜色, 不销毁任何控件。"""
        w = self if w is None else w
        try:
            kids = w.winfo_children()
        except Exception:
            kids = []
        for c in kids:
            self._reskin_widgets(lookup, new_theme, c)
        try:
            if isinstance(w, (RCard, RButton)):
                w.restyle()                 # 自绘控件: 重新算一遍颜色再画
            else:
                _reskin_widget(w, lookup, new_theme)
        except Exception:
            pass

    def _apply_theme_now(self, name, force=False):
        """就地换肤。

        旧实现是"销毁全部子控件 -> 重新 _build_ui -> _fit_width 重新居中",
        于是换色时窗口闪一下、位置也被拉回去, 设置窗口里的勾选/下拉状态同样被清空。
        现在改成: 保留窗口与所有控件, 只把旧配色的颜色翻译成新配色, 窗口几何不动。
        """
        if name not in THEMES:
            name = "light"
        # 每个窗口记自己"上一次画成哪套": 本进程只有一个窗口时等于全局 CUR_THEME;
        # 万一同一进程里有多个窗口(或测试同时开两个), 各自也能从正确的旧色翻译过去。
        old = getattr(self, "_applied_theme", None) or globals().get("CUR_THEME", "light")
        if name == old and not force:
            self._applied_theme = name
            return False
        lookup = _palette_lookup(old)       # 必须在 apply_theme 之前取旧调色板
        apply_theme(name)
        self._applied_theme = name
        new_theme = THEMES[name]
        self._reskin_widgets(lookup, new_theme)
        self._style_ttk()
        try:
            self.configure(bg=BG)
        except tk.TclError:
            pass
        self._titlebar_mode()
        # 深/浅互换时, 查壳结论条、签名警示条这类"写死了浅色底"的内容要重画一次
        # (只重建页面内部控件, 窗口本身不动), 颜色才不会停在旧模式。
        if bool(THEMES.get(old, {}).get("DARK")) != bool(new_theme.get("DARK")):
            cur_tab = getattr(self, "_cur", 0)
            self._page_ready = {0: True}
            if cur_tab:
                self.after_idle(lambda: self._render_tab(cur_tab))
        self._sync_settings_widgets()
        try:
            self.update_idletasks()
        except Exception:
            pass
        return True

    def _style_ttk(self):
        """ttk 样式(滚动条 / 下拉框)按当前配色重配。每次换肤都要重跑一遍。"""
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        for orient in ("Vertical", "Horizontal"):
            name = "DarkS.%s.TScrollbar" % orient
            st.configure(name, background=CARD_H, troughcolor=FIELD,
                         arrowcolor=MUTED, bordercolor=STROKE,
                         lightcolor=CARD_H, darkcolor=CARD_H)
            st.map(name, background=[("active", STROKE)])
        # 下拉框: 深色时默认的 clam 白底很突兀, 统一改成主题色
        try:
            st.configure("Theme.TCombobox", fieldbackground=FIELD, background=CARD,
                         foreground=TEXT, arrowcolor=TEXT, bordercolor=STROKE,
                         lightcolor=CARD, darkcolor=CARD,
                         font=(FONT, 10), padding=(_sp(6), _sp(2)))
            st.map("Theme.TCombobox",
                   fieldbackground=[("readonly", FIELD), ("disabled", CARD)],
                   foreground=[("readonly", TEXT), ("disabled", MUTED)],
                   selectbackground=[("readonly", FIELD)],
                   selectforeground=[("readonly", TEXT)],
                   background=[("active", CARD_H), ("readonly", CARD)])
        except tk.TclError:
            pass
        # 下拉列表(弹出层)的颜色只能用 option 数据库设
        for opt, val in (("*TCombobox*Listbox.background", FIELD),
                         ("*TCombobox*Listbox.foreground", TEXT),
                         ("*TCombobox*Listbox.selectBackground", ACCENT),
                         ("*TCombobox*Listbox.selectForeground", "#ffffff"),
                         ("*TCombobox*Listbox.font", (FONT, 10))):
            try:
                self.option_add(opt, val)
            except Exception:
                pass

    def _close_settings(self, dlg):
        hw = _top_hwnd_of(dlg)
        _settings_mark_clear(hw)
        if getattr(self, "_settings_dlg", None) is dlg:
            self._settings_dlg = None
        try:
            dlg.destroy()
        except tk.TclError:
            pass

    def _open_settings(self):
        """设置: 主题配色 / 跟随系统(深/浅各自记录) / 关联格式。全局只允许一个窗口。"""
        hw = _settings_window_hwnd()
        if hw:
            _activate_hwnd(hw)
            return

        dlg = tk.Toplevel(self)
        dlg.withdraw()
        dlg.title(_t("设置") + " - " + APP_TITLE)
        dlg.transient(self)             # 始终盖在所属主窗口之上
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", lambda: self._close_settings(dlg))
        self._settings_dlg = dlg
        # 内容放进可纵向滚动的 body: 高 DPI 下整页会比屏幕还高, 以前会被裁掉底部(语言/关闭按钮)。
        # 只有真的放不下时才显示滚动条, 放得下时和普通窗口没区别。
        dlg._scroll = tk.Canvas(dlg, bg=BG, highlightthickness=0, bd=0)
        dlg._vsb = ttk.Scrollbar(dlg, orient="vertical", command=dlg._scroll.yview,
                                 style="DarkS.Vertical.TScrollbar")
        dlg._scroll.configure(yscrollcommand=dlg._vsb.set)
        dlg._scroll.pack(side="left", fill="both", expand=True)
        dlg._body = tk.Frame(dlg._scroll, bg=BG)
        dlg._body_win = dlg._scroll.create_window(0, 0, window=dlg._body, anchor="nw")
        dlg.bind("<MouseWheel>", lambda e: self._settings_wheel(dlg, e))
        self._build_settings_content(dlg)
        # 内容是用中文字面量搭出来的, 只有"切换语言"那条路径会重译;
        # 直接以英文/日文启动再打开设置时, 标题是译好的、正文却还是中文(用户截图里就是这个样子)。
        # 建完先整体重译一遍, 再排版: 译文长短不同, 窗口宽度要按译后的文字算。
        try:
            _retranslate_tree(dlg)
            self._refresh_theme_labels(dlg)
        except Exception:
            pass
        self._layout_settings_dialog(dlg)
        # 窗口真正映射到屏幕之前, Tk 报出来的 HWND 是个占位窗口, 映射后才换成真窗口;
        # 映射前把 HWND 写进单实例标记, 下次点"设置"就会因为"标题对不上"而当作失效,
        # 于是又开一个 —— 表现为同一个设置窗口能开好几个。绑定 <Map> 在映射后再写。
        dlg.bind("<Map>", lambda e, d=dlg: _settings_mark_write(_top_hwnd_of(d)), add="+")
        dlg.deiconify()
        dlg.lift()
        dlg.focus_force()
        _settings_mark_write(_top_hwnd_of(dlg))
        try:
            dlg.update_idletasks()
        except Exception:
            pass
        _settings_mark_write(_top_hwnd_of(dlg))

    def _settings_wheel(self, dlg, e):
        """设置窗口里的滚轮: 内容超出屏幕时上下滚, 同时拦住主窗的全局滚轮。"""
        try:
            cv = getattr(dlg, "_scroll", None)
            if cv is not None:
                cv.yview_scroll(-1 * int(e.delta / 120), "units")
        except Exception:
            pass
        return "break"

    def _settings_vars(self, dlg):
        """设置窗口的状态变量只建一次 —— 换肤时不会再被重置。"""
        if getattr(dlg, "_sv", None) is None:
            cur = globals().get("CUR_THEME", "light")
            dlg._sv = {
                "theme": tk.IntVar(master=dlg, value=THEME_ORDER.index(cur)
                                   if cur in THEME_ORDER else 0),
                "follow": tk.IntVar(master=dlg, value=1
                                    if str(_pref_get("FollowSystem", "1")) != "0" else 0),
                "assoc": tk.StringVar(master=dlg,
                                      value=str(_pref_get("AssocMode", ASSOC_WITH_NUM))),
                "assoc_bundle": tk.BooleanVar(master=dlg,
                                              value=_pref_on("AssocBundle")),
                "dark": tk.StringVar(master=dlg,
                                    value=_theme_label(_theme_for_mode("dark"))),
                "light": tk.StringVar(master=dlg,
                                     value=_theme_label(_theme_for_mode("light"))),
                "lang": tk.StringVar(master=dlg, value=_lang_display(_LANG)),
            }
        return dlg._sv

    def _paint_theme_cards(self, dlg, idx):
        """把"已选中"的高亮框移到第 idx 张配色卡上(不重建控件)。"""
        for card, i in getattr(dlg, "_theme_cards", ()):
            try:
                if card.winfo_exists():
                    card.configure(highlightbackground=ACCENT if i == idx else STROKE)
            except Exception:
                pass

    def _retranslate_all(self):
        """换语言/启动后统一重译: 不动控件结构, 只改文字, 所以不会闪也不会跑位。"""
        try:
            _retranslate_tree(self)
        except Exception:
            pass
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    _retranslate_tree(dlg)
                    dlg.title(_t("设置") + " - " + APP_TITLE)
                    self._refresh_theme_labels(dlg)
                    note = getattr(dlg, "_assoc_note", None)
                    if note is not None and not getattr(dlg, "_assoc_busy", False):
                        note.configure(text=_i18n_text(dlg._assoc_note_text))
                    # 译文比中文长, 换语言后要重新按译后的内容定宽, 否则说明文字会被裁掉
                    self._layout_settings_dialog(dlg)
            except Exception:
                pass
        try:
            self.update_idletasks()
        except Exception:
            pass

    def _apply_lang(self, code, persist=True):
        global _LANG
        if code not in _LANG_NAMES:
            code = "zh"
        _LANG = code
        if persist:
            _pref_set("Lang", code)
        self._retranslate_all()
        self._sync_settings_widgets()

    def _refresh_theme_labels(self, dlg):
        """语言变了之后, 两个配色下拉框的候选与当前值都要换成新语言。"""
        sv = getattr(dlg, "_sv", None)
        if not sv:
            return
        for cb, keys in getattr(dlg, "_theme_combos", ()):
            try:
                cb.configure(values=[_theme_label(k) for k in keys])
            except Exception:
                pass
        try:
            sv["dark"].set(_theme_label(_theme_for_mode("dark")))
            sv["light"].set(_theme_label(_theme_for_mode("light")))
            sv["lang"].set(_lang_display(_LANG))
        except Exception:
            pass

    def _theme_cards_state(self, dlg, readonly):
        """勾选"跟随系统"时, 上方那排单选配色置灰且点不动。

        跟随系统用的是下面两套深浅配色, 再允许手选单一配色只会互相打架
        (选了下一秒又被轮询切回去), 所以干脆禁用, 视觉上同时变灰给出提示。
        """
        for card, _i in getattr(dlg, "_theme_cards", ()):
            try:
                if not card.winfo_exists():
                    continue
            except Exception:
                continue
            stack = [card]
            while stack:
                w = stack.pop()
                try:
                    stack.extend(w.winfo_children())
                    cls = w.winfo_class()
                    w.configure(bg=CARD_H if readonly else CARD)
                    if cls == "Radiobutton":
                        w.configure(state="disabled" if readonly else "normal",
                                    fg=MUTED if readonly else TEXT)
                    elif cls == "Label":
                        w.configure(fg=MUTED if readonly else TEXT,
                                    cursor="arrow" if readonly else "hand2")
                except Exception:
                    pass

    def _sync_settings_widgets(self):
        """把设置窗口里的变量/高亮同步成"当前真实设置"(别的窗口改了也能跟上)。"""
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is None:
            return
        try:
            if not dlg.winfo_exists():
                return
        except Exception:
            return
        sv = getattr(dlg, "_sv", None)
        if not sv:
            return
        follow = 1 if str(_pref_get("FollowSystem", "1")) != "0" else 0
        try:
            follow = 1 if str(_pref_get("FollowSystem", "1")) != "0" else 0
            if sv["follow"].get() != follow:
                sv["follow"].set(follow)
            cur = globals().get("CUR_THEME", "light")
            idx = THEME_ORDER.index(cur) if cur in THEME_ORDER else 0
            if sv["theme"].get() != idx:
                sv["theme"].set(idx)
            mode = str(_pref_get("AssocMode", ASSOC_WITH_NUM))
            if sv["assoc"].get() != mode:
                sv["assoc"].set(mode)
            for key, m in (("dark", "dark"), ("light", "light")):
                label = _theme_label(_theme_for_mode(m))
                if sv[key].get() != label:
                    sv[key].set(label)
            want_lang = _lang_display(_LANG)
            if sv["lang"].get() != want_lang:
                sv["lang"].set(want_lang)
            self._paint_theme_cards(dlg, idx)
        except Exception:
            pass
        # 跟随系统时必须用下面两套深浅配色, 上方单选的配色属于"手动模式",
        # 所以勾选时把整排卡片置灰、点不动, 取消勾选再恢复可选。
        self._theme_cards_state(dlg, follow)
        # 关联框忙的时候单选框要保持禁用(轮询时别被重置回可选)
        if getattr(dlg, "_assoc_busy", False):
            for w in getattr(dlg, "_assoc_radios", []):
                try:
                    w.configure(state="disabled")
                except Exception:
                    pass

    def _build_settings_content(self, dlg):
        dlg.configure(bg=BG)
        body = getattr(dlg, "_body", dlg)      # 有滚动容器时内容挂在 body 上
        sv = self._settings_vars(dlg)
        cur = globals().get("CUR_THEME", "light")
        cur_idx = THEME_ORDER.index(cur) if cur in THEME_ORDER else 0
        thumbs = []
        dlg._theme_cards = []

        def _follow_on():
            return bool(sv["follow"].get())

        def _pick(name):
            if name not in THEMES:
                return
            if _follow_on():
                # 跟随系统时这套单选是被禁用的(灰色); 这里再兜一层, 保证点不动
                return
            _pref_set("Theme", name)
            sv["theme"].set(THEME_ORDER.index(name))
            self._apply_theme_now(name)
            self._paint_theme_cards(dlg, THEME_ORDER.index(name))

        def on_theme(idx):
            _pick(THEME_ORDER[idx] if 0 <= idx < len(THEME_ORDER) else "light")

        def on_follow():
            on = bool(sv["follow"].get())
            cur_name = globals().get("CUR_THEME", "light")
            if cur_name not in THEMES:
                cur_name = "light"
            if on:
                mode = detect_system_theme()
                self._sys_theme = mode
                # 先记住"当前这套颜色属于这个系统模式", 免得开启跟随就跳到默认配色
                if bool(THEMES[cur_name]["DARK"]) == (mode == "dark"):
                    _pref_set("ThemeDark" if mode == "dark" else "ThemeLight", cur_name)
                _pref_set("FollowSystem", "1")
                # 按下面那两套深浅配色取色, 不再用上方单选的主题
                self._apply_theme_now(_theme_for_mode(mode))
            else:
                # 关闭跟随: 锁住当前配色作为"固定主题", 之后不再跟系统变
                _pref_set("Theme", cur_name)
                _pref_set("FollowSystem", "0")
            # 立刻把上方单选卡片切成可选/置灰, 不等下一次轮询
            self._theme_cards_state(dlg, on)
            self._sync_settings_widgets()

        def _label_to_key(label, keys):
            for k in keys:
                if _theme_label(k) == label:
                    return k
            return None

        def on_dark_theme(_e=None):
            keys = [n for n in THEME_ORDER if THEMES[n]["DARK"]]
            key = _label_to_key(sv["dark"].get(), keys)
            if key:
                _pref_set("ThemeDark", key)
                if _follow_on() and detect_system_theme() == "dark":
                    self._apply_theme_now(key)

        def on_light_theme(_e=None):
            keys = [n for n in THEME_ORDER if not THEMES[n]["DARK"]]
            key = _label_to_key(sv["light"].get(), keys)
            if key:
                _pref_set("ThemeLight", key)
                if _follow_on() and detect_system_theme() == "light":
                    self._apply_theme_now(key)

        def _dropdown_group(parent, caption, keys, var, on_pick, padx=(0, 0)):
            """一组「标题 + 下拉框」, 用于把深/浅两套配色挤在同一行里。"""
            box = tk.Frame(parent, bg=BG)
            box.pack(side="left", padx=padx)
            tk.Label(box, text=caption, bg=BG, fg=TEXT2,
                     font=(FONT, 10, "bold")).pack(side="left")
            cb = ttk.Combobox(box, textvariable=var, state="readonly", width=13,
                              style="Theme.TCombobox",
                              values=[_theme_label(k) for k in keys])
            cb.pack(side="left", padx=(_sp(6), 0))
            cb.bind("<<ComboboxSelected>>", on_pick)
            combos.append((cb, keys))
            return cb

        def on_assoc():
            """改关联: 注册表 + 通知外壳可能在慢盘/安全软件上耗时几秒。

            以前是在界面线程里同步干, 于是"点一下卡到假死"; 现在丢到后台线程,
            界面立刻返回, 完成后再把真实结果(有效/无效/恢复成什么程序)提示出来。
            """
            mode = sv["assoc"].get()
            if getattr(dlg, "_assoc_busy", False):
                return
            dlg._assoc_busy = True
            for w in getattr(dlg, "_assoc_radios", []):
                try:
                    w.configure(state="disabled")
                except Exception:
                    pass
            try:
                dlg._assoc_bundle_cb.configure(state="disabled")
            except Exception:
                pass
            if getattr(dlg, "_assoc_note", None) is not None:
                try:
                    dlg._assoc_note.configure(text="正在更新文件关联，请稍候…", fg=ACCENT)
                except Exception:
                    pass
            # 这里不再弹底部横幅: 设置窗口里已经有"正在更新…"的说明和结果提示,
            # 再弹一次不仅重复, 新建横幅控件本身在慢机器上会卡住点击(实测 0.4~1.3s)。

            box = {}

            def done(ok, msg):
                dlg._assoc_busy = False
                for w in getattr(dlg, "_assoc_radios", []):
                    try:
                        w.configure(state="normal")
                    except Exception:
                        pass
                try:
                    # 不关联时容器格式自然也不接管, 勾选框置灰避免误解
                    dlg._assoc_bundle_cb.configure(
                        state="disabled" if sv["assoc"].get() == ASSOC_NONE else "normal")
                except Exception:
                    pass
                if getattr(dlg, "_assoc_note", None) is not None:
                    try:
                        dlg._assoc_note.configure(
                            text=_i18n_text(dlg._assoc_note_text), fg=MUTED)
                    except Exception:
                        pass
                if not ok:
                    try:
                        messagebox.showwarning(
                            "关联设置",
                            "%s\n\n偏好已保存，但这次没有真正生效。" % msg, parent=dlg)
                    except Exception:
                        pass

            def work():
                try:
                    # 偏好也放到后台写: 主线程点一下立刻返回, 不被注册表 IO 拖住
                    _pref_set("AssocMode", mode)
                    _apply_assoc_setting(mode)
                    box["r"] = _assoc_status(mode)
                except Exception as e:
                    box["r"] = (False, "写入文件关联失败：%s" % e)

            def poll(tries=0):
                # 只在自己(主)线程里碰控件: 后台线程只往 box 里放结果。
                try:
                    if not dlg.winfo_exists():       # 设置窗已关, 别再碰它的控件
                        return
                except tk.TclError:
                    return
                if "r" in box:
                    try:
                        done(*box["r"])
                    except tk.TclError:
                        pass
                    return
                if tries > 450:                      # ~90s: 安全软件首次扫描可能要几十秒
                    done(False, "更新超时：可能被安全软件或外壳卡住了")
                    return
                try:
                    self.after(200, lambda: poll(tries + 1))
                except tk.TclError:
                    pass

            threading.Thread(target=work, daemon=True).start()
            self.after(200, poll)

        def on_lang(_e=None):
            code = _lang_from_display(sv["lang"].get())
            if code:
                self._apply_lang(code)

        head = tk.Label(body, text="设置", bg=BG, fg=TEXT, font=(FONT, 16, "bold"))
        head.pack(anchor="w", padx=_sp(18), pady=(_sp(12), _sp(6)))

        # ---- 1. 主题配色: 图片在上, 文字在下, 横向滚动 ----
        sec1 = tk.LabelFrame(body, text=" 1. 主题颜色 ", bg=BG, fg=TEXT,
                             font=(FONT, 11, "bold"), bd=1,
                             highlightbackground=STROKE)
        sec1.pack(fill="x", padx=_sp(18), pady=(0, _sp(8)))
        tk.Label(sec1, text="选中即生效；跟随系统时, 选中的配色会记到当前系统模式(深/浅)下",
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w", padx=_sp(10), pady=(_sp(4), _sp(2)))
        box = tk.Frame(sec1, bg=BG)
        box.pack(fill="x", padx=_sp(10), pady=(0, _sp(8)))
        hsb = ttk.Scrollbar(box, orient="horizontal", style="DarkS.Horizontal.TScrollbar")
        cv = tk.Canvas(box, bg=BG, highlightthickness=0, width=int(496 * self._s),
                       height=int(120 * self._s), xscrollcommand=hsb.set)
        hsb.config(command=cv.xview)
        cv.pack(side="top", fill="x", expand=True)
        hsb.pack(side="bottom", fill="x")
        cards = tk.Frame(cv, bg=BG)
        cv.create_window((0, 0), window=cards, anchor="nw")
        for i, name in enumerate(THEME_ORDER):
            t = THEMES[name]
            card = tk.Frame(cards, bg=CARD, highlightthickness=1,
                            highlightbackground=ACCENT if i == cur_idx else STROKE)
            dlg._theme_cards.append((card, i))
            img = _theme_thumb(name)
            if img is not None:
                thumbs.append(img)
                lab = tk.Label(card, image=img, bg=CARD, cursor="hand2")
                lab.pack(side="top", padx=_sp(6), pady=(_sp(6), _sp(2)))
                lab.bind("<Button-1>", lambda e, idx=i: on_theme(idx))
            else:
                tk.Frame(card, width=int(160 * self._s), height=int(84 * self._s),
                         bg=t["BG"]).pack(side="top", padx=_sp(6), pady=_sp(6))
            bottom = tk.Frame(card, bg=CARD)
            bottom.pack(side="top", fill="x", padx=_sp(6), pady=(0, _sp(6)))
            tk.Radiobutton(bottom, variable=sv["theme"], value=i,
                           command=lambda idx=i: on_theme(idx),
                           bg=CARD, fg=TEXT, selectcolor=ACCENT, activebackground=CARD_H,
                           font=(FONT, 10)).pack(side="left")
            tk.Label(bottom, text=_theme_label(name), bg=CARD, fg=TEXT,
                     font=(FONT, 10, "bold"), cursor="hand2").pack(side="left", padx=(_sp(2), 0))
            card.pack(side="left", padx=(_sp(4), 0), pady=_sp(4))
        cards.update_idletasks()
        # 卡片比预设的 120 高时(字号/内边距放大后)按实际需求撑开, 避免卡名被横向滚动条压住
        cv.configure(height=max(int(120 * self._s), cards.winfo_reqheight()),
                     scrollregion=cv.bbox("all"))
        dlg._thumbs = thumbs          # 必须留引用, 否则 PhotoImage 被 GC 后预览变空白

        # ---- 2. 跟随系统 + 深/浅两套配色 (同一行, 省高度) ----
        sec2 = tk.LabelFrame(body, text=" 2. 深浅色自动切换 ", bg=BG, fg=TEXT,
                             font=(FONT, 11, "bold"), bd=1,
                             highlightbackground=STROKE)
        sec2.pack(fill="x", padx=_sp(18), pady=(0, _sp(8)))
        tk.Checkbutton(sec2, text="跟随 Windows 系统自动切换深色 / 浅色",
                       variable=sv["follow"], command=on_follow, bg=BG, fg=TEXT,
                       selectcolor=FIELD, activebackground=BG, activeforeground=TEXT,
                       font=(FONT, 10), anchor="w").pack(fill="x", padx=_sp(10), pady=(_sp(6), _sp(2)))
        tk.Label(sec2, text="开启后按下面两套配色自动切换; 关闭时使用上方当前选中的配色。",
                 bg=BG, fg=MUTED, font=(FONT, 9), anchor="w").pack(fill="x", padx=_sp(10), pady=(0, _sp(4)))
        pick_row = tk.Frame(sec2, bg=BG)
        pick_row.pack(fill="x", padx=_sp(10), pady=(0, _sp(8)))
        dark_themes = [n for n in THEME_ORDER if THEMES[n]["DARK"]]
        light_themes = [n for n in THEME_ORDER if not THEMES[n]["DARK"]]
        combos = []
        dlg._theme_combos = combos
        _dropdown_group(pick_row, "深色时使用", dark_themes, sv["dark"], on_dark_theme)
        _dropdown_group(pick_row, "浅色时使用", light_themes, sv["light"], on_light_theme,
                        padx=(_sp(18), 0))

        # ---- 3. 关联格式 ----
        sec3 = tk.LabelFrame(body, text=" 3. 关联格式 ", bg=BG, fg=TEXT,
                             font=(FONT, 11, "bold"), bd=1,
                             highlightbackground=STROKE)
        sec3.pack(fill="x", padx=_sp(18), pady=(0, _sp(8)))
        dlg._assoc_radios = []
        dlg._assoc_busy = False
        for rb_text, rb_val, rb_pad in ((
                ("不关联任何格式（恢复系统默认）", ASSOC_NONE, (_sp(7), 0)),
                ("只关联 .apk（最保守）", ASSOC_APK_ONLY, (_sp(4), 0)),
                ("关联 .apk 和 .1（支持被重命名的 APK）", ASSOC_WITH_NUM, (_sp(4), 0)))):
            rb = tk.Radiobutton(sec3, text=rb_text, variable=sv["assoc"], value=rb_val,
                                command=on_assoc, bg=BG, fg=TEXT,
                                selectcolor=FIELD, activebackground=BG,
                                activeforeground=TEXT, font=(FONT, 10), anchor="w")
            rb.pack(fill="x", padx=_sp(10), pady=rb_pad)
            dlg._assoc_radios.append(rb)

        def on_bundle_toggle():
            """容器格式的接管开关: 先落偏好, 再走和单选一样的那套写入+回读。"""
            _pref_set("AssocBundle", "1" if sv["assoc_bundle"].get() else "0")
            on_assoc()

        bundle_cb = tk.Checkbutton(
            sec3, text="同时接管 .xapk / .apks / .apkm（双击查看、右键改名）",
            variable=sv["assoc_bundle"], command=on_bundle_toggle,
            bg=BG, fg=TEXT, selectcolor=FIELD, activebackground=BG,
            activeforeground=TEXT, font=(FONT, 10), anchor="w")
        bundle_cb.pack(fill="x", padx=_sp(28), pady=(_sp(2), _sp(4)))
        if sv["assoc"].get() == ASSOC_NONE:
            bundle_cb.configure(state="disabled")
        dlg._assoc_bundle_cb = bundle_cb
        note = ("说明：Windows 双击只看最后一段扩展名，x.apk.1 实际上走的是 .1。\n"
                "不关联：清掉本程序对 .apk / .0~.9 的接管。本机还有别的 .apk 程序就还原给它，\n"
                "        没有就让 Windows 双击时问你用哪个程序。\n"
                "只关联 .apk：最安全，完全不碰 .1，但 xxx.apk.1 不能双击打开。\n"
                "关联 .1：用智能分发器二次判断，只有文件名含 apk 且内容确实是 APK 才打开；\n"
                "model.prt.1 等文件会转给原默认程序。代价是 .0~.9 被临时接管，卸载时逐个还原。")
        dlg._assoc_note_text = note
        dlg._assoc_note = tk.Label(sec3, text=note, bg=BG, fg=MUTED, font=(FONT, 9),
                                   justify="left", anchor="w")
        dlg._assoc_note.pack(fill="x", padx=_sp(10), pady=(_sp(5), _sp(7)))

        # ---- 4. 语言 ----
        sec4 = tk.LabelFrame(body, text=" 4. 语言 ", bg=BG, fg=TEXT,
                             font=(FONT, 11, "bold"), bd=1,
                             highlightbackground=STROKE)
        sec4.pack(fill="x", padx=_sp(18), pady=(0, _sp(8)))
        lang_row = tk.Frame(sec4, bg=BG)
        lang_row.pack(fill="x", padx=_sp(10), pady=(_sp(6), _sp(8)))
        lang_cb = ttk.Combobox(lang_row, textvariable=sv["lang"], state="readonly",
                               width=26, style="Theme.TCombobox",
                               values=[name for _c, name in LANGUAGES])
        lang_cb.pack(side="left")
        lang_cb.bind("<<ComboboxSelected>>", on_lang)
        dlg._lang_combo = lang_cb

        btns = tk.Frame(body, bg=BG)
        btns.pack(fill="x", padx=_sp(18), pady=(0, _sp(10)))
        RButton(btns, "关闭", command=lambda: self._close_settings(dlg),
                kind="ghost").pack(side="right")
        # 打开时就要按当前状态定好: 跟随系统 -> 上方单选立即置灰
        self._theme_cards_state(dlg, bool(sv["follow"].get()))

    def _layout_settings_dialog(self, dlg):
        """高度按内容自适应, 再以主窗口为中心定位; transient 保证只在主窗口之上。

        宽度不能写死 520: 英文/德语这类译文比中文长, 说明文字会撑出窗口,
        左边被裁掉一截(看起来像"文字跑出框外")。所以按内容需要放宽, 只封顶屏幕宽。
        """
        dlg.update_idletasks()
        # 内容在可滚动的 Canvas+body 里: 窗口高度按 body 实际需求算, 超出屏幕才出滚动条
        body = getattr(dlg, "_body", None)
        cv = getattr(dlg, "_scroll", None)
        vsb = getattr(dlg, "_vsb", None)
        src = body if body is not None else dlg
        req_w, req_h = src.winfo_reqwidth(), src.winfo_reqheight()
        w = max(int(520 * self._s), req_w + 4)
        w = min(w, dlg.winfo_screenwidth() - 40)
        max_h = max(240, dlg.winfo_screenheight() - 80 - _sp(40))   # 再给系统标题栏留出余量
        if cv is not None and body is not None:
            need_scroll = req_h > max_h
            if need_scroll:
                if vsb is not None and not vsb.winfo_ismapped():
                    vsb.pack(side="right", fill="y")
                sbw = vsb.winfo_reqwidth() if vsb is not None else 0
            else:
                if vsb is not None:
                    vsb.pack_forget()
                sbw = 0
            cw = max(1, w - sbw)
            h = min(req_h, max_h)
            cv.itemconfigure(dlg._body_win, width=cw)
            cv.configure(width=cw, height=h, scrollregion=(0, 0, cw, req_h))
            cv.yview_moveto(0)
            dlg.geometry("%dx%d" % (w, h))
        else:
            h = min(req_h, max_h)
            dlg.geometry("%dx%d" % (w, h))
        dlg.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        x = max(0, min(x, dlg.winfo_screenwidth() - w))
        y = max(0, min(y, dlg.winfo_screenheight() - h))
        dlg.geometry("+%d+%d" % (x, y))

    def _tab_hover(self, idx, entering):
        b = self._tabs[idx]
        if idx == self._cur:
            b.config(bg=ACCENT_D if entering else ACCENT, fg="#ffffff")
        else:
            b.config(bg=CARD_H if not entering else FIELD, fg=TEXT if entering else TEXT2)

    def _select_tab(self, idx):
        self._cur = idx
        pages = (self.page_info, self.page_pack, self.page_perm, self.page_sig)
        for i, b in enumerate(self._tabs):
            active = (i == idx)
            b.config(bg=ACCENT if active else CARD_H, fg="#ffffff" if active else TEXT2)
        for p in pages:
            p.pack_forget()
        pages[idx].pack(fill="both", expand=True)
        self._render_tab(idx)

    # ---- 行渲染 ----
    def _clear_rows(self, parent):
        for x in parent.winfo_children():
            x.destroy()

    def _grid_rows(self, parent, rows):
        kids = parent.winfo_children()
        if len(kids) == 2 * len(rows):
            # 行数不变 -> 复用已有控件只更新文本, 不销毁重建 (消除补全时的整页重绘闪烁)
            for i, (k, v, _cp) in enumerate(rows):
                kids[2 * i].config(text=k)
                kids[2 * i + 1].config(text=str(v))
            parent.update_idletasks()
            self._sync_hscrolls()
            return
        self._clear_rows(parent)
        parent.columnconfigure(0, minsize=_sp(120))      # 列宽跟随最长标签, 不再写死 20 字符导致截断
        parent.columnconfigure(1, weight=1)
        for i, (k, v, _cp) in enumerate(rows):
            key = tk.Label(parent, text=k, bg=CARD, fg=TEXT2, anchor="w",
                           font=(FONT, 9), cursor="hand2")
            key.grid(row=i, column=0, sticky="w", padx=(_sp(4), _sp(10)), pady=_sp(5))
            val = tk.Label(parent, text=str(v), bg=CARD, fg=TEXT, anchor="w", justify="left",
                           font=(MONO, 9), cursor="hand2")
            val.grid(row=i, column=1, sticky="we", pady=_sp(5))
            # 双击复制读当前文本 (控件复用后仍复制最新值)
            val.bind("<Double-Button-1>", lambda e, lab=val: self._copy_text(lab.cget("text"), lab))
            key.bind("<Double-Button-1>", lambda e, lab=key: self._copy_text(lab.cget("text"), lab))
            def _enter(_e, ks=key, vs=val):
                ks.config(bg=FIELD); vs.config(bg=FIELD)
            def _leave(_e, ks=key, vs=val):
                ks.config(bg=CARD); vs.config(bg=CARD)
            for _w in (key, val):
                _w.bind("<Enter>", _enter)
                _w.bind("<Leave>", _leave)
        parent.update_idletasks()
        self._sync_hscrolls()

    def _copy_text(self, t, lab=None):
        if not t:
            return
        _clipboard_set(str(t), self)
        if lab is not None:
            try:
                old = lab.cget("fg")
                lab.config(fg=ACCENT)
            except tk.TclError:
                old = None
            if old is not None:
                # 400ms 内用户可能已切页/重开文件, 控件被销毁后 config 会抛 TclError
                def _restore():
                    try:
                        if lab.winfo_exists():
                            lab.config(fg=old)
                    except tk.TclError:
                        pass
                lab.after(400, _restore)
        self._toast(f"已复制: {str(t)[:40]}{'…' if len(str(t)) > 40 else ''}")

    def _toast(self, text, duration=None, kind="ok"):
        """底部居中横幅通知: 主题配色, 自动消失, 无需用户点击。
        kind: 'ok' 完成提示(强调色) / 'warn' 警示(橙红)。"""
        if getattr(self, "_toast_lbl", None) is not None:
            self._toast_lbl.destroy()
            self._toast_lbl = None
            if self._toast_after:
                self.after_cancel(self._toast_after)
        bg = ACCENT if kind == "ok" else "#e8590c"
        icon = "✔ " if kind == "ok" else "⚠ "
        lbl = tk.Label(self, text=icon + text, bg=bg, fg="#ffffff", bd=0,
                       font=(FONT, 10, "bold"), padx=_sp(16), pady=_sp(7))
        self._toast_lbl = lbl
        # 显示在软件窗口底部居中, 不遮挡顶部按钮行, 并避开底部滚动条
        def _place():
            lbl.place(relx=0.5, rely=1.0, x=0, y=-_sp(16), anchor="s",
                      width=max(_sp(200), self.winfo_width() - _sp(60)))
        _place()
        lbl.bind("<Configure>", lambda e: _place(), add="+")
        if duration is None:
            duration = max(1800, min(6000, 900 * (len(text) // 24 + 1)))
        self._toast_after = self.after(duration, lambda: self._toast_done(lbl))

    def _toast_done(self, lbl):
        if lbl is getattr(self, "_toast_lbl", None):
            lbl.destroy()
            self._toast_lbl = None
            self._toast_after = None

    # ---- 加载 / 渲染 (线程只算, 主线程轮询) ----
    def _err_info(self, path, tb):
        info = ApkInfo(); info.path = path; info.error = tb; info.phase = "full"
        info.app_name = os.path.basename(path); info.app_name_default = ""; info.package = ""
        info.permissions = []; info.architectures = []; info.cert = {}
        info.icon_bytes = None; info.icon_kind = ""; info.icon_path = ""
        return info

    def load(self, path):
        _old = getattr(self, "current_path", None)
        self.current_path = path
        # 索引里可能残留上次会话写入的 req 时间戳。若不把它当作"已处理",
        # 本实例启动后的第一次轮询就会把它当成新的激活请求 -> 自己抢焦点并置顶,
        # 表现就是"双击打开就一直浮在最前"。
        try:
            _e = _idx_read().get(_norm(path)) or {}
            self._last_req = float(_e.get("req", 0) or 0)
        except Exception:
            self._last_req = 0.0
        self._act_tries = 0
        try:
            if _old and _norm(_old) != _norm(path):
                _d = _idx_read(); _d.pop(_norm(_old), None); _idx_write(_d)
        except Exception:
            pass
        self._later(300, self._register_instance)
        if getattr(self, "_full_future", None) is not None:
            try:
                self._full_future.cancel()
            except Exception:
                pass
            self._full_future = None
        self._busy = False
        self.path_label.config(text=path)
        self.title_lbl.config(text="正在解析…")
        self.sub_lbl.config(text="")
        # 先给个占位, 别让上一个文件的图标/按钮状态留在界面上
        try:
            self._icon_last = None
            self.icon_canvas.delete("all")
            self.icon_canvas.create_text(int(36 * self._s), int(36 * self._s),
                                         text="…", fill=MUTED, font=(FONT, 11, "bold"))
        except Exception:
            pass
        self._enable_actions(can_icon=False, can_fix=False, can_rename=False, can_any=False)
        # 首屏解析放到后台线程: 大容器包(高德 157MB / 红果 178MB)要先解压 base.apk,
        # 同步跑会把窗口冻住一两秒, 看起来像"点了没反应"。线程只算数据, Tk 控件
        # 仍然只在主线程里碰, 完成后再 render。
        self._quick_token = getattr(self, "_quick_token", 0) + 1
        token = self._quick_token
        try:
            st = os.stat(path)
            cache_key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
        except OSError:
            cache_key = None
        box = {}

        def work():
            hit = self._quick_cache.get(cache_key) if cache_key else None
            if hit is not None:
                box["r"] = copy.deepcopy(hit)
                return
            try:
                box["r"] = ApkReader(path).read_quick()
            except Exception:
                box["r"] = self._err_info(path, traceback.format_exc())

        threading.Thread(target=work, daemon=True).start()

        def poll():
            if token != getattr(self, "_quick_token", 0):
                return                      # 用户又打开了别的文件, 这次结果作废
            if "r" not in box:
                self._later(25, poll)
                return
            self._after_quick(box.pop("r"), path, token, cache_key)

        self._later(15, poll)

    def _after_quick(self, qi, path, token, cache_key=None):
        if token != getattr(self, "_quick_token", 0) or path != self.current_path:
            return
        if cache_key and not getattr(qi, "error", ""):
            try:
                self._quick_cache[cache_key] = copy.deepcopy(qi)
                while len(self._quick_cache) > 6:
                    self._quick_cache.pop(next(iter(self._quick_cache)))
            except Exception:
                pass
        self.render(qi)
        if getattr(qi, "error", ""):
            return
        if self._pool is not None:
            try:
                self._full_future = self._pool.submit(parse_full, path)  # 独立进程, 不抢主线程 GIL
                self._later(40, self._poll_full)
                return
            except Exception:
                self._full_future = None
        # 进程池不可用 -> 退回后台线程完整解析
        self._pending_full = None
        self._busy = True

        def worker_full():
            try:
                self._pending_full = ApkReader(path).read()
            except Exception:
                self._pending_full = self._err_info(path, traceback.format_exc())

        threading.Thread(target=worker_full, daemon=True).start()
        self._later(40, self._poll_render)

    def _poll_full(self):
        fut = getattr(self, "_full_future", None)
        if fut is None:
            return
        if not fut.done():
            self._later(40, self._poll_full)
            return
        self._full_future = None
        try:
            info = fut.result()
        except Exception:
            info = self._err_info(self.current_path, traceback.format_exc())
        if getattr(info, "phase", "full") != "full":
            try:
                info.phase = "full"
            except Exception:
                pass
        self.render(info)

    def _poll_render(self):
        if not getattr(self, "_busy", False):
            return
        if getattr(self, "_pending_full", None) is not None:
            info = self._pending_full
            self._pending_full = None
            self._busy = False
            self.render(info)
        else:
            self._later(40, self._poll_render)

    def _on_close(self):
        try:
            self._cancel_afters()
        except Exception:
            pass
        try:
            self._unregister_instance()
        except Exception:
            pass
        self._shutdown_pool()
        try:
            self.destroy()
        except Exception:
            pass

    def _later(self, ms, fn):
        """self.after 的记账版。

        关窗后这些定时器如果还在队列里, destroy 之后触发就会报
        "invalid command name ..._poll_settings" —— 记下 id, 关窗时统一取消。
        """
        try:
            aid = self.after(ms, fn)
        except Exception:
            return None
        try:
            self._after_ids.append(aid)
        except Exception:
            pass
        return aid

    def _cancel_afters(self):
        ids = list(getattr(self, "_after_ids", ()) or ())
        self._after_ids = []
        for aid in ids:
            try:
                self.after_cancel(aid)
            except Exception:
                pass
        if getattr(self, "_toast_after", None):
            try:
                self.after_cancel(self._toast_after)
            except Exception:
                pass
            self._toast_after = None

    def _shutdown_pool(self):
        """关窗时真正结束子进程。

        shutdown(wait=False) 只是不阻塞调用方, 解释器退出时仍会 join 工作进程:
        大包解析中关窗会留下一个看不见的进程, 解析卡死时更是永远退不出。"""
        pool = getattr(self, "_pool", None)
        if pool is None:
            return
        self._pool = None
        # 必须在 shutdown 之前取到进程表: shutdown 之后 _processes 会被清空
        procs = list((getattr(pool, "_processes", None) or {}).values())
        try:
            pool.shutdown(wait=False, cancel_futures=True)   # 3.9+
        except TypeError:
            try:
                pool.shutdown(wait=False)
            except Exception:
                pass
        except Exception:
            pass
        for proc in procs:
            try:
                proc.terminate()
            except Exception:
                pass

    def _render_tab(self, idx):
        i = getattr(self, "info", None)
        if i is None:
            return
        if getattr(i, "error", ""):
            return          # 解析失败: 各页已在 render 的错误分支里清空, 不再渲染旧数据
        if getattr(self, "_page_ready", {}).get(idx):
            return
        try:
            if idx == 1:
                self._render_pack(i)
            elif idx == 2:
                self._render_perm(i)
            elif idx == 3:
                self._render_sig(i)
        except Exception:
            return
        self._page_ready[idx] = True
        # 这一页的固定行名是中文写的, 渲染完按当前语言重译一遍
        self._retranslate_all()

    def _render_perm(self, i):
        self._clear_rows(self.perm_grid)
        self.perm_count.config(text=_t("共声明 %d 项权限") % len(i.permissions))
        for n, p in enumerate(i.permissions):
            row = tk.Frame(self.perm_grid, bg=CARD if n % 2 == 0 else FIELD)
            row.pack(fill="x")
            pl = tk.Label(row, text=p, bg=row["bg"], fg=ACCENT, anchor="w",
                          font=(MONO, 9), cursor="hand2")
            pl.pack(side="left", padx=(_sp(4), _sp(8)), pady=_sp(4))
            dtext = describe_perm(p)
            dl = tk.Label(row, text=dtext, bg=row["bg"], fg=TEXT2, anchor="w",
                          justify="left", font=(FONT, 9), cursor="hand2")
            dl.pack(side="left", fill="x", expand=True, pady=_sp(4))
            pl.bind("<Double-Button-1>", lambda e, t=p, lab=pl: self._copy_text(t, lab))
            dl.bind("<Double-Button-1>", lambda e, t=dtext, lab=dl: self._copy_text(t, lab))
        self.perm_grid.update_idletasks()
        self._sync_hscrolls()

    def _render_sig(self, i):
        c = i.cert or {}
        for old in list(self.sig_warn.winfo_children()):
            old.destroy()
        sc = getattr(i, "signing_consistency", None) or {}
        if getattr(i, "phase", "full") == "quick":
            ph = tk.Label(self.sig_warn, text="⏳  签名 / 证书详细分析中…",
                          bg=FIELD, fg=TEXT2, anchor="w", font=(FONT, 9),
                          padx=_sp(10), pady=_sp(8))
            ph.pack(fill="x")
        elif sc.get("status") in ("mismatch", "suspicious"):
            title = crack_label(sc, long=True)
            head = tk.Label(self.sig_warn, text="⚠  " + title,
                            bg="#e8590c", fg="#ffffff", anchor="w",
                            font=(FONT, 10, "bold"), padx=_sp(10), pady=_sp(6), cursor="hand2")
            head.pack(fill="x")
            detext = "\n".join(sc.get("lines") or [sc.get("detail", "")])
            det = tk.Label(self.sig_warn, text=detext, bg="#fff3e0", fg="#7c2d12",
                           anchor="w", justify="left", font=(FONT, 9),
                           padx=_sp(10), pady=_sp(6), cursor="hand2")
            det.pack(fill="x")
            head.bind("<Double-Button-1>", lambda e, t=title, lab=head: self._copy_text(t, lab))
            det.bind("<Double-Button-1>", lambda e, t=detext, lab=det: self._copy_text(t, lab))
        sr = [
            ("签名方案", i.signatures_summary(), False),
            ("证书主体 Subject", c.get("subject", "-"), True),
            ("颁发者 Issuer", c.get("issuer", "-"), True),
            ("序列号 Serial", c.get("serial", "-"), True),
            ("签名算法", c.get("sig_alg", "-"), False),
            ("生效时间", c.get("not_before", "-"), False),
            ("到期时间", c.get("not_after", "-"), False),
            ("证书 MD5", c.get("cert_md5", "-"), True),
            ("证书 SHA-1", c.get("cert_sha1", "-"), True),
            ("证书 SHA-256", c.get("cert_sha256", "-"), True),
            ("公钥 SHA-256", c.get("pubkey_sha256", "-"), True),
        ]
        self._grid_rows(self.sig_grid, sr)

    def render(self, i):
        self.info = i
        if getattr(i, "error", ""):
            self.title_lbl.config(text="解析失败")
            self.sub_lbl.config(text="文件可能不是有效的 APK")
            self.pkg_lbl.config(text="")
            self.path_label.config(text=getattr(i, "path", "") or self.current_path or "")
            for row in (self.chip_row, self.badge_row):
                for c in row.winfo_children():
                    c.destroy()
            self.badge_row.grid_remove()
            # 不能让上一份 APK 的内容留在其它标签页里 (会被当成这次的解析结果)
            self._page_ready = {}
            for g in (self.perm_grid, self.sig_grid, self.pack_grid):
                self._clear_rows(g)
            for box in (self.sig_warn, self.pack_head):
                for c in box.winfo_children():
                    c.destroy()
            self.perm_count.config(text="")
            self._icon_last = object()          # 哨兵: 强制重画成占位图
            self._show_icon(i)
            self._sync_hscrolls()
            self._enable_actions(False, False, False, can_any=False)
            err = str(i.error).replace("\n", " ")
            self._toast(f"解析失败: {err[:60]}{'…' if len(err) > 60 else ''}",
                        duration=4500, kind="warn")
            return
        self.title_lbl.config(text=i.app_name or i.package or "未知应用")
        if i.app_name_default and i.app_name_default != i.app_name:
            self.sub_lbl.config(text=f"默认名称: {i.app_name_default}")
        else:
            self.sub_lbl.config(text=i.sdk_level_name or "APK 元数据")
        self.pkg_lbl.config(text=i.package or "")
        for c in self.chip_row.winfo_children():
            c.destroy()
        chips = []
        if i.version_name:
            chips.append(("v " + i.version_name, ACCENT, "#ffffff", ACCENT, i.version_name))
        if i.version_code:
            chips.append((f"code {i.version_code}", None, None, None, i.version_code))
        if i.min_sdk is not None:
            chips.append((f"minSdk {i.min_sdk}", None, None, None, str(i.min_sdk)))
        if i.target_sdk is not None:
            chips.append((f"target {i.target_sdk}", None, None, None, str(i.target_sdk)))
        archs = list(i.architectures or [])
        if not archs:
            abi = "通用"
        elif len(archs) <= 2:
            abi = ", ".join(archs)
        else:
            abi = "%s +%d" % (archs[0], len(archs) - 1)   # 4 个 ABI 全列会把徽章行撑爆
        chips.append((abi, None, None, None, ", ".join(archs) or "通用"))
        for t, f, g, b, cp in chips:
            chip = make_chip(self.chip_row, t, fill=f, fg=g, border=b)
            chip.pack(side="left", padx=(0, _sp(7)))
            chip.configure(cursor="hand2")
            chip.bind("<Double-Button-1>", lambda e, t=cp, lab=chip: self._copy_text(t, lab))
        # 签名异常: 独占一整行 (与徽章同行会被挤扁, 导致警示文字只剩几个字)
        for c in self.badge_row.winfo_children():
            c.destroy()
        sc = getattr(i, "signing_consistency", None) or {}
        warn = crack_label(sc)
        if warn:
            w = tk.Label(self.badge_row, text="⚠ " + warn, bg="#e8590c", fg="#ffffff", bd=0,
                         highlightthickness=1, highlightbackground="#c2410c", anchor="w",
                         font=(FONT, 9, "bold"), padx=_sp(10), pady=_sp(4), cursor="hand2")
            w.pack(fill="x")
            w.bind("<Double-Button-1>",
                   lambda e, t=sc.get("detail", ""), lab=w: self._copy_text(t, lab))
            self.badge_row.grid()
        else:
            self.badge_row.grid_remove()
        self._show_icon(i)

        ms = f"{i.min_sdk}" if i.min_sdk is not None else "-"
        ts = f"{i.target_sdk}" if i.target_sdk is not None else "-"
        xs = f"{i.max_sdk}" if i.max_sdk is not None else "-"
        rows = [
            ("应用名称", i.app_name or "-", False),
            ("默认名称", i.app_name_default or "-", False),
            ("包名", i.package or "-", True),
            ("版本名 versionName", i.version_name or "-", True),
            ("版本号 versionCode", i.version_code or "-", False),
            ("minSdkVersion", ms, False),
            ("targetSdkVersion", ts, False),
            ("maxSdkVersion", xs, False),
            ("SDK 版本", i.sdk_level_name or "-", False),
            ("ABI 架构", ", ".join(i.architectures) or "无本地库", True),
            ("启动 Activity", i.launchable_activity or "-", True),
            ("入口 Application", getattr(i, "app_class", "") or "未声明", True),
            ("可调试 debuggable", {True: "是", False: "否", None: "未声明"}[i.debuggable], False),
            ("允许备份 allowBackup", {True: "是", False: "否", None: "未声明"}[i.allow_backup], False),
            ("自适应图标", "是" if i.adaptive_icon else "否", False),
            ("图标文件", i.icon_path or "-", True),
            ("文件大小", human_size(i.file_size), False),
            ("文件 SHA-256", i.sha256, True),
            ("文件 MD5", getattr(i, "md5", "") or "-", True),
            ("文件 SHA-1", getattr(i, "sha1", "") or "-", True),
        ]
        if getattr(i, "container_kind", ""):
            # 容器包: 分包明细放在版本号后面, 结构和单 APK 的信息区分开
            extra = [("打包格式", i.container_kind, False),
                     ("主包", getattr(i, "inner_apk", "") or "-", True)]
            _splits = list(getattr(i, "splits", []) or [])
            if _splits:
                extra.append(("分包", "\n".join(split_line(s) for s in _splits), True))
            else:
                extra.append(("分包", "—", False))
            _obb = list(getattr(i, "obb", []) or [])
            if _obb:
                extra.append(("OBB 数据包",
                              "\n".join("%s (%s)" % (o.get("name", ""), human_size(o.get("size", 0)))
                                        for o in _obb), True))
            rows[5:5] = extra
        self._grid_rows(self.info_grid, rows)
        # 惰性: 权限/签名/查壳页只在切到该标签时才建控件 (大幅减少首屏 Tcl 往返)
        self._page_ready = {0: True}
        _cur = getattr(self, "_cur", 0)
        if _cur:
            self._render_tab(_cur)

        _q = getattr(i, "phase", "full") == "quick"
        self._enable_actions(
            can_icon=bool(i.icon_bytes),
            can_fix=(self.current_path is not None
                     and _rename_ext(self.current_path) == ".apk"
                     and _strip_renamed_suffix(self.current_path) != self.current_path
                     and not _q),
            # quick 阶段没有资源表, app_name 会退化成包名, 此时重命名会得到 "包名_版本.apk"
            can_rename=not _q,
            can_any=not _q,
        )
        # 页里的固定行名/占位文案是中文写的, 渲染完按当前语言重译一遍
        self._retranslate_all()

    _CONF_CN = {"high": "高", "medium": "中", "low": "低"}

    def _head_bar(self, text, sub=None, kind="warn"):
        """查壳页顶部结论条 (配色与破解警示一致), 双击可复制。"""
        if kind == "warn":
            bg, fg2, fgc = "#e8590c", "#fff3e0" if not IS_DARK else "#2a1a10", "#7c2d12" if not IS_DARK else "#f0c0a0"
        elif kind == "ok":
            bg, fg2, fgc = OK, FIELD, TEXT2
        else:
            bg, fg2, fgc = STROKE, FIELD, TEXT2
        head = tk.Label(self.pack_head, text=text, bg=bg, fg="#ffffff", anchor="w",
                        font=(FONT, 10, "bold"), padx=_sp(10), pady=_sp(6), cursor="hand2")
        head.pack(fill="x")
        head.bind("<Double-Button-1>", lambda e, t=text, lab=head: self._copy_text(t, lab))
        if sub:
            det = tk.Label(self.pack_head, text=sub, bg=fg2, fg=fgc, anchor="w",
                           justify="left", font=(FONT, 9), padx=_sp(10), pady=_sp(6), cursor="hand2")
            det.pack(fill="x")
            det.bind("<Double-Button-1>", lambda e, t=sub, lab=det: self._copy_text(t, lab))

    def _render_pack(self, i):
        for w in list(self.pack_head.winfo_children()):
            w.destroy()
        self._clear_rows(self.pack_grid)
        if getattr(i, "phase", "full") == "quick":
            self._head_bar("⏳  查壳 / 清单详细分析中…",
                           "正在后台解析资源表、签名证书与 dex 特征，稍后自动显示完整结果",
                           kind="none")
            self._grid_rows(self.pack_grid, [("查壳结论", "分析中…", False)])
            return
        pk = list(getattr(i, "packers", []) or [])
        fake = list(getattr(i, "fake_packers", []) or [])
        hint = getattr(i, "packer_hint", "") or ""
        sc = getattr(i, "signing_consistency", None) or {}
        rows = []
        if pk:
            names = "、".join(p.get("vendor", "?") for p in pk)
            top = max(pk, key=lambda p: p.get("score", 0))
            self._head_bar(
                "⚠  检测到加固 / 壳: " + names,
                "置信度 " + self._CONF_CN.get(top.get("confidence"), "-") + " · 证据:\n" +
                "\n".join(ev for p in pk for ev in p.get("evidence", [])) +
                "\n加固=业务代码被壳保护, 静态信息仍完整但代码不可见; 也是重打包/破解版的常见特征")
            rows.append(("查壳结论", f"检出 {len(pk)} 个厂商特征", False))
            for p in pk:
                det = f"{self._CONF_CN.get(p.get('confidence'), '-')}可信 · 分值 {p.get('score', 0)} · " + ", ".join(p.get("evidence", []))
                if p.get("note"):
                    det += f"  [{p['note']}]"
                rows.append((p.get("vendor", "?"), det, True))
        elif fake or hint:
            self._head_bar("⚠  未匹配到厂商特征, 但存在壳/重打包迹象",
                           "\n".join(fake + ([hint] if hint else [])), kind="warn")
            rows.append(("查壳结论", "未识别厂商特征, 但有可疑迹象", False))
        else:
            self._head_bar("✔  未检测到已知加固 / 壳特征",
                           "文件可能未加固, 或使用了本软件特征库之外的自定义壳", kind="ok")
            rows.append(("查壳结论", "未检出已知加固特征", False))
        for f in fake:
            rows.append(("伪加固警告", f, True))
        if sc.get("status") in ("mismatch", "suspicious"):
            tag = crack_label(sc)
            det_rows = sc.get("lines") or [sc.get("detail", "")]
            rows.append(("重签名检测", tag + " —\n" + "\n".join("· " + x for x in det_rows), True))
        rows.append(("入口 Application", getattr(i, "app_class", "") or "未声明", True))
        rows.append(("屏幕支持 supports-screens", getattr(i, "supports_screens", "") or "未声明", True))
        rows.append(("语言清单 localeList", getattr(i, "locale_list", "") or "未声明", True))
        feats = list(getattr(i, "features", []) or [])
        rows.append(("uses-feature", (f"共 {len(feats)} 项") if feats else "无声明", False))
        for f in feats:
            rows.append(("  · feature", f, True))
        names = list(getattr(i, "app_names_all", []) or [])
        rows.append(("应用名多语言", f"{len(names)} 种" if names else "仅 1 种 (默认)", False))
        for l, v in names:
            rows.append((f"  · [{l}]", v, True))
        self._grid_rows(self.pack_grid, rows)

    def _enable_actions(self, can_icon, can_fix, can_rename, can_any=True):
        self.btn_report.set_state(can_any)
        self.btn_custom.set_state(can_any)
        self.btn_icon.set_state(can_icon)
        self.btn_fixext.set_state(can_fix)
        self.btn_rename.set_state(can_rename)

    def _show_icon(self, i):
        _b = i.icon_bytes
        if getattr(self, "_icon_last", "x") == _b:
            return          # 图标字节没变 -> 不重画 (避免补全时的图标闪烁)
        self._icon_last = _b
        self.icon_canvas.delete("all")
        # 不画底色底板: 透明区域直接露出主题卡片色, 避免出现一圈黑底。
        b = i.icon_bytes
        _s = getattr(self, "_s", 1.0)
        # 画布是 72*_s 见方, 画图/文字都要以 scaled 中心为准; 写死 36 在高分屏上会偏到左上角
        cx = int(36 * _s)
        if not b:
            self.icon_canvas.create_text(cx, cx, text="APK", fill=MUTED,
                                         font=(FONT, 11, "bold"))
            return
        img = None
        if HAVE_PIL:
            try:
                pil = Image.open(io.BytesIO(b)).convert("RGBA")
                pil.thumbnail((int(60 * _s), int(60 * _s)))
                w, h = pil.size
                r = max(4, int(min(w, h) * 0.18))
                mask = Image.new("L", (w, h), 0)
                from PIL import ImageDraw
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, w-1, h-1], radius=r, fill=255)
                # 关键: 与原透明通道相乘, 不能 putalpha(mask) 覆盖,
                # 否则原本透明区域会变成不透明黑色 —— 就是图标下面那圈黑底。
                if pil.mode == "RGBA":
                    alpha = pil.getchannel("A")
                    pil.putalpha(ImageChops.multiply(alpha, mask))
                else:
                    pil.putalpha(mask)
                img = ImageTk.PhotoImage(pil)
            except Exception:
                img = None
        if img is None and i.icon_kind == "png":
            try:
                img = tk.PhotoImage(data=base64.b64encode(b))
                img = img.subsample(max(1, img.width() // 60), max(1, img.height() // 60))
            except Exception:
                img = None
        if img is not None:
            self._photo = img
            self.icon_canvas.create_image(cx, cx, image=img, anchor="center")
        else:
            self.icon_canvas.create_text(cx, cx, text=f".{i.icon_kind}", fill=MUTED,
                                         font=(FONT, 11, "bold"))

    # ---- 用户操作 ----
    def _top_hwnd(self):
        try:
            import ctypes, ctypes.wintypes as wt
            u = ctypes.windll.user32
            t = 0
            try:
                u.GetAncestor.restype = wt.HWND
                u.GetAncestor.argtypes = [wt.HWND, ctypes.c_uint]
                t = int(u.GetAncestor(wt.HWND(self.winfo_id()), 2) or 0)   # GA_ROOT = 真正的顶层窗口
            except Exception:
                t = 0
            if not t:
                u.GetParent.restype = wt.HWND
                u.GetParent.argtypes = [wt.HWND]
                t = int(u.GetParent(wt.HWND(self.winfo_id())) or 0)
            return t or self.winfo_id()
        except Exception:
            return self.winfo_id()

    def _register_instance(self):
        try:
            cp = getattr(self, "current_path", None)
            if not cp:
                return
            d = _idx_read()
            key = _norm(cp)
            old = d.get(key) or {}
            try:
                req = float(old.get("req", 0) or 0)      # 保留待处理的激活请求, 别被登记覆盖掉
            except Exception:
                req = 0.0
            d[key] = {"pid": os.getpid(), "hwnd": self._top_hwnd(), "req": req}
            _idx_write(d)
        except Exception:
            pass

    def _unregister_instance(self):
        try:
            cp = getattr(self, "current_path", None)
            if not cp:
                return
            d = _idx_read()
            d.pop(_norm(cp), None)
            _idx_write(d)
        except Exception:
            pass

    def _activation_poll(self):
        try:
            import ctypes
            cp = getattr(self, "current_path", None)
            if cp:
                # 索引文件没变就不解析 JSON (原来是每 200ms 无条件 json.load)
                try:
                    st = os.stat(_idx_file())
                    stamp = (st.st_mtime_ns, st.st_size)
                except OSError:
                    stamp = None
                if stamp != getattr(self, "_idx_stamp", None):
                    self._idx_stamp = stamp
                    ent = _idx_read().get(_norm(cp))
                    if ent:
                        r = float(ent.get("req", 0) or 0)
                        if r > getattr(self, "_last_req", 0.0) + 1e-6:
                            th = self._top_hwnd()
                            tries = int(getattr(self, "_act_tries", 0))
                            _diag("poll sees req=%.3f last=%.3f tries=%d self_top=%d cp=%s" % (
                                r, getattr(self, "_last_req", 0.0), tries, th, cp))
                            _activate_hwnd(th)
                            try:
                                done = (ctypes.windll.user32.GetForegroundWindow() & 0xFFFFFFFF) == (th & 0xFFFFFFFF)
                            except Exception:
                                done = True
                            tries += 1
                            if done or tries >= 6:      # 最多试 ~3s, 不要无限重复抢焦点
                                self._last_req = r
                                self._act_tries = 0
                            else:
                                self._act_tries = tries
        except Exception:
            pass
        try:
            self._later(500, self._activation_poll)
        except Exception:
            pass

    def _poll_settings(self):
        """每秒对一次设置(本进程 + 其它窗口/进程写入的偏好)。

        一处改动, 所有已打开的窗口一起换肤; 跟随系统时系统深浅色变了也自动切。
        换肤是就地翻译颜色, 不重建控件, 所以轮询频繁也不会闪。
        """
        try:
            _flush_pref_errors()          # 后台线程攒下的"设置没存上"提示, 在这里(主线程)弹
            rev = _pref_get("SettingsRev")
            changed = (rev != getattr(self, "_settings_rev", None))
            want = _desired_theme()
            if changed or want != globals().get("CUR_THEME"):
                self._settings_rev = rev
                self._sys_theme = detect_system_theme()
                self._apply_theme_now(want)
            self._sync_settings_widgets()
        except Exception:
            pass
        try:
            self._later(1000, self._poll_settings)
        except Exception:
            pass

    def _enable_drop(self):
        if self._drop_hook is None:
            self._drop_hook = enable_file_drop(self, self._on_drop_files)

    def _on_drop_files(self, files):
        """拖进窗口 = 点「打开 APK」，多个文件时取第一个有效文件。"""
        _diag("drop.files n=%d first=%s" % (len(files), files[0] if files else ""))
        for f in files:
            if f and os.path.isfile(f):
                self.load(f)
                return
        self._toast("拖进来的不是文件", kind="warn")

    def on_check_update(self):
        """手动检查更新: 不管之前忽略过哪个版本, 都要把结果告诉用户。"""
        self._toast(_t("正在检查更新…"))
        self._check_update_async(manual=True)

    def _auto_check_update(self):
        """每天第一次启动检查一次; 忽略过的版本不再弹窗(手动仍会弹)。"""
        today = time.strftime("%Y%m%d")
        if str(_pref_get("UpdateLastDay", "")) == today:
            return
        self._check_update_async(manual=False)

    def _check_update_async(self, manual):
        box = {}

        def work():
            try:
                box["r"] = check_update(force=True)
            except Exception as e:
                box["r"] = {"ok": False, "latest": "", "error": "%s: %s" % (type(e).__name__, e),
                            "urls": {}, "pwd": UPDATE_PWD}

        threading.Thread(target=work, daemon=True).start()

        def poll(tries=0):
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if "r" not in box:
                if tries < 150:                 # ~30s 超时
                    self._later(200, lambda: poll(tries + 1))
                return
            r = box["r"]
            _pref_set("UpdateLastDay", time.strftime("%Y%m%d"))
            if not r.get("ok"):
                if manual:
                    try:
                        messagebox.showwarning(_t("检查更新"), _t("检查更新失败：") + "\n" + r.get("error", ""),
                                               parent=self)
                    except Exception:
                        pass
                return
            latest = r.get("latest") or ""
            if not latest or not _ver_newer(latest, APP_VER):
                if manual:
                    self._toast(_t("已是最新版本 %s") % APP_VER)
                return
            if not manual and latest == str(_pref_get("UpdateIgnored", "")):
                return
            self._show_update(latest, r.get("urls") or {})

        self._later(60, poll)

    def _show_update(self, latest, urls=None):
        urls = urls or {}
        dlg = tk.Toplevel(self)
        dlg.title(_t("发现新版本"))
        dlg.configure(bg=BG)
        dlg.transient(self)
        dlg.resizable(False, False)
        try:
            _set_icon(dlg)
        except Exception:
            pass
        tk.Label(dlg, text=_t("发现新版本"), bg=BG, fg=TEXT,
                 font=(FONT, 16, "bold")).pack(anchor="w", padx=_sp(20), pady=(_sp(16), _sp(6)))
        tk.Label(dlg, text="%s  →  %s" % (APP_VER, latest), bg=BG, fg=ACCENT,
                 font=(MONO, 12, "bold")).pack(anchor="w", padx=_sp(20))
        tk.Label(dlg, text=_t("是否前往下载？"), bg=BG, fg=TEXT2,
                 justify="left", font=(FONT, 10)).pack(anchor="w", padx=_sp(20), pady=(_sp(8), _sp(4)))
        # 安装版 / 绿色版让人自己挑; 只有一个就只显示一个
        kinds = [k for k in ("setup", "zip") if urls.get(k)]
        var = tk.StringVar(value=kinds[0] if kinds else "")
        if kinds:
            pick = tk.Frame(dlg, bg=BG)
            pick.pack(anchor="w", padx=_sp(20), pady=(0, _sp(2)))
            for key, label in (("setup", "安装版"), ("zip", "绿色版")):
                if key not in kinds:
                    continue
                tk.Radiobutton(pick, text=_t(label), variable=var, value=key,
                               bg=BG, fg=TEXT, selectcolor=FIELD,
                               activebackground=BG, activeforeground=TEXT,
                               font=(FONT, 10)).pack(side="left", padx=(0, _sp(18)))
        else:
            tk.Label(dlg, text=_t("提取码：%s") % UPDATE_PWD, bg=BG, fg=TEXT2,
                     justify="left", font=(FONT, 10)).pack(anchor="w", padx=_sp(20), pady=(0, _sp(2)))
        tk.Label(dlg, text="APK INFO VIEWER", bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(anchor="w", padx=_sp(20))

        def go():
            url = urls.get(var.get()) or UPDATE_URL
            try:
                _clipboard_set(UPDATE_PWD, self)       # 文件夹页仍可能要用, 留着兜底
            except Exception:
                pass
            try:
                webbrowser.open(url)
            except Exception:
                pass
            self._toast(_t("已打开下载页，提取码已复制"))
            dlg.destroy()

        def ignore():
            _pref_set("UpdateIgnored", latest)
            self._toast(_t("已忽略此版本 %s") % latest)
            dlg.destroy()

        row = tk.Frame(dlg, bg=BG)
        row.pack(fill="x", padx=_sp(20), pady=(_sp(14), _sp(16)))
        RButton(row, _t("前往下载"), command=go, kind="primary").pack(side="right")
        RButton(row, _t("忽略此版本"), command=ignore, kind="ghost").pack(side="right", padx=(0, _sp(8)))
        RButton(row, _t("否"), command=dlg.destroy, kind="ghost").pack(side="right", padx=(0, _sp(8)))
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - dlg.winfo_reqwidth()) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - dlg.winfo_reqheight()) // 2)
        dlg.geometry("+%d+%d" % (x, y))
        dlg.grab_set()

    def on_open(self):
        p = filedialog.askopenfilename(title="选择安装包 (支持 .apk / .xapk / .apks / .apkm 及被重命名的 APK)",
                                       filetypes=FILETYPES)
        if p:
            self.load(p)

    def on_copy(self):
        if not self.info or not hasattr(self.info, "to_text"):
            self._toast("还没有加载任何 APK", kind="warn")
            return
        _clipboard_set(self.info.to_text(), self)
        self._toast("已复制全部信息到剪贴板")

    def on_export_report(self):
        """导出 .txt / .json 文件信息报告。"""
        i = self.info
        if not i or getattr(i, "error", ""):
            self._toast("还没有加载任何 APK", kind="warn")
            return
        app = _sanitize(i.app_name or i.package or "app")
        ver = _sanitize(i.version_name or "")
        stem = f"{app}_{ver}" if ver else app
        dst = filedialog.asksaveasfilename(
            title="导出 APK 信息报告",
            initialfile=stem + "_APK信息.txt",
            defaultextension=".txt",
            filetypes=[("文本报告 (*.txt)", "*.txt"),
                       ("JSON 报告 (*.json)", "*.json"),
                       ("所有文件 (*.*)", "*.*")],
        )
        if not dst:
            return
        as_json = dst.lower().endswith(".json")
        try:
            if as_json:
                txt = json.dumps(i.to_dict(), ensure_ascii=False, indent=2)
            else:
                txt = i.to_text()
            # txt 用 utf-8-sig 便于记事本/Excel 正确识别中文
            with open(dst, "w", encoding="utf-8-sig" if not as_json else "utf-8",
                      newline="") as f:
                f.write(txt)
            size = human_size(os.path.getsize(dst))
        except OSError as e:
            self._toast(f"报告导出失败: {e}", kind="warn")
            return
        self._toast(f"报告已导出: {dst} ({size})")

    def _png_bytes(self):
        """把应用图标统一转换为 PNG 字节 (webp/jpeg 等经 PIL 转换)。"""
        i = self.info
        b = i.icon_bytes
        if i.icon_kind == "png":
            return b, "png"
        if HAVE_PIL:
            try:
                img = Image.open(io.BytesIO(b)).convert("RGBA")
                buf = io.BytesIO()
                img.save(buf, "PNG")
                return buf.getvalue(), "png"
            except Exception:
                pass
        return b, i.icon_kind

    def on_export_icon(self):
        i = self.info
        if not i or not i.icon_bytes:
            self._toast("当前 APK 没有可导出的图标", kind="warn")
            return
        app = _sanitize(i.app_name or i.package or "app")
        data, kind = self._png_bytes()
        init = os.path.join(os.path.dirname(self.current_path or "."), app + "_icon.png")
        ftypes = [("PNG 图片", "*.png")]
        if kind != "png":
            ftypes.append((f"原始格式 (*.{kind})", f"*.{kind}"))
        ftypes.append(("所有文件", "*.*"))
        dst = filedialog.asksaveasfilename(
            title="导出 APK 图标 (PNG)" if kind == "png" else f"导出 APK 图标 ({kind.upper()})",
            initialfile=(os.path.basename(init) if kind == "png"
                         else os.path.splitext(os.path.basename(init))[0] + "." + kind),
            defaultextension=".png" if kind == "png" else "." + kind,
            filetypes=ftypes,
        )
        if not dst:
            return
        if not dst.lower().endswith(".png") and kind == "png":
            dst += ".png"
        try:
            with open(dst, "wb") as f:
                f.write(data)
        except OSError as e:
            self._toast(f"导出失败: {e}", kind="warn")
            return
        extra = "" if kind == "png" else f" (原始 {kind.upper()} 格式, 未转换)"
        if kind == "png":
            self._toast(f"图标已导出为 PNG: {dst} ({human_size(len(data))})")
        else:
            self._toast(f"图标已导出: {dst} ({human_size(len(data))}{extra}); "
                        f"安装 Pillow 后可自动转 PNG", duration=5200, kind="warn")

    def on_fix_extension(self):
        src = self.current_path
        if not src:
            return
        if _rename_ext(src) != ".apk":
            self._toast("容器包本身已是标准格式，无需改回")
            return
        dst = _strip_renamed_suffix(src)
        if dst == src:
            self._toast("文件扩展名已经是 .apk，无需修改", kind="warn")
            return
        self._do_rename(src, dst, "已改回 .apk 扩展名")

    def on_rename_app(self):
        """base.apk -> 应用名_版本名.apk (优先中文名称)"""
        i = self.info
        src = self.current_path
        if not src or not i or getattr(i, "error", ""):
            return
        app = _sanitize(i.app_name or i.package or os.path.splitext(os.path.basename(src))[0])
        ver = _sanitize(i.version_name or "")
        stem = f"{app}_{ver}" if ver else app
        target = os.path.join(os.path.dirname(src), stem + _rename_ext(src))
        if os.path.abspath(target) == os.path.abspath(src):
            self._toast("文件名已经是目标名称，无需修改", kind="warn")
            return
        dst = _unique(target, exclude=src)
        self._do_rename(src, dst, "已重命名为应用名称")

    def on_rename_custom(self):
        """自定义命名: 弹出输入框, 保存为 <名称>.apk (同目录)。"""
        src = self.current_path
        if not src:
            self._toast("还没有加载任何 APK", kind="warn")
            return
        i = self.info
        default = ""
        if i and not getattr(i, "error", ""):
            app = _sanitize(i.app_name or i.package or "")
            ver = _sanitize(getattr(i, "version_name", "") or "")
            default = f"{app}_{ver}" if ver else app
        if not default:
            default = os.path.splitext(os.path.basename(_strip_renamed_suffix(src)))[0]
        name = self._ask_text("自定义文件名", "输入新的文件名 (不含扩展名):", default)
        if name is None:
            return
        name = _sanitize(name)
        ext = _rename_ext(src)
        if name.lower().endswith(".apk"):
            name = name[:-4].strip()
        elif name.lower().endswith(ext):
            name = name[:-len(ext)].strip()
        if not name:
            self._toast("名称为空, 已取消", kind="warn")
            return
        target = os.path.join(os.path.dirname(src), name + ext)
        if os.path.abspath(target) == os.path.abspath(src):
            self._toast("文件名已经是该名称，无需修改", kind="warn")
            return
        dst = _unique(target, exclude=src)
        self._do_rename(src, dst, "已按自定义名称重命名")

    def _ask_text(self, title, prompt, default=""):
        """主题化单行输入对话框 (跟随米色/深色配色)。确定返回字符串, 取消返回 None。"""
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.configure(bg=BG)
        dlg.resizable(False, False)
        dlg.transient(self)
        box = RCard(dlg, radius=12, pad=14)
        box.pack(fill="both", expand=True, padx=_sp(14), pady=_sp(14))
        inner = box.inner
        tk.Label(inner, text=prompt, bg=CARD, fg=TEXT, anchor="w",
                 font=(FONT, 10)).pack(fill="x")
        var = tk.StringVar(value=default)
        ent = tk.Entry(inner, textvariable=var, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                       relief="flat", highlightthickness=1, highlightbackground=STROKE,
                       highlightcolor=ACCENT, font=(MONO, 11))
        ent.pack(fill="x", pady=(_sp(8), _sp(4)), ipady=_sp(6))
        preview = tk.Label(inner, text="", bg=CARD, fg=MUTED, anchor="w", font=(MONO, 9))
        preview.pack(fill="x")
        result = {}

        def upd(*_a):
            n = _sanitize(var.get() or " ")
            preview.config(text="将保存为: " + os.path.basename(n) + ".apk")

        var.trace_add("write", upd)
        upd()
        row = tk.Frame(inner, bg=CARD)
        row.pack(fill="x", pady=(_sp(12), 0))
        btns = []

        def ok(_e=None):
            result["v"] = var.get()
            dlg.destroy()

        def cancel(_e=None):
            result["v"] = None
            dlg.destroy()

        for txt, cmd, kind in (("确定", ok, "primary"), ("取消", cancel, "ghost")):
            b = RButton(row, txt, command=cmd, kind=kind, height=26, bg=CARD)
            b.pack(side="right", padx=(_sp(8), 0))
            btns.append(b)
        dlg.bind("<Return>", ok)
        dlg.bind("<Escape>", cancel)
        dlg.update_idletasks()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - dlg.winfo_reqwidth()) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - dlg.winfo_reqheight()) // 2)
        dlg.geometry(f"+{x}+{y}")
        ent.focus_set()
        ent.selection_range(0, "end")
        dlg.grab_set()
        self.wait_window(dlg)
        return result.get("v", None)

    def _do_rename(self, src, dst, what):
        if os.path.exists(dst):
            if not messagebox.askyesno(APP_TITLE,
                                       f"目标文件已存在:\n{dst}\n\n覆盖它吗？（覆盖后原文件不再保留）"):
                return
            try:
                os.replace(src, dst)
            except OSError as e:
                self._toast(f"重命名失败: {e}", kind="warn")
                return
        else:
            try:
                os.rename(src, dst)
            except OSError as e:
                self._toast(f"重命名失败: {e}", kind="warn")
                return
        self._toast(f"{what}: {dst}  正在重新加载…")
        self.load(dst)


# =====================================================================
#  安装 / 卸载
#  ---------------------------------------------------------------------
#  打包成 --onefile 后是一个独立 exe, 自带安装器:
#    * 双击(带不带 .apk 都行) -> 弹出安装界面, 安装路径可改, 默认 D:\Program Files\APK-INFO-VIEWER
#    * 安装目录里有 uninstall.exe, 双击即可卸载
#    * 同时在「控制面板 -> 程序和功能」登记卸载项
#  没有"绿色模式": 没装就装, 装了就正常看文件。
# =====================================================================
PUBLISHER    = "APK INFO VIEWER"
PROGID       = "ApkSee.apk"
# 数字扩展名(.0/.1/.../.9)不能直接指向主程序: .prt.1 / .stp.1 也会被抢走。
# 统一指向一个"智能分发器", 它只在【文件名符合 apk 重命名规则 且 内容确实是 APK】
# 时才打开查看器, 否则原样转给该扩展名原来的默认程序。
PROGID_DISPATCH = "ApkSee.dispatch"
_DISPATCH      = "--dispatch"
_DISPATCH_RENAME = "--dispatch-rename"
_MENU_NAME   = "查看 APK 信息 (APK Info Viewer)"
_MENU_RENAME = "一键改名 (APK Info Viewer)"   # 右键菜单第二项
_AUMID       = "ApkSee.ApkInfoViewer.v2"
_EXTS_APK    = [".apk"]
_EXTS_NUM    = [".%d" % i for i in range(0, 10)]   # 含 .0, 用户给的 apk.0
_EXTS        = _EXTS_APK + _EXTS_NUM
# 容器格式(xapk/apks/apkm)自己一个 ProgID: 双击直接看, 右键改名保留原扩展名
PROGID_BUNDLE = "ApkSee.bundle"
_EXTS_BUNDLE  = [".xapk", ".apks", ".apkm"]
_ALL_EXTS     = _EXTS + _EXTS_BUNDLE
_SETTINGS    = r"Software\ApkSee"
_BACKUPKEY   = r"Software\ApkSee\backup"
_PORTABLE_BACKUPKEY = r"Software\ApkSeePortableBackup"
_UNINST_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\APK-INFO-VIEWER"
APP_EXE_NAME = "APK-INFO-VIEWER.exe"
UNINST_NAME  = "uninstall.exe"
MARK_NAME    = "install.info"
APP_FOLDER   = "APK-INFO-VIEWER"      # 安装时自动建这一层, 保证目录基本是空的
RUNTIME_DIR  = "_internal"            # 目录版打包的运行时目录
PAYLOAD_DIR  = "payload"              # 单 exe 安装包里内嵌的目录版产物放在这一层
PORTABLE_MARK = "portable.txt"        # 绿色版标记: exe 旁边有它就不走安装流程

# 本程序在安装目录里"拥有"的东西。安装/卸载只碰这些, 其它文件一律不碰。
_OWN_FILES = {APP_EXE_NAME.lower(), UNINST_NAME.lower(), MARK_NAME.lower()}
_OWN_DIRS  = {RUNTIME_DIR.lower()}               # 目录版布局的运行时目录
_OWN_PREFIX = ".apksee-"                         # 自身留下的临时残片


# ---------- APK 重命名格式识别 ----------
# 用户实际会遇到的名字(全部来自同一份 APK):
#   xxx.apk / xxx.apk.1 / xxx.apk(1).1 / xxx.apk.1.1 / xxx.apk.0
#   xxx.apk(3).1 / xxx.apk(15).1 / xxx.apk.1(3).1 / xxx.apk.1.1.1 / xxx.apk(1)(1).1
# 共同特征: 把末尾的「.数字」和「(数字)」一层层剥掉后, 剩下的部分以 apk 结尾。
# .prt.1 剥掉 .1 只剩 .prt, 不匹配, 因此不会被本程序抢走。
_COPY_TAIL_RE = re.compile(r"\(\d+\)$", re.I)
_NUM_TAIL_RE  = re.compile(r"\.\d+$")


def _strip_apk_tail(s):
    """剥掉末尾任意层 .数字 / (数字), 返回主干。"""
    while True:
        m = _COPY_TAIL_RE.search(s)
        if m:
            s = s[:m.start()]
            continue
        m = _NUM_TAIL_RE.search(s)
        if m:
            s = s[:m.start()]
            continue
        return s


def _apk_like_name(path):
    """文件名是否符合 apk 重命名规则(只看名字, 不读内容)。"""
    name = os.path.basename(path or "")
    stem = _strip_apk_tail(name)
    if not stem.lower().endswith("apk"):
        return False
    pre = stem[:-3]
    # apk 要独立成段: base.apk / xxx.apk.1 可以, x.sapk.1 不算
    return not pre or not pre[-1].isalnum()


def _looks_like_apk(path):
    """内容是否像 APK: ZIP 文件头即可。名字骗人时靠这一关拦住。"""
    try:
        with open(path, "rb") as f:
            head = f.read(4)
        return head[:2] == b"PK" and len(head) == 4 and (
            head[:4] == b"PK\x03\x04" or head[:4] == b"PK\x05\x06" or
            head[:4] == b"PK\x07\x08")
    except OSError:
        return False


def _bundle_like_name(path):
    """文件名是否是容器格式(含 app.xapk.1 这类被改过名的)。"""
    stem = _strip_apk_tail(os.path.basename(path or "")).lower()
    return any(stem.endswith(ext) for ext in CONTAINER_EXTS)


def _is_dispatchable_apk(path):
    return (_apk_like_name(path) or _bundle_like_name(path)) and _looks_like_apk(path)


def _partition_dir(dst):
    """把目录内容分成 (本程序的文件, 陌生的文件)。"""
    own, foreign = [], []
    try:
        names = os.listdir(dst)
    except OSError:
        return own, foreign
    for name in names:
        p = os.path.join(dst, name)
        low = name.lower()
        if low in _OWN_FILES or low in _OWN_DIRS or low.startswith(_OWN_PREFIX):
            own.append(p)
        else:
            foreign.append(p)
    return own, foreign


def _remove_owned(paths, skip=()):
    """只删除传入的这些路径(调用方已确认是本程序的), skip 里的跳过。"""
    skipped = {os.path.normcase(os.path.abspath(s)) for s in skip if s}
    gone, failed = [], []
    for p in paths:
        if os.path.normcase(os.path.abspath(p)) in skipped:
            continue
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=False)
            else:
                os.remove(p)
            gone.append(p)
        except OSError:
            failed.append(p)
    return gone, failed


def _frozen():
    return bool(getattr(sys, "frozen", False))


# ---------- 打包产物布局 ----------
def _bundle_dir():
    """安装源根目录 —— 也就是"待铺到安装目录去的那棵树的根"。

    三种布局:
      1. **单 exe 安装包**(发给用户的那个文件): 里面内嵌了目录版产物, 落在
         sys._MEIPASS\\payload, 底下才是 APK-INFO-VIEWER.exe + _internal。
         分发物只有一个 exe, 装完是目录形态, 日常运行零解压。
      2. **目录版**(exe 旁边带 _internal): 根就是 exe 所在目录。
      3. **源码直跑**: 脚本所在目录。

    注意 2 里别用 sys._MEIPASS: PyInstaller 6 在目录版里把它指向了 _internal,
    拿它当根会把 _internal 里的东西当成根目录内容, 铺出来就全挤在安装目录根上了。
    所以先看 _MEIPASS 底下有没有 payload, 有才算 1, 没有就走 exe 所在目录。
    """
    if getattr(sys, "frozen", False):
        mp = getattr(sys, "_MEIPASS", "")
        if mp:
            p = os.path.join(mp, PAYLOAD_DIR)
            if os.path.isdir(os.path.join(p, RUNTIME_DIR)):
                return p
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _is_setup_package():
    """当前跑的是不是"单 exe 安装包"(而不是已经装好的程序)。"""
    if not getattr(sys, "frozen", False):
        return False
    return os.path.normcase(_bundle_dir()) != os.path.normcase(
        os.path.dirname(os.path.abspath(sys.executable)))


def _bundle_is_onedir():
    """安装源是不是目录形态(exe 旁边带 _internal)。"""
    return os.path.isdir(os.path.join(_bundle_dir(), RUNTIME_DIR))


def _bundle_files():
    """待安装的文件清单 [(相对路径, 绝对路径)]。

    目录形态会把 _internal 整个带上; 万一拿到的只是单个 exe, 就只装它自己。
    """
    root = _bundle_dir()
    if not _bundle_is_onedir():
        exe = os.path.abspath(sys.executable)
        if os.path.isfile(exe) and os.path.basename(exe).lower() == APP_EXE_NAME.lower():
            return [(APP_EXE_NAME, exe)]
        return []
    out = []
    skip = {UNINST_NAME.lower(), MARK_NAME.lower()}
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root)
            if rel.lower() in skip:
                continue
            out.append((rel, full))
    out.sort(key=lambda t: t[0].lower())
    return out


def _is_own_rel(rel):
    """相对路径是不是本程序自己的东西(用于覆盖安装时过滤掉用户文件)。"""
    low = rel.lower()
    first = low.split(os.sep)[0]
    if first in _OWN_DIRS or first.startswith(_OWN_PREFIX):
        return True
    return low in _OWN_FILES


def _split_tree(path, root, rels_set):
    """把目录树里的文件分成"清单里有的"和"清单里没有的"两类, 各返回绝对路径列表。

    这是"整个目录敢不敢一起 rmdir /s"的唯一依据 —— 只有 foreign 为空才敢整棵删。

    这里**不能**像别处那样用 _is_own_rel 兜底: 它只看第一层目录名,
    只要放在 _internal 下面, 用户随手丢进去的文件也会被当成自家的,
    一 rmdir /s 就跟着整棵没了 —— 那就是误删。
    所以只认安装清单; 清单不存在(老版本/被删掉)时 rels_set 为空,
    什么都匹配不上, 全部算别人的, 于是不整棵删: 宁可留下目录, 也不误删。

    空目录不校验: 清单只记录文件, 空目录里没有数据, 跟着父目录一起消失没损失。
    """
    own, foreign = [], []
    for dirpath, _dirnames, filenames in os.walk(path):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).lower()
            (own if rel in rels_set else foreign).append(full)
    return own, foreign


def _resolve_dst(path):
    """安装位置归一: 末尾不是软件名就自动补一层, 保证目录基本是空的。"""
    p = os.path.normpath(os.path.expandvars(path.strip().strip('"')))
    if os.path.basename(p).upper() != APP_FOLDER.upper():
        p = os.path.join(p, APP_FOLDER)
    return p


# ---------- 快捷方式 ----------
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


def _guid(d1, d4_last):
    g = _GUID()
    g.Data1, g.Data2, g.Data3 = d1, 0, 0
    for i in range(8):
        g.Data4[i] = 0
    g.Data4[0] = 0xC0
    g.Data4[7] = d4_last
    return g


_CLSID_SHELLLINK = _guid(0x00021401, 0x46)
_IID_ISHELLLINKW = _guid(0x000214F9, 0x46)
_IID_IPERSISTFILE = _guid(0x0000010B, 0x46)


def _vt(ptr, idx, *argtypes):
    """取 COM 对象的第 idx 个虚函数。返回的函数第一个参数是 this 指针。"""
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return proto(vtbl[idx])


def _shell_folder(csidl):
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
            return buf.value
    except Exception:
        pass
    return ""


CSIDL_PROGRAMS = 0x0002
CSIDL_DESKTOPDIRECTORY = 0x0010


def _make_lnk(lnk_path, target, workdir, icon_src, desc):
    """用 IShellLink + IPersistFile 建一个 .lnk(不依赖 pywin32)。成功返回 True。"""
    ole32 = ctypes.windll.ole32
    ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_ulong,
                                       ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoCreateInstance.restype = ctypes.HRESULT
    ole32.CoInitialize(None)
    p_sl = ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(ctypes.byref(_CLSID_SHELLLINK), None, 1,      # INPROC_SERVER
                               ctypes.byref(_IID_ISHELLLINKW), ctypes.byref(p_sl))
        _vt(p_sl, 20, ctypes.c_wchar_p)(p_sl, target)                        # SetPath
        _vt(p_sl, 9, ctypes.c_wchar_p)(p_sl, workdir)                        # SetWorkingDirectory
        _vt(p_sl, 7, ctypes.c_wchar_p)(p_sl, desc)                           # SetDescription
        _vt(p_sl, 17, ctypes.c_wchar_p, ctypes.c_int)(p_sl, icon_src, 0)     # SetIconLocation
        p_pf = ctypes.c_void_p()
        _vt(p_sl, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            p_sl, ctypes.byref(_IID_IPERSISTFILE), ctypes.byref(p_pf))       # QueryInterface
        _vt(p_pf, 6, ctypes.c_wchar_p, ctypes.c_int)(p_pf, lnk_path, 1)      # Save
        _vt(p_pf, 2)(p_pf)                                                   # Release
        _vt(p_sl, 2)(p_sl)
        return os.path.isfile(lnk_path)
    except Exception:
        return False
    finally:
        try:
            ole32.CoUninitialize()
        except Exception:
            pass


def _shortcut_paths():
    """返回 (桌面快捷方式, 开始菜单快捷方式) 的路径, 取不到的给空串。"""
    name = "%s.lnk" % APP_NAME
    desk = _shell_folder(CSIDL_DESKTOPDIRECTORY)
    prog = _shell_folder(CSIDL_PROGRAMS)
    return ((os.path.join(desk, name) if desk else ""),
            (os.path.join(prog, name) if prog else ""))


def _make_shortcuts(dst):
    """在桌面和开始菜单各建一个快捷方式, 返回成功创建的 .lnk 路径列表。"""
    app_exe = os.path.join(dst, APP_EXE_NAME)
    made = []
    for p in _shortcut_paths():
        if not p:
            continue
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
        except OSError:
            pass
        if _make_lnk(p, app_exe, dst, app_exe, "%s %s" % (APP_NAME, "查看 APK 信息")):
            made.append(p)
    return made


# ---------- 运行中的主程序 ----------
def _app_windows(dst=None):
    """标题是 APP_TITLE、且进程 exe 确实在 dst 里的窗口 [(hwnd, pid)]。"""
    out = []
    try:
        from ctypes import wintypes
        u = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        want = os.path.normcase(os.path.abspath(dst)) if dst else ""
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                   wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]

        def exe_of(pid):
            h = k32.OpenProcess(0x1000, False, pid)          # QUERY_LIMITED_INFORMATION
            if not h:
                return ""
            try:
                n = wintypes.DWORD(520)
                buf = ctypes.create_unicode_buffer(520)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    return buf.value
                return ""
            finally:
                k32.CloseHandle(h)

        def cb(h, lp):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n:
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if _title_is_ours(b.value):
                        pid = wintypes.DWORD()
                        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
                        if not want or os.path.normcase(os.path.dirname(exe_of(pid.value))) == want:
                            out.append((h, pid.value))
            return True

        u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    except Exception:
        pass
    return out


def _app_in_use(dst=None):
    return bool(_app_windows(dst))


def _close_running_app(dst, wait=6.0):
    """先发 WM_CLOSE 让它自己退, 超时再 TerminateProcess。返回是否已全部关闭。"""
    wins = _app_windows(dst)
    if not wins:
        return True
    u = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    WM_CLOSE = 0x0010
    for h, _pid in wins:
        u.PostMessageW(h, WM_CLOSE, 0, 0)
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(0.2)
        if not _app_windows(dst):
            return True
    for _h, pid in _app_windows(dst):
        h = k32.OpenProcess(0x0001, False, pid)              # PROCESS_TERMINATE
        if h:
            k32.TerminateProcess(h, 1)
            k32.CloseHandle(h)
    time.sleep(0.5)
    return not _app_windows(dst)


# ---------- 安装清单 ----------
_MANIFEST_SEP = "--- files ---"


def _read_manifest(dst):
    """读 install.info: 返回 (meta dict, [相对路径...])。读不到就给空。"""
    meta, files = {}, []
    try:
        with io.open(os.path.join(dst, MARK_NAME), "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return meta, files
    in_files = False
    for line in lines:
        if line.strip() == _MANIFEST_SEP:
            in_files = True
            continue
        if in_files:
            if line.strip():
                files.append(line)
        elif "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta, files


def _write_manifest(dst, rels, extra=None):
    """把安装内容写成清单 —— 卸载时按这份清单逐条删, 既不漏也不多。"""
    extra = extra or {}
    total = 0
    for rel in rels:
        try:
            total += os.path.getsize(os.path.join(dst, rel))
        except OSError:
            pass
    lines = ["path=%s" % dst,
             "version=%s" % APP_VER,
             "install_date=%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "file_count=%d" % len(rels),
             "total_bytes=%d" % total]
    for k, v in extra.items():
        if v:
            lines.append("%s=%s" % (k, v))
    lines.append(_MANIFEST_SEP)
    lines.extend(rels)
    try:
        with io.open(os.path.join(dst, MARK_NAME), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return True
    except OSError:
        return False


def _reg_set(sub, name, value):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def _reg_set_dword(sub, name, value):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, int(value))


def _reg_get(sub, name=""):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _reg_del_value(sub, name=""):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def _reg_del_tree(sub):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _reg_del_tree(sub + "\\" + child)
    except OSError:
        return
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
    except OSError:
        pass


def _reg_key_exists(sub):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub):
            return True
    except OSError:
        return False


def _refresh_shell():
    """告诉外壳"关联变了"。

    加 SHCNF_FLUSHNOWAIT(0x3000): 让外壳自己去后台刷新, 调用方立刻返回。
    以前不带这个标志, 有些机器上 Explorer 会同步处理, 设置窗口就"点一下卡半天"。
    """
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x3000, None, None)
    except Exception:
        pass


# ---------- 智能分发: 非 APK 交给原来的默认程序 ----------
def _assoc_backup_key():
    """绿色版和安装版用不同的备份键, 免得互相覆盖。"""
    try:
        if _is_portable():
            return _PORTABLE_BACKUPKEY
    except Exception:
        pass
    return _BACKUPKEY


def _assoc_command(progid, verb="open"):
    """问 Shell 要某个 ProgID 的命令行(ASSOCSTR_COMMAND)。"""
    if sys.platform != "win32" or not progid:
        return ""
    try:
        import ctypes
        n = ctypes.c_ulong(4096)
        buf = ctypes.create_unicode_buffer(4096)
        hr = ctypes.windll.shlwapi.AssocQueryStringW(
            0, 1, ctypes.c_wchar_p(progid), ctypes.c_wchar_p(verb),
            buf, ctypes.byref(n))
        return buf.value if hr == 0 else ""
    except Exception:
        return ""


def _progid_command(progid):
    """ProgID 的打开命令。先看 HKCU\\Software\\Classes, 再看 HKLM 那份(不依赖外壳缓存)。"""
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"Software\Classes\%s\shell\open\command" % progid) as k:
                v = winreg.QueryValue(k, "")
                if v:
                    return v
        except OSError:
            continue
    return ""


def _progid_alive(progid):
    """这个 ProgID 到底还能不能打开文件(命令存在, 且 exe 真的在)。"""
    cmd = _progid_command(progid)
    if not cmd:
        return False
    exe = cmd.strip()
    if exe.startswith('"'):
        exe = exe[1:].split('"', 1)[0]
    else:
        exe = exe.split(" ", 1)[0]
    return bool(exe) and os.path.isfile(exe)


def _progid_label(progid):
    """给用户看的名字: ProgID 的默认值(程序名), 没有就退回 exe 文件名。"""
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"Software\Classes\%s" % progid) as k:
                v = winreg.QueryValue(k, "")
                if v:
                    return v
        except OSError:
            continue
    cmd = _progid_command(progid)
    if cmd:
        exe = cmd.strip()
        if exe.startswith('"'):
            exe = exe[1:].split('"', 1)[0]
        else:
            exe = exe.split(" ", 1)[0]
        return os.path.basename(exe)
    return progid


def _original_progid(ext):
    """取回我们接管之前, 这个扩展名原本指向的 ProgID(只认可用的, 不还一个打不开的)。"""
    name = ext.lstrip(".").lower()
    ours = {PROGID.lower(), PROGID_DISPATCH.lower()}
    candidates = []
    # 1) 用户当前在「打开方式」里选的默认程序(只读, 不伪造 UserChoice)
    try:
        import winreg
        key = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
               r"\FileExts\%s\UserChoice" % ext)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            candidates.append(winreg.QueryValueEx(k, "ProgID")[0])
    except Exception:
        pass
    # 2) 安装/注册时备份下来的旧值
    candidates.append(_reg_get(_assoc_backup_key(), name) or "")
    # 3) 本机默认(HKLM) —— 注意不能读 HKCR: 它会把我们 HKCU 的接管值合并进来
    try:
        import winreg
        candidates.append(winreg.QueryValue(
            winreg.HKEY_LOCAL_MACHINE, r"Software\Classes\%s" % ext) or "")
    except Exception:
        pass
    # 4) 用户级 HKCR(没有 HKLM 时兜底)
    try:
        import winreg
        candidates.append(winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ext) or "")
    except Exception:
        pass
    for p in candidates:
        if p and p.lower() not in ours and _progid_alive(p):
            return p
    return ""


def _open_with_dialog(path):
    """实在找不到原程序, 就弹系统「打开方式」, 绝不硬塞给 APK 查看器。"""
    try:
        import ctypes
        q = '"%s"' % path
        ctypes.windll.shell32.ShellExecuteW(
            None, "open", "rundll32.exe",
            "shell32.dll,OpenAs_RunDLL " + q, None, 1)
    except Exception:
        pass


def _ext_chain(path):
    """从长到短列出文件名里的扩展名链: model.prt.1 -> ['.prt.1', '.1']。"""
    parts = os.path.basename(path).lower().split(".")
    out = []
    for i in range(1, len(parts)):
        ext = "." + ".".join(parts[i:])
        if ext not in out:
            out.append(ext)
    return out


def _forward_to_original(path):
    """把文件原样交给接管前的默认程序。"""
    chain = _ext_chain(path)
    if not chain:
        _open_with_dialog(path)
        return
    progid = ""
    for ext in chain:                              # 先看 .prt.1, 再看 .1
        progid = _original_progid(ext)
        if progid:
            break
    cmd = _assoc_command(progid) if progid else ""
    if cmd and PROGID.lower() not in cmd.lower() and PROGID_DISPATCH.lower() not in cmd.lower():
        q = '"%s"' % path
        for token in ("%1", "%L", "%V", "%l", "%v"):
            cmd = cmd.replace(token, q)
        cmd = cmd.replace("%*", "").strip()
        try:
            subprocess.Popen(cmd)
            return
        except Exception:
            pass
    _open_with_dialog(path)


# ---------- 盘符 / 默认安装位置 ----------
def _fixed_drives():
    """所有本地固定磁盘的盘符, 如 ['C:\\', 'D:\\', ...]。"""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.GetLogicalDrives.restype = ctypes.c_uint
        mask = k.GetLogicalDrives()
        k.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
        out = []
        for i in range(26):
            if mask & (1 << i):
                root = "%s:\\" % chr(65 + i)
                if k.GetDriveTypeW(root) == 3:          # DRIVE_FIXED
                    out.append(root)
        return out
    except Exception:
        return ["C:\\"]


def _detected_old_install():
    """本机旧版登记的安装目录(目录或清单还在才算), 没有就 None。"""
    p = _reg_get(_SETTINGS, "InstallPath")
    try:
        if p and os.path.isdir(p) and (os.path.isfile(os.path.join(p, APP_EXE_NAME)) or
                                       os.path.isfile(os.path.join(p, MARK_NAME))):
            return p
    except Exception:
        pass
    return None


def _default_install_dir():
    """优先沿用旧版安装位置; 没有旧版再按盘符给默认值。"""
    old = _detected_old_install()
    if old:
        return old
    drives = _fixed_drives()
    have = {d[0].upper(): d for d in drives}
    for letter in ("D", "E", "F", "G"):
        if letter in have:
            return os.path.join(have[letter], "Program Files", "APK-INFO-VIEWER")
    for d in drives:
        if d[0].upper() != "C":
            return os.path.join(d, "Program Files", "APK-INFO-VIEWER")
    return os.path.join("C:\\", "Program Files", "APK-INFO-VIEWER")


def _install_dir():
    """已安装则返回安装目录, 否则 None。"""
    p = _reg_get(_SETTINGS, "InstallPath")
    here = os.path.dirname(os.path.abspath(sys.executable))
    try:
        if p and os.path.isfile(os.path.join(p, APP_EXE_NAME)) and \
                os.path.normcase(p) == os.path.normcase(here):
            return p
    except Exception:
        pass
    # 注册表被清掉时, 靠安装目录里的标记文件认自己
    if os.path.isfile(os.path.join(here, MARK_NAME)) and os.path.isfile(os.path.join(here, APP_EXE_NAME)):
        return here
    return None


def _installed_path():
    """本机已装好的那份程序在哪 —— 不管当前跑的是安装包还是已安装的程序。

    和 _install_dir() 的区别: 那个要求"当前 exe 就在安装目录里", 安装包不满足;
    这个只看注册表登记的位置上有没有完整的程序。
    """
    p = _reg_get(_SETTINGS, "InstallPath")
    try:
        if p and os.path.isfile(os.path.join(p, APP_EXE_NAME)) and \
                os.path.isdir(os.path.join(p, RUNTIME_DIR)):
            return p
    except Exception:
        pass
    return None


# ---------- 安装 ----------
def _probe_writable(path):
    """能否在 path(含上级) 写东西 —— 用来判断要不要提权。"""
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".apksee_write_test")
        with open(probe, "wb") as f:
            f.write(b"x")
        os.remove(probe)
        return True
    except Exception:
        return False


def _elevate_install(dst):
    """以管理员身份重新运行自身做安装 (目标在 Program Files 时需要)。"""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
                    ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE),
                    ("hProcess", wintypes.HANDLE)]

    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x00000040                     # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = sys.executable
    sei.lpParameters = '--install-to "%s" --silent' % dst
    sei.nShow = 1
    try:
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
            return False                        # 用户点了"否"
        if sei.hProcess:
            ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 180000)
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)
        return os.path.isfile(os.path.join(dst, APP_EXE_NAME))
    except Exception:
        return False


def _reg_is_empty(sub):
    """键里既没有默认值也没有任何值/子键 —— 才允许删。

    默认值是空串也算"没有": 空值在 Windows 眼里等于"没有关联",
    旧版给自己留下的 .1 空键就是这种, 不清掉 regedit 里照样看得见。
    """
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            try:
                v, _t = winreg.QueryValueEx(k, "")
                if v not in ("", b""):
                    return False
            except OSError:
                pass
            try:
                winreg.EnumValue(k, 0)
                return False
            except OSError:
                pass
            try:
                winreg.EnumKey(k, 0)
                return False
            except OSError:
                return True
    except OSError:
        return False


def _reg_prune_empty(sub):
    """自底向上删掉已经空了的键。

    只删值不清键的话, regedit 里 .1 这类扩展名键依然"存在", 看起来就像
    "只关联 .apk 没生效"。
    """
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            kids, i = [], 0
            while True:
                try:
                    kids.append(sub + "\\" + winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        return
    for c in kids:
        _reg_prune_empty(c)
    if _reg_is_empty(sub):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
        except OSError:
            pass


# ---- 资源管理器"打开方式"里的残留 (只清 Software\Classes 是不够的) ----
_EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer"


def _reg_enum_values(sub):
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumValue(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def _purge_openwithlist(base):
    """把「打开方式」候选列表里指向本程序的 exe 去掉, 并重建 MRUList。"""
    sub = base + r"\OpenWithList"
    vals = _reg_enum_values(sub)
    if not vals:
        return
    ours = APP_EXE_NAME.lower()
    drop = [n for n, v, _t in vals
            if n.upper() != "MRULIST" and isinstance(v, str)
            and os.path.basename(v).lower() == ours]
    if not drop:
        return
    for n in drop:
        _reg_del_value(sub, n)
    keep = sorted(n for n, v, _t in vals if n not in drop and n.upper() != "MRULIST")
    if keep:
        _reg_set(sub, "MRUList", "".join(keep))
    else:
        _reg_del_value(sub, "MRUList")


def _purge_assoc_toasts():
    """「已更改默认应用」气泡的残留记录: <ProgID>_<扩展名>。"""
    sub = _EXPLORER + r"\ApplicationAssociationToasts"
    ours = (PROGID.lower() + "_", PROGID_DISPATCH.lower() + "_")
    for n, _v, _t in _reg_enum_values(sub):
        if n.lower().startswith(ours):
            _reg_del_value(sub, n)


def _purge_explorer_ext(ext, drop_userchoice=True):
    """清掉 FileExts\\<ext> 下本程序留下的"打开方式/默认应用"记录。

    这是"只关联 .apk 却仍然把 .1 注册着"的真正原因: 用户在「始终用本程序打开」
    之后, Windows 会在 HKCU\\...\\Explorer\\FileExts\\.1 写 OpenWithProgids /
    OpenWithList / UserChoice, 它们优先于 Software\\Classes\\.1 的默认值。
    """
    base = _EXPLORER + r"\FileExts" + "\\" + ext
    if not _reg_key_exists(base):
        return
    for pid in (PROGID, PROGID_DISPATCH, PROGID_BUNDLE):
        _reg_del_value(base + r"\OpenWithProgids", pid)
    _purge_openwithlist(base)
    if drop_userchoice:
        uc = base + r"\UserChoice"
        if _reg_get(uc, "ProgID") in (PROGID, PROGID_DISPATCH, PROGID_BUNDLE):
            _reg_del_tree(uc)
    _reg_prune_empty(base + r"\OpenWithProgids")
    _reg_prune_empty(base + r"\OpenWithList")
    _reg_prune_empty(base)


def _restore_numeric_assoc(backup_key):
    """把 .0~.9 从智能分发器还原回接管前的默认程序, 并清掉打开方式里的残留。"""
    _restore_exts(backup_key, _EXTS_NUM)
    _reg_del_tree(r"%s\%s" % (r"Software\Classes", PROGID_DISPATCH))
    _purge_assoc_toasts()
    for ext in _EXTS_NUM:
        _purge_explorer_ext(ext)


def _restore_exts(backup_key, exts):
    """把给定扩展名从本程序接管还原回原默认程序(默认值 + OpenWithProgids)。

    还原完还会剪掉被清空的子键/扩展名键 —— 否则 regedit 里 ".1" 依然存在,
    看上去就像"只关联 .apk 没生效"。
    """
    classes = r"Software\Classes"
    for ext in exts:
        sub = r"%s\%s" % (classes, ext)
        cur = _reg_get(sub)
        ours = (PROGID, PROGID_DISPATCH, PROGID_BUNDLE)
        has_our_open = any(_reg_get(sub + r"\OpenWithProgids", pid) is not None
                           for pid in ours)
        if cur not in ours and not has_our_open:
            # 默认值已经不是我们的, 但可能还留着早期版本写的空 OpenWithProgids
            # (regedit 里".1"依然存在 => 看着像没生效), 照样剪掉再说。
            _reg_prune_empty(sub + r"\OpenWithProgids")
            _reg_prune_empty(sub)
            continue
        bak = _reg_get(backup_key, ext.lstrip("."))
        if not bak or bak.lower() in tuple(p.lower() for p in ours) or \
                not _progid_alive(bak):
            # 备份没有/不可用就找回本机原来的默认程序, 免得"取消关联"后没有默认程序,
            # .apk 图标变成白纸, 双击还得自己挑。
            bak = _original_progid(ext)
        if bak:
            _reg_set(sub, "", bak)
        else:
            # 本机没有还能用的原程序(HKLM 里那个可能指向已卸载的软件): 给 .apk 写空串,
            # 盖住 HKLM 的失效默认值, 双击时 Windows 会问"用什么打开"。
            # 数字扩展名(.0~.9)不写值, 直接删掉, 免得注册表里又留下一堆 .1 空键。
            if ext in _EXTS_APK:
                _reg_set(sub, "", "")
            else:
                _reg_del_value(sub, "")
        for pid in (PROGID, PROGID_DISPATCH):
            _reg_del_value(sub + r"\OpenWithProgids", pid)
        if (_reg_get(sub + r"\DefaultIcon") or "").lower().find("apk-info-viewer") >= 0:
            _reg_del_tree(sub + r"\DefaultIcon")
        _reg_prune_empty(sub + r"\OpenWithProgids")
        _reg_prune_empty(sub)


def _remove_assoc(backup_key):
    """不关联任何格式: 删掉本程序 ProgID, 并把 .apk / .0~.9 / 容器格式全部还原。"""
    classes = r"Software\Classes"
    _reg_del_tree(r"%s\%s" % (classes, PROGID))
    _reg_del_tree(r"%s\%s" % (classes, PROGID_DISPATCH))
    _reg_del_tree(r"%s\%s" % (classes, PROGID_BUNDLE))
    _restore_exts(backup_key, _ALL_EXTS)
    _purge_assoc_toasts()
    for ext in _ALL_EXTS:
        _purge_explorer_ext(ext)


def _write_assoc(dst, portable=False, mode=None):
    """登记文件关联 + 右键菜单, 全部写 HKCU。

    mode=ASSOC_APK_ONLY 只接管 .apk; mode=ASSOC_WITH_NUM 另外把 .0~.9
    指向智能分发器 ProgID, 避免 .prt.1 被抢走。
    portable=True 时只写文件关联, 不写卸载项/InstallPath/AUMID。
    """
    mode = mode or str(_pref_get("AssocMode", ASSOC_WITH_NUM))
    if mode == ASSOC_NONE:
        # 不关联任何格式: 删掉本程序 ProgID, 把 .apk / .0~.9 全部还原回原默认程序。
        _remove_assoc(_PORTABLE_BACKUPKEY if portable else _BACKUPKEY)
        _refresh_shell()
        return
    app_exe = os.path.join(dst, APP_EXE_NAME)
    uninst = os.path.join(dst, UNINST_NAME)
    icon = '"%s",0' % app_exe
    open_cmd = '"%s" "%%1"' % app_exe
    classes = r"Software\Classes"
    backup_key = _PORTABLE_BACKUPKEY if portable else _BACKUPKEY
    for pid in ((PROGID, PROGID_DISPATCH) if mode == ASSOC_WITH_NUM else (PROGID,)):
        _reg_set(r"%s\%s" % (classes, pid), "", APP_NAME)
        _reg_set(r"%s\%s\DefaultIcon" % (classes, pid), "", icon)
    _reg_set(r"%s\%s\shell\open" % (classes, PROGID), "", _MENU_NAME)
    _reg_set(r"%s\%s\shell\open\command" % (classes, PROGID), "", open_cmd)
    # 右键第二项: 一键改名。open 是默认动词排在首位, RenameApp 紧随其后。
    # 卸载时 _uninstall_registry() 会删掉整个 PROGID 键, 这里不用单独清理。
    _reg_set(r"%s\%s\shell\RenameApp" % (classes, PROGID), "", _MENU_RENAME)
    _reg_set(r"%s\%s\shell\RenameApp\command" % (classes, PROGID), "",
             '"%s" --rename "%%1"' % app_exe)
    if mode == ASSOC_WITH_NUM:
        # 分发器也有右键菜单, 但只对"真 APK"生效; 其它文件会被转发给原程序。
        _reg_set(r"%s\%s\shell\open" % (classes, PROGID_DISPATCH), "", _MENU_NAME)
        _reg_set(r"%s\%s\shell\open\command" % (classes, PROGID_DISPATCH), "",
                 '"%s" %s "%%1"' % (app_exe, _DISPATCH))
        _reg_set(r"%s\%s\shell\RenameApp" % (classes, PROGID_DISPATCH), "", _MENU_RENAME)
        _reg_set(r"%s\%s\shell\RenameApp\command" % (classes, PROGID_DISPATCH), "",
                 '"%s" %s "%%1"' % (app_exe, _DISPATCH_RENAME))
    else:
        # 只关联 .apk: .0~.9 与智能分发器必须彻底退场(含"打开方式"里的残留),
        # 否则 Windows 会继续用 FileExts 里的旧记录把 .1 交给本程序。
        _restore_numeric_assoc(backup_key)
        _reg_del_value(r"%s\.apk\OpenWithProgids" % classes, PROGID_DISPATCH)
    _reg_del_tree(r"%s\%s\shell\ViewInfo" % (classes, PROGID))     # 旧版留下的重复动词
    _reg_del_tree(r"%s\.apk\shell\ApkSee" % classes)
    for ext in (_EXTS if mode == ASSOC_WITH_NUM else _EXTS_APK):
        sub = r"%s\%s" % (classes, ext)
        pid = PROGID if ext in _EXTS_APK else PROGID_DISPATCH
        cur = _reg_get(sub)
        if cur and cur not in (PROGID, PROGID_DISPATCH):            # 覆盖前记下原来的默认程序
            name = ext.lstrip(".")
            if _reg_get(backup_key, name) is None:
                _reg_set(backup_key, name, cur)
        _reg_set(sub, "", pid)
        _reg_set(sub + r"\DefaultIcon", "", icon)
        _reg_set(sub + r"\OpenWithProgids", pid, "")
    # Windows 把「用户亲自选过的默认程序」记在 FileExts\<ext>\UserChoice, 它的优先级
    # 高于 Software\Classes 的默认值: 不把它挪开, 选了关联也是"看着不生效"。
    # 只在本程序要接管这个扩展名时清, 别人的 UserChoice 一概不碰(除非它指向本程序旧值)。
    for ext in (_EXTS if mode == ASSOC_WITH_NUM else _EXTS_APK):
        uc = _EXPLORER + r"\FileExts" + "\\" + ext + r"\UserChoice"
        pid_uc = _reg_get(uc, "ProgID") or ""
        if pid_uc.lower() not in (PROGID.lower(), PROGID_DISPATCH.lower()):
            _reg_del_tree(uc)
    if mode == ASSOC_WITH_NUM:
        # 数字扩展名统一走分发器: 把"打开方式"里指向主程序 ProgID 的旧值换成有效的情况下
        for ext in _EXTS_NUM:
            _reg_del_value(_EXPLORER + r"\FileExts" + "\\" + ext + r"\OpenWithProgids",
                           PROGID)
    # 容器格式: 双击直接打开查看器, 右键改名保留原扩展名(改成 .apk 就打不开了)。
    # 单独一个复选项控制, 默认开; 关掉时把这三个扩展名还原给原来的程序。
    bundle_on = _pref_on("AssocBundle")
    if bundle_on:
        for pid in (PROGID_BUNDLE,):
            _reg_set(r"%s\%s" % (classes, pid), "", APP_NAME)
            _reg_set(r"%s\%s\DefaultIcon" % (classes, pid), "", icon)
        _reg_set(r"%s\%s\shell\open" % (classes, PROGID_BUNDLE), "", _MENU_NAME)
        _reg_set(r"%s\%s\shell\open\command" % (classes, PROGID_BUNDLE), "", open_cmd)
        _reg_set(r"%s\%s\shell\RenameApp" % (classes, PROGID_BUNDLE), "", _MENU_RENAME)
        _reg_set(r"%s\%s\shell\RenameApp\command" % (classes, PROGID_BUNDLE), "",
                 '"%s" --rename "%%1"' % app_exe)
        for ext in _EXTS_BUNDLE:
            sub = r"%s\%s" % (classes, ext)
            cur = _reg_get(sub)
            if cur and cur not in (PROGID_BUNDLE,):                 # 覆盖前记下原来的默认程序
                name = ext.lstrip(".")
                if _reg_get(backup_key, name) is None:
                    _reg_set(backup_key, name, cur)
            _reg_set(sub, "", PROGID_BUNDLE)
            _reg_set(sub + r"\DefaultIcon", "", icon)
            _reg_set(sub + r"\OpenWithProgids", PROGID_BUNDLE, "")
        for ext in _EXTS_BUNDLE:
            uc = _EXPLORER + r"\FileExts" + "\\" + ext + r"\UserChoice"
            pid_uc = _reg_get(uc, "ProgID") or ""
            if pid_uc.lower() != PROGID_BUNDLE.lower():
                _reg_del_tree(uc)
    else:
        _reg_del_tree(r"%s\%s" % (classes, PROGID_BUNDLE))
        _restore_exts(backup_key, _EXTS_BUNDLE)
        for ext in _EXTS_BUNDLE:
            _purge_explorer_ext(ext)
    for i in range(0, 10):                                         # 早期版本留下的双扩展名键
        _reg_del_tree(r"%s\.apk.%d" % (classes, i))
    if portable:
        return
    _reg_set(r"%s\AppUserModelId\%s" % (classes, _AUMID), "ApplicationName", APP_NAME)
    _reg_set(r"%s\AppUserModelId\%s" % (classes, _AUMID), "IconUri", app_exe)
    # 控制面板 -> 程序和功能
    _reg_set(_UNINST_KEY, "DisplayName", APP_NAME)
    _reg_set(_UNINST_KEY, "DisplayVersion", APP_VER)
    _reg_set(_UNINST_KEY, "Publisher", PUBLISHER)
    _reg_set(_UNINST_KEY, "DisplayIcon", icon)
    _reg_set(_UNINST_KEY, "InstallLocation", dst)
    _reg_set(_UNINST_KEY, "UninstallString", '"%s"' % uninst)
    _reg_set(_UNINST_KEY, "QuietUninstallString", '"%s" --silent' % uninst)
    _reg_set(_UNINST_KEY, "InstallDate", time.strftime("%Y%m%d"))
    _reg_set_dword(_UNINST_KEY, "NoModify", 1)
    _reg_set_dword(_UNINST_KEY, "NoRepair", 1)
    try:
        # 硬链接(主程序与 uninstall.exe 是同一份文件)只能算一次, 否则体积翻倍
        seen, total = set(), 0
        for dirpath, _dirnames, filenames in os.walk(dst):
            for name in filenames:
                p = os.path.join(dirpath, name)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                key = (st.st_dev, st.st_ino)
                if key in seen:
                    continue
                seen.add(key)
                total += st.st_size
        _reg_set_dword(_UNINST_KEY, "EstimatedSize", max(1, total // 1024))
    except OSError:
        pass


def _assoc_status(mode):
    """回读注册表, 判断"这次设置到底生效了没有", 并给一句人话给用户看。"""
    classes = r"Software\Classes"
    own = (PROGID.lower(), PROGID_DISPATCH.lower())

    def cur(ext):
        return (_reg_get(r"%s\%s" % (classes, ext)) or "")

    def userchoice(ext):
        return (_reg_get(_EXPLORER + r"\FileExts" + "\\" + ext + r"\UserChoice",
                         "ProgID") or "")

    if mode == ASSOC_NONE:
        v = cur(".apk")
        if v.lower() in own:
            return False, "关联没有清掉，.apk 仍然指向本程序"
        left = [e for e in _EXTS_BUNDLE if cur(e).lower() == PROGID_BUNDLE.lower()]
        if left:
            return False, "关联没有清掉，%s 仍然指向本程序" % ", ".join(left)
        if v:
            return True, "已取消关联，.apk 恢复为「%s」" % _progid_label(v)
        return True, "已取消关联；本机没有其它已安装的 .apk 程序，双击时由 Windows 选程序"

    if mode == ASSOC_WITH_NUM:
        if cur(".apk").lower() != PROGID.lower():
            return False, "写入后 .apk 的默认程序不是本程序"
        bad = [e for e in _EXTS_NUM
               if cur(e).lower() not in (PROGID_DISPATCH.lower(),)]
        if bad:
            return False, "写入后 %s 没有指向智能分发器" % ", ".join(bad[:3])
        if _pref_on("AssocBundle"):
            bad = [e for e in _EXTS_BUNDLE if cur(e).lower() != PROGID_BUNDLE.lower()]
            if bad:
                return False, "写入后 %s 的默认程序不是本程序" % ", ".join(bad)
        return True, "已关联 .apk 和 .1（.1 走智能分发器）"

    if cur(".apk").lower() != PROGID.lower():
        return False, "写入后 .apk 的默认程序不是本程序"
    uc = userchoice(".apk")
    if uc and uc.lower() not in own:
        # 别的程序在 FileExts 里写着"用户就是选它", Windows 会优先用它
        return False, "Windows 的「默认应用」里还记着另一个程序「%s」" % _progid_label(uc)
    if _pref_on("AssocBundle"):
        bad = [e for e in _EXTS_BUNDLE if cur(e).lower() != PROGID_BUNDLE.lower()]
        if bad:
            return False, "写入后 %s 的默认程序不是本程序" % ", ".join(bad)
    return True, "已关联 .apk（不碰 .1 等其它扩展名）"


def _apply_assoc_setting(mode):
    """设置窗口改关联格式后立即生效; 偏好本身由调用方已经写好。"""
    dst = _install_dir()
    portable = _is_portable()
    if not dst:
        dst = os.path.dirname(os.path.abspath(sys.executable))
    if not dst:
        return False
    _write_assoc(dst, portable=portable, mode=mode)
    _refresh_shell()
    return bool(_assoc_status(mode)[0])


def _preinstall_uninstall_old(dst):
    """覆盖安装前, 就在安装包进程里把旧版按清单卸干净, 再装新版。

    为什么不去跑旧目录里的 uninstall.exe --silent:
      卸载器删不掉自己(Windows 不允许进程删自己), 它会 spawn 一个外部 cmd,
      在 2~24 秒内反复 rmdir /s 旧目录。我们随后铺进去的新文件恰好落在同一批
      路径上, 那个残留 cmd 会把新文件一起删掉 —— 这就是"误伤"。
      安装包自己运行在 %TEMP%\\_MEI 里, 不占用旧目录的任何文件, 所以直接按
      旧清单删即可, 完全不需要延迟清理。

    安全约束与卸载器一致: 只删旧清单里的文件; 用户塞进去的东西一个不动;
    目录空了才删目录; 只认清单不认目录名, 避免误删 _internal 里的外来文件。
    """
    dst = os.path.abspath(dst)
    targets = [dst]
    old_path = _reg_get(_SETTINGS, "InstallPath")
    if old_path:
        op = os.path.abspath(old_path)
        if os.path.normcase(op) not in {os.path.normcase(t) for t in targets}:
            targets.append(op)                      # 上次装在别的目录, 也一起收掉

    here = os.path.normcase(os.path.abspath(sys.executable))
    had_old = bool(old_path)
    for t in targets:
        if not os.path.isdir(t):
            continue
        if _app_in_use(t) and not _close_running_app(t):
            return False, ("旧版本正在运行且无法自动关闭。\n\n"
                           "请先关掉 APK INFO VIEWER 的窗口，再重新安装。")
        meta, rels = _read_manifest(t)
        if rels or os.path.isfile(os.path.join(t, APP_EXE_NAME)):
            had_old = True
        if not rels:
            own, _foreign = _partition_dir(t)
            rels = [os.path.relpath(p, t) for p in own]
        rels_set = {r.lower().replace("/", "\\") for r in rels}
        for rel in rels:
            p = os.path.join(t, rel)
            if os.path.normcase(os.path.abspath(p)) == here or not os.path.exists(p):
                continue
            try:
                if os.path.isdir(p):
                    own_in, foreign_in = _split_tree(p, t, rels_set)
                    if not foreign_in:
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        for f in own_in:            # 混了别人的文件 -> 只点名删自家的
                            try:
                                os.remove(f)
                            except OSError:
                                pass
                else:
                    os.remove(p)
            except OSError:
                pass
        for key in ("shortcut_desktop", "shortcut_startmenu"):
            p = meta.get(key) or ""
            if p and os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        try:
            if not os.listdir(t):
                os.rmdir(t)
        except OSError:
            pass

    # 旧卸载项 / 右键菜单 / .apk 关联一次清掉, 并还原旧版接管前的默认程序;
    # 紧接着的 install_to() 会重新登记, 备份链不会断。
    # 关键: 覆盖安装【不能】顺手删掉 HKCU\Software\ApkSee —— 那里面存着用户的
    # 主题配色 / 跟随系统 / 关联格式, 删了就等于"升级一次设置全丢"。
    if had_old:
        _uninstall_registry(keep_settings=True)
    _diag("preinstall.old_removed targets=%d had_old=%s" % (len(targets), had_old))
    return True, None


def install_to(dst):
    """把打包内容铺到 dst 并登记, 返回 (ok, 说明)。不处理提权, 由 _do_install 负责。

    安装 = 把"解压后"的文件原样铺开(目录版), 运行时不再往临时目录解压。
    覆盖安装先用 _preinstall_uninstall_old() 精确卸掉旧版, 再只铺本程序的文件;
    目录里若有别人的文件, 一个都不动(也不因此拒绝安装)。
    """
    dst = os.path.abspath(dst)
    src_root = os.path.abspath(_bundle_dir())
    app_exe = os.path.join(dst, APP_EXE_NAME)
    uninst = os.path.join(dst, UNINST_NAME)
    if not _probe_writable(dst):
        return False, "ELEVATE"

    same_dir = os.path.normcase(src_root) == os.path.normcase(dst)
    if not same_dir:
        ok, msg = _preinstall_uninstall_old(dst)
        if not ok:
            return False, msg

    files = _bundle_files()
    if not files:
        return False, "打包内容为空, 无法安装。"

    if same_dir:
        # 已经在安装目录里跑: 文件就是目标文件, 不删不复制, 只补登记。
        # 必须过滤 —— 否则用户放在这个目录里的东西会被写进清单, 卸载时被误删。
        rels = [rel for rel, _full in files if _is_own_rel(rel)]
    else:
        # 旧文件已由 _preinstall_uninstall_old() 按清单精确删过, 这里只补清顶层残留文件。
        # 绝不能对 _internal 这类目录整棵 rmtree: 里面可能有用户自己放的东西。
        # 新文件直接覆盖同名路径即可, 外来文件原样留着。
        own, _foreign = _partition_dir(dst)
        for p in own:
            if os.path.isdir(p):
                continue
            if os.path.normcase(os.path.abspath(p)) == os.path.normcase(src_root):
                continue
            try:
                os.remove(p)
            except OSError:
                pass
        for rel, full in files:
            target = os.path.join(dst, rel)
            parent = os.path.dirname(target)
            if parent:
                try:
                    os.makedirs(parent, exist_ok=True)
                except OSError as e:
                    return False, "创建目录失败:\n%s\n%s" % (parent, e)
            try:
                shutil.copy2(full, target)
            except OSError as e:
                return False, "复制文件失败:\n%s\n%s" % (rel, e)
        rels = [rel for rel, _full in files]

    # 卸载程序: 优先硬链接(同一份文件, 不额外占空间), 不支持再复制
    try:
        if os.path.exists(uninst) and not same_dir:
            os.remove(uninst)
        if not os.path.exists(uninst):
            try:
                os.link(app_exe, uninst)
            except OSError:
                shutil.copy2(app_exe, uninst)
    except OSError as e:
        return False, "创建卸载程序失败:\n%s" % e
    if UNINST_NAME not in rels:
        rels.append(UNINST_NAME)
    if MARK_NAME not in rels:
        rels.append(MARK_NAME)

    # 桌面 + 开始菜单
    desk_lnk, menu_lnk = _shortcut_paths()
    made = _make_shortcuts(dst)
    if not _write_manifest(dst, rels, {"shortcut_desktop": desk_lnk if desk_lnk in made else "",
                                       "shortcut_startmenu": menu_lnk if menu_lnk in made else ""}):
        return False, "写入安装清单失败, 请检查目录权限。"

    old = _reg_get(_SETTINGS, "InstallPath")
    try:
        _write_assoc(dst)
    except OSError as e:
        return False, "写注册表失败:\n%s" % e
    _reg_set(_SETTINGS, "InstallPath", dst)

    # 换目录安装: 旧目录里只删本程序自己的文件, 别人的东西原样留着
    if old and os.path.normcase(old) != os.path.normcase(dst) and os.path.isdir(old):
        _old_own, _old_foreign = _partition_dir(old)
        for p in _old_foreign:
            _diag("install.keep_foreign old_dir=%r" % p)
        _remove_owned(_old_own)
        if not _old_foreign:
            try:
                os.rmdir(old)
            except OSError:
                pass
    _refresh_shell()
    return True, dst


def _do_install(dst):
    """安装(必要时提权), 返回 (ok, message)。"""
    dst = os.path.abspath(dst)
    if _probe_writable(dst):
        return install_to(dst)
    if _elevate_install(dst):
        try:
            _reg_set(_SETTINGS, "InstallPath", dst)
        except OSError:
            pass
        return True, dst
    return False, ("没有权限写入:\n%s\n\n请换一个目录, 例如 D:\\Program Files\\APK-INFO-VIEWER。"
                   % dst)


# ---------- 卸载 ----------
def _uninstall_registry(portable=False, keep_settings=False):
    """移除关联(把用户原来的默认程序还原回去)、右键菜单、控制面板项。

    keep_settings=True 用于"覆盖安装": 升级只清程序登记, 不碰用户的设置
    (主题配色 / 跟随系统 / 关联格式都记在 HKCU\\Software\\ApkSee 里)。
    """
    classes = r"Software\Classes"
    backup_key = _PORTABLE_BACKUPKEY if portable else _BACKUPKEY
    for pid in (PROGID, PROGID_DISPATCH, PROGID_BUNDLE):
        _reg_del_tree(r"%s\%s" % (classes, pid))
    for ext in _ALL_EXTS:
        sub = r"%s\%s" % (classes, ext)
        if not _reg_key_exists(sub):
            continue
        name = ext.lstrip(".")
        bak = _reg_get(backup_key, name)
        if not bak or bak.lower() in (PROGID.lower(), PROGID_DISPATCH.lower()) or \
                not _progid_alive(bak):
            bak = _original_progid(ext)            # 备份不可用就找本机现存的默认程序
        if bak:
            _reg_set(sub, "", bak)                 # 还原成本程序接管之前的那个
        elif _reg_get(sub) in (PROGID, PROGID_DISPATCH):
            # 没有能用的原程序: .apk 用空串盖住 HKLM 的失效默认值(让 Windows 询问),
            # 数字扩展名直接删值, 不留空键。
            if ext in _EXTS_APK:
                _reg_set(sub, "", "")
            else:
                _reg_del_value(sub, "")
        for pid in (PROGID, PROGID_DISPATCH, PROGID_BUNDLE):
            _reg_del_value(sub + r"\OpenWithProgids", pid)
        if (_reg_get(sub + r"\DefaultIcon") or "").lower().find("apk-info-viewer") >= 0:
            _reg_del_tree(sub + r"\DefaultIcon")
        _reg_prune_empty(sub + r"\OpenWithProgids")
        _reg_prune_empty(sub)
    _purge_assoc_toasts()
    for ext in _ALL_EXTS:
        _purge_explorer_ext(ext)
    if portable:
        _refresh_shell()
        return
    _reg_del_tree(r"%s\AppUserModelId\%s" % (classes, _AUMID))
    _reg_del_tree(_UNINST_KEY)
    if not keep_settings:
        _reg_del_tree(_SETTINGS)                   # 含 InstallPath 与备份
    _refresh_shell()


def _schedule_reboot_delete(paths):
    """把删不掉的文件/目录登记为"下次启动时删除"(系统级标准做法)。"""
    try:
        import ctypes
        for p in paths:
            if os.path.exists(p):
                ctypes.windll.kernel32.MoveFileExW(ctypes.c_wchar_p(p), None, 0x4)
    except Exception:
        pass


def _spawn_dir_removal(dst, files=(), dirs=(), rounds=12, delay=2):
    """等本进程退出后, 删掉这几个自己残留的文件/目录, 最后尝试删空目录。

    目录版运行时, 卸载器自己就加载着 _internal 里的 DLL, 这些文件在进程活着时
    无论如何删不掉, 必须等它退出 —— 所以只能交给外部进程。

    两处踩过的坑:
    1) 直接 Popen 出来的 cmd 属于本进程的作业/进程组, 父进程一退就被连带结束
       (日志里 "spawned 成功" 但文件一个没删, 就是这个原因)。交给 shell 启动的
       进程与我们的进程树无关, 能活下来 —— 所以走 ShellExecuteW。
    2) 别落地写 .bat。打包环境里那一步会莫名失败(日志 cleanup.bat_write_failed
       FileNotFoundError(2), 落盘文件 0 字节, 解释器里同样的代码却正常)。改成
       把命令串直接交给 cmd /c, 少一个会出错的环节。

    安全约束: files 只逐个 del(点名删), dirs 里的每个目录在调用前都已校验过
    "里面所有文件都在安装清单里", 所以对它们用 rmdir /s 是安全的;
    末尾的 rmdir 不带 /s —— 目录非空时只会失败, 不会误删。
    """
    dst = os.path.abspath(dst)
    files = [os.path.abspath(p) for p in files if p]
    dirs = [os.path.abspath(p) for p in dirs if p]

    def _pings(n):
        return "ping -n " + str(max(2, int(n))) + " 127.0.0.1 >nul"

    # head: 点名删残留文件; tail: 收拾自家目录, 最后再试一次"删空目录"
    head, tail = [], []
    if files:
        head.append('del /f /q ' + " ".join('"' + f + '"' for f in files) + ' >nul 2>nul')
    for d in dirs:
        tail.append('rmdir /s /q "' + d + '" >nul 2>nul')
    tail.append('rmdir "' + dst + '" >nul 2>nul')

    def _assemble(head_rounds):
        seq = [_pings(3)]
        for i in range(max(1, int(rounds))):
            if i:
                seq.append(_pings(delay))
            if i < head_rounds:                     # 头几轮连点名删一起重试
                seq.extend(head)
            seq.extend(tail)
        return " & ".join(seq)

    # cmd 命令行上限 8191, 留点余量。混合目录那种情况(既留着目录又要点名删里面
    # 二十来个被占用的 DLL)最容易把命令行撑爆, 所以逐级减少"点名删"的重试轮数,
    # 而不是一刀切把它砍掉 —— 砍掉就真的一个都删不掉了。
    cmd = ""
    for _hr in (4, 3, 2, 1):
        cmd = _assemble(_hr)
        if len(cmd) <= 6500:
            break
    else:
        _diag("cleanup.cmd_tight len=%d files=%d" % (len(cmd), len(files)))

    def _fire(command):
        try:
            # SW_HIDE(0) 不弹黑框; 由 shell 启动, 它的父进程是 explorer, 不是我们。
            # 第 5 个参数是指定工作目录 —— 必须给, 否则会继承 CWD(可能正是安装
            # 目录), 那条路径会一直被占着, rmdir 永远失败。
            r = ctypes.windll.shell32.ShellExecuteW(
                None, "open", "cmd.exe", '/c "' + command + '"',
                os.environ.get("TEMP") or os.environ.get("TMP") or "C:\\Windows\\Temp", 0)
            _diag("cleanup.shellexec r=%s len=%d" % (r, len(command)))
            return r > 32
        except Exception as e:
            _diag("cleanup.shellexec_error %r" % e)
            return False

    if len(cmd) <= 7500 and _fire(cmd):
        _diag("cleanup.ok dst=%r files=%d dirs=%d len=%d" % (dst, len(files), len(dirs), len(cmd)))
        time.sleep(0.6)                                 # 让它先跑起来再退出
        return True

    # 太长或 shell 启动失败: 把点名删拆成几批, 每批一条短命令, 最后一轮只删目录
    chunks = [files[i:i + 8] for i in range(0, len(files), 8)] or [[]]
    ok = False
    for ci, ch in enumerate(chunks):
        part = []
        if ch:
            part.append('del /f /q ' + " ".join('"' + f + '"' for f in ch) + ' >nul 2>nul')
        if ci == len(chunks) - 1:
            part.extend(tail * 1)
        part_cmd = " & ".join([_pings(3)] + part)
        if len(part_cmd) <= 7500 and _fire(part_cmd):
            ok = True
    if ok:
        _diag("cleanup.chunked parts=%d files=%d dirs=%d" % (len(chunks), len(files), len(dirs)))
        time.sleep(0.6)
        return True

    # 最后的退路: 直接 Popen 试一次(可能会被父进程退出连带杀掉, 但聊胜于无)
    try:
        p = subprocess.Popen('cmd.exe /c "' + _assemble(1) + '"', creationflags=0x08000000,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             cwd=os.environ.get("TEMP") or tempfile.gettempdir())
        _diag("cleanup.fallback_popen pid=%s" % getattr(p, "pid", "?"))
        try:
            p.wait(timeout=1.2)
        except subprocess.TimeoutExpired:
            pass
        return True
    except Exception as e:
        _diag("cleanup.popen_failed %r" % e)
        return False


# 卸载界面要先把"已完成"提示走完(那时进程还不能死), 所以把自删动作推迟到窗口关闭之后
_CLEANUP = {"dst": None, "files": [], "dirs": []}


def _defer_cleanup(dst, files=(), dirs=()):
    _CLEANUP["dst"] = dst
    _CLEANUP["files"] = [p for p in files if p]
    _CLEANUP["dirs"] = [p for p in dirs if p]


def _run_deferred_cleanup():
    dst = _CLEANUP.get("dst")
    files = list(_CLEANUP.get("files") or [])
    dirs = list(_CLEANUP.get("dirs") or [])
    if not dst:
        return
    _CLEANUP["dst"], _CLEANUP["files"], _CLEANUP["dirs"] = None, [], []
    if not _spawn_dir_removal(dst, files=files, dirs=dirs):
        _schedule_reboot_delete(files + dirs + [dst])


def uninstall_all(dst, silent=False, gui=False, on_file=None):
    """卸载: 按安装清单逐条删除, 再清快捷方式与注册表。返回 (ok, 说明)。

    安全约束: 只删清单里属于本程序的文件, 别人的文件一个不动。
    删完目录空 -> 连目录一起删; 还剩下别人的东西 -> 目录和它们原样保留。
    on_file(相对路径, 已删数, 总数) 用于界面滚动显示"正在删除 xxx"。
    """
    dst = os.path.abspath(dst or "")
    _diag("uninstall.enter dst=%r exists=%s gui=%s" % (dst, os.path.isdir(dst), gui))
    if not dst or not os.path.isdir(dst):
        _uninstall_registry()
        return True, "程序文件已不存在，已清理关联与卸载项。"

    # 1) 主程序还开着就先关掉(WP_CLOSE, 不行再 Terminate)
    if _app_in_use(dst):
        _diag("uninstall.close_running")
        if not _close_running_app(dst):
            return False, ("APK INFO VIEWER 正在运行，自动关闭没有成功。\n\n"
                           "请手动关掉它的窗口后再试。")

    # 2) 按清单逐条删
    meta, rels = _read_manifest(dst)
    if not rels:                                   # 旧版没有清单, 按白名单兜底
        own, _f = _partition_dir(dst)
        rels = [os.path.relpath(p, dst) for p in own]
    rels = ([r for r in rels if os.path.basename(r).lower() != MARK_NAME.lower()] +
            ([MARK_NAME] if any(os.path.basename(r).lower() == MARK_NAME.lower()
                                for r in rels) else []))

    here = os.path.normcase(os.path.abspath(sys.executable))
    total = len(rels)
    gone, failed, skipped = [], [], []
    for i, rel in enumerate(rels):
        p = os.path.join(dst, rel)
        if os.path.exists(p):
            if os.path.normcase(os.path.abspath(p)) == here:
                skipped.append(p)                  # 正在跑的卸载器自己, 关窗后再删
            else:
                try:
                    if os.path.isdir(p):
                        # ignore_errors=True: 能删的先删, 被占用的留下交给收尾阶段。
                        # 用 False 的话, 第一个被占用的文件就会让整个目录的删除
                        # 中途放弃, 目录里明明能删的几百个文件也一起留下了。
                        shutil.rmtree(p, ignore_errors=True)
                        (failed if os.path.exists(p) else gone).append(p)
                    else:
                        os.remove(p)
                        gone.append(p)
                except OSError:
                    failed.append(p)
        if on_file:
            on_file(rel, i + 1, total)

    # 3) 快捷方式(桌面 + 开始菜单)
    for key in ("shortcut_desktop", "shortcut_startmenu"):
        p = meta.get(key) or ""
        if p and os.path.isfile(p):
            try:
                os.remove(p)
                gone.append(p)
            except OSError:
                failed.append(p)
    if not meta:                                   # 清单丢了, 把标准位置也扫一遍
        for p in _shortcut_paths():
            if p and os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    # 4) 清单之外可能还有自家残片(旧版本遗留), 按白名单补一遍。
    #    这里只处理顶层文件: 目录一律留给第 5 步, 因为那边会先核对
    #    "目录里每个文件都在安装清单里"才敢整棵删 —— 万一用户往 _internal
    #    里放过东西, 在这儿整棵 rmtree 就误删了。
    for p in _partition_dir(dst)[0]:
        if os.path.isdir(p):
            continue
        if os.path.normcase(os.path.abspath(p)) == here:
            if p not in skipped:
                skipped.append(p)
            continue
        try:
            os.remove(p)
        except OSError:
            if p not in failed:
                failed.append(p)

    _uninstall_registry()
    _diag("uninstall.removed gone=%d failed=%r skipped=%r" % (len(gone), failed, skipped))

    # 5) 收尾: 空了删目录; 非空则区分"自己的(被进程占着)"和"别人的"
    try:
        left = os.listdir(dst)
    except OSError:
        left = []
    if not left:
        try:
            os.rmdir(dst)
        except OSError:
            pass
        return True, "已卸载。\n\n程序文件、桌面与开始菜单快捷方式、.apk 关联都已移除，安装目录也一并删除。"

    rels_set = {r.lower() for r in rels}
    strangers, ours_files, ours_dirs = [], [], []
    for n in left:
        p = os.path.join(dst, n)
        if not _is_own_rel(n):
            strangers.append(n)
        elif os.path.isdir(p):
            # 整个目录敢不敢一起删: 里面每个文件都得在清单里
            own_in, foreign_in = _split_tree(p, dst, rels_set)
            if rels_set and not foreign_in:
                ours_dirs.append(p)          # 整棵都是自家的, 交给 rmdir /s 一起收
            else:
                # 混了别人的东西 -> 目录留着, 但里面自家的文件仍点名删掉,
                # 免得留下二三十个被占用的 DLL 在别人的目录里当垃圾
                strangers.append(n)
                ours_files.extend(own_in)
                if foreign_in:
                    _diag("uninstall.dir_kept %r foreign=%d own=%d"
                          % (n, len(foreign_in), len(own_in)))
        else:
            ours_files.append(p)

    if ours_files or ours_dirs:
        _defer_cleanup(dst, files=ours_files, dirs=ours_dirs)

    if strangers:
        shown = "\n".join("  " + n for n in strangers[:8])
        more = "" if len(strangers) <= 8 else "\n  … 还有 %d 项" % (len(strangers) - 8)
        return True, ("已卸载。\n\n本程序的文件、快捷方式、.apk 关联都已移除。\n\n"
                      "安装目录里还有不属于本程序的内容，目录和它们都原样保留：\n\n"
                      "%s%s\n\n目录：%s" % (shown, more, dst))

    return True, ("已卸载。\n\n程序文件、快捷方式、.apk 关联都已移除。\n\n"
                  "安装目录里还剩几个正在被占用的文件（本卸载程序自身要等窗口关闭后才能退出），\n"
                  "关闭本窗口后会自动删除；万一没删掉，重启电脑即消失。\n\n"
                  "在目录清空之前，请不要运行里面的程序。\n\n目录：%s" % dst)


# ---------- 界面 ----------
def _center(win, w, h):
    """第一个窗口居中; 同时开多个就依次错开, 全关掉后再开回到正中间。

    用"当前桌面上已有几个本程序窗口"当偏移量, 不需要跨进程共享计数器:
    窗口关掉后枚举数量自然归零, 下次自然是居中位置。
    """
    try:
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        try:
            n = len(_app_windows())
        except Exception:
            n = 0
        step = n % 5
        x = max(0, (sw - w) // 2 + step * 28)
        y = max(0, (sh - h) // 2 + step * 24)
        x, y = min(x, max(0, sw - w)), min(y, max(0, sh - h))
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))
    except Exception:
        pass


def _ui_font():
    return ("Microsoft YaHei UI", 9)


def _set_icon(win):
    try:
        p = os.path.join(_res_base(), "assets", "app.ico")
        if os.path.isfile(p):
            win.iconbitmap(p)
    except Exception:
        pass


def _installer_ui():
    """安装界面。返回安装目录; 用户取消返回 None。"""
    root = tk.Tk()
    root.withdraw()                     # 布局/定位都做完再显示, 避免左上角闪现
    root.title("安装 %s %s" % (APP_NAME, APP_VER))
    root.resizable(False, False)
    _set_icon(root)
    _center(root, 580, 360)

    bg = "#f7f4ee"
    root.configure(bg=bg)
    pad = {"padx": 22}

    tk.Label(root, text=APP_NAME, bg=bg, fg="#2b2119",
             font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", pady=(18, 2), **pad)
    tk.Label(root, text="版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK"
             % APP_VER, bg=bg, fg="#7a6a56", font=_ui_font()).pack(anchor="w", **pad)

    tk.Label(root, text="安装位置（可直接修改路径，例如把 C 改成 D 就能装到别的盘）：",
             bg=bg, fg="#3a2f24", font=_ui_font()).pack(anchor="w", pady=(16, 6), **pad)

    row = tk.Frame(root, bg=bg)
    row.pack(fill="x", **pad)
    old_detected = _detected_old_install()
    var = tk.StringVar(value=old_detected or _default_install_dir())
    ent = tk.Entry(row, textvariable=var, font=("Consolas", 10), relief="solid", bd=1,
                   bg="#ffffff", fg="#241c14")
    ent.pack(side="left", fill="x", expand=True, ipady=5)

    def browse():
        from tkinter import filedialog
        cur = var.get().strip() or _default_install_dir()
        d = filedialog.askdirectory(parent=root, title="选择安装位置",
                                    initialdir=cur if os.path.isdir(cur) else "C:\\")
        if d:
            var.set(os.path.normpath(d))

    tk.Button(row, text="浏览…", command=browse, font=_ui_font(), relief="solid", bd=1,
              bg="#eee7db", activebackground="#e2d8c8", padx=10).pack(side="left", padx=(8, 0))

    real = tk.Label(root, text="", bg=bg, fg="#c4712b", font=_ui_font())
    real.pack(anchor="w", pady=(6, 0), **pad)

    def refresh_real(*_a):
        try:
            real.config(text="实际安装到：%s" % _resolve_dst(var.get()))
        except Exception:
            pass

    var.trace_add("write", refresh_real)
    refresh_real()

    if old_detected:
        tk.Label(root, text="已检测到旧版安装位置，已自动填入；直接点「安装」即可覆盖升级。"
                 "旧版文件会先按清单卸载，目录里其它文件不受影响。",
                 bg=bg, fg="#1f7a4d", font=("Microsoft YaHei UI", 8), wraplength=530,
                 justify="left").pack(anchor="w", pady=(2, 0), **pad)

    tk.Label(root, text="目录不存在会自动创建；覆盖安装只会替换本程序的文件，"
                        "目录里其它文件一概不碰。\n"
                        "同时创建桌面快捷方式与开始菜单程序项，"
                        "并登记 .apk（含 app.apk.1 等）的双击关联与右键菜单。",
             bg=bg, fg="#7a6a56", font=("Microsoft YaHei UI", 8), wraplength=530,
             justify="left").pack(anchor="w", pady=(8, 0), **pad)

    status = tk.Label(root, text="", bg=bg, fg="#c4712b", font=_ui_font())
    status.pack(anchor="w", pady=(8, 0), **pad)

    btns = tk.Frame(root, bg=bg)
    btns.pack(side="bottom", fill="x", pady=(0, 16), **pad)
    result = {"dir": None}

    def do_install():
        raw = os.path.expandvars(var.get().strip().strip('"'))
        if not raw:
            status.config(text="请填写安装位置")
            return
        if not os.path.isabs(raw):
            status.config(text="请填写完整路径，例如 D:\\Program Files")
            return
        dst = _resolve_dst(raw)
        go.config(state="disabled", text="正在安装…")
        status.config(text="正在写出文件、创建快捷方式并登记关联，请稍候…")
        root.update_idletasks()
        ok, msg = _do_install(dst)
        if ok:
            result["dir"] = dst
            status.config(text="安装完成")
            root.after(220, root.destroy)
        else:
            from tkinter import messagebox
            go.config(state="normal", text="安装")
            status.config(text="")
            messagebox.showerror("安装失败", msg, parent=root)

    quitb = tk.Button(btns, text="退出", command=root.destroy, font=_ui_font(), width=10,
                      relief="solid", bd=1, bg="#eee7db", activebackground="#e2d8c8")
    quitb.pack(side="right")
    go = tk.Button(btns, text="安装", command=do_install, font=("Microsoft YaHei UI", 9, "bold"),
                   width=12, relief="solid", bd=1, bg="#c4712b", fg="#ffffff",
                   activebackground="#a95d1e", activeforeground="#ffffff")
    go.pack(side="right", padx=(0, 8))

    ent.focus_set()
    ent.icursor("end")
    root.bind("<Return>", lambda e: do_install())
    root.deiconify()
    root.mainloop()
    try:
        root.destroy()
    except Exception:
        pass
    return result["dir"]


def _uninstaller_ui(dst):
    """卸载界面。删除过程逐条滚动显示, 让用户看得见删了什么。"""
    from tkinter import messagebox

    meta, rels = _read_manifest(dst)
    if not rels:
        _own, _f = _partition_dir(dst)
        rels = [os.path.relpath(p, dst) for p in _own]
    total = len(rels)

    root = tk.Tk()
    root.withdraw()                     # 布局/定位都做完再显示, 避免左上角闪现
    root.title("卸载 %s %s" % (APP_NAME, APP_VER))
    root.resizable(False, False)
    _set_icon(root)
    _center(root, 700, 440)
    bg = "#f7f4ee"
    root.configure(bg=bg)
    pad = {"padx": 22}

    tk.Label(root, text="卸载 %s" % APP_NAME, bg=bg, fg="#2b2119",
             font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", pady=(16, 4), **pad)
    tk.Label(root, text="安装位置：%s" % dst, bg=bg, fg="#3a2f24",
             font=_ui_font()).pack(anchor="w", **pad)
    tk.Label(root, text="将删除 %d 个属于本程序的文件；目录里其它文件一概不动。" % total,
             bg=bg, fg="#3a2f24", font=_ui_font()).pack(anchor="w", pady=(8, 4), **pad)

    box = tk.Text(root, height=11, font=("Consolas", 9), relief="solid", bd=1,
                  bg="#ffffff", fg="#3a2f24", wrap="none")
    box.pack(fill="both", expand=True, **pad)
    box.insert("1.0", "点「卸载」开始。")
    box.configure(state="disabled")

    tk.Label(root, text="同时移除桌面与开始菜单的快捷方式、解除 .apk 关联"
                        "（你原来的默认打开方式会还原）。",
             bg=bg, fg="#7a6a56", font=("Microsoft YaHei UI", 8)).pack(anchor="w", **pad, pady=(6, 0))

    status = tk.Label(root, text="", bg=bg, fg="#c4712b", font=_ui_font())
    status.pack(anchor="w", **pad, pady=(4, 0))
    btns = tk.Frame(root, bg=bg)
    btns.pack(side="bottom", fill="x", **pad, pady=(0, 14))
    done = {"ok": False}
    buf = []

    def flush():
        if not buf:
            return
        box.configure(state="normal")
        box.insert("end", "\n".join(buf) + "\n")
        box.see("end")
        box.configure(state="disabled")
        del buf[:]
        root.update_idletasks()          # 先让界面真的画出来, 再往下走
        time.sleep(0.010)                # 轻微节流, 滚动才看得清

    def on_file(rel, i, tot):
        buf.append("%4d/%d  %s" % (i, tot, rel))
        if len(buf) >= 8 or i >= tot:
            flush()
        if i % 40 == 0:
            status.config(text="正在删除… %d / %d" % (i, tot))

    def do_uninstall():
        # 主程序开着: 问一句, 同意就关掉再卸
        if _app_in_use(dst):
            if not messagebox.askyesno("APK INFO VIEWER 正在运行",
                                       "APK INFO VIEWER 正在运行，是否关闭后卸载？",
                                       parent=root):
                return
            status.config(text="正在关闭 APK INFO VIEWER…")
            root.update_idletasks()
        go.config(state="disabled")
        quitb.config(state="disabled")
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.configure(state="disabled")
        status.config(text="正在卸载…")
        root.update_idletasks()

        ok, msg = uninstall_all(dst, silent=True, gui=True, on_file=on_file)
        flush()
        done["ok"] = ok
        if ok:
            status.config(text="已卸载")
            messagebox.showinfo("卸载完成", msg, parent=root)
            root.destroy()
        else:
            go.config(state="normal")
            quitb.config(state="normal")
            status.config(text="")
            messagebox.showerror("未卸载", msg, parent=root)

    quitb = tk.Button(btns, text="取消", command=root.destroy, font=_ui_font(), width=10,
                      relief="solid", bd=1, bg="#eee7db", activebackground="#e2d8c8")
    quitb.pack(side="right")
    go = tk.Button(btns, text="卸载", command=do_uninstall, font=("Microsoft YaHei UI", 9, "bold"),
                   width=12, relief="solid", bd=1, bg="#c4712b", fg="#ffffff",
                   activebackground="#a95d1e", activeforeground="#ffffff")
    go.pack(side="right", padx=(0, 8))
    root.deiconify()
    root.mainloop()
    try:
        root.destroy()
    except Exception:
        pass
    # 窗口已关、提示也已确认, 这时才安排自删 —— 本进程马上就要退出, 短等待才对得上
    _run_deferred_cleanup()
    return done["ok"]


def _arg_value(argv, key):
    for i, a in enumerate(argv):
        if a == key and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(key + "="):
            return a.split("=", 1)[1]
    return None


def main():
    _set_dpi_aware()
    ApkViewer().mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    # 必须在创建任何 Tk 窗口之前声明 DPI 感知, 否则整张窗口会被系统拉伸、字发虚
    _set_dpi_aware()
    argv = sys.argv[1:]
    flags = [a for a in argv if a.startswith("-")]
    pos = [a for a in argv if not a.startswith("-")]
    exe_name = os.path.basename(os.path.abspath(sys.executable)).lower()

    # --- 右键菜单「一键改名」 ---
    # 注册表命令: "<exe>" --rename "%1"; 成功静默(资源管理器里文件名会直接变),
    # 失败才弹提示, 免得右键点一下老弹窗很烦。
    if "--rename" in flags:
        ok, msg = rename_by_app_cli(_arg_value(argv, "--rename"))
        if not ok:
            try:
                messagebox.showerror("一键改名失败", msg)
            except Exception:
                pass
        sys.exit(0 if ok else 1)

    # --- 绿色版注册表脚本调用: "<exe>" --register-assoc / --unregister-assoc ---
    # 两个 bat 只做薄封装, 真正的注册逻辑跟安装版共用一份, 不会出现两套规则。
    if "--register-assoc" in flags or "--unregister-assoc" in flags:
        try:
            if "--register-assoc" in flags:
                _write_assoc(os.path.dirname(os.path.abspath(sys.executable)), portable=True)
            else:
                _uninstall_registry(portable=True)
            sys.exit(0)
        except Exception as e:
            try:
                messagebox.showerror("文件关联设置失败", str(e))
            except Exception:
                pass
            sys.exit(1)

    # --- 数字扩展名的智能分发 ---
    # Windows 只按最后一段扩展名(.1/.2/...)关联, 没法直接注册 .apk.1 这种复合键。
    # 所以这里二次确认: 名字像 APK 且内容确实是 ZIP 才打开查看器;
    # .prt.1 / .stp.1 之类原样转给原来的默认程序。
    if _DISPATCH in flags or _DISPATCH_RENAME in flags:
        key = _DISPATCH_RENAME if _DISPATCH_RENAME in flags else _DISPATCH
        target = _arg_value(argv, key)
        if not target or not os.path.isfile(target):
            sys.exit(1)
        if not _is_dispatchable_apk(target):
            _forward_to_original(target)
            sys.exit(0)
        if key == _DISPATCH_RENAME:
            ok, msg = rename_by_app_cli(target)
            if not ok:
                try:
                    messagebox.showerror("一键改名失败", msg)
                except Exception:
                    pass
            sys.exit(0 if ok else 1)
        pos = [target]

    # --- 卸载 ---
    if "--uninstall" in flags or exe_name == UNINST_NAME:
        try:
            # 双击卸载时本进程的工作目录就是安装目录, 会让那个目录一直"正在使用"删不掉
            os.chdir(tempfile.gettempdir())
        except OSError:
            pass
        dst = _install_dir() or _reg_get(_SETTINGS, "InstallPath") or \
            os.path.dirname(os.path.abspath(sys.executable))
        if "--silent" in flags:
            ok, _msg = uninstall_all(dst, silent=True)
            _run_deferred_cleanup()
            sys.exit(0 if ok else 1)
        _uninstaller_ui(dst)
        sys.exit(0)

    dst = _arg_value(argv, "--install-to")

    # 双击 Setup.exe 永远走安装界面; 已装过则由 install_to() 先精确卸旧版再装新版。
    # 不再有"检测到已安装就直接拉起旧程序"的分支。

    # --- 安装 / 正常运行 ---
    # 绿色版(_is_portable)跳过安装流程, 直接进查看器。
    # 带 --install-to 的静默安装要先于"已安装"判断: 以前这两句写在一个条件里,
    # 机器上已经装过时 --install-to 被整个忽略、直接弹出查看器, 打补丁脚本会以为装成功了。
    # 用目录布局判"这是不是安装包"(单 exe 包解自身到临时目录), 不再看 exe 文件名:
    # 安装包被改名成 APK-INFO-VIEWER.exe 不该失灵, 已装好的程序被改名也不该被当成安装包。
    if _frozen() and not _is_portable() and dst and _is_setup_package():
        ok, msg = install_to(_resolve_dst(dst))
        sys.exit(0 if ok else 1)
    if _frozen() and not _is_portable() and not _install_dir():
        dst = _installer_ui()
        if not dst:
            sys.exit(0)
        subprocess.Popen([os.path.join(dst, APP_EXE_NAME)] + pos)
        sys.exit(0)

    path = pos[0] if pos and os.path.isfile(pos[0]) else None
    # 绿色版不和已安装版共用单实例索引, 否则会用绿色版打开却跳到装好的那个窗口
    if path and not _is_portable() and try_activate_existing(path):
        time.sleep(0.5)
        sys.exit(0)
    v = ApkViewer(path)
    v.mainloop()



