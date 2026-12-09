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

    check(expected.issubset(seen), "覆盖所有指定 APK 包",
          "missing=%s" % sorted(expected - seen))
    if FAILS:
        print("失败 %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
