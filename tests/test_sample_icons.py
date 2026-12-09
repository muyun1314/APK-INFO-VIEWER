# -*- coding: utf-8 -*-
"""Regression checks for the APK icon failures in 测试用/."""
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


def check(ok, label, detail=""):
    print(("  [ok] " if ok else "  [FAIL] ") + label + (("  " + detail) if detail else ""))
    if not ok:
        FAILS.append(label)


def main():
    apks = sorted(glob.glob(os.path.join(SAMPLES, "*.apk")))
    if not apks:
        print("[skip] tests/../测试用 中没有 APK 样本")
        return 0

    expected = {
        "com.duolingo",
        "com.lightmeter.precise",
        "com.workbuddy.moneybook",
        "com.sjrulertoolhh.cn",
        "com.lemurbrowser.exts",
        "com.wang.ssts",
    }
    seen = set()
    for path in apks:
        info = ApkReader(path).read()
        quick = ApkReader(path).read_quick()
        seen.add(info.package)
        raw = info.icon_bytes or b""
        try:
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
        except Exception as exc:
            check(False, os.path.basename(path) + " 可读取图标", repr(exc))
            continue

        label = os.path.basename(path)
        check(info.adaptive_icon, label + " 识别为自适应图标")
        check(image.size == (216, 216), label + " 输出 216x216 PNG", str(image.size))
        check(info.icon_kind == "png" and raw.startswith(b"\x89PNG\r\n\x1a\n"),
              label + " 输出 PNG")
        check(image.getpixel((0, 0))[3] == 0, label + " 圆角外透明", str(image.getpixel((0, 0))))
        check(quick.icon_bytes == raw and quick.icon_path == info.icon_path,
              label + " 快速预览与完整解析一致")

        if info.package == "com.wang.ssts":
            top = image.getpixel((108, 30))
            bottom = image.getpixel((108, 186))
            check(bottom[1] > top[1] + 15, label + " 保留橙色渐变背景",
                  "top=%s bottom=%s" % (top, bottom))
            check(image.getpixel((108, 108))[3] > 240, label + " 耳机主体可见")

        # 自适应图标必须裁掉 108dp 画布四周的 18dp 出血区再放大, 否则整圈偏小、
        # 四周留白。这里按"内容占整块图标的比例"卡住缩放, 未裁切时白卡只有 56%。
        if info.package == "com.workbuddy.moneybook":
            white = [x for y in range(0, 216, 3) for x in range(216)
                     if image.getpixel((x, y))[3] > 250
                     and image.getpixel((x, y))[0] > 235
                     and image.getpixel((x, y))[1] > 235
                     and image.getpixel((x, y))[2] > 235]
            ratio = (max(white) - min(white) + 1) / 216.0 if white else 0.0
            check(0.76 <= ratio <= 0.90, label + " 前景按启动器比例放大",
                  "white card %.0f%%" % (ratio * 100))

        if info.package == "com.lightmeter.precise":
            cyan = [x for y in range(216) for x in range(216)
                    if image.getpixel((x, y))[2] > 200
                    and image.getpixel((x, y))[1] > 150
                    and image.getpixel((x, y))[0] < 80
                    and image.getpixel((x, y))[3] > 200]
            ratio = (max(cyan) - min(cyan) + 1) / 216.0 if cyan else 0.0
            check(0.50 <= ratio <= 0.66, label + " 中心圆按启动器比例放大",
                  "cyan circle %.0f%%" % (ratio * 100))

        check(image.getpixel((108, 4))[3] >= 250, label + " 背景铺满整块图标",
              str(image.getpixel((108, 4))))

    check(expected.issubset(seen), "覆盖所有指定 APK 包",
          "missing=%s" % sorted(expected - seen))
    if FAILS:
        print("失败 %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
