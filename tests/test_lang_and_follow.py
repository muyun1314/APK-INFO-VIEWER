# -*- coding: utf-8 -*-
"""测试: 多语言切换 + 跟随系统时单选配色置灰。

真 tkinter, 窗口一律 withdraw; 偏好写 HKCU\\Software\\ApkSeeTestLang, 结束删除。
注意: 测试体必须放在 main() 里 —— ApkViewer 的 ProcessPoolExecutor 用 spawn 起子进程,
子进程会以 __mp_main__ 重新执行本文件, 顶层代码不设防会被整套重跑一遍。
运行: python tests/test_lang_and_follow.py
"""
import importlib.machinery
import importlib.util
import os
import sys
import time
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ApkSee", "apksee.pyw")
sys.path.insert(0, os.path.join(ROOT, "ApkSee"))

loader = importlib.machinery.SourceFileLoader("apksee_l", SRC)
spec = importlib.util.spec_from_loader("apksee_l", loader)
mod = importlib.util.module_from_spec(spec)
sys.modules["apksee_l"] = mod
loader.exec_module(mod)

TEST_KEY = r"Software\ApkSeeTestLang"
mod._SETTINGS = TEST_KEY
mod._BACKUPKEY = TEST_KEY + r"\backup"

FAILS = []


def check(cond, msg, extra=""):
    print(("  [ok] " if cond else "  [FAIL] ") + msg + (("  " + extra) if extra else ""))
    if not cond:
        FAILS.append(msg)


def deltree(sub):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                deltree(sub + "\\" + child)
    except OSError:
        return
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
    except OSError:
        pass


def ids(root):
    out = []
    for w in root.winfo_children():
        out.append(str(w))
        out.extend(ids(w))
    return out


def radios_in_cards(dlg):
    out = []
    for card, _i in dlg._theme_cards:
        for child in card.winfo_children():
            for w in child.winfo_children():
                if isinstance(w, tk.Radiobutton):
                    out.append(w)
    return out


def main():
    deltree(TEST_KEY)
    mod._pref_set("FollowSystem", "1")
    mod._pref_set("ThemeDark", "night")
    mod._pref_set("ThemeLight", "blue")
    mod._pref_set("Lang", "zh")

    print("== 1. 语言清单 ==")
    codes = [c for c, _n in mod.LANGUAGES]
    want = {"zh", "en", "ja", "ko", "fr", "de", "es", "pt", "ru",
            "it", "nl", "hi", "th", "vi", "id", "tr"}
    check(set(codes) == want, "16 种语言都在列表里", "缺少 %s / 多出 %s"
          % (want - set(codes), set(codes) - want))
    check(len(codes) == len(set(codes)), "没有重复语言代码")
    check(len(mod._I18N) == len(codes) - 1, "除中文外每门语言都有词典",
          "词典 %d / 应有 %d" % (len(mod._I18N), len(codes) - 1))
    rtl = {"ar", "he", "fa", "ur"} & set(codes)
    check(not rtl, "不含从右往左书写的语言(阿语/希伯来语/波斯语/乌尔都语)", str(rtl))
    check("ar" not in mod._I18N and "العربية" not in mod._LANG_NAMES,
          "阿语词条与名称已彻底移除")

    print("\n== 2. 每门语言的词条完整 ==")
    keys = list(mod._I18N["en"].keys())
    for code in codes:
        if code == "zh":
            continue
        d = mod._I18N[code]
        missing = [k for k in keys if not d.get(k)]
        check(not missing, "%s 词条齐全(%d 条)" % (code, len(keys)),
              "" if not missing else "缺 %d 条: %r" % (len(missing), missing[:3]))

    print("\n== 3. 切换语言: 就地重译, 不重建控件 ==")
    app = mod.ApkViewer()
    app.withdraw()
    app.update()
    check(mod._LANG == "zh", "默认是中文")
    check(app._tabs[0].cget("text") == "基本信息", "中文界面")
    app._open_settings()
    app.update()
    dlg = app._settings_dlg
    before_main = ids(app)
    before_dlg = ids(dlg)
    for code, tab_text, head_text in (("en", "Basic info", "Settings"),
                                     ("ja", "基本情報", "設定"),
                                     ("fr", "Informations", "Paramètres"),
                                     ("ru", "Основное", "Настройки"),
                                     ("hi", "मूल जानकारी", "सेटिंग्स"),
                                     ("th", "ข้อมูลพื้นฐาน", "การตั้งค่า"),
                                     ("tr", "Temel bilgi", "Ayarlar")):
        app._apply_lang(code)
        app.update()
        check(app._tabs[0].cget("text") == tab_text, "%s: 主界面标签已翻译" % code,
              app._tabs[0].cget("text"))
        heads, _st = [], [dlg]
        while _st:
            _w = _st.pop()
            _st.extend(_w.winfo_children())
            if isinstance(_w, tk.Label):
                heads.append(_w.cget("text"))
        check(head_text in heads, "%s: 设置标题已翻译" % code, str(heads[:2]))
        check(ids(app) == before_main, "%s: 主窗口控件没有被重建" % code)
        check(ids(dlg) == before_dlg, "%s: 设置窗口控件没有被重建" % code)

    app._apply_lang("zh")
    app.update()
    check(app._tabs[0].cget("text") == "基本信息", "切回中文正常")
    combo = dlg._lang_combo
    names = list(combo.cget("values"))
    check(len(names) == len(mod.LANGUAGES), "语言下拉框列出全部语言", str(len(names)))
    combo.set("Français")
    combo.event_generate("<<ComboboxSelected>>")
    app.update()
    check(mod._LANG == "fr", "下拉框选 Français 真的切到法语", mod._LANG)
    check(app._tabs[0].cget("text") == "Informations", "下拉框切换后界面是法语",
          app._tabs[0].cget("text"))
    app._apply_lang("zh")
    app.update()

    print("\n== 3b. 非中文状态下新建设置窗口, 正文也要是译文 ==")
    # 之前正文是拿中文字面量搭的, 只有"切换语言"那次会重译;
    # 直接以英文启动再点设置, 就出现"标题是 Settings、里面全是中文"。
    app._apply_lang("en")
    app.update()
    app._close_settings(app._settings_dlg)
    app.update()
    app._open_settings()
    app.update()
    dlg_en = app._settings_dlg
    body = []
    stack = [dlg_en]
    while stack:
        w = stack.pop()
        for c in w.winfo_children():
            stack.append(c)
            try:
                body.append(c.cget("text"))
            except Exception:
                pass
    cjk = [t for t in body if t and any("\u4e00" <= ch <= "\u9fff" for ch in t)]
    check(not cjk, "新开的设置窗口没有残留中文", str(cjk[:3]))
    check(dlg_en.title().startswith("Settings - "), "标题也是英文", dlg_en.title())
    # 单实例标记靠窗口标题校验, 窗口没真正映射到屏幕时标题还是空的(测试里主窗口是 withdraw 的),
    # 所以先把窗口显示出来再点第二次
    app.deiconify()
    app.update()
    before = str(dlg_en)
    app._open_settings()                 # 英文标题下再点一次, 不应再开一个
    app.update()
    check(str(app._settings_dlg) == before, "英文标题下设置窗口仍然是单实例",
          str(app._settings_dlg))
    app.withdraw()
    app.update()
    app._close_settings(dlg_en)
    app.update()
    app._apply_lang("zh")
    app.update()
    app._open_settings()
    app.update()
    dlg = app._settings_dlg

    print("\n== 4. 语言偏好持久化 ==")
    app._apply_lang("ko")
    check(mod._pref_get("Lang") == "ko", "语言偏好已写入注册表")
    app._on_close()

    app2 = mod.ApkViewer()
    app2.withdraw()
    app2.update()
    check(mod._LANG == "ko", "重开按保存的语言启动")
    check(app2._tabs[0].cget("text") == "기본 정보", "重开是韩语界面",
          app2._tabs[0].cget("text"))
    app2._apply_lang("zh")
    app2._open_settings()
    app2.update()
    dlg2 = app2._settings_dlg

    def wait_theme(wanted, sec=3.0):
        t0 = time.time()
        while time.time() - t0 < sec:
            app2.update()
            time.sleep(0.05)
            if mod.CUR_THEME == wanted:
                return True
        return mod.CUR_THEME == wanted

    print("\n== 5. 跟随系统: 用深浅两套配色, 上方单选置灰 ==")
    mod.detect_system_theme = lambda: "dark"
    wait_theme("night")
    app2.update()
    check(dlg2._sv["follow"].get() == 1, "跟随系统是勾选状态")
    rs = radios_in_cards(dlg2)
    check(len(rs) == len(mod.THEME_ORDER), "配色卡片上的单选都找到了", str(len(rs)))
    check(all(str(r.cget("state")) == "disabled" for r in rs), "跟随系统时单选全部禁用")
    check(all(r.cget("fg") == mod.MUTED for r in rs), "禁用时文字置灰")
    check(dlg2._theme_cards[0][0].cget("bg") == mod.CARD_H, "禁用时卡片底色变灰")
    theme_before = mod.CUR_THEME
    idx = mod.THEME_ORDER.index("purple")      # 浅色卡, 系统深色 -> 点了必须无效
    rs[idx].invoke()
    app2.update()
    check(mod.CUR_THEME == theme_before, "灰掉后点卡片不会换主题", mod.CUR_THEME)
    check(mod._pref_get("Theme") != "purple", "灰掉后点卡片不会改 Theme 偏好")

    print("\n== 6. 跟随系统时按 ThemeDark / ThemeLight 取色 ==")
    check(mod._desired_theme() == "night", "系统深色 -> 用 ThemeDark(夜间)",
          mod._desired_theme())
    check(mod.CUR_THEME == "night", "窗口实际也换成了 ThemeDark", mod.CUR_THEME)
    mod.detect_system_theme = lambda: "light"
    check(wait_theme("blue"), "系统浅色 -> 用 ThemeLight(清爽工程蓝)", mod.CUR_THEME)

    print("\n== 7. 取消跟随: 单选恢复可选, 手选生效 ==")
    cb = None
    follow_var = str(dlg2._sv["follow"])
    _st = list(dlg2.winfo_children())
    while _st:
        c = _st.pop()
        _st.extend(c.winfo_children())
        # 设置页还有"同时接管容器格式"的勾选框, 必须按绑定的变量认,
        # 不能拿最后一个 Checkbutton 充数。内容现在包在滚动容器里, 得递归找。
        if isinstance(c, tk.Checkbutton) and str(c.cget("variable")) == follow_var:
            cb = c
    check(cb is not None, "找到跟随系统的勾选框")
    cb.invoke()          # 取消勾选
    app2.update()
    check(dlg2._sv["follow"].get() == 0, "取消后是未勾选")
    check(all(str(r.cget("state")) == "normal" for r in radios_in_cards(dlg2)),
          "取消后单选恢复可点")
    check(all(r.cget("fg") == mod.TEXT for r in radios_in_cards(dlg2)), "取消后文字恢复")
    check(mod._pref_get("FollowSystem") == "0", "偏好写成 0")
    rs2 = radios_in_cards(dlg2)
    rs2[mod.THEME_ORDER.index("teal")].invoke()
    app2.update()
    check(mod._pref_get("Theme") == "teal", "手选配色写入 Theme")
    check(mod.CUR_THEME == "teal", "手选配色立即生效", mod.CUR_THEME)

    print("\n== 8. 收尾 ==")
    app2._on_close()
    deltree(TEST_KEY)
    check(True, "测试键已清理")

    print()
    if FAILS:
        print("失败 %d 项: %r" % (len(FAILS), FAILS))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
