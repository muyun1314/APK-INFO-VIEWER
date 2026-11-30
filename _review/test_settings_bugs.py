# -*- coding: utf-8 -*-
"""2.0.4 bug 修复验证: 设置窗口定位/单例/即时生效, 不碰真实注册表。"""
import importlib.machinery
import importlib.util
import multiprocessing
import sys
import tkinter as tk

multiprocessing.freeze_support()

ENTRY = r"F:\WorkSpace\apksee\ApkSee\apksee.pyw"
loader = importlib.machinery.SourceFileLoader("apksee_bug_mod", ENTRY)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

fail = []


def check(label, got, want):
    if got != want:
        fail.append("%s: got=%r want=%r" % (label, got, want))


def main():
    prefs = {"FollowSystem": "0", "Theme": "blue", "AssocMode": m.ASSOC_WITH_NUM}
    m._pref_get = lambda name, default=None: prefs.get(name, default)
    m._pref_set = lambda name, value: prefs.__setitem__(name, str(value))
    m.detect_system_theme = lambda: "dark"
    assoc_calls = []
    m._apply_assoc_setting = lambda mode: assoc_calls.append(mode) or True
    m._refresh_shell = lambda: None

    app = m.ApkViewer(theme="blue")
    app.attributes("-topmost", True)
    app.lift()
    steps = []


    def walk(w):
        out = [w]
        for c in w.winfo_children():
            out.extend(walk(c))
        return out


    def find_text(parent, text):
        for w in walk(parent):
            try:
                if str(w.cget("text")) == text:
                    return w
            except tk.TclError:
                pass
        return None


    def dialogs():
        return [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]


    def check_dialog():
        ds = dialogs()
        check("one settings dialog", len(ds), 1)
        if not ds:
            return None
        d = ds[0]
        check("dialog has geometry", d.geometry() not in ("1x1+0+0", ""), True)
        # 不能贴在屏幕左上角
        rx, ry = d.winfo_rootx(), d.winfo_rooty()
        check("not top-left", rx > 0 and ry > 0, True)
        # 应在主窗口范围内居中附近
        check("near parent center", abs((rx + d.winfo_width() // 2) -
                                        (app.winfo_rootx() + app.winfo_width() // 2)) < 30, True)
        return d


    def stage1():
        d = check_dialog()
        if d is None:
            app.destroy()
            return
        check("marker set", m._settings_window_hwnd() != 0, True)
        # 再点一次设置: 不应再弹一个
        app._open_settings()
        app.after(200, stage2)


    def stage2():
        check_dialog()
        # 关联格式: 点一下立即生效
        rb = find_text(dialogs()[0], "只关联 .apk（最保守）")
        check("assoc radio exists", rb is not None, True)
        if rb:
            rb.invoke()
        check("assoc applied immediately", assoc_calls[-1:] , [m.ASSOC_APK_ONLY])
        check("assoc pref saved", prefs["AssocMode"], m.ASSOC_APK_ONLY)
        app.after(200, stage3)


    def stage3():
        # 跟随系统: 点一下立即生效并重建对话框
        cb = find_text(dialogs()[0], "跟随 Windows 系统自动切换深色 / 浅色")
        check("follow checkbox exists", cb is not None, True)
        if cb:
            cb.invoke()
        app.after(500, stage4)


    def stage4():
        d = check_dialog()
        if d is None:
            app.destroy()
            return
        check("follow on", prefs["FollowSystem"], "1")
        check("system theme applied", m.CUR_THEME, "dark")
        # 主题颜色: 点琥珀橙, 立即生效并重建对话框
        rb = None
        for w in walk(dialogs()[0]):
            if isinstance(w, tk.Radiobutton):
                children = w.master.winfo_children()
                if any(str(c.cget("text")) == "琥珀暖橙" for c in children if hasattr(c, "cget")):
                    rb = w
                    break
        check("theme radio exists", rb is not None, True)
        if rb:
            rb.invoke()
        app.after(800, stage5)


    def stage5():
        d = check_dialog()
        if d is None:
            app.destroy()
            return
        check("theme applied", m.CUR_THEME, "amber")
        check("theme pref saved (dark mode)", prefs.get("ThemeDark"), "amber")
        # 跟随系统勾选可以取消: 再点一次应关闭
        cb = find_text(dialogs()[0], "跟随 Windows 系统自动切换深色 / 浅色")
        if cb:
            cb.invoke()
            check("follow can be unchecked", prefs["FollowSystem"], "0")
            cb.invoke()
            check("follow can be re-checked", prefs["FollowSystem"], "1")
        # 高度自适应: 不应是写死的 760
        check("height adaptive", d.winfo_height() < 1000, True)
        app._close_settings(dialogs()[0])
        app.after(100, app.destroy)


    app.after(100, app._open_settings)
    app.after(350, stage1)
    app.mainloop()

    if fail:
        print("FAILED %d:" % len(fail))
        for x in fail:
            print("  - " + x)
        sys.exit(1)
    print("OK: settings bugfix tests passed")

if __name__ == "__main__":
    main()
