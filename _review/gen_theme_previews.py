# -*- coding: utf-8 -*-
"""生成 7 套主题的配色预览图（写实软件界面缩略图）。

输出:
  ApkSee/assets/themes/<name>.png   供设置窗口内嵌显示
  docs/theme-previews/<name>.png    供文档/用户直接查看
"""
import importlib.machinery
import importlib.util
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = r"F:\WorkSpace\apksee"
ENTRY = os.path.join(ROOT, "ApkSee", "apksee.pyw")
ASSETS = os.path.join(ROOT, "ApkSee", "assets", "themes")
DOCS = os.path.join(ROOT, "docs", "theme-previews")
os.makedirs(ASSETS, exist_ok=True)
os.makedirs(DOCS, exist_ok=True)

loader = importlib.machinery.SourceFileLoader("apksee_theme_mod", ENTRY)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)


def font(size, bold=False):
    path = r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc"
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


F10, F11, F12B = font(10), font(11), font(12, True)


def rr(d, box, r, fill, outline=None, width=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw(name, t):
    W, H = 640, 336
    img = Image.new("RGB", (W, H), t["BG"])
    d = ImageDraw.Draw(img)
    # 标题栏（用 BG2 稍微区分，右侧最小化/最大化/关闭）
    d.rectangle([0, 0, W, 26], fill=t["BG2"])
    d.text((12, 7), "APK INFO VIEWER 2.0.4", font=F10, fill=t["TEXT2"])
    for i, c in enumerate((t["MUTED"], t["MUTED"], t["ACCENT"])):
        d.ellipse([W - 62 + i * 18, 9, W - 52 + i * 18, 19], fill=c)

    # 顶部按钮栏
    d.rectangle([10, 34, W - 10, 68], fill=t["BG2"])
    x = 18
    rr(d, [x, 40, x + 64, 62], 6, t["ACCENT"])
    d.text((x + 9, 45), "打开 APK", font=F10, fill="#FFFFFF")
    x += 72
    for label, w in (("复制全部", 58), ("导出图标", 58), ("改回.apk", 60), ("设置", 40)):
        rr(d, [x, 40, x + w, 62], 6, t["CARD"], t["STROKE"])
        d.text((x + 5, 45), label, font=F10, fill=t["TEXT"])
        x += w + 6

    # Tab 行（激活项主色底白字）+ 导出报告
    x = 14
    for label, w in (("基本信息", 72), ("查壳/清单", 76), ("权限列表", 72), ("签名/校验", 76)):
        active = label == "基本信息"
        rr(d, [x, 76, x + w, 102], 6, t["ACCENT"] if active else t["CARD_H"])
        d.text((x + 6, 82), label, font=F10, fill="#FFFFFF" if active else t["TEXT2"])
        x += w + 4
    rr(d, [x + 8, 76, x + 80, 102], 6, t["CARD"], t["STROKE"])
    d.text((x + 14, 82), "导出报告", font=F10, fill=t["TEXT"])

    # 英雄卡
    rr(d, [14, 110, W - 14, 186], 10, t["CARD"], t["STROKE"])
    rr(d, [24, 120, 76, 172], 10, t["FIELD"], t["STROKE"])
    d.text((35, 140), "APK", font=F11, fill=t["MUTED"])
    d.text((88, 122), "示例应用", font=F12B, fill=t["TEXT"])
    d.text((88, 145), "com.example.demo", font=F10, fill=t["ACCENT"])
    d.text((24, 168), "路径  C:\\Download\\demo.apk", font=F10, fill=t["MUTED"])

    # 内容卡 + 示例行
    rr(d, [14, 194, W - 14, H - 14], 10, t["CARD"], t["STROKE"])
    rows = [
        ("应用名称", "示例应用"), ("包名", "com.example.demo"),
        ("版本", "1.2.3 (1023)"), ("签名", "v1 + v2 + v3"),
        ("架构", "arm64-v8a / armeabi-v7a"), ("SHA-256", "7a9c...e1f4"),
    ]
    for i, (k, v) in enumerate(rows):
        y = 208 + i * 19
        d.text((26, y), k, font=F10, fill=t["MUTED"])
        d.text((130, y), v, font=F10, fill=t["TEXT2"])
        d.line([24, y + 16, W - 24, y + 16], fill=t["STROKE"], width=1)
    # 右下角主色小徽章，突出主题色
    rr(d, [W - 118, 286, W - 26, 312], 6, t["ACCENT"])
    d.text((W - 108, 292), "签名校验通过", font=F10, fill="#FFFFFF")

    out1 = os.path.join(ASSETS, name + ".png")
    out2 = os.path.join(DOCS, name + ".png")
    img.save(out1)
    img.save(out2)
    print("%-8s %s" % (name, out1))


for key in m.THEME_ORDER:
    draw(key, m.THEMES[key])
