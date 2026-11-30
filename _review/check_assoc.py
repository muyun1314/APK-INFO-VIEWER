"""核对 .apk / .1~.9 的关联状态（用 winreg，避免 PowerShell 读数假象）。"""
import winreg

SFX = "Software\\Classes\\"
for ext in [".apk"] + [".%d" % i for i in range(1, 10)]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SFX + ext) as k:
            try:
                d = winreg.QueryValueEx(k, "")[0]
            except OSError:
                d = "<none>"
            try:
                with winreg.OpenKey(k, "OpenWithProgids") as k2:
                    ow = [n for n, _ in (winreg.EnumValue(k2, i) for i in range(winreg.QueryInfoKey(k2)[1]))]
            except OSError:
                ow = []
            print("%-5s default=%-14r OpenWithProgids=%r" % (ext, d, ow))
    except OSError:
        print("%-5s <key gone>" % ext)
