# -*- coding: utf-8 -*-
"""把 Android 的矢量图标渲染成位图。

覆盖的资源类型:
  <vector>           pathData 路径(含 M/L/H/V/C/S/Q/T/A/Z, 绝对与相对坐标), fillColor/strokeColor
  <adaptive-icon>    background / foreground 两层合成 (sdk>=26 的自适应图标)
  <layer-list>       逐层叠加
  <shape>            rectangle + solid + corners (常见于背景层)
  <bitmap>           直接取引用到的位图
  <selector>/<ripple> 取第一个带 drawable 的子项

依赖 Pillow; 没装 Pillow 时 render_icon 直接返回 None, 调用方自行回退。
之所以自己写: So Novel 这类包根本没有位图图标, application@icon 一条位图都没有,
链路全是 vector, 不渲染就永远拿不到图。
"""
from __future__ import annotations

import io
import math
import re
import struct

from .axml import parse_axml
from .res import TYPE_INT_DEC, TYPE_INT_HEX, TYPE_REFERENCE

COLOR_TYPES = (0x1C, 0x1D, 0x1E, 0x1F)   # ARGB8 / RGB8 / ARGB4 / RGB4
TYPE_FLOAT = 0x04
TYPE_STRING = 0x03
TYPE_FRACTION = 0x06
_IMG_EXT = (".png", ".webp", ".jpg", ".jpeg", ".gif", ".bmp")
_MAX_DEPTH = 8

# 矢量/图层里直接引用 android 框架自带颜色(应用自己的 resources.arsc 里没有这些 id)。
# 常见: @android:color/white = 0x0106000b, black = 0x0106000c, transparent = 0x0106000d。
# 不兜底的话 fillColor 解析成 None, 像 ZArchiver 图标里的白色 "ZA" 字就整块丢了。
_FRAMEWORK_COLORS = {
    0x0106000b: (255, 255, 255, 255),   # @android:color/white
    0x0106000c: (0, 0, 0, 255),         # @android:color/black
    0x0106000d: (0, 0, 0, 0),           # @android:color/transparent
}


def _attr(el, name):
    for a in el.attrs:
        if a.name == name:
            return a
    return None


def _num(a):
    """属性转 float: 支持 float(0x04) / 整数 / 字符串三种存法。"""
    if a is None:
        return None
    dt = a.data_type
    if dt == TYPE_FLOAT:
        try:
            return struct.unpack("<f", struct.pack("<I", a.data))[0]
        except Exception:
            return None
    if dt in (TYPE_INT_DEC, TYPE_INT_HEX):
        return float(a.data)
    s = a.raw_value if a.raw_value is not None else a.resolved
    if s:
        try:
            return float(str(s).strip())
        except ValueError:
            return None
    return None


def _color_of(dt, data):
    """Android 的颜色打包是高字节在前(AA RR GG BB), 这里统一返回 (R,G,B,A)。

    注意: AXML 里 fillColor 的类型标记常常是 0x1D(resolved 后是 0x1C), 而 0x1C
    才是带 alpha 的 ARGB8 —— 两者都按 AA RR GG BB 取, 区别只在"alpha 字节为 0 时
    0x1D 视为不透明", 否则会把纯绿色解成半透明粉色。
    """
    if dt == 0x1C:                       # ARGB8
        return ((data >> 16) & 0xFF, (data >> 8) & 0xFF, data & 0xFF, (data >> 24) & 0xFF)
    if dt == 0x1D:                       # RGB8 (高字节为 0 时按不透明)
        a = (data >> 24) & 0xFF
        return ((data >> 16) & 0xFF, (data >> 8) & 0xFF, data & 0xFF, a if a else 255)
    if dt == 0x1E:                       # ARGB4
        return ((data >> 8 & 0xF) * 17, (data >> 4 & 0xF) * 17,
                (data & 0xF) * 17, (data >> 12 & 0xF) * 17)
    if dt == 0x1F:                       # RGB4
        return ((data >> 8 & 0xF) * 17, (data >> 4 & 0xF) * 17, (data & 0xF) * 17, 255)
    return None


def _gradient_stops(grad, color_of):
    """解析 <gradient> 的颜色停靠点 -> [(offset 0..1, RGBA), ...] 按 offset 排序。

    两种写法都要认:
      1) 属性式: android:startColor / android:centerColor / android:endColor
      2) AAPT 内联式: <item android:color="#fff" android:offset="0.0"/> 子元素
         (欧路词典图标的圆环/字母渐变就是这种, 只读属性会一个颜色都拿不到)
    """
    stops = []
    for name, off in (("startColor", 0.0), ("centerColor", 0.5), ("endColor", 1.0)):
        a = _attr(grad, name)
        if a is not None:
            c = color_of(a)
            if c is not None:
                stops.append((off, c))
    items = []
    kids = [c for c in grad.children if c.tag == "item"]
    for i, ch in enumerate(kids):
        c = color_of(_attr(ch, "color"))
        if c is None:
            continue
        off = _num(_attr(ch, "offset"))
        if off is None:
            off = (i / (len(kids) - 1)) if len(kids) > 1 else 0.0
        items.append((max(0.0, min(1.0, off)), c))
    if items and len(stops) < 2:
        stops = items
    stops.sort(key=lambda t: t[0])
    return stops


def _sample_stops(stops, t):
    """按 offset 停靠点做线性插值, 返回 RGBA(0..255)。"""
    t = max(0.0, min(1.0, t))
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        o0, c0 = stops[i]
        o1, c1 = stops[i + 1]
        if o0 <= t <= o1:
            span = o1 - o0
            f = 0.0 if span <= 0 else (t - o0) / span
            return tuple(int(c0[k] + (c1[k] - c0[k]) * f) for k in range(4))
    return stops[-1][1]


def _linear_gradient_image(stops, angle_deg, size):
    """生成 size×size 的线性渐变图。angle 按 Android GradientDrawable: 0=左→右, 90=下→上。"""
    from PIL import Image
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    th = math.radians(angle_deg)
    dx, dy = math.cos(th), -math.sin(th)      # 屏幕坐标 y 向下
    corners = ((0, 0), (size - 1, 0), (0, size - 1), (size - 1, size - 1))
    proj = [x * dx + y * dy for x, y in corners]
    lo, hi = min(proj), max(proj)
    span = (hi - lo) or 1.0
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = ((x * dx + y * dy) - lo) / span
            px[x, y] = _sample_stops(stops, t)
    return img


class _Ctx:
    """渲染上下文: ZIP + 资源表 + "资源表路径 -> 实际条目名" 的解析函数。"""

    def __init__(self, zf, arsc, resolve):
        self.zf = zf
        self.arsc = arsc
        self.resolve = resolve

    def read(self, path):
        q = self.resolve(path)
        if not q:
            return None, None
        try:
            return self.zf.read(q), q
        except Exception:
            return None, q

    def entries(self, rid):
        try:
            return [e for e in self.arsc.entries(rid) if e.value]
        except Exception:
            return []

    def drawable_path(self, rid):
        """资源 id -> 路径。优先 xml(矢量/自适应), xml 里优先 sdk 高的那个; 否则取密度最大的位图。"""
        ents = self.entries(rid)
        if not ents:
            return None
        xml = [e for e in ents if str(e.value).lower().endswith(".xml")]
        if xml:
            xml.sort(key=lambda e: (e.sdk, e.density))
            return xml[-1].value
        ents.sort(key=lambda e: e.density)
        return ents[-1].value

    def color(self, a, depth=0):
        """属性 -> RGBA。支持直接颜色值、@color 引用、颜色状态列表(取第一项)。"""
        if a is None:
            return None
        if a.data_type in COLOR_TYPES:
            c = _color_of(a.data_type, a.data)
            if c:
                return c
        rid = a.resource_ref
        if rid and rid != 0xFFFFFFFF and depth < 4:
            # Drawable lookup filters out non-string values; color resources
            # are typed integers and therefore have value=None.
            try:
                entries = self.arsc.entries(rid)
            except Exception:
                entries = []
            if not entries:
                fw = _FRAMEWORK_COLORS.get(rid)
                if fw is not None:
                    return fw
            for e in entries:
                if e.data_type in COLOR_TYPES:
                    return _color_of(e.data_type, e.data)
                if e.value and str(e.value).lower().endswith(".xml"):
                    blob, _q = self.read(e.value)
                    if not blob:
                        continue
                    try:
                        doc = parse_axml(blob)
                    except Exception:
                        continue
                    if getattr(doc.root, "tag", "") == "gradient":
                        stops = _gradient_stops(doc.root, lambda a: self.color(a, depth + 1))
                        if stops:
                            # 单一颜色回退时取停靠点中点颜色, 文字/描边不至于透明
                            mid = len(stops) // 2
                            if len(stops) % 2:
                                return stops[mid][1]
                            return tuple((stops[mid - 1][1][i] + stops[mid][1][i]) // 2
                                         for i in range(4))
                    st = [doc.root]
                    while st:
                        el = st.pop(0)
                        for child in el.children:
                            c2 = self.color(_attr(child, "color"), depth + 1)
                            if c2:
                                return c2
                        st.extend(el.children)
        return None


# ---------------- pathData ----------------

_TOK = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _angle(ux, uy):
    a = math.atan2(uy, ux)
    return a


def _cubic(p0, p1, p2, p3, n=16):
    out = []
    for i in range(1, n + 1):
        t = i / n
        mt = 1 - t
        x = mt * mt * mt * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t * t * t * p3[0]
        y = mt * mt * mt * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t * t * t * p3[1]
        out.append((x, y))
    return out


def _quad(p0, p1, p2, n=12):
    out = []
    for i in range(1, n + 1):
        t = i / n
        mt = 1 - t
        out.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                    mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
    return out


def _arc(p0, rx, ry, phi_deg, large, sweep, p1, n=18):
    """SVG 端点参数 -> 中心参数, 采样成折线。"""
    x1, y1 = p0
    x2, y2 = p1
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [p1]
    phi = math.radians(phi_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = 0.0
    if den:
        coef = (-1.0 if bool(large) == bool(sweep) else 1.0) * math.sqrt(max(0.0, num / den))
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0
    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    a1 = _angle(ux, uy)
    a2 = _angle(vx, vy)
    dth = a2 - a1
    if not sweep and dth > 0:
        dth -= 2 * math.pi
    elif sweep and dth < 0:
        dth += 2 * math.pi
    out = []
    for i in range(1, n + 1):
        th = a1 + dth * i / n
        ex, ey = rx * math.cos(th), ry * math.sin(th)
        out.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
    return out


def flatten_path(d, n_curve=16):
    """pathData -> [(点列表, 是否闭合), ...]。"""
    if not d:
        return []
    toks = _TOK.findall(d)
    i = 0
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    prev_ctrl = None
    prev_cmd = ""
    closed = False
    subs = []
    pts = []
    cmd = ""

    def nxt():
        nonlocal i
        v = float(toks[i]); i += 1
        return v

    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Zz":
                if pts:
                    subs.append((pts, True))
                pts = []
                cur = start
                prev_ctrl = None
                prev_cmd = cmd
                continue
        # 没写命令时沿用上一条 (M 之后的坐标按 L 处理)
        c = cmd
        if c in ("M", "m"):
            x, y = nxt(), nxt()
            if c == "m":
                x, y = cur[0] + x, cur[1] + y
            if pts:
                subs.append((pts, False))
            pts = [(x, y)]
            cur = start = (x, y)
            prev_ctrl = None
            prev_cmd = "M" if c == "M" else "m"
            cmd = "L" if c == "M" else "l"
        elif c in ("L", "l"):
            x, y = nxt(), nxt()
            if c == "l":
                x, y = cur[0] + x, cur[1] + y
            pts.append((x, y)); cur = (x, y); prev_ctrl = None; prev_cmd = c
        elif c in ("H", "h"):
            x = nxt()
            if c == "h":
                x = cur[0] + x
            pts.append((x, cur[1])); cur = (x, cur[1]); prev_ctrl = None; prev_cmd = c
        elif c in ("V", "v"):
            y = nxt()
            if c == "v":
                y = cur[1] + y
            pts.append((cur[0], y)); cur = (cur[0], y); prev_ctrl = None; prev_cmd = c
        elif c in ("C", "c"):
            x1, y1, x2, y2, x, y = (nxt() for _ in range(6))
            if c == "c":
                x1, y1 = cur[0] + x1, cur[1] + y1
                x2, y2 = cur[0] + x2, cur[1] + y2
                x, y = cur[0] + x, cur[1] + y
            pts.extend(_cubic(cur, (x1, y1), (x2, y2), (x, y), n_curve))
            cur = (x, y); prev_ctrl = (x2, y2); prev_cmd = "C"
        elif c in ("S", "s"):
            x2, y2, x, y = (nxt() for _ in range(4))
            if c == "s":
                x2, y2 = cur[0] + x2, cur[1] + y2
                x, y = cur[0] + x, cur[1] + y
            if prev_cmd in ("C", "S") and prev_ctrl:
                x1, y1 = 2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1]
            else:
                x1, y1 = cur
            pts.extend(_cubic(cur, (x1, y1), (x2, y2), (x, y), n_curve))
            cur = (x, y); prev_ctrl = (x2, y2); prev_cmd = "S"
        elif c in ("Q", "q"):
            x1, y1, x, y = (nxt() for _ in range(4))
            if c == "q":
                x1, y1 = cur[0] + x1, cur[1] + y1
                x, y = cur[0] + x, cur[1] + y
            pts.extend(_quad(cur, (x1, y1), (x, y)))
            cur = (x, y); prev_ctrl = (x1, y1); prev_cmd = "Q"
        elif c in ("T", "t"):
            x, y = nxt(), nxt()
            if c == "t":
                x, y = cur[0] + x, cur[1] + y
            if prev_cmd in ("Q", "T") and prev_ctrl:
                x1, y1 = 2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1]
            else:
                x1, y1 = cur
            pts.extend(_quad(cur, (x1, y1), (x, y)))
            cur = (x, y); prev_ctrl = (x1, y1); prev_cmd = "T"
        elif c in ("A", "a"):
            rx, ry, rot, large, sweep, x, y = (nxt() for _ in range(7))
            if c == "a":
                x, y = cur[0] + x, cur[1] + y
            pts.extend(_arc(cur, rx, ry, rot, int(large), int(sweep), (x, y)))
            cur = (x, y); prev_ctrl = None; prev_cmd = c
        else:
            i += 1
            continue

    if pts:
        subs.append((pts, bool(closed)))
    return [s for s in subs if len(s[0]) >= 2]


# ---------------- 各种 drawable ----------------

# 仿射矩阵 (a,b,c,d,e,f): (x,y) -> (a*x + c*y + e, b*x + d*y + f)
_IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _dstr(attr):
    """pathData 可能是字符串, 也可能是 @string/ 引用解析出来的值。"""
    if attr is None:
        return None
    v = attr.raw_value if attr.raw_value is not None else attr.resolved
    return str(v) if v is not None else None


def _mul(m, n):
    """先做 n 再套 m, 返回合成矩阵。"""
    a1, b1, c1, d1, e1, f1 = m
    a2, b2, c2, d2, e2, f2 = n
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _group_matrix(el):
    """<group> 的局部变换, 顺序照 Android VectorDrawable.Group 来:

    translate(-pivot) -> scale -> rotate -> translate(translate + pivot)
    少了这一步, 带 rotation/scale 的矢量图标会画歪甚至整块空白。
    """
    px = _num(_attr(el, "pivotX")) or 0.0
    py = _num(_attr(el, "pivotY")) or 0.0
    tx = _num(_attr(el, "translateX")) or 0.0
    ty = _num(_attr(el, "translateY")) or 0.0
    sx = _num(_attr(el, "scaleX"))
    sy = _num(_attr(el, "scaleY"))
    sx = 1.0 if sx is None else sx
    sy = 1.0 if sy is None else sy
    rot = _num(_attr(el, "rotation")) or 0.0
    th = math.radians(rot)
    cs, sn = math.cos(th), math.sin(th)
    # 链式顺序: 先平移到 -pivot, 再缩放、再旋转, 最后平移回去(Android 的写法)
    m = (1.0, 0.0, 0.0, 1.0, -px, -py)
    m = _mul((sx, 0.0, 0.0, sy, 0.0, 0.0), m)
    m = _mul((cs, sn, -sn, cs, 0.0, 0.0), m)
    return _mul((1.0, 0.0, 0.0, 1.0, tx + px, ty + py), m)


def _vector_image(ctx, root, size, depth):
    from PIL import Image, ImageDraw

    vw = _num(_attr(root, "viewportWidth"))
    vh = _num(_attr(root, "viewportHeight"))
    if not vw or not vh:
        vw = _num(_attr(root, "width")) or 24.0
        vh = _num(_attr(root, "height")) or vw
    if vw <= 0 or vh <= 0:
        return None
    ss = 2                                   # 2 倍超采样, 缩小后边缘更干净
    canvas = size * ss
    scale = canvas / max(vw, vh)
    ox = (canvas - vw * scale) / 2.0
    oy = (canvas - vh * scale) / 2.0

    def gradient_for(attr, mat):
        rid = getattr(attr, "resource_ref", None) if attr is not None else None
        if not rid:
            return None
        for entry in ctx.entries(rid):
            if not entry.value or not str(entry.value).lower().endswith(".xml"):
                continue
            blob, _q = ctx.read(entry.value)
            if not blob:
                continue
            try:
                grad = parse_axml(blob).root
            except Exception:
                continue
            if getattr(grad, "tag", "") != "gradient":
                continue
            stops = _gradient_stops(grad, ctx.color)
            if len(stops) < 2:
                continue
            start_x = _num(_attr(grad, "startX"))
            start_y = _num(_attr(grad, "startY"))
            end_x = _num(_attr(grad, "endX"))
            end_y = _num(_attr(grad, "endY"))
            if None in (start_x, start_y, end_x, end_y):
                angle = math.radians(_num(_attr(grad, "angle")) or 0.0)
                dx, dy = math.cos(angle), math.sin(angle)
                half = (abs(dx) * vw + abs(dy) * vh) / 2.0
                start_x, start_y = vw / 2.0 - dx * half, vh / 2.0 - dy * half
                end_x, end_y = vw / 2.0 + dx * half, vh / 2.0 + dy * half
            a, b, c, d, e, f = mat
            p0 = (ox + (a * start_x + c * start_y + e) * scale,
                  oy + (b * start_x + d * start_y + f) * scale)
            p1 = (ox + (a * end_x + c * end_y + e) * scale,
                  oy + (b * end_x + d * end_y + f) * scale)
            return stops, p0, p1
        return None

    def draw_gradient(target, mask, spec):
        from PIL import Image, ImageChops
        stops, p0, p1 = spec
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        denom = dx * dx + dy * dy
        if denom <= 0:
            return
        bounds = mask.getbbox()
        if not bounds:
            return
        x0, y0, x1, y1 = bounds
        grad = Image.new("RGBA", (x1 - x0, y1 - y0))
        px = grad.load()
        for y in range(y0, y1):
            for x in range(x0, x1):
                t = max(0.0, min(1.0, ((x - p0[0]) * dx + (y - p0[1]) * dy) / denom))
                px[x - x0, y - y0] = _sample_stops(stops, t)
        local_mask = mask.crop(bounds)
        grad.putalpha(ImageChops.multiply(grad.getchannel("A"), local_mask))
        target.alpha_composite(grad, (x0, y0))

    def rgba(c, alpha):
        if not c:
            return None
        return (c[0], c[1], c[2], max(0, min(255, int(c[3] * alpha))))

    def to_screen(mat, pts):
        """viewport 坐标 -> 画布像素: 先走 group 变换, 再乘上整体缩放和平移。"""
        a, b, c, d, e, f = mat
        out = []
        for x, y in pts:
            gx = a * x + c * y + e
            gy = b * x + d * y + f
            out.append((ox + gx * scale, oy + gy * scale))
        return out

    def dof(mat):
        """变换后 1 个单位在屏幕上的平均长度, 用来换算 strokeWidth。"""
        a, b, c, d = mat[0], mat[1], mat[2], mat[3]
        return scale * math.sqrt(abs(a * d - b * c)) or scale

    def signed_area(pts):
        a = 0.0
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            a += x1 * y2 - x2 * y1
        return a * 0.5

    def inside(x, y, poly):
        res = False
        n = len(poly)
        j = n - 1
        for i in range(n):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if (yi > y) != (yj > y):
                xc = (xj - xi) * (y - yi) / (yj - yi) + xi
                if x < xc:
                    res = not res
            j = i
        return res

    def compound_mask(infos, even_odd):
        """把一个 <path> 的多个子路径按 fillType 合成覆盖率蒙版。

        矢量填充不是"每个子路径各画一块": 非零环绕(nonZero, 默认)下方向相反的嵌套
        子路径是镂空(数据清理图标里机器人头两只眼睛就是两个洞), 奇偶规则(evenOdd)
        下嵌套一层就是洞。以前每个子路径都实心画, 洞会被填死。
        """
        mask = Image.new("L", (canvas, canvas), 0)
        md = ImageDraw.Draw(mask)
        order = sorted(range(len(infos)), key=lambda i: -abs(infos[i][1]))
        done = []
        for i in order:
            pts, area = infos[i][0], infos[i][1]
            if len(pts) < 3 or abs(area) < 1e-9:
                continue
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            px, py = pts[0]
            ancestors = []
            for j in done:
                pj = infos[j][0]
                if inside(px, py, pj) or inside(cx, cy, pj):
                    ancestors.append(j)
            if even_odd:
                filled = (len(ancestors) % 2 == 0)
            else:
                wind = sum(1 if infos[j][1] > 0 else -1 for j in ancestors)
                wind += 1 if area > 0 else -1
                filled = wind != 0
            md.polygon(pts, fill=255 if filled else 0)
            done.append(i)
        return mask

    def paint(children, mat):
        layer = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        clips = []
        for el in children:
            if el.tag == "group":
                sub = paint(el.children, _mul(mat, _group_matrix(el)))
                if sub is not None:
                    layer = Image.alpha_composite(layer, sub)
                    dr = ImageDraw.Draw(layer)      # alpha_composite 换对象了
                continue
            if el.tag == "clip-path":
                data = _attr(el, "pathData")
                dstr = _dstr(data)
                if not dstr:
                    continue
                try:
                    for pts, _cl in flatten_path(dstr):
                        poly = to_screen(mat, pts)
                        if len(poly) >= 3:
                            clips.append(poly)
                except Exception:
                    pass
                continue
            if el.tag != "path":
                continue
            dstr = _dstr(_attr(el, "pathData"))
            if not dstr:
                continue
            fill = ctx.color(_attr(el, "fillColor"))
            gradient = gradient_for(_attr(el, "fillColor"), mat)
            stroke = ctx.color(_attr(el, "strokeColor"))
            sw = _num(_attr(el, "strokeWidth")) or 0.0
            fa = _num(_attr(el, "fillAlpha"))
            sa = _num(_attr(el, "strokeAlpha"))
            fa = 1.0 if fa is None else fa
            sa = 1.0 if sa is None else sa
            even_odd = (_num(_attr(el, "fillType")) == 1)
            try:
                subs = flatten_path(dstr)
            except Exception:
                continue
            infos = []
            for pts, is_closed in subs:
                tp = to_screen(mat, pts)
                if len(tp) >= 2:
                    infos.append((tp, signed_area(tp), is_closed))
            if not infos:
                continue
            fc = rgba(fill, fa)
            if gradient is not None:
                draw_gradient(layer, compound_mask(infos, even_odd), gradient)
                dr = ImageDraw.Draw(layer)
            elif fc and fc[3] > 0 and fa > 0:
                if len(infos) == 1:
                    tp = infos[0][0]
                    if len(tp) >= 3:
                        dr.polygon(tp, fill=fc)
                else:
                    mask = compound_mask(infos, even_odd)
                    if mask.getbbox() is not None:
                        col = Image.new("RGBA", (canvas, canvas), (fc[0], fc[1], fc[2], 0))
                        a = mask
                        if fc[3] < 255:
                            a = mask.point(lambda v, k=fc[3]: (v * k) // 255)
                        col.putalpha(a)
                        layer.alpha_composite(col)
                        dr = ImageDraw.Draw(layer)
            sc = rgba(stroke, sa)
            # 注意: strokeColor 完全透明(#00000000)时千万别画 —— PIL 的 dr.line 是
            # 直接替换像素, 用透明色描边等于沿路径把底下刚填好的颜色擦掉一圈。
            if sc and sc[3] > 0 and sw > 0:
                for tp, _area, is_closed in infos:
                    if len(tp) >= 2:
                        line = tp + [tp[0]] if is_closed else tp
                        dr.line(line, fill=sc,
                                width=max(1, int(round(sw * dof(mat)))), joint="curve")

        if clips:                                  # <clip-path> 只留多边形内的内容
            mask = Image.new("L", (canvas, canvas), 0)
            md = ImageDraw.Draw(mask)
            for poly in clips:
                md.polygon(poly, fill=255)
            layer.putalpha(Image.composite(layer.getchannel("A"),
                                           Image.new("L", (canvas, canvas), 0), mask))
        return layer

    img = paint(root.children, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    if img.getbbox() is None:
        return None
    return img.resize((size, size), Image.LANCZOS)


def _shape_image(ctx, root, size, depth):
    """<shape> 背景: 纯色(<solid>) 或线性渐变(<gradient>, 欧路词典图标背景就是渐变),
    可带圆角(<corners>)。"""
    from PIL import Image, ImageDraw, ImageChops

    solid = None
    grad_stops = None
    grad_angle = 0.0
    radius = 0.0
    for el in root.children:
        if el.tag == "solid":
            solid = ctx.color(_attr(el, "color"))
        elif el.tag == "gradient":
            st = _gradient_stops(el, ctx.color)
            if len(st) >= 2:
                grad_stops = st
                grad_angle = _num(_attr(el, "angle")) or 0.0
        elif el.tag == "corners":
            r = _num(_attr(el, "radius"))
            if r:
                radius = r
    if solid is None and grad_stops is None:
        return None
    if grad_stops is not None:
        img = _linear_gradient_image(grad_stops, grad_angle, size)
    else:
        img = Image.new("RGBA", (size, size), solid)
    rr = max(0, min(size // 2, int(radius)))
    if rr:
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=rr, fill=255)
        img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img


def _layer_image(ctx, path, size, depth):
    """把任意 drawable 路径渲染成 size×size 的 RGBA 图。"""
    blob, q = ctx.read(path)
    if not blob:
        return None
    low = (q or path).lower()
    if low.endswith(_IMG_EXT):
        from PIL import Image
        try:
            return Image.open(io.BytesIO(blob)).convert("RGBA").resize((size, size), Image.LANCZOS)
        except Exception:
            return None
    head = blob[:12]
    if head[:8] == b"\x89PNG\r\n\x1a\n" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP") or head[:3] == b"\xff\xd8\xff":
        from PIL import Image
        try:
            return Image.open(io.BytesIO(blob)).convert("RGBA").resize((size, size), Image.LANCZOS)
        except Exception:
            return None
    if depth > _MAX_DEPTH:
        return None
    try:
        doc = parse_axml(blob)
    except Exception:
        return None
    return _image_of(ctx, doc.root, size, depth + 1)


def _complex_fraction(a):
    """AXML 里 6% / 18% 这类百分比存成 TYPE_FRACTION(0x06) 的复数编码。

    编码: data = mantissa<<8 | radix<<4 | type; 值 = mantissa / div[radix],
    其中 div 依次是 1 / 2^7 / 2^15 / 2^23(23p0 / 16p7 / 8p15 / 0p23)。
    """
    if a is None:
        return None
    if a.data_type == TYPE_FLOAT:
        return _num(a)
    if a.data_type != TYPE_FRACTION:
        return None
    data = a.data
    radix = (data >> 4) & 0x3
    mant = (data >> 8) & 0xFFFFFF
    div = (1.0, float(1 << 7), float(1 << 15), float(1 << 23))[radix]
    return mant / div


def _inset_px(a, base):
    """<inset> 的 inset 属性: 支持百分比(按画布边长取比例)与普通数值。"""
    if a is None:
        return 0
    v = _complex_fraction(a)
    if v is None:
        v = _num(a)
    if v is None:
        return 0
    return int(round(v * base))


def _inset_image(ctx, root, size, depth):
    """<inset android:drawable="@drawable/x" android:inset="18%"/>:
    把内层 drawable 缩进后居中画到透明画布上。自适应图标前景常用它来控制安全区留白,
    小苹果影视 / 极巧立算 的图标前景都是这一种。"""
    from PIL import Image

    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    src = _attr(root, "drawable")
    p = None
    if src is not None and src.resource_ref:
        p = ctx.drawable_path(src.resource_ref)
    if not p:
        return None
    allv = _inset_px(_attr(root, "inset"), size)
    l = _inset_px(_attr(root, "insetLeft"), size) if _attr(root, "insetLeft") is not None else allv
    t = _inset_px(_attr(root, "insetTop"), size) if _attr(root, "insetTop") is not None else allv
    r = _inset_px(_attr(root, "insetRight"), size) if _attr(root, "insetRight") is not None else allv
    b = _inset_px(_attr(root, "insetBottom"), size) if _attr(root, "insetBottom") is not None else allv
    iw = max(1, size - l - r)
    ih = max(1, size - t - b)
    im = _layer_image(ctx, p, max(iw, ih), depth + 1)
    if im is None:
        return None
    if im.size != (iw, ih):
        im = im.resize((iw, ih), Image.LANCZOS)
    out.alpha_composite(im, (l, t))
    return out


def _image_of(ctx, root, size, depth):
    if root is None or depth > _MAX_DEPTH:
        return None
    tag = root.tag

    if tag == "vector":
        return _vector_image(ctx, root, size, depth)

    if tag == "shape":
        return _shape_image(ctx, root, size, depth)

    if tag == "inset":
        return _inset_image(ctx, root, size, depth)

    if tag == "bitmap":
        src = _attr(root, "src")
        if src and src.resource_ref:
            p = ctx.drawable_path(src.resource_ref)
            if p:
                return _layer_image(ctx, p, size, depth + 1)
        return None

    if tag == "adaptive-icon":
        from PIL import Image
        layers = []
        for name in ("background", "foreground", "monochrome"):
            el = None
            for c in root.children:
                if c.tag == name:
                    el = c
                    break
            if el is None or name == "monochrome":     # monochrome 是给系统取单色用的, 不上色
                continue
            src = _attr(el, "drawable")
            if src is not None and src.resource_ref:
                if name == "background":
                    color = ctx.color(src)
                    if color is not None:
                        layers.append(Image.new("RGBA", (size, size), color))
                        continue
                p = ctx.drawable_path(src.resource_ref)
                if not p:
                    continue
                im = _layer_image(ctx, p, size, depth + 1)
            else:
                # 内联子元素写法: <foreground><inset android:drawable="@drawable/..." .../></foreground>
                # (极巧立算这类包的前景不是 drawable 属性, 而是直接嵌了一个 <inset>)
                im = None
                for c in el.children:
                    im = _image_of(ctx, c, size, depth + 1)
                    if im is not None:
                        break
            if im is not None:
                layers.append(im)
        if not layers:
            return None
        out = layers[0]
        for im in layers[1:]:
            out = Image.alpha_composite(out, im)
        return out

    if tag in ("layer-list", "selector", "ripple", "animation-list"):
        from PIL import Image
        base = None
        for c in root.children:
            src = _attr(c, "drawable")
            if c.tag == "item":
                if src is None:
                    src = _attr(c, "drawable")
            if src is None or not src.resource_ref:
                continue
            p = ctx.drawable_path(src.resource_ref)
            if not p:
                continue
            im = _layer_image(ctx, p, size, depth + 1)
            if im is None:
                continue
            base = im if base is None else Image.alpha_composite(base, im)
        return base

    if tag == "animated-vector":
        src = _attr(root, "drawable")
        if src and src.resource_ref:
            p = ctx.drawable_path(src.resource_ref)
            if p:
                return _layer_image(ctx, p, size, depth + 1)
    return None


_ADAPTIVE_ZOOM = 2.0 / 3.0        # 108dp 画布里只有中央 72dp 安全区会被启动器放大显示
_ADAPTIVE_RADIUS = 0.20           # 圆角半径占图标宽度的比例


def _crop_adaptive_icon(img):
    """裁掉自适应图标 108dp 画布四周的 18dp 出血区并放大回原尺寸。

    逐图层的 drawable 都是 108×108dp, 内容只画在中央 72dp 安全区内, 外层 18dp
    留给启动器的视差/动画。Android 启动器显示时会把这个安全区放大到整块图标,
    直接按 108dp 输出就会"整圈偏小、四周留白" —— 实机上看到的图案才是正常比例。
    """
    from PIL import Image

    w, h = img.size
    cw, ch = int(round(w * _ADAPTIVE_ZOOM)), int(round(h * _ADAPTIVE_ZOOM))
    x0, y0 = (w - cw) // 2, (h - ch) // 2
    return img.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.LANCZOS)


def _mask_adaptive_icon(img):
    """Apply a common launcher rounded-square mask to adaptive icon output.

    Android applies the launcher/device mask after composing its background
    and foreground. The viewer also rounds previews, but exported PNGs need
    transparent corners too. A supersampled rounded-square mask is a stable
    cross-device approximation; launchers remain free to apply their own mask.
    """
    from PIL import Image, ImageDraw, ImageChops

    w, h = img.size
    ss = 4
    mask = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, w * ss - 1, h * ss - 1),
        radius=int(min(w, h) * ss * _ADAPTIVE_RADIUS), fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    img = img.convert("RGBA")
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img


def icon_source(arsc, rid):
    """资源 id 对应的 drawable 路径(xml / 图片名), 给"图标文件"那一栏显示用。"""
    try:
        return _Ctx(None, arsc, lambda p: p).drawable_path(rid)
    except Exception:
        return None


def render_icon(zf, arsc, resolve, rid, size=216):
    """资源 id -> PNG 字节。渲染不出来(缺 Pillow / 纯位图 / 解析失败)则返回 None。

    resolve: "资源表里的路径 -> ZIP 实际条目名" 的解析函数(处理混淆名)。
    """
    if not rid:
        return None
    try:
        from PIL import Image           # noqa: F401
    except Exception:
        return None
    ctx = _Ctx(zf, arsc, resolve)
    try:
        path = ctx.drawable_path(rid)
        if not path:
            return None
        low = path.lower()
        if low.endswith(_IMG_EXT):
            return None                 # 本来就是位图, 交给调用方按原逻辑取
        img = _layer_image(ctx, path, size, 0)
        if img is None:
            return None
        try:
            root = parse_axml(ctx.read(path)[0]).root
        except Exception:
            root = None
        if getattr(root, "tag", "") == "adaptive-icon":
            img = _crop_adaptive_icon(img)
            img = _mask_adaptive_icon(img)
        if img.getbbox() is None:
            return None
        img = img.convert("RGBA")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None
