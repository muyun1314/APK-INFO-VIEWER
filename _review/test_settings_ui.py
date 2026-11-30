# -*- coding: utf-8 -*-
"""2.0.4 设置/主题/关联模式测试。

不碰真实注册表: 全部用内存字典模拟。
"""
import importlib.machinery
import importlib.util
import os
import sys
import tkinter as tk

ENTRY = r"F:\WorkSpace\apksee\ApkSee\apksee.pyw"
loader = importlib.machinery.SourceFileLoader("apksee_settings_mod", ENTRY)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

fail = []


def check(label, got, want):
    if got != want:
        fail.append("%s: got=%r want=%r" % (label, got, want))


# ---------- 1. 七套配色 ----------
check("theme count", len(m.THEMES), 7)
check("theme order", m.THEME_ORDER,
      ("light", "dark", "blue", "night", "teal", "amber", "purple"))
expect = {
    "blue": ("#F6F8FB", "#EFF3F9", "#2563EB", "#1E293B", "#334155", "#64748B"),
    "night": ("#1A202C", "#2D3748", "#3182CE", "#F7FAFC", "#E2E8F0", "#A0AEC0"),
    "teal": ("#F4F7F6", "#E8EFED", "#0D9488", "#1C3430", "#334E4A", "#64827D"),
    "amber": ("#FFF9F2", "#F8EFE3", "#D97706", "#3F2C1A", "#5C422A", "#927454"),
    "purple": ("#F7F5FC", "#EFEAF8", "#7C3AED", "#2E1E4E", "#47336B", "#8370A8"),
}
for name, vals in expect.items():
    t = m.THEMES[name]
    got = tuple(t[k] for k in ("BG", "BG2", "ACCENT", "TEXT", "TEXT2", "MUTED"))
    check("colors " + name, got, vals)

# ---------- 2. 跟随系统偏好 ----------
m._pref_get = lambda name, default=None: {
    "FollowSystem": "0", "Theme": "teal",
}.get(name, default)
check("manual theme", m._initial_theme(), "teal")
m._pref_get = lambda name, default=None: {"FollowSystem": "1"}.get(name, default)
m.detect_system_theme = lambda: "dark"
check("system theme", m._initial_theme(), "dark")

# ---------- 3. 主题缩略图 ----------
root = tk.Tk()
root.withdraw()
img = m._theme_thumb("blue")
check("thumb loaded", img is not None, True)
if img is not None:
    check("thumb width", img.width(), 160)
root.destroy()

# ---------- 4. 关联模式 ----------
reg = {}


def g(sub, name="", default=None):
    return reg.get((sub.lower(), name.lower()), default)


def s(sub, name, value):
    reg[(sub.lower(), name.lower())] = value


def d(sub, name=""):
    reg.pop((sub.lower(), name.lower()), None)


def exists(sub):
    return any(k[0] == sub.lower() for k in reg)


def dtree(sub):
    for k in list(reg):
        if k[0] == sub.lower() or k[0].startswith(sub.lower() + "\\"):
            del reg[k]


m._reg_get, m._reg_set, m._reg_del_value = g, s, d
m._reg_key_exists, m._reg_del_tree = exists, dtree
m._refresh_shell = lambda: None
m._is_portable = lambda: False
m._pref_get = lambda name, default=None: default

classes = r"Software\Classes"
s(classes + r"\.apk", "", "Old.Apk")
s(classes + r"\.1", "", "PTC.Creo")
s(m._BACKUPKEY, "apk", "Old.Apk")
s(m._BACKUPKEY, "1", "PTC.Creo")

# 先装“apk + 数字”模式
m._write_assoc(r"D:\app", mode=m.ASSOC_WITH_NUM)
check("num on: .apk", g(classes + r"\.apk"), m.PROGID)
check("num on: .1", g(classes + r"\.1"), m.PROGID_DISPATCH)
# 再切到“只关联 .apk”
m._write_assoc(r"D:\app", mode=m.ASSOC_APK_ONLY)
check("num off: .apk", g(classes + r"\.apk"), m.PROGID)
check("num off: .1 restored", g(classes + r"\.1"), "PTC.Creo")
check("num off: dispatch gone", exists(classes + "\\" + m.PROGID_DISPATCH), False)
check("num off: .1 openwith cleared", g(classes + r"\.1\OpenWithProgids", m.PROGID_DISPATCH), None)
# 再切到“不关联任何格式”
m._write_assoc(r"D:\app", mode=m.ASSOC_NONE)
check("none: .apk restored", g(classes + r"\.apk"), "Old.Apk")
check("none: .1 restored", g(classes + r"\.1"), "PTC.Creo")
check("none: progid gone", exists(classes + "\\" + m.PROGID), False)
check("none: dispatch gone", exists(classes + "\\" + m.PROGID_DISPATCH), False)

if fail:
    print("FAILED %d:" % len(fail))
    for x in fail:
        print("  - " + x)
    sys.exit(1)
print("OK: settings/theme/assoc-mode tests passed")
