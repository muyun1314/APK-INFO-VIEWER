# -*- coding: utf-8 -*-
"""查注册表: 卸载项 / 设置项 / .apk 关联 / ProgID, 判断卸载是否清干净。"""
import winreg

KEYS = [
    (r"Software\Microsoft\Windows\CurrentVersion\Uninstall\APK-INFO-VIEWER", "卸载项"),
    (r"Software\ApkSee", "设置项"),
    (r"Software\Classes\ApkSee.apk", "ProgID"),
]
for k, name in KEYS:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k):
            print("%-8s 仍存在  %s" % (name, k))
    except OSError:
        print("%-8s 已清除  %s" % (name, k))

# .apk 关联: OpenWithProgids 里是否还有 ApkSee.apk
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.apk\OpenWithProgids") as k:
        i = 0
        found = []
        while True:
            try:
                found.append(winreg.EnumValue(k, i)[0])
            except OSError:
                break
            i += 1
        print(".apk 关联残留:", found or "无")
except OSError:
    print(".apk 关联: 键不存在")

try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.apk") as k:
        i = 0
        vals = []
        while True:
            try:
                vals.append(winreg.EnumValue(k, i))
            except OSError:
                break
            i += 1
        print(".apk 键本身:", vals or "空")
except OSError:
    print(".apk 键: 不存在")
