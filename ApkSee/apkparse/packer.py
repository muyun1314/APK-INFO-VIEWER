# -*- coding: utf-8 -*-
"""APK 加固/壳 检测引擎 (纯标准库)。

检测维度 (每命中一路特征累加分, 分数决定置信度):
  1. lib/ 下壳 so 文件名           +2
  2. assets / 根目录特征文件       +2
  3. AndroidManifest application 入口类  +3 (最强)
  4. classes*.dex 内特征字符串      +1/个(至多+2)

并识别常见的"伪加固"仿冒特征 (恶意包冒充正规壳)。
特征来源: APKiD 规则、看雪/掘金公开研究、各加固厂商公开资料 (2025 整理)。
"""
from __future__ import annotations
from typing import Dict, List, Optional

# ---------------------------------------------------------------- 特征库
# so: so 文件名(小写)精确; sop: so 文件名前缀; sow: 通用 so 名(弱特征,仅+1);
# fs: zip 内路径子串(小写); app: application 类名前缀; dex: dex 原始字节中的子串
PACKERS = [
    dict(key="qihoo", name="360加固保",
         so=["libjiagu.so", "libjiagu_art.so", "libjiagu_x86.so", "libjiagu_x64.so",
             "libjiagu_a64.so", "libjiagu_ls.so", "libjiagu_vip.so", "libprotectclass.so"],
         sop=["libjiagu"],
         fs=["assets/.appkey", "jiagu_res", "assets/jiagu"],
         app=["com.stub.stubapp", "com.qihoo.util.stubapp", "com.stub.stub"],
         dex=[b"com/qihoo/util", b"com/stub/StubApp", b"libjiagu", b"JiaguSDK"],
         note="奇虎360旗下, 市占率最高的免费加固之一"),
    dict(key="ijiami", name="爱加密",
         so=["libexec.so", "libexecmain.so", "libijm-emulator.so", "libzxprotect.so"],
         sop=["libijmdataencryption", "libijiami"],
         fs=["ijiami.dat", "ijiami2.dat", "ijiami.ajm", "ijm_lib", "ijmdal.data"],
         app=["s.h.e.l.l.s", "com.shell.superapplication", "com.ijiami.core.application"],
         dex=[b"ijiami", b"com/ijiami", b"s.h.e.l.l", b"com/shell/SuperApplication", b"IJMDal"],
         note="企业版常见 s.h.e.l.l.S 入口 + ijiami.dat 载荷"),
    dict(key="bangcle", name="梆梆安全",
         so=["libsecexe.so", "libsecmain.so", "libdexhelper.so", "libdexhelper-x86.so",
             "libdexjni.so", "libdatajar.so", "libsecshell.so", "libsecshell_x86.so",
             "libsecshell_art.so", "libsecshell64.so", "libnetmobsec.so"],
         sop=["libnetmobsec"],
         fs=["secdata0.jar", "assets/secexe"],
         app=["com.secneo.apkwrapper", "com.secshell.shellwrapper", "com.bangcle.",
              "com.secshell.secdata"],
         dex=[b"com/secneo/apkwrapper", b"bangcle", b"com/secshell/", b"libDexHelper",
              b"secneo"],
         note="入口多为 com.secneo.apkwrapper.AW / SecAppWrapper"),
    dict(key="legu", name="腾讯乐固",
         so=["liblegudb.so", "libtprt.so", "libtxgif.so"],
         sop=["libshella-", "libshellx-", "libshell-", "libshellcom"],
         fs=["mix.dex", "assets/0oo00l111l1l"],
         app=["com.tencent.stubshell", "com.meta.box"],
         dex=[b"com/tencent/StubShell", b"TxAppEntry", b"legudb", b"shell-super"],
         note="现名腾讯 Knox 移动应用安全加固"),
    dict(key="yugual", name="腾讯御安全",
         so=["libtosprotection.so"],
         sop=["libtosprotection", "libshell-supervbasic"],
         fs=["tosversion", "dexmethod_"],
         app=["mywrapperproxyapplication", "com.wrapper.proxyapplication"],
         dex=[b"tosprotection", b"WrapperProxyApplication", b"com/wrapper/proxyapplication"],
         note="御手机版加固, 代理 Application 入口"),
    dict(key="baidu", name="百度加固",
         so=["libbaiduprotect.so", "libbaiduprotect_x86.so", "libbaiduprotect_art.so",
             "libbaiduprotect_x64.so", "libbaiduprotect_a64.so"],
         sop=["libbaiduprotect"],
         fs=["baiduprotect1.jar", "baiduprotect.jar"],
         app=["com.baidu.protect"],
         dex=[b"com/baidu/protect", b"baiduprotect", b"BaiduProtect"],
         note="入口 com.baidu.protect.StubApplication"),
    dict(key="alibaba", name="阿里云/聚安全",
         so=["libdemolish.so", "libsgmain.so", "libsgsecuritybody.so", "libsgavmp.so",
             "libsgnative.so", "libmobisec.so"],
         sop=["libsg", "libdemolish"],
         fs=["libdemolishdata.so", "aliprotect.dat"],
         app=["com.alibaba.wireless.security"],
         dex=[b"com/alibaba/wireless/security", b"mobisec", b"SecurityGuardManager", b"demolish"],
         note="方法抽取型加固, 入口常保持原类"),
    dict(key="naga", name="娜迦加固",
         so=["libddog.so", "libcdog.so", "libfdog.so", "libedog.so", "libchaosvmp.so"],
         sop=["libchaosvmp"],
         fs=[],
         app=["com.naga.shell"],
         dex=[b"chaosvmp", b"libddog", b"nqvm", b"naga"],
         note="以 VMP 虚拟化保护著称 (dog 系列 so)"),
    dict(key="dingxiang", name="顶象加固",
         so=["libx3g.so"], sow=["libjni.so", "libsec.so"],
         sop=["libx3g"],
         fs=[],
         app=["cn.securitystack.stee", "com.security.shell.appstub", "com.x3g."],
         dex=[b"securitystack", b"AppStub1", b"x3g", b"stub000"],
         note="全 native 化, dex 中大量 stub 类 (libjni/libsec 是通用名, 仅作弱证据)"),
    dict(key="topbig", name="通付盾",
         so=["libegis.so", "libnsonlysafer.so", "libnsaferonly.so"],
         sop=["libegis"],
         fs=["assets/mode", "assets/virtual", "assets/pk", "libegis.a"],
         app=["com.payegis", "firstapplication"],
         dex=[b"payegis", b"com/egis", b"FirstApplication", b"NSaferOnly"],
         note="assets 下常见 mode/PK/virtual 目录"),
    dict(key="webqin", name="网秦",
         so=["libnqshield.so"], sop=["libnqshield"],
         fs=[], app=["com.nqmobile"],
         dex=[b"nqshield", b"com/nqmobile", b"CheckMark"],
         note="网秦(CheckMark)安全盾"),
    dict(key="kiwisec", name="几维安全",
         so=["libkwscmm.so", "libkwscr.so", "libkwslinker.so", "libkwsdataenc.so",
             "libkwprotectsdk.so", "libkiwi_dumper.so", "libkwvm.so", "libkwj2c.so"],
         sop=["libkws", "libkiwi", "libkwv"],
         fs=["ec_dt.lic", "kwpt.lincense", "kwpt.license", "assets/dex.dat"],
         app=["com.kiwisec.", "com.kiwivm.security.stubapplication", "com.kiwisec.kiwisecapplication"],
         dex=[b"kiwisec", b"KiwiVM", b"kwvm", b"KiwiSecApplication", b"kwpt"],
         note="KiwiVM 虚拟化 + Java2C, 特征为 kw 系列 so"),
    dict(key="yidun", name="网易易盾",
         so=["libnesec.so", "libdexvmp.so"], sop=["libnesec"],
         fs=["nedata.db"],
         app=["com.netease.nis.wrapper"],
         dex=[b"netease/nis", b"nesec", b"nedata.db"],
         note="入口 com.netease.nis.wrapper.MyApplication"),
    dict(key="mogosec", name="移动魔固云",
         so=["libcmvmp.so"], sop=["libcmvmp"],
         fs=["mogosec_"],
         app=["com.mogosec."],
         dex=[b"mogosec", b"AppMgr"],
         note="中国移动 MogoSec"),
    dict(key="coral", name="珊瑚灵御",
         so=["libreincp.so"], sop=["libreincp"],
         fs=[], app=["com.coral.util.stubapplication"],
         dex=[b"reincp", b"com/coral/util"],
         note="珊瑚灵御 (Coral)" ),
    dict(key="virbox", name="Virbox",
         so=["libvirboxprotector.so"], sop=["libvirbox"],
         fs=[], app=[],
         dex=[b"virbox", b"Versa"],
         note="威步 Virbox Protector"),
    dict(key="ruixing", name="瑞星",
         so=["librsprotect.so"], sop=["librsprotect"],
         fs=[], app=[],
         dex=[b"rsprotect"],
         note="瑞星移动安全"),
    dict(key="shanda", name="盛大",
         so=["libapssec.so"], sop=["libapssec"],
         fs=[], app=[],
         dex=[b"apssec", b"aps/protect"],
         note="盛大 ADS 安全组件"),
    dict(key="apkprotect", name="APKProtect",
         so=["libapkprotect.so"], sop=["libapkprotect"],
         fs=[], app=["com.apkprotect"],
         dex=[b"apkprotect"],
         note="APKProtect 在线加固"),
    # ---------------- 国际厂商 ----------------
    dict(key="dexguard", name="DexGuard",
         so=["libdexguard.so"], sop=["libdexguard"],
         fs=[], app=[],
         dex=[b"dexguard", b"com/guardsquare"],
         note="GuardSquare 商业加固/混淆 (国际)"),
    dict(key="dexprotector", name="DexProtector",
         so=["libdexprotector.so"], sop=["libdexprotector"],
         fs=["classes.dex.dat"],
         app=[],
         dex=[b"dexprotector", b"licel"],
         note="Licel DexProtector (国际)"),
    dict(key="appsealing", name="AppSealing",
         so=["libcovault-appsec.so", "libappsealing.so"], sop=["libappsealing", "libcovault"],
         fs=["appsealing"],
         app=["com.appsealing"],
         dex=[b"appsealing", b"covault", b"AppSealingCallbacks"],
         note="INKA/AppSealing (国际)"),
    dict(key="liapp", name="LIAPP",
         so=["libliapp.so", "libliappmain.so"], sop=["libliapp"],
         fs=[], app=["com.skshield.", "com.securekey."],
         dex=[b"liapp", b"skshield"],
         note="韩国 SKT LIAPP (国际)"),
    dict(key="promon", name="Promon SHIELD",
         so=["libpromon.so", "libpromon_rasp.so"], sop=["libpromon"],
         fs=[], app=["no.promon.shadow"],
         dex=[b"promon", b"shadowhook"],
         note="挪威 Promon (国际)"),
    dict(key="verimatrix", name="Verimatrix",
         so=[], sow=["libencryption.so"], sop=["libencryption"],
         fs=[], app=["com.verimatrix"],
         dex=[b"verimatrix", b"insidesecure"],
         note="法国 Verimatrix XTD (国际)"),
    dict(key="appdome", name="Appdome",
         so=[], sow=["libloader.so"], sop=["libappdome"],
         fs=["appdome"],
         app=["com.appdome."],
         dex=[b"appdome"],
         note="Appdome 无代码加固 (特征较弱)"),
]

# 已知仿冒/伪加固特征
# qihoo_fake: com.qihoo.util.stub + 纯数字后缀 且无 .appkey 文件 -> 假360
_FAKE_QIHOO = "com.qihoo.util.stub"
# secoen: 拼写仿冒梆梆 secneo
_FAKE_BANGCLE = "com.secoen."
_FAKE_TEXT_QIHOO = ("入口类 %s 是仿冒 360 的随机数字后缀命名且缺少 360 正规特征文件 .appkey — "
                    "疑似恶意包伪装 360 加固")
_FAKE_TEXT_BANGCLE = "入口类 com.secoen.* 拼写仿冒梆梆的 secneo — 疑似恶意包伪装梆梆加固"


def _score_one(pk: dict, so_names: set, file_paths: str, app_class: str,
               dex_hit) -> dict:
    """对单个厂商特征计分。dex_hit(bytes)->bool。返回 {vendor,evidence,score}。"""
    ev = []
    score = 0
    hit_so = None
    for n in so_names:
        if n in pk["so"]:
            hit_so = n
            break
        for p in pk["sop"]:
            if n.startswith(p):
                hit_so = n
                break
        if hit_so:
            break
    if hit_so:
        ev.append("so: " + hit_so)
        score += 2
    else:
        # sow = 通用 so 名(libjni/libsec/libloader 等很多正常应用也有), 只给 1 分,
        # 单独不足以达到判定线(>=2), 必须再有别的维度佐证
        for n in so_names:
            if n in pk.get("sow", ()):
                ev.append("so(通用名,弱): " + n)
                score += 1
                break
    for sub in pk["fs"]:
        if sub and sub in file_paths:
            ev.append("file: " + sub)
            score += 2
            break
    if app_class:
        for a in pk["app"]:
            if app_class.startswith(a):
                ev.append("入口类: " + app_class)
                score += 3
                break
    dn = 0
    pats = pk["dex"]
    if pats:
        if ev:  # 已有 so/file/入口类证据: 全量扫该厂商特征串
            dn = sum(1 for p in pats if dex_hit(p))
        elif dex_hit(pats[0]):  # 否则先测首要特征, 命中再补扫 (控制大 dex 总耗时)
            dn = 1 + sum(1 for p in pats[1:] if dex_hit(p))
    if dn:
        ev.append("dex 字符串 ×%d" % dn)
        score += min(2, dn)
    return {"vendor": pk["name"], "key": pk["key"], "evidence": ev, "score": score,
            "note": pk.get("note", "")}


def detect(so_names, file_paths_lower, app_class: str = "", dex_hits=None):
    """检测加壳/加固。
    so_names: zip 内 lib/**/*.so 的文件名(小写)集合
    file_paths_lower: 全部 zip 路径拼成的小写字符串 (用于子串匹配)
    app_class: application android:name 原文 (内部转小写比较)
    dex_hits: 可调用 fn(pattern: bytes)->bool, 对 classes*.dex 做子串探测
    返回 (结果列表按分数降序, 伪加固警告列表)。每项:
      {vendor, evidence[], score, confidence}"""
    ac = (app_class or "").strip().lower()
    out = []
    for pk in PACKERS:
        r = _score_one(pk, so_names, file_paths_lower, ac,
                       dex_hits or (lambda p: False))
        if r["score"] >= 2:
            r["confidence"] = "high" if r["score"] >= 5 else ("medium" if r["score"] >= 3 else "low")
            out.append(r)
    out.sort(key=lambda x: -x["score"])
    fakes = []
    # 假 360: 入口是 com.qihoo.util.stub+数字 或缺少 .appkey (合法的为 com.qihoo.util.StubApp)
    if ac.startswith(_FAKE_QIHOO) and ac != "com.qihoo.util.stubapp":
        tail = ac[len(_FAKE_QIHOO):]
        if ".appkey" not in file_paths_lower or tail.isdigit():
            fakes.append(_FAKE_TEXT_QIHOO % app_class)
    if ac.startswith(_FAKE_BANGCLE):
        fakes.append(_FAKE_TEXT_BANGCLE)
    return out, fakes


def structure_hint(dex_total: int, apk_size: int, asset_blobs: int):
    """结构启发式: 代码与包体严重不符 -> 疑似整体加固 (未识别厂商时用)。
    dex_total: 所有 classes*.dex 解压后字节数; apk_size: 整包大小"""
    if apk_size <= 0 or dex_total <= 0:
        return None
    if dex_total < 120 * 1024 and apk_size > 5 * 1024 * 1024:
        return ("dex 代码总量仅 %.1f KB 而安装包 %.1f MB, 业务代码大概率被整体加密移出 dex (疑似加固)"
                % (dex_total / 1024.0, apk_size / 1024.0 / 1024.0))
    return None
