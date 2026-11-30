# =====================================================================
#  安装 / 卸载
#  ---------------------------------------------------------------------
#  打包成 --onefile 后是一个独立 exe, 自带安装器:
#    * 双击(带不带 .apk 都行) -> 弹出安装界面, 安装路径可改, 默认 D:\Program Files\APK-INFO-VIEWER
#    * 安装目录里有 uninstall.exe, 双击即可卸载
#    * 同时在「控制面板 -> 程序和功能」登记卸载项
#  没有"绿色模式": 没装就装, 装了就正常看文件。
# =====================================================================
APP_NAME     = "APK INFO VIEWER"
APP_VER      = "1.9.7"
PUBLISHER    = "APK INFO VIEWER"
PROGID       = "ApkSee.apk"
_MENU_NAME   = "查看 APK 信息 (APK Info Viewer)"
_AUMID       = "ApkSee.ApkInfoViewer.v2"
_EXTS        = [".apk"] + [".%d" % i for i in range(1, 10)]
_SETTINGS    = r"Software\ApkSee"
_BACKUPKEY   = r"Software\ApkSee\backup"
_UNINST_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\APK-INFO-VIEWER"
APP_EXE_NAME = "APK-INFO-VIEWER.exe"
UNINST_NAME  = "uninstall.exe"
MARK_NAME    = "install.info"


def _frozen():
    return bool(getattr(sys, "frozen", False))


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
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass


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


def _default_install_dir():
    """默认 D:\\Program Files\\APK-INFO-VIEWER; 本机没有 D 盘就顺延, 只有 C 盘时用 C。"""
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


def _write_assoc(dst):
    """登记 .apk / .1-.9 关联 + 右键菜单 + 控制面板卸载项, 全部写 HKCU。"""
    app_exe = os.path.join(dst, APP_EXE_NAME)
    uninst = os.path.join(dst, UNINST_NAME)
    icon = '"%s",0' % app_exe
    open_cmd = '"%s" "%%1"' % app_exe
    classes = r"Software\Classes"
    _reg_set(r"%s\%s" % (classes, PROGID), "", APP_NAME)
    _reg_set(r"%s\%s\DefaultIcon" % (classes, PROGID), "", icon)
    _reg_set(r"%s\%s\shell\open" % (classes, PROGID), "", _MENU_NAME)
    _reg_set(r"%s\%s\shell\open\command" % (classes, PROGID), "", open_cmd)
    _reg_del_tree(r"%s\%s\shell\ViewInfo" % (classes, PROGID))     # 旧版留下的重复动词
    _reg_del_tree(r"%s\.apk\shell\ApkSee" % classes)
    for ext in _EXTS:
        sub = r"%s\%s" % (classes, ext)
        cur = _reg_get(sub)
        if cur and cur != PROGID:                                  # 覆盖前记下用户原来的默认程序
            name = ext.lstrip(".")
            if _reg_get(_BACKUPKEY, name) is None:
                _reg_set(_BACKUPKEY, name, cur)
        _reg_set(sub, "", PROGID)
        _reg_set(sub + r"\DefaultIcon", "", icon)
        _reg_set(sub + r"\OpenWithProgids", PROGID, "")
    for i in range(1, 10):                                         # 早期版本留下的双扩展名键
        _reg_del_tree(r"%s\.apk.%d" % (classes, i))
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
        total = sum(os.path.getsize(os.path.join(dst, n)) for n in os.listdir(dst)
                    if os.path.isfile(os.path.join(dst, n)))
        _reg_set_dword(_UNINST_KEY, "EstimatedSize", max(1, total // 1024))
    except OSError:
        pass


def install_to(dst):
    """复制自身到 dst 并登记, 返回 (ok, 说明)。不处理提权, 由 _do_install 负责。"""
    dst = os.path.abspath(dst)
    src = os.path.abspath(sys.executable)
    app_exe = os.path.join(dst, APP_EXE_NAME)
    uninst = os.path.join(dst, UNINST_NAME)
    if not _probe_writable(dst):
        return False, "ELEVATE"
    # 升级安装: 清掉目标目录里的旧文件(正在运行的那个 exe 覆盖不了, 会单独报错)
    for name in os.listdir(dst):
        p = os.path.join(dst, name)
        if os.path.normcase(p) in (os.path.normcase(app_exe), os.path.normcase(uninst)):
            continue
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except OSError:
            pass
    try:
        if os.path.normcase(src) != os.path.normcase(app_exe):
            shutil.copy2(src, app_exe)
    except PermissionError:
        return False, "安装目录里的旧版本正在运行。\n请先关闭 APK INFO VIEWER 的窗口, 再重新安装。"
    except OSError as e:
        return False, "复制主程序失败:\n%s" % e
    # 卸载程序: 优先硬链接(同一份文件, 不额外占空间), 不支持再复制
    try:
        if os.path.exists(uninst):
            os.remove(uninst)
        try:
            os.link(app_exe, uninst)
        except OSError:
            shutil.copy2(app_exe, uninst)
    except OSError as e:
        return False, "创建卸载程序失败:\n%s" % e
    try:
        with io.open(os.path.join(dst, MARK_NAME), "w", encoding="utf-8") as f:
            f.write("path=%s\nversion=%s\ninstall_date=%s\n"
                    % (dst, APP_VER, time.strftime("%Y-%m-%d %H:%M:%S")))
    except OSError:
        pass
    old = _reg_get(_SETTINGS, "InstallPath")
    try:
        _write_assoc(dst)
    except OSError as e:
        return False, "写注册表失败:\n%s" % e
    _reg_set(_SETTINGS, "InstallPath", dst)
    # 换目录安装时把旧目录清掉, 避免两份并存
    if old and os.path.normcase(old) != os.path.normcase(dst) and os.path.isdir(old):
        shutil.rmtree(old, ignore_errors=True)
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
def _uninstall_registry():
    """移除关联(把用户原来的默认程序还原回去)、右键菜单、控制面板项。"""
    classes = r"Software\Classes"
    _reg_del_tree(r"%s\%s" % (classes, PROGID))
    for ext in _EXTS:
        sub = r"%s\%s" % (classes, ext)
        if not _reg_key_exists(sub):
            continue
        name = ext.lstrip(".")
        bak = _reg_get(_BACKUPKEY, name)
        if bak:
            _reg_set(sub, "", bak)                 # 还原成本程序接管之前的那个
        elif _reg_get(sub) == PROGID:
            _reg_del_value(sub, "")
        _reg_del_value(sub + r"\OpenWithProgids", PROGID)
        if (_reg_get(sub + r"\DefaultIcon") or "").lower().find("apk-info-viewer") >= 0:
            _reg_del_tree(sub + r"\DefaultIcon")
    _reg_del_tree(r"%s\AppUserModelId\%s" % (classes, _AUMID))
    _reg_del_tree(_UNINST_KEY)
    _reg_del_tree(_SETTINGS)                       # 含 InstallPath 与备份
    _refresh_shell()


def _wait_pid(pid, timeout=30):
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))   # SYNCHRONIZE
        if h:
            ctypes.windll.kernel32.WaitForSingleObject(h, int(timeout * 1000))
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        time.sleep(1.0)


def _del_self_later(path):
    try:
        import ctypes
        ctypes.windll.kernel32.MoveFileExW(ctypes.c_wchar_p(path), None, 0x4)  # DELAY_UNTIL_REBOOT
    except Exception:
        pass


def _app_in_use(dst):
    exe = os.path.join(dst, APP_EXE_NAME)
    if not os.path.isfile(exe):
        return False
    tmp = exe + ".chk"
    try:
        os.rename(exe, tmp)
        os.rename(tmp, exe)
        return False
    except OSError:
        return True


def uninstall_all(dst, silent=False):
    """卸载: 清注册表 + 删除目录。返回 (ok, 说明)。

    从安装目录里运行时(双击 uninstall.exe), 自己这个文件被锁着删不掉,
    所以先复制一份到 %TEMP%, 由它等本进程退出后再删整个目录。
    """
    dst = os.path.abspath(dst or "")
    if not dst or not os.path.isdir(dst):
        _uninstall_registry()
        return True, "程序文件已不存在, 已清理注册表"
    _uninstall_registry()
    if _app_in_use(dst):
        return False, "APK INFO VIEWER 正在运行。\n请先关闭它的窗口, 再卸载。"
    here = os.path.dirname(os.path.abspath(sys.executable))
    if os.path.normcase(here) != os.path.normcase(dst):
        # 已经是 %TEMP% 里的副本, 直接删
        ok = False
        for _ in range(20):
            shutil.rmtree(dst, ignore_errors=True)
            if not os.path.exists(dst):
                ok = True
                break
            time.sleep(0.4)
        _del_self_later(os.path.abspath(sys.executable))
        return ok, ("已卸载" if ok else "部分文件被占用, 请重启后再删除目录")
    # 从安装目录运行: 交给临时副本
    tmp = os.path.join(tempfile.gettempdir(), "apksee_uninst_%d.exe" % os.getpid())
    try:
        shutil.copy2(sys.executable, tmp)
    except OSError as e:
        return False, "无法创建临时卸载程序:\n%s" % e
    args = [tmp, "--uninstall-run", dst, "--wait-pid", str(os.getpid())]
    try:
        subprocess.Popen(args)
    except OSError as e:
        return False, "无法启动卸载进程:\n%s" % e
    return True, "正在卸载…"


# ---------- 界面 ----------
def _center(win, w, h):
    try:
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        win.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 3)))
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
    root.title("安装 %s %s" % (APP_NAME, APP_VER))
    root.resizable(False, False)
    _set_icon(root)
    _center(root, 580, 268)

    bg = "#f7f4ee"
    root.configure(bg=bg)
    pad = {"padx": 22}

    tk.Label(root, text=APP_NAME, bg=bg, fg="#2b2119",
             font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", pady=(18, 2), **pad)
    tk.Label(root, text="版本 %s    ·    只读查看 APK 的签名 / 权限 / 加固信息，不安装也不运行 APK"
             % APP_VER, bg=bg, fg="#7a6a56", font=_ui_font()).pack(anchor="w", **pad)

    tk.Label(root, text="安装位置（可直接修改，例如把 C 改成 D 就能装到别的盘）：",
             bg=bg, fg="#3a2f24", font=_ui_font()).pack(anchor="w", pady=(16, 6), **pad)

    row = tk.Frame(root, bg=bg)
    row.pack(fill="x", **pad)
    var = tk.StringVar(value=_default_install_dir())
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

    tk.Label(root, text="安装后会登记 .apk（含 app.apk.1 等）的双击关联与右键菜单；"
                        "卸载可在「控制面板 → 程序和功能」或安装目录的 uninstall.exe 里完成。",
             bg=bg, fg="#7a6a56", font=("Microsoft YaHei UI", 8), wraplength=530,
             justify="left").pack(anchor="w", pady=(10, 0), **pad)

    status = tk.Label(root, text="", bg=bg, fg="#c4712b", font=_ui_font())
    status.pack(anchor="w", pady=(8, 0), **pad)

    btns = tk.Frame(root, bg=bg)
    btns.pack(side="bottom", fill="x", pady=(0, 16), **pad)
    result = {"dir": None}

    def do_install():
        dst = var.get().strip().strip('"')
        dst = os.path.expandvars(dst)
        if not dst:
            status.config(text="请填写安装位置")
            return
        if not os.path.isabs(dst):
            status.config(text="请填写完整路径，例如 D:\\Program Files\\APK-INFO-VIEWER")
            return
        dst = os.path.normpath(dst)
        if os.path.isdir(dst) and os.listdir(dst) and \
                os.path.normcase(dst) != os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))):
            from tkinter import messagebox
            if not messagebox.askyesno("确认",
                                       "该目录不是空的：\n%s\n\n继续安装会删除其中的文件，确定吗？" % dst,
                                       parent=root):
                return
        go.config(state="disabled", text="正在安装…")
        status.config(text="正在复制文件并登记关联，请稍候…")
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
    root.mainloop()
    try:
        root.destroy()
    except Exception:
        pass
    return result["dir"]


def _uninstaller_ui(dst):
    """卸载界面。返回 True 表示已开始卸载。"""
    from tkinter import messagebox
    root = tk.Tk()
    root.title("卸载 %s" % APP_NAME)
    root.resizable(False, False)
    _set_icon(root)
    _center(root, 520, 210)
    bg = "#f7f4ee"
    root.configure(bg=bg)
    tk.Label(root, text="卸载 %s" % APP_NAME, bg=bg, fg="#2b2119",
             font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", padx=22, pady=(18, 4))
    tk.Label(root, text="安装位置：%s" % dst, bg=bg, fg="#3a2f24",
             font=_ui_font()).pack(anchor="w", padx=22)
    tk.Label(root, text="将删除程序文件与 .apk 关联（你原来的默认打开方式会还原）。",
             bg=bg, fg="#7a6a56", font=_ui_font()).pack(anchor="w", padx=22, pady=(8, 0))
    status = tk.Label(root, text="", bg=bg, fg="#c4712b", font=_ui_font())
    status.pack(anchor="w", padx=22, pady=(10, 0))
    btns = tk.Frame(root, bg=bg)
    btns.pack(side="bottom", fill="x", padx=22, pady=(0, 16))
    done = {"ok": False}

    def do_uninstall():
        go.config(state="disabled")
        status.config(text="正在卸载，请稍候…")
        root.update_idletasks()
        ok, msg = uninstall_all(dst, silent=True)
        done["ok"] = ok
        if ok:
            status.config(text="已卸载")
            root.after(150, root.destroy)
        else:
            go.config(state="normal")
            status.config(text="")
            messagebox.showerror("卸载失败", msg, parent=root)

    quitb = tk.Button(btns, text="取消", command=root.destroy, font=_ui_font(), width=10,
                      relief="solid", bd=1, bg="#eee7db", activebackground="#e2d8c8")
    quitb.pack(side="right")
    go = tk.Button(btns, text="卸载", command=do_uninstall, font=("Microsoft YaHei UI", 9, "bold"),
                   width=12, relief="solid", bd=1, bg="#c4712b", fg="#ffffff",
                   activebackground="#a95d1e", activeforeground="#ffffff")
    go.pack(side="right", padx=(0, 8))
    root.mainloop()
    try:
        root.destroy()
    except Exception:
        pass
    return done["ok"]


def _arg_value(argv, key):
    for i, a in enumerate(argv):
        if a == key and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(key + "="):
            return a.split("=", 1)[1]
    return None


def main():
    ApkViewer().mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    argv = sys.argv[1:]
    flags = [a for a in argv if a.startswith("-")]
    pos = [a for a in argv if not a.startswith("-")]
    exe_name = os.path.basename(os.path.abspath(sys.executable)).lower()

    # --- 卸载进程(由 uninstall.exe 派生出的临时副本) ---
    if "--uninstall-run" in flags:
        _wait_pid(int(_arg_value(argv, "--wait-pid") or 0))
        uninstall_all(_arg_value(argv, "--uninstall-run") or "", silent=True)
        _del_self_later(os.path.abspath(sys.executable))
        sys.exit(0)

    # --- 卸载 ---
    if "--uninstall" in flags or exe_name == UNINST_NAME:
        dst = _install_dir() or _reg_get(_SETTINGS, "InstallPath") or \
            os.path.dirname(os.path.abspath(sys.executable))
        if "--silent" in flags:
            ok, _msg = uninstall_all(dst, silent=True)
            sys.exit(0 if ok else 1)
        _uninstaller_ui(dst)
        sys.exit(0)

    dst = _arg_value(argv, "--install-to")

    # --- 安装 / 正常运行 ---
    if _frozen() and not _install_dir():
        if dst:                                       # 脚本或提权子进程的静默安装
            ok, msg = install_to(dst)
            sys.exit(0 if ok else 1)
        dst = _installer_ui()
        if not dst:
            sys.exit(0)
        subprocess.Popen([os.path.join(dst, APP_EXE_NAME)] + pos)
        sys.exit(0)

    path = pos[0] if pos and os.path.isfile(pos[0]) else None
    if path and try_activate_existing(path):
        time.sleep(0.5)
        sys.exit(0)
    v = ApkViewer(path)
    v.mainloop()
