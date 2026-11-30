# -*- coding: utf-8 -*-
"""裁掉截图四周的桌面残边(GetWindowRect 含了 DWM 阴影扩展), 并统一保存为文档配图。"""
import os

from PIL import Image

SRC = r"F:\WorkSpace\apksee\_doc_img"
DST = os.path.join(SRC, "final")
os.makedirs(DST, exist_ok=True)

# 文件名 -> 边距(left, top, right, bottom)
JOBS = {
    "newpipe_tab1_basic.png": (9, 0, 9, 6),
    "newpipe_tab4_sign.png": (9, 0, 9, 6),
    "newpipe_tab3_perm.png": (9, 0, 9, 6),
    "newpipe_tab2_packer.png": (9, 0, 9, 6),
    "app_tab2_packer.png": (9, 0, 9, 6),
    "app_tab4_sign.png": (9, 0, 9, 6),
}

for fn, (l, t, r, b) in JOBS.items():
    p = os.path.join(SRC, fn)
    if not os.path.isfile(p):
        print("跳过", fn)
        continue
    im = Image.open(p).convert("RGB")
    w, h = im.size
    im2 = im.crop((l, t, w - r, h - b))
    out = os.path.join(DST, fn)
    im2.save(out, optimize=True)
    print("%-24s %s -> %s" % (fn, im.size, im2.size))

# 安装/卸载截图也从 _shot 拷过来裁一下
SHOT = r"F:\WorkSpace\apksee\_shot"
for fn, box in (("setup_1_ui.png", (7, 0, 7, 5)), ("u4_rolling_2.png", (9, 0, 9, 6))):
    p = os.path.join(SHOT, fn)
    if not os.path.isfile(p):
        print("跳过", fn)
        continue
    im = Image.open(p).convert("RGB")
    w, h = im.size
    im2 = im.crop((box[0], box[1], w - box[2], h - box[3]))
    im2.save(os.path.join(DST, fn), optimize=True)
    print("%-24s %s -> %s" % (fn, im.size, im2.size))
