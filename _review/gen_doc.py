# -*- coding: utf-8 -*-
"""一份内容, 多种输出。

  docs/APK-INFO-VIEWER-使用说明.html      公众号 / 支持富文本粘贴的地方(图片 base64 内联)
  docs/APK-INFO-VIEWER-使用说明.md        Markdown 站点
  docs/forum/吾爱破解-BBCode.txt          ★ Discuz 论坛: 勾「纯文本」再粘, 样式最全
  docs/forum/吾爱破解-纯文本.txt           最保守: 只有换行和空行, 什么标记都不带
  docs/forum/富文本试一试.html             万一某个论坛吃 br, 可以直接复制这个

为什么不能只给 HTML:
  Discuz 的粘贴过滤器会剥掉全部块级标签(<p>/<div>/<br>), 只留 inline 的 <b> 和颜色,
  于是整篇挤成一段、图也没了。所以论坛只能走「纯文本 + BBCode」。

文本里的 **强调** 会被各渲染器转成对应写法。
"""
import base64
import os

ROOT = r"F:\WorkSpace\apksee"
IMG = os.path.join(ROOT, "_doc_img", "final")
OUT = os.path.join(ROOT, "docs")
OUT_FORUM = os.path.join(OUT, "forum")
OUT_IMG = os.path.join(OUT, "images")
for d in (OUT, OUT_FORUM, OUT_IMG):
    os.makedirs(d, exist_ok=True)

FIGS = {
    "f1": ("newpipe_tab1_basic.png", "主界面：应用图标、名称、包名、版本与 ABI 一览"),
    "f2": ("newpipe_tab4_sign.png", "签名 · 校验：签名方案、证书主体、各算法指纹"),
    "f3": ("newpipe_tab3_perm.png", "权限列表：权限全名 + 中文释义，顶部给出总数"),
    "f4": ("app_tab2_packer.png", "查壳 / 清单：加固结论 + 入口类、屏幕支持、语言、feature"),
    "f5": ("setup_1_ui.png", "安装界面：一个 exe，选路径即可，实际安装位置实时显示"),
    "f6": ("uninst_rolling.png", "卸载：逐条滚动显示正在删除哪个文件，删除按钮同步置灰"),
}
FIG_NO = {"f1": 1, "f2": 2, "f3": 3, "f4": 4, "f5": 5, "f6": 6}

# ---------------- 内容 ----------------
BLOCKS = [
    ("h1", "APK INFO VIEWER｜双击就能看清一个 APK 的签名、权限和加固"),
    ("lead", "别人发来一个 apk，到底是官方原版还是被人重新打包过的？装之前它究竟要哪些权限？"
             "这个 Windows 小工具双击就能看——不用装 Python，不用联网，不上传任何文件。"),
    ("hr",),

    ("h2", "一、它解决什么问题"),
    ("p", "Windows 默认打不开 apk。收到文件想确认来源、想看权限清单，过去只能装一堆手机工具，"
          "或者干脆先装上再说——这恰恰是最不该做的事。"),
    ("p", "这个工具的做法很直接：把 apk 当压缩包拆开，读出里面的 AndroidManifest、签名证书、"
          "资源表和 dex 特征，全部摊成一张表给你看。"),
    ("p", "三个最常见的场景："),
    ("li", "别人发来一个 apk，想确认是不是官方渠道那个版本"),
    ("li", "装之前想看清楚它要哪些权限，有没有“开机自启动”“读通讯录”这类"),
    ("li", "想知道这个包有没有被加固/加壳、是不是被人改过"),

    ("h2", "二、第一眼：基本信息"),
    ("fig", "f1"),
    ("p", "双击就出结果。实测首屏 6~11 毫秒先出基础信息，完整解析（哈希、签名、查壳）"
          "几百毫秒补齐，中间不会白屏。"),
    ("p", "顶部是一张“英雄卡”：应用图标、应用名、Android 版本、包名、文件路径，下面一排徽章——"
          "版本号、versionCode、minSdk、targetSdk、CPU 架构（多个架构会折叠成 **arm64-v8a +3**）。"),
    ("p", "再往下按行列出全部字段，左边字段名、右边取值，一眼扫完。"),

    ("h2", "三、签名 · 校验：判断“是不是官方的那个”"),
    ("fig", "f2"),
    ("p", "apk 的签名相当于身份证。同一个应用，官方版和你自己重新打包的版本，"
          "包名、图标可以做得一模一样，但**签名证书一定不同**。"),
    ("p", "这一页把签名相关的信息全列出来："),
    ("li", "签名方案：v1(JAR) / v2 / v3 / v3.1，看出这个包用了哪几套"),
    ("li", "证书主体 Subject、颁发者 Issuer、序列号、签名算法"),
    ("li", "生效时间与到期时间"),
    ("li", "证书 MD5 / SHA-1 / SHA-256，公钥 SHA-256"),
    ("p", "判断方法很简单：拿官方渠道的包和手里的包对比“证书 SHA-256”。一致，"
          "说明是同一把钥匙签的；不一致，就是被重新签过。"),
    ("p", "程序自己也会做比对：v1/v2/v3 各渠道的证书指纹不一致，就提示“疑似重签名”；再叠加"
          "“证书签发不到 180 天”“证书名里带 patch/crack”“现代 targetSdk 却只有 v1 签名”"
          "这类线索，会在顶部弹橙色警示条，并把命中的证据逐条列出来。"),
    ("note", "**不会乱报警。**单条弱证据不作数——比如 F-Droid 的官方构建就只有 v1 签名，"
             "这是正常的，不会被判成破解版。"),

    ("h2", "四、权限列表：中文明细，装之前先看清"),
    ("fig", "f3"),
    ("p", "顶部先给总数：**共声明 11 项权限**。"),
    ("p", "每行左边是权限全名，右边直接给中文释义——“查看网络连接状态”“运行前台服务”"
          "“发送通知(Android 13+)”“开机自启动”“显示悬浮窗”。"
          "不用再去翻文档查 android.permission.XXX 到底是干嘛的。"),

    ("h2", "五、查壳：这个包有没有被加固"),
    ("fig", "f4"),
    ("p", "内置 20+ 家加固厂商的特征库，覆盖 360 加固保、爱加密、梆梆安全、腾讯乐固、阿里安全、"
          "百度加固、娜迦、顶象、通付盾、网秦、几维安全、网易易盾、御安全，以及 DexGuard、"
          "DexProtector、AppSealing、Verimatrix、Appdome 等海外方案。"),
    ("p", "判定用四维加权（so 文件名 / 资源文件 / dex 字符串 / 入口类），给出的是"
          "**置信度 + 命中的具体证据**，而不是拍脑袋一个结论。"),
    ("p", "顺带还能识别“仿冒壳名”的包：比如假的 360 随机数字后缀入口、"
          "拼写仿冒梆梆的 com.secoen.*。"),
    ("note", "**结论仅供参考。**未收录的自定义壳/新型壳可能只给出“未检出 + 结构可疑”，"
             "加固结论不等于安全性结论。"),

    ("h2", "六、几个顺手的小功能"),
    ("li", "**直接拖进去**——从资源管理器把 apk 拖到主窗口，和点「打开 APK」一模一样"),
    ("li", "**标题栏带版本号**——当前是 2.0.4，一眼就知道自己用的是哪一版"),
    ("li", "**双击任意一行就复制**——应用名、包名、路径、每一串指纹，双击即进剪贴板，"
           "末尾会有提示条"),
    ("li", "**导出报告**——存成 txt 或 json，含文件路径和生成时间，方便存档或发给别人核对"),
    ("li", "**导出图标**——把应用图标存成 png，WebP/JPEG 格式的图标会自动转换"),
    ("li", "**改回 .apk**——从网盘、微信下载的 apk 常被改名成 app.apk.1、xxx.apk(3).1，一键改回来"),
    ("li", "**按应用名命名**——把 xxx.apk 改成“微信.apk”这种看得懂的名字，重名会自动加序号"),

    ("h2", "七、2.0.0 新增：右键一键改名 + 绿色版"),
    ("p", "安装版在 apk 的右键菜单里放两项：第一项是“查看 APK 信息”，第二项是“一键改名”。"),
    ("li", "**一键改名**——不用打开界面，点一下就把文件改成“应用名_版本名.apk”。"
           "优先中文应用名，重名自动加序号，成功时静默完成、失败才弹提示。"),
    ("li", "**绿色免安装版**——解压到任意文件夹，双击 exe 直接进主界面；不写注册表、"
           "不建快捷方式、不登记卸载项，U 盘里也能带着走。"),
    ("li", "**绿色版自带两个注册表脚本**——想获得双击关联 apk 和右键一键改名，"
           "运行“添加注册表.bat”；不想用了运行“卸载注册表.bat”，原来的默认程序会还原。"),
    ("p", "两个版本功能完全一样，区别只在动不动系统设置：要双击关联 apk、要开始菜单和卸载项，"
          "用单 exe 安装包；只是想随手查看，用绿色版。"),

    ("h2", "八、2.0.4 新增：七套配色与设置窗口"),
    ("p", "顶部按钮栏最右边多了「设置」。主题颜色一共七套：经典米色、经典深空蓝、"
          "清爽工程蓝、护眼深色、低饱和青灰、琥珀暖橙、淡紫科技，每套都有预览图，"
          "点一下立即换肤，不用重启。"),
    ("li", "**深浅色自动切换**——可以跟着 Windows 走，也可以固定用选中的配色。"),
    ("li", "**关联格式可自己选**——只关联 .apk 最保守；关联 .apk + .1 支持被改名的 APK，"
           "但由智能分发器二次判断，不会抢走 .prt.1。窗口里直接写明了两种取舍。"),
    ("li", "**按钮位置调整**——导出报告移到「签名 / 校验」标签后面；"
           "APK Logo 下方那圈黑底也去掉了，透明区域直接露出主题卡片色。"),

    ("h2", "九、2.0.3 新增：只认真正的 APK 改名文件"),
    ("p", "网盘和聊天工具会把 apk 改成 apk.1、apk(3).1、apk.1.1.1 这种名字。"
          "Windows 双击时只看最后一段扩展名，所以想让这类文件也能双击打开，"
          "就得接管 .1 到 .9。但直接接管会把 .prt.1 这类 3D 图档也一起抢走。"),
    ("li", "**智能分发**——.1~.9 不再直接指向查看器，而是先过一道判断："
           "文件名剥掉末尾的 .数字 和 (数字) 后要以 apk 结尾，且文件内容确实是 ZIP/APK，"
           "两个条件都满足才打开查看器。"),
    ("li", "**不误伤其它文件**——model.prt.1 之类的文件，名字不含 apk，"
           "会原样转给它原来的默认程序；找不到原程序就弹系统「打开方式」，绝不硬塞给本程序。"),
    ("li", "**卸载能还原**——接管前先记下每个扩展名原来的默认程序，卸载时逐个还原。"),

    ("h2", "十、安装和卸载"),
    ("fig", "f5"),
    ("p", "安装包就是**一个 exe，约 40MB**。双击 → 选安装路径 → 点安装，几秒装完并自动启动，"
          "桌面和开始菜单同时建好快捷方式，之后双击 .apk 就直接用它打开。"),
    ("fig", "f6"),
    ("p", "卸载走安装目录里的 uninstall.exe，或者控制面板“程序和功能”。"),
    ("p", "这里有一点值得单独说：**卸载只删它自己的文件**。安装时会把全部 1007 个文件的相对路径"
          "写成一份清单，卸载严格按清单逐条删；目录里如果有你自己放进去的东西，一个都不动；"
          "删完还剩东西，目录也原样保留。删除过程会像上图那样逐条滚动，删了什么你全看得见。"),

    ("h2", "十一、常见问题"),
    ("q", "会不会把我的 apk 上传到服务器？", "不会。全部本地解析，程序不联网。"),
    ("q", "能安装或运行 apk 吗？",
          "不能，也不打算做。它只负责“看”——不解包 dex、不反编译代码、不安装。"),
    ("q", "需要装 Python 或别的运行库吗？",
          "不需要。安装包自带运行时，Windows 10 / 11 直接双击可用。"),
    ("q", "绿色版是不是功能少一些？",
          "不是，解析和导出功能完全一样；只是不写注册表、不建快捷方式，解压到哪都能用。"),
    ("q", "签名显示“仅 v1”就是破解版吗？",
          "不一定。老应用、F-Droid 官方构建都可能只有 v1。真正要看的是证书 SHA-256 和官方是否一致。"),
    ("q", "查壳显示“未检出”就安全吗？",
          "只能说明没命中已知的加固特征，不代表这个包没问题。它不做病毒扫描。"),
    ("q", "会不会把我的 .prt.1 / .stp.1 也抢走？",
          "不会。2.0.4 起数字扩展名走智能分发，只有文件名含 apk 且内容确实是 APK 才打开查看器，"
          "其它文件转给原来的默认程序。"),

    ("hr",),
    ("p", "一句话总结：在把 apk 装到手机之前，先花三秒看清它到底是什么。"),
    ("foot", "APK INFO VIEWER 2.0.4　·　仅解析元数据，不安装、不运行 apk"),
]


def strip_bold(t):
    return t.replace("**", "")


# ---------------- 渲染: 公众号 HTML ----------------
C_H1 = "font-size:22px;font-weight:bold;line-height:1.55;color:#2b2119;margin:0 0 16px;"
C_LEAD = ("font-size:15px;line-height:1.85;color:#7a6a56;margin:0 0 4px;"
          "padding:14px 16px;background:#faf7f2;border-left:3px solid #c4712b;")
C_H2 = ("font-size:18px;font-weight:bold;color:#2b2119;margin:34px 0 14px;"
        "padding:9px 0 9px 13px;background:#f7f2e9;border-left:4px solid #c4712b;")
C_P = "font-size:15.5px;line-height:1.9;color:#3a3f45;margin:0 0 16px;letter-spacing:.2px;"
C_LI = "font-size:15.5px;line-height:1.9;color:#3a3f45;margin:0 0 10px;padding-left:22px;"
C_CAP = "font-size:13px;line-height:1.6;color:#9b8d7a;text-align:center;margin:8px 0 26px;"
C_NOTE = ("font-size:14.5px;line-height:1.85;color:#6b5c48;margin:0 0 16px;"
          "padding:13px 15px;background:#fdf8f0;border:1px solid #efe4d2;border-radius:4px;")
C_IMG = ("display:block;width:100%;max-width:668px;height:auto;margin:0 auto;"
         "border:1px solid #e8dfd0;border-radius:3px;")
C_FOOT = "font-size:13px;line-height:1.9;color:#a89a86;text-align:center;margin:6px 0 0;"
C_HR = "border:none;border-top:1px solid #e8dfd0;margin:26px 0;"
C_B = "color:#c4712b;font-weight:bold;"


def rich(t):
    """把 **强调** 转成 HTML。"""
    out, bold = [], False
    for seg in t.split("**"):
        out.append('<span style="%s">%s</span>' % (C_B, seg) if bold else seg)
        bold = not bold
    return "".join(out)


def render_html(embed):
    body = []
    for blk in BLOCKS:
        k = blk[0]
        if k == "h1":
            body.append('<p style="%s">%s</p>' % (C_H1, blk[1]))
        elif k == "lead":
            body.append('<p style="%s">%s</p>' % (C_LEAD, blk[1]))
        elif k == "hr":
            body.append('<hr style="%s">' % C_HR)
        elif k == "h2":
            body.append('<p style="%s">%s</p>' % (C_H2, blk[1]))
        elif k == "p":
            body.append('<p style="%s">%s</p>' % (C_P, rich(blk[1])))
        elif k == "li":
            body.append('<p style="%s">·&nbsp;&nbsp;%s</p>' % (C_LI, rich(blk[1])))
        elif k == "note":
            body.append('<p style="%s">%s</p>' % (C_NOTE, rich(blk[1])))
        elif k == "foot":
            body.append('<p style="%s">%s</p>' % (C_FOOT, blk[1]))
        elif k == "q":
            body.append('<p style="%s"><b>Q：%s</b><br>A：%s</p>' % (C_P, blk[1], rich(blk[2])))
        elif k == "fig":
            fn, cap = FIGS[blk[1]]
            if embed:
                with open(os.path.join(IMG, fn), "rb") as f:
                    src = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
            else:
                src = "images/" + fn
            body.append('<p style="margin:0;"><img src="%s" alt="%s" style="%s"></p>'
                        '<p style="%s">%s</p>' % (src, cap, C_IMG, C_CAP, cap))
    return "\n".join(body)


def page(content, tip):
    tiphtml = ""
    if tip:
        tiphtml = (
            '<div id="tip" style="position:fixed;left:0;top:0;right:0;bottom:0;'
            'background:rgba(43,33,25,.62);z-index:99;display:flex;align-items:center;'
            "justify-content:center;\">"
            '<div style="background:#fff;max-width:430px;padding:26px 28px;border-radius:6px;'
            "font-family:'Microsoft YaHei UI',sans-serif;\">"
            '<p style="margin:0 0 12px;font-size:17px;font-weight:bold;color:#2b2119;">'
            '怎么用这份稿子</p>'
            '<p style="margin:0 0 10px;font-size:14.5px;line-height:1.85;color:#3a3f45;">'
            '1. 点下面的按钮关掉这个提示<br>'
            '2. 在页面上按 <b>Ctrl + A</b> 全选，再 <b>Ctrl + C</b> 复制<br>'
            '3. 到公众号编辑器里 <b>Ctrl + V</b> 粘贴</p>'
            '<p style="margin:0 0 18px;font-size:13px;line-height:1.8;color:#9b8d7a;">'
            '图片已内嵌在页面里，会跟着一起粘贴过去，不用另外上传。<br>'
            '论坛（Discuz）请改用 forum 目录里的 BBCode 版本。</p>'
            "<button onclick=\"document.getElementById('tip').style.display='none'\" "
            'style="padding:9px 22px;font-size:14px;color:#fff;background:#c4712b;border:none;'
            'border-radius:4px;cursor:pointer;">开始复制</button>'
            '</div></div>')
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
            "<title>APK INFO VIEWER 使用说明</title>\n</head>\n"
            "<body style=\"margin:0;padding:0;background:#efece5;\">\n" + tiphtml + "\n"
            '<div style="max-width:700px;margin:0 auto;padding:34px 16px 60px;background:#fff;'
            "font-family:'Microsoft YaHei UI','Microsoft YaHei','PingFang SC',sans-serif;"
            '-webkit-font-smoothing:antialiased;">\n' + content + "\n</div>\n</body>\n</html>\n")


# ---------------- 渲染: BBCode (Discuz 纯文本模式) ----------------
def bb_all(t):
    out, bold = [], False
    for seg in t.split("**"):
        out.append("[b]%s[/b]" % seg if bold else seg)
        bold = not bold
    return "".join(out)


def render_bbcode():
    L = ["[color=#888]↓ 这段说明粘完请删掉 ↓[/color]",
         "[color=#888]用法：编辑器右上角勾上「纯文本」→ 把箭头以下全文粘进去 → "
         "再取消「纯文本」回到可视化模式 → 到各处【图 N】的位置用「图片」按钮上传对应文件。"
         "配图文件名见文末清单，传完把清单也删掉。[/color]",
         "", "-" * 46, ""]
    prev = None
    for blk in BLOCKS:
        k = blk[0]
        # 一组「·」列表结束后必须补一个空行, 否则论坛会把列表和下一段并成一段
        if prev == "li" and k != "li":
            L.append("")
        if k == "h1":
            L += ["[size=5][b]%s[/b][/size]" % blk[1], ""]
        elif k == "lead":
            L += ["[quote]%s[/quote]" % blk[1], ""]
        elif k == "hr":
            L += ["[hr]", ""]
        elif k == "h2":
            L += ["[size=4][b][color=#c4712b]%s[/color][/b][/size]" % blk[1], ""]
        elif k == "p":
            L += [bb_all(blk[1]), ""]
        elif k == "li":
            L.append("· %s" % bb_all(blk[1]))
        elif k == "note":
            L += ["[color=#8a7a63]%s[/color]" % bb_all(blk[1]), ""]
        elif k == "q":
            L += ["[b]Q：%s[/b]" % blk[1], "A：%s" % bb_all(blk[2]), ""]
        elif k == "foot":
            L += ["[color=#999][size=2]%s[/size][/color]" % blk[1]]
        elif k == "fig":
            L += ["【图 %d】%s" % (FIG_NO[blk[1]], FIGS[blk[1]][1]), ""]
        prev = k
    L += ["", "-" * 46, "[color=#888]↓ 配图清单，贴完图整段删掉 ↓[/color]"]
    for key in ("f1", "f2", "f3", "f4", "f5", "f6"):
        L.append("[color=#888]【图 %d】= docs/images/%s[/color]"
                 % (FIG_NO[key], FIGS[key][0]))
    return "\n".join(L)


# ---------------- 渲染: 纯文本 ----------------
def render_txt():
    L = ["用法：编辑器右上角勾「纯文本」，把下面全文粘进去，再取消勾选回到可视化模式。",
         "图片要手动上传——论坛没有素材库，粘贴是带不过去图的。",
         "=" * 46, ""]
    prev = None
    for blk in BLOCKS:
        k = blk[0]
        if prev == "li" and k != "li":
            L.append("")
        if k == "h1":
            L += [strip_bold(blk[1]), "=" * 40]
        elif k == "lead":
            L += [strip_bold(blk[1]), ""]
        elif k == "hr":
            L.append("-" * 40)
        elif k == "h2":
            L += ["", "【%s】" % strip_bold(blk[1])]
        elif k == "p":
            L += [strip_bold(blk[1]), ""]
        elif k == "li":
            L.append("　· %s" % strip_bold(blk[1]))
        elif k == "note":
            L += ["（%s）" % strip_bold(blk[1]), ""]
        elif k == "q":
            L += ["Q：%s" % strip_bold(blk[1]), "A：%s" % strip_bold(blk[2]), ""]
        elif k == "foot":
            L.append(strip_bold(blk[1]))
        elif k == "fig":
            L += ["［此处放图 %d：%s］" % (FIG_NO[blk[1]], FIGS[blk[1]][1]), ""]
        prev = k
    return "\n".join(L)


# ---------------- 写盘 ----------------
with open(os.path.join(OUT, "APK-INFO-VIEWER-使用说明.html"), "w", encoding="utf-8") as f:
    f.write(page(render_html(True), True))

with open(os.path.join(OUT_FORUM, "富文本试一试.html"), "w", encoding="utf-8") as f:
    f.write(page(render_html(False), False))

with open(os.path.join(OUT_FORUM, "吾爱破解-BBCode.txt"), "w",
          encoding="utf-8", newline="\r\n") as f:
    f.write(render_bbcode())

with open(os.path.join(OUT_FORUM, "吾爱破解-纯文本.txt"), "w",
          encoding="utf-8", newline="\r\n") as f:
    f.write(render_txt())

MD = ["# " + BLOCKS[0][1], ""]
for blk in BLOCKS[1:]:
    k = blk[0]
    if k == "lead":
        MD += ["> " + blk[1], ""]
    elif k == "hr":
        MD += ["---", ""]
    elif k == "h2":
        MD += ["## " + blk[1], ""]
    elif k == "p":
        MD += [strip_bold(blk[1]), ""]
    elif k == "li":
        MD.append("- " + strip_bold(blk[1]))
    elif k == "note":
        MD += ["> " + strip_bold(blk[1]), ""]
    elif k == "q":
        MD += ["**Q：%s**  " % blk[1], "A：" + strip_bold(blk[2]), ""]
    elif k == "foot":
        MD += ["*%s*" % blk[1], ""]
    elif k == "fig":
        fn, cap = FIGS[blk[1]]
        MD += ["![%s](images/%s)" % (cap, fn), "*%s*" % cap, ""]
with open(os.path.join(OUT, "APK-INFO-VIEWER-使用说明.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(MD))

for fn, _cap in FIGS.values():
    with open(os.path.join(IMG, fn), "rb") as s:
        with open(os.path.join(OUT_IMG, fn), "wb") as d:
            d.write(s.read())

for p in ("APK-INFO-VIEWER-使用说明.html", "APK-INFO-VIEWER-使用说明.md",
          os.path.join("forum", "吾爱破解-BBCode.txt"),
          os.path.join("forum", "吾爱破解-纯文本.txt"),
          os.path.join("forum", "富文本试一试.html")):
    fp = os.path.join(OUT, p)
    print("%-42s %6.1f KB" % (p, os.path.getsize(fp) / 1024.0))
print("图片 %d 张" % len(os.listdir(OUT_IMG)))
