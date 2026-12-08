# -*- coding: utf-8 -*-
"""边界回归: 多层后缀改名、设置窗口单实例标题、矢量 <group> 变换、签名块定位、
dex 扫描内存上限、占位符数字规则、文件名净化。

这些点 2.1.6 之前都是"看着能用其实会错"的地方, 单独拎出来测, 免得再退化。
跑法: python tests/test_edge_cases.py
"""
import importlib.machinery
import importlib.util
import io
import os
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

fails = []


def check(ok, msg, extra=""):
    if ok:
        print("  [ok] %s  %s" % (msg, extra))
    else:
        print("  [FAIL] %s  %s" % (msg, extra))
        fails.append(msg)


def load_main():
    src = os.path.join(ROOT, "ApkSee", "apksee.pyw")
    loader = importlib.machinery.SourceFileLoader("apksee_edge", src)
    spec = importlib.util.spec_from_loader("apksee_edge", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def t_rename_suffix():
    print("== 1. 多层后缀还原 .apk ==")
    m = load_main()
    cases = [
        ("base.apk", "base.apk"),
        ("base.apk.1", "base.apk"),
        ("base.apk.1.1.1", "base.apk"),
        ("base.apk(3).1", "base.apk"),
        ("base.apk.1(3).1", "base.apk"),
        ("base.apk(1)(1).1", "base.apk"),
        ("专注力_M0.apk.1.1", "专注力_M0.apk"),
        ("随便什么名字", "随便什么名字.apk"),
    ]
    for src, want in cases:
        got = m._strip_renamed_suffix(src)
        check(got == want, "%s -> %s" % (src, want), got)
    # 剥法和分发判定必须一致: 能被识别成 APK 的名字, 还原后必须只剩 .apk
    for name in ("x.apk.1.1.1", "x.apk(3).1", "x.apk.1(3).1"):
        check(m._apk_like_name(name) and m._strip_renamed_suffix(name).lower().endswith(".apk"),
              "%s 分发判定与还原口径一致" % name)


def t_settings_title():
    print("== 2. 设置窗口单实例不依赖中文标题 ==")
    m = load_main()
    d = tempfile.mkdtemp()
    old = os.environ.get("APKDIR")
    os.environ["APKDIR"] = d          # 让标记文件落在临时目录, 不碰真实用户配置
    try:
        m._settings_mark_write(4321)
        got = m._settings_mark_hwnd() if hasattr(m, "_settings_mark_hwnd") else None
        # hwnd 4321 不存在 -> 应返回 0 并清掉标记, 这里主要验证函数不崩
        check(got in (0, None), "失效窗口返回 0", str(got))
    finally:
        if old is None:
            os.environ.pop("APKDIR", None)
        else:
            os.environ["APKDIR"] = old
    src = open(os.path.join(ROOT, "ApkSee", "apksee.pyw"), encoding="utf-8").read()
    check('"设置 - APK INFO"' not in src, "代码里不再硬编码中文设置标题")
    check("APP_TITLE not in buf.value" in src, "改为按 APP_TITLE 后缀判定")


def t_group_matrix():
    print("== 3. 矢量 <group> 变换 ==")
    from apkparse import vector as V

    class A:
        def __init__(self, name, val, t=0x04):
            self.name = name
            self.data_type = t
            self.data = val
            self.raw_value = None
            self.resolved = None

    class E:
        def __init__(self, tag, attrs):
            self.tag = tag
            self.attrs = attrs
            self.children = []

    def f(x):
        import struct
        return struct.unpack("<I", struct.pack("<f", x))[0]

    # 纯平移
    g = E("group", [A("translateX", f(2.0)), A("translateY", f(3.0))])
    m = V._group_matrix(g)
    check(abs(m[4] - 2.0) < 1e-6 and abs(m[5] - 3.0) < 1e-6, "translate 生效", str(m[:2]))

    # 绕 pivot 旋转 90°: (pivot,0) 点不动
    g = E("group", [A("rotation", f(90.0)), A("pivotX", f(5.0)), A("pivotY", f(5.0))])
    m = V._group_matrix(g)
    ax = m[0] * 5.0 + m[2] * 5.0 + m[4]
    ay = m[1] * 5.0 + m[3] * 5.0 + m[5]
    check(abs(ax - 5.0) < 1e-5 and abs(ay - 5.0) < 1e-5, "旋转中心(pivot)保持不动",
          "%.2f,%.2f" % (ax, ay))
    px = m[0] * 6.0 + m[2] * 5.0 + m[4]
    py = m[1] * 6.0 + m[3] * 5.0 + m[5]
    check(abs(px - 5.0) < 1e-5 and abs(py - 6.0) < 1e-5, "顺时针 90° 方向正确",
          "%.2f,%.2f" % (px, py))

    # scale 绕 pivot
    g = E("group", [A("scaleX", f(2.0)), A("scaleY", f(0.5)), A("pivotX", f(2.0)),
                    A("pivotY", f(2.0))])
    m = V._group_matrix(g)
    sx = m[0] * 3.0 + m[2] * 2.0 + m[4]
    sy = m[1] * 3.0 + m[3] * 2.0 + m[5]
    check(abs(sx - 4.0) < 1e-5 and abs(sy - 2.0) < 1e-5, "缩放绕 pivot 生效",
          "%.2f,%.2f" % (sx, sy))

    # 套嵌: 父平移 (1,1) + 子平移 (1,0) 应叠加成 (2,1)
    par = V._group_matrix(E("group", [A("translateX", f(1.0)), A("translateY", f(1.0))]))
    child = V._group_matrix(E("group", [A("translateX", f(1.0))]))
    tot = V._mul(par, child)
    check(abs(tot[4] - 2.0) < 1e-6 and abs(tot[5] - 1.0) < 1e-6, "父子 group 变换叠加",
          "%.2f,%.2f" % (tot[4], tot[5]))

    # 真渲染一遍: 方块放在 group 里平移 12 单位, 红色像素应落在右半边
    class S(A):
        def __init__(self, name, val):
            self.name = name
            self.data_type = 0x03
            self.data = 0
            self.raw_value = val
            self.resolved = None

    class Ctx:
        def color(self, a):
            if a is None:
                return None
            return ((a.data >> 16) & 0xFF, (a.data >> 8) & 0xFF, a.data & 0xFF, 255)

    root = E("vector", [A("viewportWidth", f(24.0)), A("viewportHeight", f(24.0))])
    grp = E("group", [A("translateX", f(12.0))])
    path = E("path", [S("pathData", "M0,0 L5,0 L5,5 L0,5 Z"),
                      A("fillColor", 0xFFFF0000, 0x1D)])
    grp.children.append(path)
    root.children.append(grp)
    img = V._vector_image(Ctx(), root, 216, 0)
    check(img is not None, "带 group 的矢量能画出图", str(img and img.size))
    if img is not None:
        px = img.convert("RGBA").load()
        c = px[int(216 * 15.5 / 24), int(216 * 2.5 / 24)]
        check(c[0] > 200 and c[1] < 60, "平移后的方块落在右半边", str(c))
        c2 = px[int(216 * 2.5 / 24), int(216 * 2.5 / 24)]
        check(c2[3] == 0, "原位置没有被重复画一份", str(c2))


def t_signing_block_locator():
    print("== 4. 签名块定位(注释里藏 EOCD 签名 / 大中央目录) ==")
    from apkparse import reader as R

    def build(comment):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("AndroidManifest.xml", b"\x00" * 64)
            z.writestr("classes.dex", b"\x00" * 256)
            z.comment = comment
        return buf.getvalue()

    plain = build(b"hello")
    found, blocks, ok = R._scan_signing_block(plain)
    check(not ok and not found, "未签名包: 定位到但没有 v2/v3", "ok=%s" % ok)

    # 在 EOCD 注释里塞一个假的 "PK\x05\x06": zipfile 会拒绝, 所以手工追加注释字节,
    # 中央目录偏移先从未加注释的包取, 再验证 cd_hint 能顶住
    cd = None
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        cd = z.start_dir
    import struct
    eocd = plain.rfind(b"PK\x05\x06")
    fake_comment = b"PK\x05\x06" + b"x" * 18
    tricky = plain[:eocd + 20] + struct.pack("<H", len(fake_comment)) + fake_comment
    found, blocks, ok = R._scan_signing_block(tricky, cd_hint=cd)
    check(not ok and not found, "注释里含 EOCD 签名也不误判", "ok=%s" % ok)

    p = os.path.join(tempfile.mkdtemp(), "t.apk")
    open(p, "wb").write(tricky)
    f1, b1, k1 = R._scan_signing_block_file(p)
    check(k1 == ok and f1 == found, "文件路径分支与内存分支同结论", "ok=%s" % k1)


def t_idsig_stem():
    print("== 5. v4 .idsig 文件名还原 ==")
    from apkparse import reader as R
    d = tempfile.mkdtemp()
    base = os.path.join(d, "app.apk")
    open(base + ".idsig", "wb").write(b"x")
    check(R._has_idsig(base), "正常 app.apk 能找到 app.apk.idsig")
    moved = os.path.join(d, "app.apk.1.1.1")
    open(moved, "wb").write(b"PK")
    check(R._has_idsig(moved), "改名成 app.apk.1.1.1 也能找到 app.apk.idsig")


def t_dex_budget():
    print("== 6. dex 扫描总内存上限 ==")
    from apkparse import reader as R
    d = tempfile.mkdtemp()
    p = os.path.join(d, "big.apk")
    big = b"\x00" * (9 * 1024 * 1024)
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(12):
            z.writestr("classes%d.dex" % i if i else "classes.dex", big)
    with zipfile.ZipFile(p) as z:
        s = R._DexScout(z, z.namelist())
    used = sum(len(b) for b in s.blobs)
    check(used <= R._DexScout._BUDGET * 1.05, "12 个 9MB dex 的驻留量不超预算",
          "%.1f MB" % (used / 1048576.0))


def t_placeholder_numeric():
    print("== 7. 占位符数字规则 ==")
    from apkparse import reader as R
    check(R._placeholder_fields("C=CN, O=1, CN=某某") == [], "O=1(公司编号)不算占位符")
    check(R._placeholder_fields("C=CN, CN=1") == ["CN"], "CN=1 仍算占位符")
    check(R._placeholder_fields("C=CN, O=X, CN=某某") == ["O"], "O=X 仍算占位符")


def t_sanitize():
    print("== 8. 文件名净化 ==")
    m = load_main()
    got = m._sanitize("a\x00b\x07c\r\nd")
    check(got == "abcd", "控制字符全部清掉", repr(got))
    check(m._sanitize("a/b:c") == "a_b_c", "非法字符换成下划线", m._sanitize("a/b:c"))


def main():
    t_rename_suffix()
    t_settings_title()
    t_group_matrix()
    t_signing_block_locator()
    t_idsig_stem()
    t_dex_budget()
    t_placeholder_numeric()
    t_sanitize()
    print()
    if fails:
        print("失败 %d 项: %s" % (len(fails), fails))
        sys.exit(1)
    print("全部通过")


if __name__ == "__main__":
    main()
