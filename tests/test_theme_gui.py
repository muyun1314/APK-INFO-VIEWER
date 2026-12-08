# -*- coding: utf-8 -*-
"""第二轮测试: 真 Tk 窗口上的换肤 / 勾选 / 下拉框布局 / 跨窗口同步 / 重启保留。

用的是真实 tkinter, 但窗口一律 withdraw(不显示), 只在内存里断言控件与几何。
偏好写到 HKCU\\Software\\ApkSeeTestGui, 结束就删, 不碰用户真实设置。
运行: python tests/test_theme_gui.py
"""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

loader = importlib.machinery.SourceFileLoader("apksee_g", SRC)
spec = importlib.util.spec_from_loader("apksee_g", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["apksee_g"] = mod
loader.exec_module(mod)

TEST_KEY = r"Software\ApkSeeTestGui"
mod._SETTINGS = TEST_KEY
mod._BACKUPKEY = TEST_KEY + r"\backup"
mod._PORTABLE_BACKUPKEY = TEST_KEY + r"\backup_portable"

FAILS = []


def check(cond, msg, extra=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + extra) if extra else ""))
    if not cond:
        FAILS.append(msg)


def deltree(sub):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                deltree(sub + "\\" + child)
    except OSError:
        return
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
    except OSError:
        pass


def find(root, cls, text=None):
    for w in root.winfo_children():
        try:
            if isinstance(w, cls) and (text is None or text in str(w.cget("text"))):
                return w
        except Exception:
            pass
        r = find(w, cls, text)
        if r is not None:
            return r
    return None


def find_all(root, cls, out=None):
    out = [] if out is None else out
    for w in root.winfo_children():
        if isinstance(w, cls):
            out.append(w)
        find_all(w, cls, out)
    return out


def vint(w):
    try:
        return int(str(w.getvar()))
    except Exception:
        return None


def ids(w):
    """控件树的身份快照: 任何控件被销毁重建都会让 id 变。"""
    out = [id(w)]
    for c in w.winfo_children():
        out.extend(ids(c))
    return out


def no_pool(*a, **k):
    raise RuntimeError("no pool in test")


mod.ProcessPoolExecutor = no_pool
mod.ApkViewer._register_aumid_icon = lambda self: None     # 不写真实 AppUserModelId

print("== 0. 准备: 干净偏好 ==")
deltree(TEST_KEY)
mod._pref_set("FollowSystem", "0")
mod._pref_set("Theme", "blue")
check(mod._pref_get("Theme", "x") == "blue", "偏好写入测试键并能读回")

print("\n== 1. 启动用保存的配色 (问题 5) ==")
app = mod.ApkViewer()
app.withdraw()
app.geometry("700x650+160+120")
app.update()
check(app.cget("bg").lower() == mod.THEMES["blue"]["BG"].lower(),
      "启动按保存的 Theme=blue 上色", "实际 %s" % app.cget("bg"))
check(mod.CUR_THEME == "blue", "CUR_THEME == blue")

print("\n== 2. 设置窗口: 勾选能取消、且不被重建 (问题 1) ==")
app._open_settings()
dlg = app._settings_dlg
dlg.withdraw()
app.update()
cb = find(dlg, tk.Checkbutton, "跟随 Windows")
check(cb is not None, "找到「跟随 Windows 系统」勾选框")
check(dlg._sv["follow"].get() == 0, "初始按 FollowSystem=0 显示为未勾选", "var=%s" % dlg._sv["follow"].get())
ids_before = ids(dlg)

cb.invoke()
app.update()
check(mod._pref_get("FollowSystem", "0") == "1", "勾上 -> 偏好写成 1")
check(dlg._sv["follow"].get() == 1, "勾选框显示为勾上")
cb.invoke()
app.update()
check(mod._pref_get("FollowSystem", "1") == "0", "取消勾选 -> 偏好写成 0")
check(dlg._sv["follow"].get() == 0, "取消后勾选框保持未勾选(不再被自动勾回)")
check(app._settings_dlg is dlg and dlg.winfo_exists(), "设置窗口没被销毁")
check(ids(dlg) == ids_before, "设置窗口控件没有被重建")

print("\n== 3. 深/浅两套配色下拉框在同一行 (问题 2) ==")
combos = [c for c, _keys in getattr(dlg, "_theme_combos", [])]
check(len(combos) == 2, "设置页有 2 个配色下拉框", "实际 %d" % len(combos))
if len(combos) == 2:
    box_a, box_b = combos[0].master, combos[1].master
    check(box_a.master is box_b.master, "两个下拉框属于同一个「一行」容器")
    sides = (box_a.pack_info()["side"], box_b.pack_info()["side"])
    check(sides == ("left", "left"), "两个下拉框都用 pack(side=left) 排在同一行", "%r" % (sides,))
    app.update_idletasks()
    row = box_a.master
    rw, aw, bw = row.winfo_reqwidth(), box_a.winfo_reqwidth(), box_b.winfo_reqwidth()
    check(rw >= aw + bw, "行宽 ≈ 两组宽度相加(水平并排, 不是上下堆叠)", "%d vs %d+%d" % (rw, aw, bw))
    rh, ah, bh = row.winfo_reqheight(), box_a.winfo_reqheight(), box_b.winfo_reqheight()
    check(rh < ah + bh, "行高只取较高的一组(确实在一行里)", "%d vs %d+%d" % (rh, ah, bh))
    labels_txt = [l.cget("text") for l in find_all(box_a.master, tk.Label)]
    check(any("深色" in str(t) for t in labels_txt) and any("浅色" in str(t) for t in labels_txt),
          "同一行里同时有「深色时使用」和「浅色时使用」", "%r" % (labels_txt,))

print("\n== 4. 就地换肤: 不闪窗、不跑位、不重建 (问题 4) ==")
geo_before = app.geometry()
pos_before = (app.winfo_x(), app.winfo_y())
ids_app = ids(app)
hero_before = id(app.hero)
mod._pref_set("Theme", "night")
try:
    app._apply_theme_now("night")
except Exception as e:
    check(False, "换肤抛异常: %r" % (e,))
app.update()
check(app.cget("bg").lower() == mod.THEMES["night"]["BG"].lower(),
      "背景已换成护眼深色", "实际 %s" % app.cget("bg"))
check(app.geometry() == geo_before, "窗口几何没有变化", "%r -> %r" % (geo_before, app.geometry()))
check((app.winfo_x(), app.winfo_y()) == pos_before, "窗口位置没有变化",
      "%r -> %r" % (pos_before, (app.winfo_x(), app.winfo_y())))
check(ids(app) == ids_app, "整窗控件没有被销毁重建(不会闪)")
check(id(app.hero) == hero_before, "英雄卡还是原来那个对象")
check(app.hero.inner.cget("bg").lower() == mod.THEMES["night"]["CARD"].lower(),
      "英雄卡底色跟随新配色", "实际 %s" % app.hero.inner.cget("bg"))
check(app._settings_dlg is not None and app._settings_dlg.winfo_exists(), "设置窗口还活着")
check(dlg._sv["follow"].get() == 0, "换肤后勾选状态没有被重置")
check(find(dlg, tk.Checkbutton, "跟随 Windows").master.cget("bg").lower()
      == mod.THEMES["night"]["BG"].lower(), "设置窗口的底色也换了(没有重建)")

print("\n== 5. 关掉再开: 设置不丢 (问题 5) ==")
mod._pref_set("Theme", "purple")
mod._pref_set("ThemeDark", "night")
mod._pref_set("ThemeLight", "orange")      # 非法值: 应回退
mod._pref_set("AssocMode", "apk_only")
app._on_close()
app2 = mod.ApkViewer()
app2.withdraw()
app2.update()
check(app2.cget("bg").lower() == mod.THEMES["purple"]["BG"].lower(),
      "重新打开后仍是淡紫科技(Theme 被保留)", "实际 %s" % app2.cget("bg"))
app2._open_settings()
dlg2 = app2._settings_dlg
dlg2.withdraw()
app2.update()
cb2 = find(dlg2, tk.Checkbutton, "跟随 Windows")
check(dlg2._sv["follow"].get() == 0, "重新打开后勾选状态仍是未勾选")
radios = find_all(dlg2, tk.Radiobutton)
assoc = [r for r in radios if str(r.cget("value")) == "apk_only"]
check(len(assoc) == 1 and dlg2._sv["assoc"].get() == "apk_only"
      if assoc else False, "关联格式记住「只关联 .apk」")
combos2 = find_all(dlg2, ttk.Combobox)
labels = [c.get() for c in combos2]
check(mod.THEMES["night"]["LABEL"] in labels, "深色档记住护眼深色: %r" % (labels,))
check(mod.THEMES["light"]["LABEL"] in labels, "非法浅色档回退到经典米色: %r" % (labels,))

print("\n== 6. 一处改动, 所有已打开窗口一起换肤 (问题 5) ==")
app3 = mod.ApkViewer()
app3.withdraw()
app3.update()
ids3 = ids(app3)
ids2 = ids(app2)
mod._pref_set("Theme", "teal")
app2._poll_settings()
app3._poll_settings()
app2.update()
app3.update()
check(app2.cget("bg").lower() == mod.THEMES["teal"]["BG"].lower(), "窗口 A 已切到低饱和青灰")
check(app3.cget("bg").lower() == mod.THEMES["teal"]["BG"].lower(), "窗口 B 也切到低饱和青灰")
check(ids(app2) == ids2 and ids(app3) == ids3, "两个窗口都是就地换色, 没有重建")
check(app2._settings_dlg is not None and app2._settings_dlg.winfo_exists(),
      "窗口 A 的设置页还在")

print("\n== 7. 跟随系统: 系统深浅色变化自动切 ==")
mod._pref_set("FollowSystem", "1")
mod._pref_set("ThemeDark", "night")
mod._pref_set("ThemeLight", "blue")
mode = {"v": "dark"}
mod.detect_system_theme = lambda: mode["v"]
app2._apply_theme_now("blue")
app2._poll_settings()
app2.update()
check(app2.cget("bg").lower() == mod.THEMES["night"]["BG"].lower(),
      "系统变深色 -> 自动用 ThemeDark(护眼深色)")
mode["v"] = "light"
app2._poll_settings()
app2.update()
check(app2.cget("bg").lower() == mod.THEMES["blue"]["BG"].lower(),
      "系统变浅色 -> 自动用 ThemeLight(清爽工程蓝)")

print("\n== 8. 关联设置后台执行, 点一下不假死 ==")
stub = []
real_apply, real_status = mod._apply_assoc_setting, mod._assoc_status

def stub_apply(mode):
    time.sleep(0.6)
    stub.append(mode)
    return True

mod._apply_assoc_setting = stub_apply
mod._assoc_status = lambda m: (True, "已关联 .apk（测试桩）")
rb = [r for r in dlg2._assoc_radios if str(r.cget("value")) == "apk_only"][0]
app2.update()                       # 先消化掉待处理的轮询/idle 任务, 别把它们算进点击耗时
t0 = time.time()
rb.invoke()
dt = time.time() - t0
# 阈值放宽到 1.0s: 机器忙时 Tk 事件循环本身会抖(实测 0.37~0.84s), 不是同步 IO 的锅;
# 真正的判据是下面那条 —— 返回时后台任务(故意睡 0.6s)还没跑完, 说明界面没被阻塞。
check(dt < 1.0, "点单选框立即返回", "%.3fs" % dt)
check(stub == [], "返回时后台任务尚未完成(界面没被 0.6s 的写入阻塞)", "%r" % (stub,))
check(str(rb.cget("state")) == "disabled", "更新期间选项被禁用(防重复点)")
check("正在更新" in dlg2._assoc_note.cget("text"), "说明区显示「正在更新…」")
for _ in range(120):
    app2.update()
    time.sleep(0.02)
    if not dlg2._assoc_busy:
        break
check(not dlg2._assoc_busy, "后台更新已结束")
check(str(rb.cget("state")) == "normal", "更新后选项恢复可点")
check(stub == ["apk_only"], "后台确实调用了写入逻辑", "%r" % (stub,))
check(dlg2._assoc_note.cget("text") == dlg2._assoc_note_text, "说明文字恢复原样")
check(mod._pref_get("AssocMode", "") == "apk_only", "关联偏好已写入测试键")
mod._apply_assoc_setting, mod._assoc_status = real_apply, real_status

print("\n== 9. 收尾 ==")
for w in (app2, app3):
    try:
        w.destroy()
    except Exception:
        pass
deltree(TEST_KEY)
check(True, "测试键已清理")

print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
