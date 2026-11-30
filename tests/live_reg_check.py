# -*- coding: utf-8 -*-
"""第三轮: 真实注册表端到端验证 —— 「只关联 .apk」必须真的不碰 .1。

本机当前恰好是"用户选了只关联 .apk, 但 .1 还留着残留"的现场样本:
    FileExts\\.1\\OpenWithProgids\\ApkSee.apk
    FileExts\\.1\\OpenWithList\\b=APK-INFO-VIEWER.exe
    Software\\Classes\\.0~.9\\OpenWithProgids   (空键)
先整份 export 备份到 %TEMP%\\apksee_regbackup, 再执行修复, 再逐项核对。

运行: python tests/live_reg_check.py
"""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

loader = importlib.machinery.SourceFileLoader("apksee_live", SRC)
spec = importlib.util.spec_from_loader("apksee_live", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["apksee_live"] = mod
loader.exec_module(mod)

FAILS = []

# 用 python 直接跑脚本时 _install_dir() 认不出"已安装"(它要求 sys.executable 就在安装目录里),
# 会退回到 python.exe 所在目录, 把 .apk 的打开命令写成 python 目录下的 exe。
# 这里显式指向真实安装目录, 才是用户双击时的真实情况。
INSTALL_DIR = (mod._reg_get(mod._SETTINGS, "InstallPath") or "").strip()
if not (INSTALL_DIR and os.path.isfile(os.path.join(INSTALL_DIR, mod.APP_EXE_NAME))):
    for cand in (r"F:\Program\APK-INFO-VIEWER", r"F:\Program Files\APK-INFO-VIEWER"):
        if os.path.isfile(os.path.join(cand, mod.APP_EXE_NAME)):
            INSTALL_DIR = cand
            break
if INSTALL_DIR and os.path.isdir(INSTALL_DIR):
    mod._install_dir = lambda: INSTALL_DIR


def check(cond, msg, extra=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + extra) if extra else ""))
    if not cond:
        FAILS.append(msg)


def key_exists(sub):
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub))
        return True
    except OSError:
        return False


def values(sub):
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
            i = 0
            while True:
                try:
                    n, v, _t = winreg.EnumValue(k, i)
                except OSError:
                    break
                out[n] = v
                i += 1
    except OSError:
        pass
    return out


def default_of(sub):
    return values(sub).get("")


BAK = os.path.join(tempfile.gettempdir(), "apksee_regbackup")
os.makedirs(BAK, exist_ok=True)
BACKUP_KEYS = [
    r"Software\Classes\.apk",
    r"Software\Classes\ApkSee.apk",
    r"Software\ApkSee",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1",
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.apk",
] + [r"Software\Classes\.%d" % i for i in range(10)]

print("== 0. 备份受影响的键到 %s ==" % BAK)
for k in BACKUP_KEYS:
    if not key_exists(k):
        continue
    name = k.split("\\")[-1].replace(".", "ext") + ".reg"
    p = os.path.join(BAK, name)
    r = subprocess.run(["reg", "export", "HKCU\\" + k, p, "/y"],
                       capture_output=True, text=True)
    check(r.returncode == 0, "导出 %s -> %s" % (k, os.path.basename(p)))

print("\n== 1. 修复前的现场 (问题 3 的复现样本) ==")
pre = {}
pre["ext1_classes"] = key_exists(r"Software\Classes\.1")
pre["ext1_progids"] = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1\OpenWithProgids")
pre["ext1_list"] = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1\OpenWithList")
pre["num_classes"] = [e for e in range(10) if key_exists(r"Software\Classes\.%d" % e)]
print("  Classes\\.1 存在=%s  FileExts\\.1\\OpenWithProgids=%r  OpenWithList=%r  Classes\\.0~.9=%r"
      % (pre["ext1_classes"], pre["ext1_progids"], pre["ext1_list"], pre["num_classes"]))
print("  当前偏好 AssocMode=%r" % (mod._pref_get("AssocMode", ""),))

print("\n== 2. 执行「只关联 .apk」 ==")
ok = mod._apply_assoc_setting(mod.ASSOC_APK_ONLY)
check(ok, "写入文件关联返回成功")
mod._pref_set("AssocMode", mod.ASSOC_APK_ONLY)

print("\n== 3. 修复后逐项核对 ==")
check(not key_exists(r"Software\Classes\.1"), "Software\\Classes\\.1 键已彻底消失")
left_nums = [e for e in range(10) if key_exists(r"Software\Classes\.%d" % e)]
check(not left_nums, "Software\\Classes\\.0~.9 全部清掉", "残留 %r" % (left_nums,))

fe1_prog = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1\OpenWithProgids")
check(not [n for n in fe1_prog if "apksee" in str(n).lower()],
      "FileExts\\.1\\OpenWithProgids 里没有本程序的 ProgID", "%r" % (fe1_prog,))
fe1_list = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1\OpenWithList")
check(not [n for n, v in fe1_list.items()
           if n.upper() != "MRULIST" and isinstance(v, str)
           and os.path.basename(v).lower() == mod.APP_EXE_NAME.lower()],
      "FileExts\\.1\\OpenWithList 里没有本程序的 exe", "%r" % (fe1_list,))
uc = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.1\UserChoice")
check(str(uc.get("ProgID", "")).lower() not in ("apksee.apk", "apksee.dispatch"),
      "FileExts\\.1\\UserChoice 不再指向本程序", "%r" % (uc,))

check(default_of(r"Software\Classes\.apk") == mod.PROGID,
      "Software\\Classes\\.apk 仍由本程序接管(只关联 .apk 本身要保留)",
      "%r" % (default_of(r"Software\Classes\.apk"),))
check(not key_exists(r"Software\Classes\%s" % mod.PROGID_DISPATCH),
      "智能分发器 ProgID 已删除(apk_only 下不该存在)")
apk_cmd = default_of(r"Software\Classes\%s\shell\open\command" % mod.PROGID)
check(mod._DISPATCH not in apk_cmd, "双击 .apk 走主程序而不是分发器", "%r" % (apk_cmd,))
check(apk_cmd.lower().find(INSTALL_DIR.lower()) >= 0,
      "打开命令指向真实安装目录里的 exe", "%r" % (apk_cmd,))

toasts = values(r"Software\Microsoft\Windows\CurrentVersion\Explorer\ApplicationAssociationToasts")
check(not [n for n in toasts if str(n).lower().startswith(("apksee.apk_", "apksee.dispatch_"))],
      "「已更改默认应用」气泡残留已清")

print("\n== 4. 再切到「关联 .1」再切回, 保证幂等 ==")
mod._apply_assoc_setting(mod.ASSOC_WITH_NUM)
check(default_of(r"Software\Classes\.1") == mod.PROGID_DISPATCH,
      "切到「关联 .1」后 .1 交给分发器", "%r" % (default_of(r"Software\Classes\.1"),))
mod._apply_assoc_setting(mod.ASSOC_APK_ONLY)
check(not key_exists(r"Software\Classes\.1"), "再切回只关联 .apk, .1 又被清干净")
check(not key_exists(r"Software\Classes\%s" % mod.PROGID_DISPATCH), "分发器 ProgID 再次删除")

print("\n== 5. 偏好落盘核对 ==")
check(mod._pref_get("AssocMode", "") == mod.ASSOC_APK_ONLY,
      "AssocMode 已持久化", "%r" % (mod._pref_get("AssocMode", ""),))
check(bool(mod._pref_get("SettingsRev")), "SettingsRev 已写(其它窗口靠它同步)")

print("\n== 6. 别的程序占着「默认应用」时, 选择关联也要能生效 ==")
uc_sub = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
          r"\FileExts\.apk\UserChoice")
import time
import winreg as _wr
with _wr.CreateKeyEx(_wr.HKEY_CURRENT_USER, uc_sub, 0, _wr.KEY_WRITE) as k:
    _wr.SetValueEx(k, "ProgID", 0, _wr.REG_SZ, "FakeOther.apk")
    _wr.SetValueEx(k, "Hash", 0, _wr.REG_SZ, "fakehash")
check(mod._reg_get(uc_sub, "ProgID") == "FakeOther.apk", "已伪造一个「别人的默认应用」")
t0 = time.time()
ok = mod._apply_assoc_setting(mod.ASSOC_APK_ONLY)
dt = time.time() - t0
check(ok, "外部 UserChoice 存在时也判定为生效")
check(dt < 6.0, "写入耗时 %.2fs, 不会把界面卡死" % dt)
check(mod._reg_get(uc_sub, "ProgID") is None, "外部 UserChoice 已清掉, Classes 默认值才管用")
check(default_of(r"Software\Classes\.apk") == mod.PROGID, ".apk 现在指向本程序")
st6, msg6 = mod._assoc_status(mod.ASSOC_APK_ONLY)
check(st6, "状态回读: %s" % msg6)

print("\n== 7. 取消关联后 .apk 仍有可用的默认程序 ==")
mod._apply_assoc_setting(mod.ASSOC_NONE)
d = default_of(r"Software\Classes\.apk")
uc2 = mod._reg_get(uc_sub, "ProgID") or ""
check((d or "").lower() not in ("apksee.apk", "apksee.dispatch"), "不再指向本程序", "%r" % (d,))
check(uc2.lower() not in ("apksee.apk", "apksee.dispatch"), "UserChoice 也没指向本程序")
if d:
    check(mod._progid_alive(d), "默认程序是真实可用的: %r -> %s" % (d, mod._progid_label(d)))
    check(default_of(r"Software\Classes\.apk").lower() != "ldmnq.apk",
          "不会还原到 HKLM 里那个已卸载的 LDPlayer")
else:
    hv = values(r"Software\Classes\.apk")
    check("" in hv, "本机没有可用原程序时写空值, 盖住 HKLM 的失效默认值(双击让 Windows 询问)")
    check(not mod._progid_alive("ldmnq.apk"), "确认 HKLM 的 ldmnq.apk 确实是失效的(解释白图标现象)")
st7, msg7 = mod._assoc_status(mod.ASSOC_NONE)
check(st7, "状态回读: %s" % msg7)
check(not key_exists(r"Software\Classes\%s" % mod.PROGID), "本程序 ProgID 已撤销")
check(not key_exists(r"Software\Classes\%s" % mod.PROGID_DISPATCH), "分发器 ProgID 已撤销")

print("\n== 8. 恢复成用户当前选择(只关联 .apk) ==")
mod._apply_assoc_setting(mod.ASSOC_APK_ONLY)
check(default_of(r"Software\Classes\.apk") == mod.PROGID, ".apk 重新归本程序")
check(not key_exists(r"Software\Classes\.1"), ".1 依然干净")
check(not key_exists(r"Software\Classes\%s" % mod.PROGID_DISPATCH), "分发器仍未注册")

print("\n备份目录(需要还原就 reg import 对应 .reg): %s" % BAK)
print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
