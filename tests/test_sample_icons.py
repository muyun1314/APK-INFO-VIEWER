# -*- coding: utf-8 -*-
"""Regression checks for the APK icon/name failures in 测试用/.

覆盖本批 6 个样本:
  ZArchiver Pro  — 矢量前景引用 @android:color/white(框架颜色) 才能画出白色 "ZA"
  小苹果影视      — 自适应前景 <inset drawable=... inset="18%"> 包着位图
  数据清理        — android:icon 是 Slime 位图, roundIcon 是旧的绿色机器人 adaptive-icon;
                    实机显示 icon, 不能拿 roundIcon 顶替(同时覆盖矢量镂空/透明描边修复)
  极巧立算        — <foreground> 里内联 <inset> + 位图前景 + 渐变背景
  欧路词典        — <shape><gradient> 背景 + <gradient> 子元素 <item> 停靠点;
                    应用名应取简体默认值"欧路词典"而不是 zh-TW 的"歐路翻譯"
  电工计算器      — ZIP 条目 CRC 错误但数据完好, 资源表/图标/中文名仍要能读出来
"""
import glob
import io
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

from PIL import Image  # noqa: E402
from apkparse.reader import ApkReader  # noqa: E402

SAMPLES = os.path.join(ROOT, "测试用")
FAILS = []

EXPECT = {
    "ru.zdevs.zarchiver.pro": {"name": "ZArchiver Pro", "adaptive": True, "size": (216, 216)},
    "com.LittleAppleTVBox.mobile": {"name": "小苹果影视盒子", "adaptive": True, "size": (216, 216)},
    "com.goldslime.diskclean": {"name": "数据清理", "adaptive": False, "size": (256, 256)},
    "com.jessen.unitsconverter": {"name": "极巧立算", "adaptive": True, "size": (216, 216)},
    "com.eusoft.eudic": {"name": "欧路词典", "default": "欧路词典", "adaptive": True, "size": (216, 216)},
    "it.Ettore.calcolielettrici": {"name": "电工计算器", "default": "Electrical Calculations",
                                     "adaptive": False, "size": (192, 192)},
}


def check(ok, label, detail=""):
    tail = ("  " + str(detail)) if detail != "" and detail is not None else ""
    print(("  [ok] " if ok else "  [FAIL] ") + label + tail)
    if not ok:
        FAILS.append(label)


def count(im, pred):
    return sum(1 for y in range(im.height) for x in range(im.width) if pred(im.getpixel((x, y))))


def main():
    apks = sorted(glob.glob(os.path.join(SAMPLES, "*.apk")))
    if not apks:
        print("[skip] tests/../测试用 中没有 APK 样本")
        return 0

    seen = set()
    for path in apks:
        info = ApkReader(path).read()
        quick = ApkReader(path).read_quick()
        pkg = info.package
        seen.add(pkg)
        label = os.path.basename(path)
        exp = EXPECT.get(pkg)
        if exp is None:
            print("  [skip] 未登记样本: %s (%s)" % (label, pkg))
            continue

        raw = info.icon_bytes or b""
        try:
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
        except Exception as exc:
            check(False, label + " 可读取图标", repr(exc))
            continue

        check(info.app_name == exp["name"], label + " 应用名=" + exp["name"], repr(info.app_name))
        if "default" in exp:
            check(info.app_name_default == exp["default"], label + " 默认名=" + exp["default"],
                  repr(info.app_name_default))
        check(info.adaptive_icon == exp["adaptive"], label + " adaptive 标记", info.adaptive_icon)
        check(image.size == exp["size"], label + " 输出尺寸 " + str(exp["size"]), str(image.size))
        check(info.icon_kind == "png" and raw.startswith(b"\x89PNG\r\n\x1a\n"),
              label + " 输出 PNG")
        check(quick.icon_bytes == raw and quick.icon_path == info.icon_path and quick.app_name == info.app_name,
              label + " 快速预览与完整解析一致")
        if exp["adaptive"]:
            check(image.getpixel((0, 0))[3] == 0, label + " 圆角外透明", str(image.getpixel((0, 0))))

        if pkg == "ru.zdevs.zarchiver.pro":
            # @android:color/white 解析不出时白色 ZA 字整块消失
            white = count(image, lambda p: p[3] > 200 and p[0] > 240 and p[1] > 240 and p[2] > 240)
            check(white > 2500, label + " 白色 ZA 字可见(框架白色已解析)", white)
        elif pkg == "com.LittleAppleTVBox.mobile":
            green = count(image, lambda p: p[3] > 200 and p[1] > 150 and p[0] < 100)
            check(green > 8000, label + " 绿苹果前景可见(inset 已渲染)", green)
            check(image.getpixel((10, 108))[:3] == (255, 255, 255), label + " 白色背景",
                  str(image.getpixel((10, 108))))
        elif pkg == "com.goldslime.diskclean":
            # 实机启动器显示的是 android:icon 的 Slime 位图; roundIcon 里留着旧的
            # 绿色机器人 adaptive-icon, 不能拿它顶替 icon。
            col = count(image, lambda p: p[3] > 200 and p[0] > 150 and p[2] > 100
                        and abs(p[0] - p[1]) > 20)
            check(col > 2000, label + " 显示 Slime 彩色字样图标", col)
            check(image.getpixel((128, 20))[:3] == (255, 255, 255), label + " 白色背景",
                  str(image.getpixel((128, 20))))
            green = count(image, lambda p: p[3] > 200 and p[1] > p[0] + 40 and p[1] > p[2] + 40)
            check(green < 200, label + " 不是 roundIcon 的绿色机器人旧图标", green)
            check(image.size == (256, 256), label + " 取 icon 位图原尺寸", str(image.size))
        elif pkg == "com.jessen.unitsconverter":
            white = count(image, lambda p: p[3] > 200 and p[0] > 240 and p[1] > 240 and p[2] > 240)
            check(white > 1500, label + " 白色运算符可见(内联 inset 前景已渲染)", white)
            bg = image.getpixel((10, 108))
            check(bg[2] > 180 and bg[0] < 80, label + " 蓝色渐变背景", str(bg))
        elif pkg == "com.eusoft.eudic":
            white = count(image, lambda p: p[3] > 200 and p[0] > 230 and p[1] > 230 and p[2] > 230)
            check(white > 2000, label + " 白色圆环/字母可见(渐变停靠点已解析)", white)
            bg = image.getpixel((10, 108))
            check(bg[2] > 170 and bg[2] > bg[0] + 80, label + " 蓝色渐变背景", str(bg))
            check("歐路翻譯" != info.app_name, label + " 不拿繁体名顶替简体名", repr(info.app_name))
        elif pkg == "it.Ettore.calcolielettrici":
            check(image.size == (192, 192), label + " 图标从 CRC 错误的条目读出", str(image.size))
            mid = image.getpixel((96, 96))
            check(mid[3] > 200, label + " 图标居中不透明(圆形图标已读出)", str(mid))

    check(set(EXPECT).issubset(seen), "覆盖所有指定 APK 包",
          "missing=%s" % sorted(set(EXPECT) - seen))
    if FAILS:
        print("失败 %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())