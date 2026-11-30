# -*- coding: utf-8 -*-
"""把项目源代码打成一个 zip。

包含: 源码 / 文档 / 构建脚本 / 测试脚本
排除: 构建产物(dist, _payload, build, *.spec 的产物)、测试截图、样例 apk、__pycache__
输出: F:\\WorkSpace\\apksee-backup\\apksee-src-<版本>-<时间>.zip
"""
import os
import time
import zipfile

ROOT = r"F:\WorkSpace\apksee"
DEST = r"F:\WorkSpace\apksee-backup"

# 需要打包的顶层条目
INCLUDE = [
    "ApkSee", "docs",
    "build.py", "README.md", "代码审查报告.md",
    "install.bat", "install.ps1", "uninstall.bat", "uninstall.ps1",
    "APK-INFO-VIEWER.spec", "APK-INFO-VIEWER-Setup.spec",
]

# 目录名命中即跳过(任意层级)
SKIP_DIRS = {"__pycache__", ".git", ".workbuddy", ".qoder-input-images",
             "dist", "_payload", "build", "build_setup", "_backup",
             "_build_backup", "_doc_img", "_shot", "samples"}

# _review 只要 .py(里面有回归测试和探针脚本, 留着有用)
REVIEW_EXT = {".py"}


def version():
    p = os.path.join(ROOT, "ApkSee", "version.txt")
    try:
        with open(p, encoding="utf-8") as f:
            first = f.readline().strip()
        return first.split()[-1] if first else "unknown"
    except OSError:
        return "unknown"


def collect():
    items = []
    for name in INCLUDE:
        p = os.path.join(ROOT, name)
        if os.path.isfile(p):
            items.append((p, name))
        elif os.path.isdir(p):
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for fn in filenames:
                    full = os.path.join(dirpath, fn)
                    items.append((full, os.path.relpath(full, ROOT)))
    # _review 里的 .py
    rv = os.path.join(ROOT, "_review")
    if os.path.isdir(rv):
        for fn in sorted(os.listdir(rv)):
            full = os.path.join(rv, fn)
            if os.path.isfile(full) and os.path.splitext(fn)[1].lower() in REVIEW_EXT:
                items.append((full, os.path.relpath(full, ROOT)))
    # 保险: 任何 __pycache__ 都不进来
    items = [t for t in items if "__pycache__" not in t[1]]
    items.sort(key=lambda t: t[1].lower())
    return items


INFO = """APK INFO VIEWER —— 源代码备份
========================================
版本      : {ver}
备份时间  : {ts}
源目录    : {root}

包含内容
--------
ApkSee/                程序本体(apksee.pyw 界面+安装器, apk_cli.py 命令行, apkparse/ 解析引擎, assets/)
docs/                  宣传稿(HTML 公众号版 / MD / forum 论坛 BBCode 版 / images 配图)
_review/*.py           回归测试(regression.py)与各类探针脚本
build.py               两阶段构建脚本
README.md              说明文档
代码审查报告.md         历史修复记录与验证数据
install/uninstall.*    源码方式的安装卸载脚本
*.spec                 PyInstaller 构建配置

未包含(故意排除)
----------------
dist/ _payload/ build/  构建产物(约 85MB, 跑 python build.py 可重新生成)
samples/*.apk           测试用 APK(24MB)
_shot/ _doc_img/        测试截图
__pycache__/            Python 字节码缓存

怎么还原
--------
1. 解压到任意目录
2. 直接跑:  python ApkSee\\apksee.pyw
3. 重新打包安装包:
   C:\\Users\\D\\AppData\\Local\\Programs\\Python\\Python312\\python.exe build.py
   (要求装了 PyInstaller 的 Python 3.12)
4. 自检:  python _review\\regression.py
   不含 samples 时跑 16 项(依赖两个真实 APK 的 26 项会提示"跳过", 不会假装通过)。
   要跑满 42 项, 把任意两个 apk 放回 samples/ 并命名为 newpipe.apk 和 app-release.apk。

文件清单见 zip 内的 files.txt。
"""


def main():
    os.makedirs(DEST, exist_ok=True)
    ver = version()
    stamp = time.strftime("%Y%m%d-%H%M")
    out = os.path.join(DEST, "apksee-src-%s-%s.zip" % (ver, stamp))
    items = collect()

    manifest = ["%10d  %s" % (os.path.getsize(f), rel) for f, rel in items]
    info = INFO.format(ver=ver, ts=time.strftime("%Y-%m-%d %H:%M:%S"), root=ROOT)

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for full, rel in items:
            z.write(full, rel.replace("\\", "/"))
        z.writestr("BACKUP-INFO.txt", info.encode("utf-8"))
        z.writestr("files.txt", ("\n".join(manifest) + "\n").encode("utf-8"))

    # 回读校验
    with zipfile.ZipFile(out) as z:
        bad = z.testzip()
        n = len(z.namelist())
        total = sum(i.file_size for i in z.infolist())

    print("备份文件: %s" % out)
    print("大小    : %.2f MB (压缩后)" % (os.path.getsize(out) / 1048576.0))
    print("条目    : %d 个 (解开 %.2f MB)" % (n, total / 1048576.0))
    print("完整性  : %s" % ("OK" if bad is None else "损坏 -> " + str(bad)))
    return 0 if bad is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
