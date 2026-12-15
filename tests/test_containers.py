# -*- coding: utf-8 -*-
"""容器格式(xapk / apks / apkm)回归测试。

覆盖: 选主包(两种布局) / 分包 ABI·语言·密度 / OBB 归类 / 主包损坏自动换包 /
空容器 / 无扩展名按内容识别 / 改名保留扩展名。全部用合成夹具, 不碰真实注册表。
运行: python tests/test_containers.py
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import zipfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")
BASE_APK = os.path.join(ROOT, "samples", "app-release.apk")

sys.path.insert(0, os.path.join(ROOT, "ApkSee"))
from apkparse.reader import ApkReader, ApkInfo, split_line, _MultiZip, _MultiArsc  # noqa: E402
from apkparse.arsc import ResourceTable, Entry  # noqa: E402

FAILS = []


def check(cond, msg, detail=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(msg)


def make_flat(path, base):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("base.apk", base)
        z.writestr("split_config.arm64_v8a.apk", base)
        z.writestr("split_config.zh.apk", base)
        z.writestr("split_config.xxhdpi.apk", base)
        z.writestr("Android/obb/com.test/main.1.com.test.obb", b"x" * 4096)
        z.writestr("manifest.json", json.dumps({
            "package_name": "com.test",
            "split_apks": [{"file": "base.apk", "id": "base"}]}))


def make_apks(path, base):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("toc.pb", b"\x00" * 64)
        z.writestr("splits/base-master.apk", base)
        z.writestr("splits/base-arm64_v8a.apk", base)
        z.writestr("splits/base-zh.apk", base)
        z.writestr("standalones/standalone-arm64_v8a.apk", base)


def main():
    if not os.path.isfile(BASE_APK):
        print("[skip] 缺少 samples/app-release.apk")
        return 0
    base = open(BASE_APK, "rb").read()
    tmp = tempfile.mkdtemp(prefix="apksee_bundle_")

    print("== 1. xapk: 平铺布局 ==")
    p = os.path.join(tmp, "t.xapk")
    make_flat(p, base)
    q = ApkReader(p).read_quick()
    f = ApkReader(p).read()
    check(q.container_kind == "XAPK", "识别为 XAPK", q.container_kind)
    check(q.inner_apk == "base.apk", "选中 base.apk", q.inner_apk)
    check(q.package == f.package and q.package, "主包清单可读", q.package)
    check(q.app_name == f.app_name and q.app_name,
          "快速预览直接显示应用名(不是包名)", (q.app_name, f.app_name))
    check(len(f.splits) == 3, "三个分包", len(f.splits))
    abi = {s["abi"] for s in f.splits if s["abi"]}
    lang = {s["lang"] for s in f.splits if s["lang"]}
    den = {s["density"] for s in f.splits if s["density"]}
    check(abi == {"arm64-v8a"}, "识别 ABI 分包", abi)
    check(lang == {"zh"}, "识别语言分包", lang)
    check(den == {"xxhdpi"}, "识别密度分包", den)
    check(len(f.obb) == 1 and f.obb[0]["size"] == 4096, "OBB 归类与大小", f.obb)
    check(q.icon_bytes == f.icon_bytes and q.icon_path == f.icon_path,
          "快速预览与完整解析图标一致")
    check("arm64-v8a" in f.architectures, "分包 ABI 并入架构列表", f.architectures)
    line = split_line([s for s in f.splits if s["abi"]][0])
    check("ABI arm64-v8a" in line and "config" in line, "报告行包含 ABI 与类型", line)

    print("\n== 2. apks: splits/ 与 standalones/ 布局 ==")
    p2 = os.path.join(tmp, "t.apks")
    make_apks(p2, base)
    f2 = ApkReader(p2).read()
    check(f2.container_kind == "APKS", "识别为 APKS", f2.container_kind)
    check(f2.inner_apk == "splits/base-master.apk", "选中 splits/base-master.apk", f2.inner_apk)
    check(not f2.error, "能解析主包", f2.error)
    kinds = {s["name"]: s["kind"] for s in f2.splits}
    check(kinds.get("standalones/standalone-arm64_v8a.apk") == "standalone",
          "standalone 标为独立包", kinds)

    print("\n== 3. apkm: 平铺布局 + OBB ==")
    p3 = os.path.join(tmp, "t.apkm")
    make_flat(p3, base)
    f3 = ApkReader(p3).read()
    check(f3.container_kind == "APKM", "识别为 APKM", f3.container_kind)
    check(len(f3.obb) == 1, "OBB 列表", f3.obb)

    print("\n== 4. 主包损坏 -> 自动换下一个内层 APK ==")
    p4 = os.path.join(tmp, "broken.xapk")
    with zipfile.ZipFile(p4, "w") as z:
        z.writestr("base.apk", b"not a zip" * 100)
        z.writestr("split_config.arm64_v8a.apk", base)
    f4 = ApkReader(p4).read()
    check(f4.inner_apk == "split_config.arm64_v8a.apk", "换到能解析的内层包", f4.inner_apk)
    check(not f4.error and f4.package, "换包后解析成功", f4.error)

    print("\n== 5. 空容器 / 无扩展名 ==")
    p5 = os.path.join(tmp, "empty.xapk")
    with zipfile.ZipFile(p5, "w") as z:
        z.writestr("readme.txt", b"hi")
    f5 = ApkReader(p5).read()
    check("没有找到任何 APK" in f5.error, "空容器给出明确错误", f5.error)
    p6 = os.path.join(tmp, "mystery.dat")
    with zipfile.ZipFile(p6, "w") as z:
        z.writestr("app/base.apk", base)
    f6 = ApkReader(p6).read()
    check(f6.container_kind == "ZIP" and f6.package, "无扩展名按内容识别", f6.container_kind)

    print("\n== 6. 图标: 查不到时不许乱抓图 / split 资源表可合并 ==")
    # 6a. 清单声明的 icon id 在资源表里没有条目时, 以前会从 res/ 里随手挑一张
    #     (高德 .apks 就显示成了 progress_view_close_white.png), 现在必须留空。
    with zipfile.ZipFile(BASE_APK) as bz:
        info = ApkInfo(path=BASE_APK)
        ApkReader._load_icon(info, bz, ResourceTable(), 0x7F00FFFF, 0, bz.namelist())
        check(not info.icon_bytes, "资源表查不到图标时不拿无关图片顶替",
              info.icon_path)
        check(info.icon_from_resource is False, "未标记为从资源取到")

        # 6b. 资源表里真有条目时仍然正常取图
        table = ResourceTable()
        png = next(n for n in bz.namelist()
                   if n.lower().endswith(".png") and bz.getinfo(n).file_size > 2000)
        table._entries[0x7F00FFFF] = [Entry(3, 0, png, 0, 0, "", "")]
        info2 = ApkInfo(path=BASE_APK)
        ApkReader._load_icon(info2, bz, table, 0x7F00FFFF, 0, bz.namelist())
        check(info2.icon_bytes and info2.icon_path == png, "有条目时正常读到图标",
              info2.icon_path)

    # 6c. 多张资源表 / 多个内层 ZIP 合并查找
    import io as _io
    t1 = ResourceTable(); t2 = ResourceTable()
    t2._entries[0x7F001234] = [Entry(3, 0, "res/x.png", 0, 0, "", "")]
    ma = _MultiArsc([t1, t2])
    check(len(_MultiArsc([t1, t2]).entries(0x7F001234)) == 1, "多资源表按顺序合并",
          len(ma.entries(0x7F001234)))
    b1 = _io.BytesIO(); b2 = _io.BytesIO()
    with zipfile.ZipFile(b1, "w") as z: z.writestr("a.txt", b"A")
    with zipfile.ZipFile(b2, "w") as z: z.writestr("b.txt", b"B")
    mz = _MultiZip([zipfile.ZipFile(b1), zipfile.ZipFile(b2)])
    check(mz.read("b.txt") == b"B", "虚拟 ZIP 能读到第二个内层包里的文件")
    check(mz.getinfo("b.txt").file_size == 1, "虚拟 ZIP 的 getinfo 走对了包")

    # 6d. 真实样本(本机有才测): 高德 .apks 的图标只存在于 xxhdpi split
    real = r"C:\Users\D\Desktop\高德地图V16.12.0.1395谷歌版.apks"
    if os.path.isfile(real):
        fr = ApkReader(real).read()
        check(fr.icon_from_resource and fr.icon_split == "split_config.xxhdpi.apk",
              "真实 .apks: 图标从 xxhdpi 分包取到", (fr.icon_split, fr.icon_path))
        check("v3_icon.png" in (fr.icon_path or ""), "真实 .apks: 图标文件正确",
              fr.icon_path)
    else:
        print("  [skip] 本机没有高德 .apks 样本")

    print("\n== 7. 改名保留扩展名 ==")
    loader = importlib.machinery.SourceFileLoader("apksee_b", SRC)
    spec = importlib.util.spec_from_loader("apksee_b", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["apksee_b"] = mod
    loader.exec_module(mod)
    cases = {"a.xapk": ".xapk", "a.xapk.1": ".xapk", "a.apks": ".apks",
             "a.apkm(2).1": ".apkm", "a.apk": ".apk", "a.apk.1.1": ".apk",
             "app": ".apk"}
    bad = {k: (mod._rename_ext(k), v) for k, v in cases.items() if mod._rename_ext(k) != v}
    check(not bad, "扩展名保留规则", bad)
    check(mod._bundle_like_name("x.xapk.1"), "分发器认得改过名的 xapk")
    check(not mod._bundle_like_name("x.apk.1"), "apk 不会被当成容器")

    # 真实文件改名: 容器不能被改成 .apk
    p7 = os.path.join(tmp, "rename_me.xapk")
    make_flat(p7, base)
    ok, dst = mod.rename_by_app_cli(p7)
    check(ok and dst.lower().endswith(".xapk"), "右键改名保留 .xapk", dst)
    check(os.path.exists(dst) if ok else False, "改名后文件存在", dst)

    print("\n" + ("全部通过" if not FAILS else "失败 %d 项: %r" % (len(FAILS), FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())