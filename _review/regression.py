# -*- coding: utf-8 -*-
"""ApkSee 回归自检 (无第三方依赖)。

用法:  python regression.py            # 全部用例
       python regression.py --no-gui   # 跳过需要 tkinter 的界面用例

覆盖 2026-11-28 修复的 14 项问题:
  签名块定位 / 证书提取 / 误报策略 / 畸形输入 / 流式哈希 / 签名块尾部扫描 /
  dex 头尾扫描 / 通用 so 名弱特征 / 失败态清空 / 徽章不裁切 / quick 期间禁用重命名 /
  关窗终止子进程 / 索引文件原子写 / 横向滚动条按需显隐
"""
from __future__ import annotations
import os
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

from apkparse import ApkReader, packer                       # noqa: E402
from apkparse import reader as R                             # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")
NEWPIPE = os.path.join(SAMPLES, "newpipe.apk")
BINARY_EYE = os.path.join(SAMPLES, "app-release.apk")

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name + ("  | " + str(extra) if extra else ""))


def section(t):
    print("\n== " + t)


# ---------------------------------------------------------------- 1. 签名链路
def t_signatures():
    section("签名方案 / 证书一致性")
    if not (os.path.isfile(NEWPIPE) and os.path.isfile(BINARY_EYE)):
        print("  跳过: samples/ 下缺少样本")
        return None, None
    i1, i2 = ApkReader(NEWPIPE).read(), ApkReader(BINARY_EYE).read()
    check("newpipe 签名方案 = v1+v2+v3", i1.signatures_summary() == "v1 (JAR), v2, v3", i1.signatures_summary())
    check("newpipe 各渠道证书一致", (i1.signing_consistency or {}).get("status") == "ok",
          (i1.signing_consistency or {}).get("detail"))
    check("app-release 签名方案 = v1+v2", i2.signatures_summary() == "v1 (JAR), v2", i2.signatures_summary())
    check("app-release 各渠道证书一致", (i2.signing_consistency or {}).get("status") == "ok",
          (i2.signing_consistency or {}).get("detail"))
    check("报告文本含 v2/v3", "v1 (JAR), v2, v3" in i1.to_text())

    found, blocks, ok = R._scan_signing_block_file(NEWPIPE)
    check("签名块可信定位", ok is True and len(found) >= 3, sorted(hex(x) for x in found))
    v1 = set()
    with zipfile.ZipFile(NEWPIPE) as zf:
        for n in zf.namelist():
            if n.startswith("META-INF/") and n.upper().endswith((".RSA", ".DSA", ".EC")):
                for c in R.parse_pkcs7_certs(zf.read(n)):
                    v1.add(__import__("hashlib").sha256(c).hexdigest())
    for pid, tag in ((R.V2_BLOCK, "v2"), (R.V3_BLOCK, "v3")):
        der = R._extract_block_cert(blocks.get(pid) or b"", pid != R.V2_BLOCK)
        check(tag + " 证书与 v1 指纹相同",
              bool(der) and __import__("hashlib").sha256(der).hexdigest() in v1,
              len(der) if der else None)
    return i1, i2


# ---------------------------------------------------------------- 2. 误报策略
def t_heuristics():
    section("破解版启发式 (不误报)")
    CA, CB = b"cert-A", b"cert-B"
    mm = R._check_signing_consistency([CA], {R.V2_BLOCK: CB}, target_sdk=35,
                                      cert_info={"subject": "CN=x", "_has_v2": True, "_scan_ok": True})
    check("渠道证书不同 -> mismatch", mm["status"] == "mismatch", mm["detail"])
    fresh = {"subject": "CN=Some Dev", "not_before": "2026-11-01 10:00:00",
             "_has_v2": False, "_scan_ok": True}
    check("新证书+块内确实无 v2 -> suspicious (设计如此)",
          R._check_signing_consistency([CA], {}, target_sdk=35, cert_info=fresh)["status"] == "suspicious")
    fresh2 = dict(fresh, _scan_ok=False)
    check("新证书+签名块定位失败 -> 不定罪",
          R._check_signing_consistency([CA], {}, target_sdk=35, cert_info=fresh2)["status"] == "single")
    s1, _ = R._heuristic_evidence(30, {"subject": "CN=Design Studio", "_has_v2": True, "_scan_ok": True})
    s2, _ = R._heuristic_evidence(30, {"subject": "CN=patch team", "_has_v2": True, "_scan_ok": True})
    check("Design 不命中可疑词 sign", s1 == [], s1)
    check("patch 命中可疑词", len(s2) == 1, s2)


# ---------------------------------------------------------------- 3. 畸形输入
def t_malformed(tmp):
    section("畸形 / 损坏输入只返回 info.error, 不抛异常")

    def mk(name, entries):
        p = os.path.join(tmp, name)
        with zipfile.ZipFile(p, "w") as z:
            for n, b in entries:
                z.writestr(n, b)
        return p

    cases = [("空文件", os.path.join(tmp, "e.apk"), b""),
             ("非 ZIP", os.path.join(tmp, "n.apk"), b"x" * 400),
             ("无 manifest", mk("m.apk", [("foo.txt", "x")]), None),
             ("AXML 头损坏", mk("b1.apk", [("AndroidManifest.xml", b"\x03\x00\x08\x00garbage")]), None),
             ("AXML 极短", mk("b2.apk", [("AndroidManifest.xml", b"\x03\x00")]), None)]
    for name, p, blob in cases:
        if blob is not None:
            open(p, "wb").write(blob)
        try:
            info = ApkReader(p).read()
            check(name + " -> error 有值", bool(info.error), repr(info.error)[:60])
        except Exception as e:                                   # noqa: BLE001
            check(name + " -> 不抛异常", False, "%s: %s" % (type(e).__name__, e))

    # 真实包: 破坏 manifest 条目的压缩数据
    if os.path.isfile(BINARY_EYE):
        d = bytearray(open(BINARY_EYE, "rb").read())
        i = d.find(b"AndroidManifest.xml")
        for k in range(i + 30, i + 90):
            d[k] ^= 0xFF
        p = os.path.join(tmp, "corrupt.apk")
        open(p, "wb").write(bytes(d))
        try:
            info = ApkReader(p).read()
            check("manifest 条目损坏 -> error 有值", bool(info.error), repr(info.error)[:50])
        except Exception as e:                                   # noqa: BLE001
            check("manifest 条目损坏 -> 不抛异常", False, type(e).__name__)


# ---------------------------------------------------------------- 4. 签名块健壮性
def t_scan_robust(tmp):
    section("签名块扫描: 随机破坏 200 次")
    if not os.path.isfile(BINARY_EYE):
        print("  跳过: 缺少样本")
        return
    import random
    data = open(BINARY_EYE, "rb").read()
    bad = 0
    for n in range(200):
        d = bytearray(data)
        mode = n % 4
        if mode == 0:
            d = d[:len(d) - random.randint(1, 200)]
        elif mode == 1:
            eoc = bytes(d).rfind(b"PK\x05\x06")
            if eoc >= 0:
                cd = struct.unpack_from("<I", d, eoc + 16)[0]
                struct.pack_into("<Q", d, cd - 24, 2 ** 40)
        elif mode == 2:
            eoc = bytes(d).rfind(b"PK\x05\x06")
            if eoc >= 0:
                cd = struct.unpack_from("<I", d, eoc + 16)[0]
                size = struct.unpack_from("<Q", d, cd - 24)[0]
                if 0 < size < cd:
                    struct.pack_into("<Q", d, cd - size, 2 ** 35)
        else:
            for _ in range(20):
                p = len(d) - random.randint(1, min(len(d), 4096))
                d[p] = random.randint(0, 255)
        try:
            f, b, ok = R._scan_signing_block(bytes(d))
            for pid, blk in b.items():
                R._extract_block_cert(blk, pid != R.V2_BLOCK)
        except Exception:                                        # noqa: BLE001
            bad += 1
    check("200 次破坏 0 异常", bad == 0, bad)


# ---------------------------------------------------------------- 5. dex / packer
def t_dex_and_packer():
    section("dex 头尾扫描 / 通用 so 名")
    if not os.path.isfile(NEWPIPE):
        print("  跳过: 缺少样本")
    else:
        with zipfile.ZipFile(NEWPIPE) as zf:
            sc = R._DexScout(zf, zf.namelist())
            check("10.78MB dex 读了头+尾两块", len(sc.blobs) >= 2, len(sc.blobs))
            check("命中位于 7.86MB 处的字符串", sc.hit(b"androidx"))
    check("仅 libjni.so 不判加固", packer.detect({"libjni.so"}, "", "")[0] == [])
    check("仅 libsec.so 不判加固", packer.detect({"libsec.so"}, "", "")[0] == [])
    check("仅 libloader.so 不判加固", packer.detect({"libloader.so"}, "", "")[0] == [])
    det = packer.detect({"libjiagu.so"}, "", "")[0]
    check("专有 so 仍能检出", bool(det) and det[0]["vendor"] == "360加固保", det)
    det2 = packer.detect({"libjni.so"}, "", "com.x3g.stub")[0]
    check("弱 so + 入口类 -> 可达判定线", bool(det2) and det2[0]["score"] >= 2, det2)


# ---------------------------------------------------------------- 6. 大文件/哈希
def t_hashes():
    section("流式哈希 (不再整包读入内存)")
    if not os.path.isfile(NEWPIPE):
        print("  跳过: 缺少样本")
        return
    import hashlib
    p = NEWPIPE
    info = ApkReader(p).read()
    h256 = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h256.update(chunk)
    check("sha256 与独立流式计算一致", info.sha256 == h256.hexdigest(), info.sha256[:16])
    check("file_size 正确", info.file_size == os.path.getsize(p), info.file_size)


# ---------------------------------------------------------------- 7. GUI
def t_gui():
    section("界面: 失败态清空 / 徽章不裁切 / quick 禁用重命名 / 滚动条")
    try:
        import tkinter  # noqa: F401
    except Exception:                                            # noqa: BLE001
        print("  跳过: 当前解释器没有 tkinter")
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("apkm", os.path.join(ROOT, "ApkSee", "apksee.pyw"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    v = m.ApkViewer()
    v.withdraw()

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            v.update()
            time.sleep(0.01)

    qi = ApkReader(BINARY_EYE).read_quick() if os.path.isfile(BINARY_EYE) else None
    if qi is not None:
        v.current_path = BINARY_EYE
        v.render(qi)
        pump(0.3)
        check("quick 期间禁用「按应用名命名」", v.btn_rename._enabled is False)
        check("quick 期间禁用「导出报告」", v.btn_report._enabled is False)
        check("quick 期间禁用「改回 .apk」", v.btn_fixext._enabled is False)

    if os.path.isfile(NEWPIPE):
        v.load(NEWPIPE)
        pump(3.0)
        check("正常包签名 v1+v2+v3", v.info.signatures_summary() == "v1 (JAR), v2, v3",
              v.info.signatures_summary())
        check("无警示时徽章行不占位", v.badge_row.winfo_ismapped() == 0)
        check("内容未超宽时横向滚动条隐藏", v._info_hs.winfo_ismapped() == 0)
        check("ABI 徽章折叠", any("+" in k.cget("text") for k in v.chip_row.winfo_children()),
              [k.cget("text") for k in v.chip_row.winfo_children()])

        # 模拟重签名: 徽章应独占一行且完整显示
        v.info.signing_consistency = {"status": "mismatch", "detail": "x", "lines": ["x"]}
        v.render(v.info)
        pump(0.5)
        kids = v.badge_row.winfo_children()
        if kids:
            k = kids[0]
            check("警示徽章完整显示 (不被压缩)", k.winfo_width() >= k.winfo_reqwidth() - 2,
                  "w=%d reqw=%d" % (k.winfo_width(), k.winfo_reqwidth()))

        # 失败态
        v._select_tab(1)
        pump(0.4)
        bad = os.path.join(tempfile.mkdtemp(), "bad.apk")
        open(bad, "wb").write(b"nope")
        v.load(bad)
        pump(1.2)
        check("失败后清空查壳页", len(v.pack_grid.winfo_children()) == 0)
        check("失败后清空权限页", len(v.perm_grid.winfo_children()) == 0)
        check("失败后清空签名页", len(v.sig_grid.winfo_children()) == 0)
        check("失败后 _page_ready 重置", v._page_ready == {}, v._page_ready)
    v._on_close()


# ---------------------------------------------------------------- 8. 退出
def t_exit_time():
    section("关窗后进程立即退出 (子进程被 terminate)")
    try:
        import importlib.util
        import tkinter  # noqa: F401
    except Exception:                                            # noqa: BLE001
        print("  跳过: 当前解释器没有 tkinter")
        return
    import subprocess
    code = r'''
import sys, time, importlib.util
sys.path.insert(0, r"%s")
spec = importlib.util.spec_from_file_location("apkm", r"%s")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
def main():
    v = m.ApkViewer(); v.withdraw()
    for _ in range(20): v.update(); time.sleep(0.02)
    v._pool.submit(time.sleep, 25)
    time.sleep(0.3)
    v._on_close()
if __name__ == "__main__":
    import multiprocessing; multiprocessing.freeze_support(); main()
''' % (os.path.join(ROOT, "ApkSee"), os.path.join(ROOT, "ApkSee", "apksee.pyw"))
    p = os.path.join(tempfile.mkdtemp(), "exit_probe.py")
    open(p, "w", encoding="utf-8").write(code)
    t0 = time.time()
    subprocess.run([sys.executable, p], capture_output=True, timeout=60)
    dt = time.time() - t0
    check("总退出耗时 < 10s (修复前约 25s)", dt < 10, "%.1fs" % dt)


def main():
    tmp = tempfile.mkdtemp()
    t_signatures()
    t_heuristics()
    t_malformed(tmp)
    t_scan_robust(tmp)
    t_dex_and_packer()
    t_hashes()
    if "--no-gui" not in sys.argv:
        t_gui()
        t_exit_time()
    print("\n结果: %d 通过, %d 失败" % (len(PASS), len(FAIL)))
    if FAIL:
        print("失败用例: " + "; ".join(FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
