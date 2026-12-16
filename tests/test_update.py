# -*- coding: utf-8 -*-
"""检查更新: 版本比较 / 文件名解析 / 蓝奏云列表读取。

联网用例失败只打 [skip], 不判失败(离线机器也要能跑完)。
运行: python tests/test_update.py
"""
import importlib.machinery
import importlib.util
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

loader = importlib.machinery.SourceFileLoader("apksee_u", SRC)
spec = importlib.util.spec_from_loader("apksee_u", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["apksee_u"] = mod
loader.exec_module(mod)

FAILS = []


def check(cond, msg, detail=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(msg)


def main():
    print("== 1. 版本号比较(按数字, 不按字符串) ==")
    check(mod._ver_key("2.1.13") == (2, 1, 13, 0), "点分版本转元组", mod._ver_key("2.1.13"))
    check(mod._ver_newer("2.1.14", "2.1.13"), "2.1.14 > 2.1.13")
    check(mod._ver_newer("2.2.0", "2.1.99"), "2.2.0 > 2.1.99")
    check(not mod._ver_newer("2.1.9", "2.1.10"), "2.1.9 不大于 2.1.10(字符串比较会错)")
    check(not mod._ver_newer("2.1.13", "2.1.13"), "同版本不算更新")
    check(mod._ver_newer("2.1.13.1", "2.1.13"), "四段版本可比较")

    print("\n== 2. 从分享文件名里取版本 ==")
    names = ["APK-INFO-VIEWER-2.1.10-Setup.exe",
             "APK-INFO-VIEWER-2.1.10-绿色版.zip",
             "APK-INFO-VIEWER-2.1.14-Setup.exe",
             "APK-INFO-VIEWER-2.1.9-Setup.exe",
             "别的文件-9.9.9.zip"]
    vers = []
    for n in names:
        vers += mod.UPDATE_NAME_RE.findall(n)
    check(vers == ["2.1.10", "2.1.10", "2.1.14", "2.1.9"], "只认本程序的文件名", vers)
    check(max(vers, key=mod._ver_key) == "2.1.14", "取最大版本", max(vers, key=mod._ver_key))

    print("\n== 2b. 文件夹里有多个版本时取最新的(离线模拟) ==")
    import json
    import urllib.request
    html = ("<script>var cfg = {'fid':12345, 'uid':'67890', 'puid':'abc'};"
            "var t = '1700000000'; var k = '0123456789abcdef0123456789abcdef';"
            "var url = 'filemoreajax.php?file=54321'; // pgs=1</script>")
    names = [("APK-INFO-VIEWER-2.1.16-Setup.exe", "f16s"),
             ("APK-INFO-VIEWER-2.1.16-绿色版.zip", "f16z"),
             ("APK-INFO-VIEWER-2.1.17-Setup.exe", "f17s"),
             ("APK-INFO-VIEWER-2.1.17-绿色版.zip", "f17z"),
             ("APK-INFO-VIEWER-2.1.18-Setup.exe", "f18s"),
             ("APK-INFO-VIEWER-2.1.18-绿色版.zip", "f18z"),
             ("APK-INFO-VIEWER-2.1.9-Setup.exe", "f09s")]

    class _Resp:
        def __init__(self, s):
            self._b = s.encode("utf-8")

        def read(self):
            return self._b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fake(req, timeout=0):
        if getattr(req, "data", None) is None:
            return _Resp(html)
        return _Resp(json.dumps({"zt": 1, "text": [{"name_all": n, "id": i} for n, i in names]}))

    _orig = urllib.request.urlopen
    try:
        urllib.request.urlopen = _fake
        latest, err, urls = mod._lanzou_latest(timeout=5)
    finally:
        urllib.request.urlopen = _orig
    check(latest == "2.1.18" and not err, "2.1.16/2.1.17/2.1.18 并存时选 2.1.18", (latest, err))
    check(urls.get("setup", "").endswith("/f18s") and urls.get("zip", "").endswith("/f18z"),
          "下载页也只要 2.1.18 的安装版/绿色版", urls)

    print("\n== 3. 蓝奏云分享文件夹(联网) ==")
    try:
        latest, err, urls = mod._lanzou_latest(timeout=10)
    except Exception as e:
        latest, err, urls = "", repr(e), {}
    if not err:
        check(re.fullmatch(r"\d+(\.\d+)+", latest) is not None, "读到最新版本号", latest)
        check(all(u.startswith("https://sharer.lanzouv.com/") and u != mod.UPDATE_URL
                  for u in urls.values()), "给出文件页(不用输提取码)", urls)
        check("setup" in urls or "zip" in urls, "至少有一种下载版本", list(urls))
    else:
        print("  [skip] 联网检查不可用: %s" % err)
    try:
        r = mod.check_update(force=True, timeout=10)
    except Exception as e:
        r = {"ok": False, "error": repr(e)}
    if r.get("ok"):
        check(r["pwd"] == "h1uz", "提取码随结果返回(兜底用)", r.get("pwd"))
        check(isinstance(r.get("urls"), dict) and r["urls"], "结果里带安装版/绿色版地址",
              r.get("urls"))
    else:
        print("  [skip] check_update 不可用: %s" % r.get("error"))

    print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())