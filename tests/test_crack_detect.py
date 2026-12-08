# -*- coding: utf-8 -*-
"""破解版检测回归: 注入框架 / 证书占位符 / 可疑命名 + 正常包不误报

覆盖:
  1. 纯函数: 占位符字段、可疑命名(含 CamelCase 粘连)、注入框架扫描与强弱分级
  2. 真包: 易背单词_解锁版(Frida + 占位符证书) 必须判 suspicious / kind=both
     易背单词原版(v2-only) 必须能显示证书且不判可疑
  3. 正常包: newpipe / app-release / 单词拼读王 不判可疑

运行: python tests/test_crack_detect.py
"""
import sys, os
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # GBK 控制台下打印阿拉伯语样例会炸
except Exception:
    pass


sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ApkSee"))

from apkparse import reader as R          # noqa: E402

YINGYU = r"F:\WorkSpace\yingyu"
CRACK = os.path.join(YINGYU, "易背单词_5.0.1_解锁版.apk")
ORIG = os.path.join(YINGYU, "易背单词_5.0.1.apk")
DESKTOP = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\D"), "Desktop")
CHERRY = os.path.join(DESKTOP, "樱桃加速G_v2.2.6.apk")
MOON = os.path.join(DESKTOP, "Moon_Reader_Pro-v10.9_build_1009002-Balatan.apk")
NEWPIPE = r"F:\WorkSpace\apksee\samples\newpipe.apk"
APPREL = r"F:\WorkSpace\apksee\samples\app-release.apk"
PINDU = os.path.join(YINGYU, "单词拼读王_3.0.1.apk")

fails = []


def check(cond, name, detail=""):
    if cond:
        print("  [ok] %s%s" % (name, ("  " + detail) if detail else ""))
    else:
        print("  [FAIL] %s  %s" % (name, detail))
        fails.append(name)


def t_units():
    print("== 1. 纯函数 ==")
    ph = R._placeholder_fields("C=CN, ST=X, L=X, O=X, OU=X, CN=YB")
    check(set(ph) == {"ST", "L", "O", "OU"}, "占位符字段识别", str(ph))
    check(R._placeholder_fields("C=DE, CN=Christian Schabesberger") == [], "正常主体没有占位符")
    check(R._placeholder_fields("C=CN, O=yourcomname, OU=IT, CN=yourcomname") == [],
          "Unity 模板 yourcomname 不算占位符")
    # 有的证书主体是空格分隔的, 只按逗号切会整串当一个值, 占位符全漏
    ph2 = R._placeholder_fields("CN=rockz5555 OU=Droid Freedom Unit O=Droid Freedom Inc "
                                "L=Unknown S=Unknown C=LK")
    check(ph2 == ["L", "S"], "空格分隔的 RDN 也能切出来", str(ph2))

    check(R._subject_suspect("C=CN, ST=NA, L=NA, O=Dev, OU=Dev, CN=CherryPatch") == "patch",
          "CamelCase 粘连的 CherryPatch 能认出来")
    check(R._subject_suspect("C=DE, O=Design Studio, CN=Someone") is None,
          "Design Studio 里的 sign 不误报")
    check(R._subject_suspect("CN=易背单词") is None, "纯中文主体不误报")

    hits = R._scan_injection(["lib/arm64-v8a/libgadget.so", "lib/armeabi-v7a/libgadget.config.so",
                              "lib/x86/libdobby.so", "lib/x86/libjni.so"])
    fws = {h[1] for h in hits}
    check("Frida Gadget" in fws, "Frida Gadget 被识别", str(fws))
    check(all(h[2] for h in hits if h[1] == "Frida Gadget"), "Frida 算强证据")
    check(all(h[2] is False for h in hits if h[1] == "Dobby"), "Dobby 这种内联 hook 只算弱证据")
    check(R._scan_injection(["lib/arm64-v8a/libjni.so"]) == [], "普通 so 不误报")

    strong, weak, flags = R._heuristic_evidence(36, {"subject": "C=CN, O=X, CN=YB",
                                                     "not_before": "2026-12-05 09:41:34"})
    check(flags.get("resign") is True, "占位符主体直接把 resign 标上")
    check(any("占位符" in s for s in strong), "占位符进强证据")
    check(any("天前刚生成" in s for s in weak), "新证书进弱证据")


def t_crack():
    print("== 2. 真包: 易背单词 解锁版 ==")
    if not os.path.exists(CRACK):
        print("  [skip] 没有 %s" % CRACK)
        return
    i = R.ApkReader(CRACK).read()
    sc = i.signing_consistency or {}
    check(sc.get("status") == "suspicious", "判定为可疑", sc.get("status"))
    check(sc.get("kind") == "both", "结论是 重签名+注入", str(sc.get("kind")))
    txt = " | ".join(sc.get("lines", []))
    check("Frida Gadget" in txt, "证据里有 Frida Gadget")
    check("占位符" in txt, "证据里有证书占位符")
    check(len(sc.get("lines", [])) <= 5, "证据不刷屏(同框架合并)", "%d 条" % len(sc.get("lines", [])))


def t_orig():
    print("== 3. 真包: 易背单词 原版 (v2-only 证书回填) ==")
    if not os.path.exists(ORIG):
        print("  [skip] 没有 %s" % ORIG)
        return
    i = R.ApkReader(ORIG).read()
    c = i.cert or {}
    check(c.get("subject") == "CN=易背单词", "证书从 v2 签名块回填出来了", str(c.get("subject")))
    check(c.get("not_before", "").startswith("2025-04-28"), "签发时间正确", c.get("not_before"))
    sc = i.signing_consistency or {}
    check(sc.get("status") not in ("suspicious", "mismatch"), "原版不被判可疑", sc.get("status"))


def t_normal():
    print("== 4. 正常包不误报 ==")
    for apk in (NEWPIPE, APPREL, PINDU):
        if not os.path.exists(apk):
            print("  [skip] 没有 %s" % os.path.basename(apk))
            continue
        i = R.ApkReader(apk).read()
        sc = i.signing_consistency or {}
        check(sc.get("status") not in ("suspicious", "mismatch"),
              "%s 不判可疑" % os.path.basename(apk)[:18], sc.get("status"))
    if os.path.exists(CHERRY):
        i = R.ApkReader(CHERRY).read()
        sc = i.signing_consistency or {}
        check(sc.get("status") == "suspicious", "CherryPatch 证书被兜住", sc.get("status"))
        check(sc.get("kind") == "resign", "且归为重签名类", str(sc.get("kind")))
    else:
        print("  [skip] 没有 樱桃加速 样本")

    if os.path.exists(MOON):
        i = R.ApkReader(MOON).read()
        sc = i.signing_consistency or {}
        check(sc.get("status") == "suspicious", "Moon Reader(Balatan 改版) 被兜住", sc.get("status"))
        check(sc.get("kind") == "resign", "且归为重签名类", str(sc.get("kind")))
        check(any("占位符" in l for l in sc.get("lines", [])),
              "证据里说明是证书占位符", str(sc.get("lines"))[:60])
    else:
        print("  [skip] 没有 Moon Reader 样本")


def main():
    t_units()
    t_crack()
    t_orig()
    t_normal()
    print()
    if fails:
        print("失败 %d 项: %s" % (len(fails), ", ".join(fails)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
