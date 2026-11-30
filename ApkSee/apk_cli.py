import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apkparse import ApkReader
def main():
    args=[a for a in sys.argv[1:] if not a.startswith("-")]
    if not args: print("usage: python apk_cli.py <path.apk 或 .apk.1 等任意APK内容文件> [--json]"); return 2
    i=ApkReader(args[0]).read()
    print(json.dumps(i.to_dict(),ensure_ascii=False,indent=2) if "--json" in sys.argv else i.to_text())
    return 0 if not i.error else 1
if __name__=="__main__": sys.exit(main())
