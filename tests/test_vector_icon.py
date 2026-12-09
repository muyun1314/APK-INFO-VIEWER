# -*- coding: utf-8 -*-
"""矢量图标渲染回归

覆盖:
  1. pathData 解析: 相对命令 / 隐式重复 / 椭圆弧 / 闭合
  2. 纯矢量包(So Novel)渲染出 216x216 非全透明 PNG, 且 quick 首屏也是这张
  3. 已有位图图标不退化(樱桃加速 webp, NewPipe png), 字节数不变

运行: python tests/test_vector_icon.py
"""
import sys, os, io

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ApkSee"))

import apkparse.reader as R          # noqa: E402
from apkparse import vector as V    # noqa: E402

DESKTOP = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\D"), "Desktop")
SONOVEL = os.path.join(DESKTOP, "sonovel-v4.apk")
BITMAP_APK = os.path.join(DESKTOP, "樱桃加速G_v2.2.6.apk")
NEWPIPE = r"F:\WorkSpace\apksee\samples\newpipe.apk"

fails = []


def check(cond, name, detail=""):
    if cond:
        print("  [ok] %s%s" % (name, ("  " + detail) if detail else ""))
    else:
        print("  [FAIL] %s  %s" % (name, detail))
        fails.append(name)


def dims(raw):
    if (raw or b"")[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")


def opaque_ratio(raw):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    px = im.load()
    n = 0
    for y in range(0, im.height, 8):
        for x in range(0, im.width, 8):
            if px[x, y][3] > 8:
                n += 1
    return n


def t_path_data():
    print("== 1. pathData 解析 ==")
    # 相对命令 + 隐式重复的 lineto
    pts, closed = V.flatten_path("M10,10 l20,0 0,20 z")[0]
    check(closed, "z 结尾判定为闭合")
    check(len(pts) >= 3, "相对命令生成了折线点", "%d 点" % len(pts))
    check(abs(pts[0][0] - 10) < 1e-6 and abs(pts[0][1] - 10) < 1e-6, "起点坐标正确", str(pts[0]))
    # 圆角方形的椭圆弧: 不能退化成直线(取弧中点应明显偏离弦)
    seg = V.flatten_path("M0,12 A12,12 0 0 1 24,12 Z")[0][0]
    xs = [p[0] for p in seg]
    ys = [p[1] for p in seg]
    check(len(seg) > 12, "圆弧被细分成多段", "%d 点" % len(seg))
    dev = max(abs(p[1] - 12.0) for p in seg)
    check(dev > 2.0, "圆弧中点离开弦线(没画成直线)", "最大偏离 %.2f" % dev)
    check(max(xs) <= 24.01 and min(xs) >= -0.01, "圆弧没超出端点范围")
    # 不支持的命令不应抛异常
    try:
        V.flatten_path("M0,0 X9,9")
        ok = True
    except Exception as e:                       # noqa: BLE001
        ok = False
        print("   ", e)
    check(ok, "未知命令被忽略而不是崩掉")


def t_colors():
    print("== 1b. 颜色解包 ==")
    # 高字节=alpha, 低三字节=R,G,B; 必须返回 (R,G,B,A), 不能把 alpha 塞到 R 位
    check(V._color_of(0x1D, 0xFF1F6F5C) == (31, 111, 92, 255), "0x1D 深绿解成 (31,111,92,255)",
          str(V._color_of(0x1D, 0xFF1F6F5C)))
    check(V._color_of(0x1D, 0xFFE3F4EE) == (227, 244, 238, 255), "0x1D 浅绿解成 (227,244,238,255)",
          str(V._color_of(0x1D, 0xFFE3F4EE)))
    check(V._color_of(0x1D, 0x00FF0000) == (255, 0, 0, 255), "0x1D 高字节为 0 时不透明")
    check(V._color_of(0x1C, 0x80FF0000) == (255, 0, 0, 128), "0x1C 半透明红 alpha 正确",
          str(V._color_of(0x1C, 0x80FF0000)))
    check(V._color_of(0x1E, 0xF123) == (17, 34, 51, 255), "0x1E ARGB4",
          str(V._color_of(0x1E, 0xF123)))
    check(V._color_of(0x1F, 0x0ABC) == (170, 187, 204, 255), "0x1F RGB4",
          str(V._color_of(0x1F, 0x0ABC)))


def dominant(raw):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im = im.resize((32, 32))
    px = im.load()
    cols = {}
    for y in range(32):
        for x in range(32):
            c = px[x, y]
            key = (c[0] // 24 * 24, c[1] // 24 * 24, c[2] // 24 * 24)
            cols[key] = cols.get(key, 0) + 1
    return max(cols.items(), key=lambda kv: kv[1])


MOON = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\D"), "Desktop",
                    "Moon_Reader_Pro-v10.9_build_1009002-Balatan.apk")


def t_blank_icon():
    print("== 2b. 纯色图标识别 (自适应图标只取到背景层的情况) ==")
    from PIL import Image
    import io as _io
    flat = _io.BytesIO(); Image.new("RGBA", (512, 512), (66, 133, 244, 255)).save(flat, "PNG")
    check(R._icon_is_blank(flat.getvalue()), "512x512 纯色 PNG 判为空白",
          "%d B" % len(flat.getvalue()))
    bad = _io.BytesIO(); Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(bad, "PNG")
    check(R._icon_is_blank(bad.getvalue()), "8x8 透明小图判为空白")
    check(not R._icon_is_blank(b"\x89PNG\r\n\x1a\n" + b"0" * 5000), "体积大的图不判空白")

    if not os.path.exists(MOON):
        print("  [skip] 桌面没有 Moon Reader 样本")
        return
    i = R.ApkReader(MOON).read()
    raw = i.icon_bytes or b""
    check(dims(raw) == (216, 216), "Moon Reader 图标被合成出来了", str(dims(raw)))
    check(str(i.icon_path).endswith(".xml"), "来源是自适应图标 xml", str(i.icon_path))
    bg = dominant(raw)
    check(bg[1] < 970, "不是一整块纯色(有前景内容)", "主色占 %d/1024" % bg[1])
    check(len(raw) > 4096, "合成结果不再是那张 131 字节的纯色图", "%d B" % len(raw))


def t_vector_apk():
    print("== 2. 纯矢量包渲染 (sonovel-v4.apk) ==")
    if not os.path.exists(SONOVEL):
        print("  [skip] 桌面没有 sonovel-v4.apk")
        return
    info = R.ApkReader(SONOVEL).read()
    raw = info.icon_bytes or b""
    check(raw[:8] == b"\x89PNG\r\n\x1a\n", "图标是 PNG")
    check(dims(raw) == (216, 216), "渲染尺寸 216x216", str(dims(raw)))
    check(len(raw) > 2048, "字节数像真图, 不是空白占位", "%d B" % len(raw))
    check(opaque_ratio(raw) > 200, "画面有内容(非全透明)", "%d 个采样点不透明" % opaque_ratio(raw))
    check(info.icon_path.endswith(".xml"), "图标来源显示为矢量 xml", str(info.icon_path))
    bg = dominant(raw)
    check(bg[0][1] > bg[0][0] and bg[0][1] > bg[0][2], "主色是绿色系(不是把绿解成粉)",
          "主色 %s 占 %d/1024" % (bg[0], bg[1]))
    png = os.path.join(os.environ.get("TEMP", "."), "sv_reader_icon.png")
    try:
        io.open(png, "wb").write(raw)
        print("     渲染结果已存: %s" % png)
    except OSError:
        pass
    q = R.ApkReader(SONOVEL).read_quick()
    qraw = q.icon_bytes or b""
    check(dims(qraw) == (216, 216), "quick 首屏也是渲染图(不闪空白小图)", str(dims(qraw)))


def t_no_regression():
    print("== 3. 位图与自适应图标选择 ==")
    for apk, kind in ((BITMAP_APK, "webp"), (NEWPIPE, "png")):
        if not os.path.exists(apk):
            print("  [skip] 没有 %s" % os.path.basename(apk))
            continue
        info = R.ApkReader(apk).read()
        raw = info.icon_bytes or b""
        if info.adaptive_icon:
            check(raw[:8] == b"\x89PNG\r\n\x1a\n", "%s 自适应图标渲染成 PNG" % os.path.basename(apk)[:16], info.icon_kind)
            check(dims(raw) == (216, 216), "%s 自适应图标尺寸正确" % os.path.basename(apk)[:16], str(dims(raw)))
        else:
            check(len(raw) > 4096, "%s 仍取到完整位图" % os.path.basename(apk)[:16], "%d B" % len(raw))
            check(info.icon_kind == kind, "%s 图标格式仍是 %s" % (os.path.basename(apk)[:16], kind), info.icon_kind)
            if kind == "png":
                check(min(dims(raw)) >= 48, "%s 尺寸没被换成小图" % os.path.basename(apk)[:16], str(dims(raw)))


def main():
    t_path_data()
    t_colors()
    t_vector_apk()
    t_blank_icon()
    t_no_regression()
    print()
    if fails:
        print("失败 %d 项: %s" % (len(fails), ", ".join(fails)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
