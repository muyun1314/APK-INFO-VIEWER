# -*- coding: utf-8 -*-
"""回归测试: 资源名被写成"非法 UTF-8 字节"的 APK 也要能取到图标。

NP 管理器 3.1.14 这类包:
  - ZIP 条目名字节是 \\xdb\\xa6\\xdb\\xa7 这种"半截 UTF-8", 又没置 UTF-8 标志位,
    zipfile 按 cp437 解出 "█ª█º";
  - resources.arsc 字符串池里存的是同样字节对应的 UTF-8 文本 "ۦۧ";
  - 于是 p in zf.namelist() 永远 False, 图标就此丢掉。
修法: 按条目名原始字节再对一次。

运行: python tests/test_icon_obfuscated.py
"""
import importlib.machinery
import importlib.util
import os
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # GBK 控制台下打印阿拉伯语样例会炸
except Exception:
    pass


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

import apkparse.reader as R  # noqa: E402

FAILS = []


def check(cond, msg, extra=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + extra) if extra else ""))
    if not cond:
        FAILS.append(msg)


class _ZI:
    """仿 zipfile.ZipInfo, 只带这两个字段。"""
    def __init__(self, filename, flag_bits=0, orig=None):
        self.filename = filename
        self.flag_bits = flag_bits
        self.orig_filename = filename if orig is None else orig


def main():
    print("== 1. 原始字节还原 ==")
    zi = _ZI("█ª█º")
    check(R._zip_raw_key(zi) == b"\xdb\xa6\xdb\xa7", "cp437 名可还原成原始字节", repr(R._zip_raw_key(zi)))
    zi_u = _ZI("ۦۧ", flag_bits=0x800)
    check(R._zip_raw_key(zi_u) == "ۦۧ".encode("utf-8"), "UTF-8 标志位的条目按 utf-8 编码")

    print("\n== 2. 按字节对上资源表里的路径 ==")
    names = ["█ª█º", "█ú█º██.xml", "AndroidManifest.xml"]
    zmap = {b"\xdb\xa6\xdb\xa7": "█ª█º", b"\xdb\xba\xdb\xba.xml": "█ú█º██.xml"}
    check(R._zip_name(zmap, names, "ۦۧ") == "█ª█º", "ARSC 的 'ۦۧ' 映射到实际条目",
          str(R._zip_name(zmap, names, "ۦۧ")))
    check(R._zip_name(zmap, names, "AndroidManifest.xml") == "AndroidManifest.xml", "普通名字按字符串直接命中")
    check(R._zip_name(zmap, names, "cls/不存在") is None, "对不上的名字返回 None")

    print("\n== 3. 真实 APK(桌面有就测) ==")
    apk = r"C:\Users\D\Desktop\NP管理器 3.1.14.apk"
    if not os.path.isfile(apk):
        print("  [skip] 桌面上没有这个包, 跳过真实样本")
    else:
        info = R.ApkReader(apk).read()
        check(bool(info.icon_bytes), "取到图标字节", "%d 字节" % len(info.icon_bytes or b""))
        check((info.icon_bytes or b"")[:8] == b"\x89PNG\r\n\x1a\n", "图标确实是 PNG")
        check(info.icon_kind == "png", "图标类型判定为 png", info.icon_kind)
        check(info.app_name != "", "应用名没受影响", info.app_name)

    print()
    if FAILS:
        print("失败 %d 项: %r" % (len(FAILS), FAILS))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
