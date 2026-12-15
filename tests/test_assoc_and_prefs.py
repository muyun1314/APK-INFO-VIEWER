# -*- coding: utf-8 -*-
"""第一轮测试: 偏好读写 + 文件关联(apk_only / apk_num / none)。

用内存版 winreg 跑真实代码路径, 逐项断言, 不碰用户的真实注册表。
运行: python tests/test_assoc_and_prefs.py
"""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")

sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

import fake_winreg

sys.modules["winreg"] = fake_winreg.FakeWinReg()

loader = importlib.machinery.SourceFileLoader("apksee_t", SRC)
spec = importlib.util.spec_from_loader("apksee_t", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["apksee_t"] = mod
loader.exec_module(mod)

REG = sys.modules["winreg"]
FAILS = []


def check(cond, msg):
    if cond:
        print("  [ok] " + msg)
    else:
        print("  [FAIL] " + msg)
        FAILS.append(msg)


def seed_windows_like_state(tmp):
    """造一个和这台机器现状一样的起点:

    .apk -> ApkSee.apk
    .0~.9 -> ApkSee.dispatch (带 OpenWithProgids)
    FileExts\\.1 里还有 OpenWithProgids / OpenWithList / UserChoice (我们的)
    """
    exe = os.path.join(tmp, mod.APP_EXE_NAME)
    open(exe, "wb").close()
    classes = "Software\\Classes"
    REG.CreateKeyEx(REG.HKEY_CURRENT_USER, classes + "\\" + mod.PROGID)
    REG.CreateKeyEx(REG.HKEY_CURRENT_USER, classes + "\\" + mod.PROGID_DISPATCH)
    for ext in [".apk"] + [".%d" % i for i in range(10)]:
        sub = classes + "\\" + ext
        pid = mod.PROGID if ext == ".apk" else mod.PROGID_DISPATCH
        REG.CreateKeyEx(REG.HKEY_CURRENT_USER, sub)
        _set(sub, "", pid)
        _set(sub + "\\DefaultIcon", "", '"%s",0' % exe)
        _set(sub + "\\OpenWithProgids", pid, "")
    # 资源管理器侧的残留(旧版从来没清过)
    for ext in [".apk", ".1"]:
        base = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\" + ext
        REG.CreateKeyEx(REG.HKEY_CURRENT_USER, base)
        _set(base + "\\OpenWithProgids", mod.PROGID, "")
        _set(base + "\\OpenWithList", "a", "pythonw.exe")
        _set(base + "\\OpenWithList", "b", mod.APP_EXE_NAME)
        _set(base + "\\OpenWithList", "MRUList", "ba")
    _set("Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.1\\UserChoice",
         "ProgID", mod.PROGID)
    REG.SetValueEx(REG.CreateKeyEx(REG.HKEY_CURRENT_USER, mod._UNINST_KEY), "DisplayName",
                   0, REG.REG_SZ, mod.APP_NAME)
    return exe


def _set(sub, name, value):
    REG.SetValueEx(REG.CreateKeyEx(REG.HKEY_CURRENT_USER, sub), name, 0, REG.REG_SZ, value)


def _get(sub, name=""):
    try:
        return REG.QueryValueEx(REG.OpenKey(REG.HKEY_CURRENT_USER, sub), name)[0]
    except OSError:
        return None


print("== 1. 偏好读写 (问题 1 / 5 的根因) ==")
check(mod._pref_get("NeverSet", "DEF") == "DEF", "未设置的项返回默认值")
mod._pref_set("FollowSystem", "0")
check(mod._pref_get("FollowSystem", "1") == "0", "FollowSystem=0 能读回来(旧版永远读回默认 1)")
mod._pref_set("Theme", "purple")
check(mod._pref_get("Theme", "light") == "purple", "Theme=purple 能读回来")
mod._pref_set("AssocMode", "apk_only")
check(mod._pref_get("AssocMode", "apk_num") == "apk_only", "AssocMode 能读回来")
_set(mod._SETTINGS, "ThemeDark", "")
check(mod._pref_get("ThemeDark", "dark") == "dark", "空字符串按『没设过』处理")
check(str(mod._pref_get("SettingsRev", "")) != "", "写设置会记录 SettingsRev(供多窗口同步)")

print("\n== 2. 跟随系统配色必须同深浅 ==")
mod._pref_set("ThemeDark", "blue")          # 浅色主题被误存进深色档
check(mod._theme_for_mode("dark") == "dark", "深色档存了浅色主题 -> 回退到深色默认")
mod._pref_set("ThemeDark", "night")
check(mod._theme_for_mode("dark") == "night", "深色档存护眼深色 -> 生效")
mod._pref_set("ThemeLight", "blue")
check(mod._theme_for_mode("light") == "blue", "浅色档存清爽工程蓝 -> 生效")

tmp = tempfile.mkdtemp(prefix="apksee_test_")
print("\n== 3. 只关联 .apk: 起步是『全接管』状态 ==")
exe = seed_windows_like_state(tmp)
check(_get("Software\\Classes\\.1") == mod.PROGID_DISPATCH, "起点: .1 指向分发器")

mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_APK_ONLY)

print("  -- 切换后 Software\\Classes --")
check(_get("Software\\Classes\\.apk") == mod.PROGID, ".apk 仍指向本程序")
check(("software\\classes\\.apk") in REG.tree, ".apk 键保留")
for ext in [".%d" % i for i in range(10)]:
    sub = "Software\\Classes\\" + ext
    alive = sub.lower() in REG.tree
    check(not alive, "Software\\Classes\\%s 已彻底移除" % ext)
check(("software\\classes\\" + mod.PROGID_DISPATCH.lower()) not in REG.tree,
      "ApkSee.dispatch ProgID 已移除")
leftover = REG.find("apksee.dispatch")
check(not leftover, "整个注册表里没有 ApkSee.dispatch 残留: %r" % (leftover,))

print("  -- 切换后 FileExts(资源管理器『打开方式』) --")
fe1 = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.1"
check(_get(fe1 + "\\OpenWithProgids", mod.PROGID) is None, ".1 的 OpenWithProgids 里没有本程序")
check(_get(fe1 + "\\UserChoice", "ProgID") is None, ".1 的 UserChoice 已清掉")
listvals = []
try:
    k = REG.OpenKey(REG.HKEY_CURRENT_USER, fe1 + "\\OpenWithList")
    i = 0
    while True:
        n, v, t = REG.EnumValue(k, i)
        listvals.append((n, v))
        i += 1
except OSError:
    pass
check(all(v != mod.APP_EXE_NAME for n, v in listvals if n != "MRUList"),
      ".1 的 OpenWithList 里没有 APK-INFO-VIEWER.exe: %r" % (listvals,))
check(not [h for h in REG.find("apksee") if "fileexts\\\\.1" in h[1]],
      "FileExts\\.1 下没有本程序的 OpenWith/UserChoice 残留")
fe_apk = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.apk"
check(_get(fe_apk + "\\OpenWithProgids", mod.PROGID) == "", ".apk 的 OpenWithProgids 仍保留本程序")

print("\n== 4. 关联 .apk 和 .1: 数字扩展名重新接管 ==")
mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_WITH_NUM)
check(_get("Software\\Classes\\.1") == mod.PROGID_DISPATCH, ".1 回到分发器")
check(_get("Software\\Classes\\.0") == mod.PROGID_DISPATCH, ".0 回到分发器")
check(("software\\classes\\" + mod.PROGID_DISPATCH.lower()) in REG.tree, "分发器 ProgID 重新登记")
check(_get("Software\\Classes\\.apk") == mod.PROGID, ".apk 仍是主程序 ProgID")

print("\n== 4b. 容器格式 .xapk / .apks / .apkm ==")
# 造一个"别的程序占着这三个扩展名"的起点, 验证接管前的备份与还原
OTHER = "Other.Bundle.App"
for ext in mod._EXTS_BUNDLE:
    sub = "Software\\Classes\\" + ext
    REG.CreateKeyEx(REG.HKEY_CURRENT_USER, sub)
    _set(sub, "", OTHER)
_set("Software\\Classes\\" + OTHER + "\\shell\\open\\command", "",
     '"C:\\Windows\\System32\\notepad.exe" "%1"')
mod._pref_set("AssocBundle", "1")
mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_WITH_NUM)
for ext in mod._EXTS_BUNDLE:
    sub = "Software\\Classes\\" + ext
    check(_get(sub) == mod.PROGID_BUNDLE, "%s 指向容器 ProgID (%s)" % (ext, _get(sub)))
    check(_get(sub + "\\OpenWithProgids", mod.PROGID_BUNDLE) == "",
          "%s 的打开方式里有本程序" % ext)
check((_get("Software\\Classes\\" + mod.PROGID_BUNDLE + "\\shell\\open\\command") or "")
      .find(mod.APP_EXE_NAME) >= 0, "双击打开命令指向本程序")
check("--rename" in (_get("Software\\Classes\\" + mod.PROGID_BUNDLE
                           + "\\shell\\RenameApp\\command") or ""),
      "右键改名动词已登记")
check(mod._assoc_status(mod.ASSOC_WITH_NUM)[0], "回读判定: 容器格式已生效")

mod._pref_set("AssocBundle", "0")
mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_WITH_NUM)
for ext in mod._EXTS_BUNDLE:
    check(_get("Software\\Classes\\" + ext) == OTHER,
          "关掉开关后 %s 还原给原程序 (%s)" % (ext, _get("Software\\Classes\\" + ext)))
check(("software\\classes\\" + mod.PROGID_BUNDLE.lower()) not in REG.tree,
      "关掉开关后容器 ProgID 已移除")

mod._pref_set("AssocBundle", "1")
mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_WITH_NUM)

print("\n== 5. 不关联任何格式: 全部还原 ==")
mod._write_assoc(tmp, portable=False, mode=mod.ASSOC_NONE)
for ext in [".apk"] + [".%d" % i for i in range(10)]:
    key = "software\\classes\\" + ext.lower()
    if ext == ".apk":
        # .apk 允许留一个"默认值为空"的键: 专门用来盖住 HKLM 里指向已卸载软件的
        # 默认程序, 这样双击时 Windows 会问用哪个, 而不是去启动不存在的程序。
        check(key not in REG.tree or _get("Software\\Classes\\.apk") in ("", None),
              ".apk 不再指向本程序(空值或已删除)")
    else:
        check(key not in REG.tree, "%s 的接管已完全撤销" % ext)
check(("software\\classes\\" + mod.PROGID.lower()) not in REG.tree
      and ("software\\classes\\" + mod.PROGID_DISPATCH.lower()) not in REG.tree
      and ("software\\classes\\" + mod.PROGID_BUNDLE.lower()) not in REG.tree,
      "三个 ProgID 都删掉了")
for ext in mod._EXTS_BUNDLE:
    check(_get("Software\\Classes\\" + ext) != mod.PROGID_BUNDLE,
          "%s 不再指向本程序 (%s)" % (ext, _get("Software\\Classes\\" + ext)))
bad = [h for h in REG.find("apk-info-viewer")
       if "uninstall" not in h[1] and "appusermodelid" not in h[1]]
check(not bad, "关联与打开方式里没有本程序 exe 路径: %r" % (bad,))

print("\n== 6. 安装(默认设置) / 覆盖安装不能丢设置 ==")
mod._pref_set("Theme", "amber")
mod._pref_set("FollowSystem", "0")
mod._uninstall_registry(keep_settings=True)
check(mod._pref_get("Theme", "x") == "amber", "覆盖安装(keep_settings)后 Theme 还在")
check(mod._pref_get("FollowSystem", "1") == "0", "覆盖安装后 FollowSystem 还在")
mod._uninstall_registry()                    # 真正的卸载
check(mod._pref_get("Theme", "x") == "x", "真卸载才清掉用户设置")

print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
