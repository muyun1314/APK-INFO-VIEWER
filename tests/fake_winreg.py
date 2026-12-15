# -*- coding: utf-8 -*-
"""内存版 winreg —— 让文件关联逻辑能在不碰真实注册表的前提下被精确验证。

用法:
    sys.modules["winreg"] = fake_winreg.FakeWinReg()
必须在导入 apksee 模块之前装上(模块里的 import winreg 都发生在函数内)。
"""
import sys

HKEY_CURRENT_USER = 0x80000001
HKEY_CLASSES_ROOT = 0x80000000
HKEY_LOCAL_MACHINE = 0x80000002

KEY_READ = 0x20019
KEY_WRITE = 0x20006
KEY_SET_VALUE = 0x0002
KEY_ALL_ACCESS = 0xF003F

REG_NONE = 0
REG_SZ = 1
REG_EXPAND_SZ = 2
REG_BINARY = 3
REG_DWORD = 4


def norm(path):
    return path.strip("\\").lower()


class _Key(object):
    def __init__(self, reg, path):
        self.reg = reg
        self.path = path

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def Close(self):
        pass


class FakeWinReg(object):
    """极简注册表: {path: {"values": {name: (type, value)}}}"""

    HKEY_CURRENT_USER = HKEY_CURRENT_USER
    HKEY_CLASSES_ROOT = HKEY_CLASSES_ROOT
    HKEY_LOCAL_MACHINE = HKEY_LOCAL_MACHINE
    KEY_READ = KEY_READ
    KEY_WRITE = KEY_WRITE
    KEY_SET_VALUE = KEY_SET_VALUE
    KEY_ALL_ACCESS = KEY_ALL_ACCESS
    REG_NONE = REG_NONE
    REG_SZ = REG_SZ
    REG_EXPAND_SZ = REG_EXPAND_SZ
    REG_BINARY = REG_BINARY
    REG_DWORD = REG_DWORD

    def __init__(self):
        self.tree = {}

    # ---- 内部 ----
    def _p(self, root, sub):
        if root == HKEY_CLASSES_ROOT:
            return norm(r"Software\Classes\%s" % sub) if sub else norm(r"Software\Classes")
        return norm(sub)

    def ensure(self, path):
        """像真实 winreg 一样, 自动把父键也建出来。"""
        p = norm(path)
        parts = p.split("\\")
        for i in range(1, len(parts) + 1):
            self.tree.setdefault("\\".join(parts[:i]), {"values": {}})
        return p

    def _key(self, root, sub):
        p = self._p(root, sub)
        if p not in self.tree:
            raise OSError(2, "not found", p)
        return _Key(self, p)

    # ---- API ----
    def CreateKeyEx(self, root, sub, reserved=0, access=KEY_WRITE):
        return _Key(self, self.ensure(self._p(root, sub)))

    def CreateKey(self, root, sub):
        return _Key(self, self.ensure(self._p(root, sub)))

    def OpenKey(self, root, sub, reserved=0, access=KEY_READ):
        return self._key(root, sub)

    def QueryValueEx(self, key, name):
        v = self.tree[norm(key.path)]["values"]
        if name not in v:
            raise OSError(2, "value not found", name)
        return v[name][1], v[name][0]

    def QueryValue(self, root, sub=""):
        # 真 winreg 的第一个参数既可以是 HKEY, 也可以是 OpenKey 拿到的句柄;
        # 产品代码 _progid_command() 传的就是句柄, 这里要跟着支持。
        try:
            if isinstance(root, _Key):
                return self.QueryValueEx(root, sub or "")[0]
            return self.QueryValueEx(self._key(root, sub), "")[0]
        except OSError:
            return ""

    def SetValueEx(self, key, name, reserved, typ, value):
        self.tree[norm(key.path)]["values"][name] = (typ, value)

    def DeleteValue(self, key, name):
        v = self.tree[norm(key.path)]["values"]
        if name not in v:
            raise OSError(2, "value not found", name)
        del v[name]

    def DeleteKey(self, root, sub):
        p = self._p(root, sub)
        if p not in self.tree:
            raise OSError(2, "key not found", p)
        del self.tree[p]

    def EnumKey(self, key, index):
        p = norm(key.path)
        kids = sorted(k for k in self.tree if k.startswith(p + "\\")
                      and k.count("\\") == p.count("\\") + 1)
        if index >= len(kids):
            raise OSError(259, "no more data")
        return kids[index][len(p) + 1:]

    def EnumValue(self, key, index):
        items = list(self.tree[norm(key.path)]["values"].items())
        if index >= len(items):
            raise OSError(259, "no more data")
        n, (t, v) = items[index]
        return n, v, t

    # ---- 测试辅助 ----
    def find(self, needle):
        """所有键/值里出现 needle 的位置, 用来断言"注册表里没有本程序残留"。"""
        hits = []
        needle = needle.lower()
        for path, node in self.tree.items():
            if needle in path:
                hits.append(("key", path))
            for name, (t, v) in node["values"].items():
                if needle in name.lower() or (isinstance(v, str) and needle in v.lower()):
                    hits.append(("value", path + " [" + (name or "(default)") + "] = " + str(v)))
        return hits

    def dump(self, prefix):
        prefix = norm(prefix)
        out = []
        for path in sorted(self.tree):
            if not path.startswith(prefix):
                continue
            out.append("[" + path + "]")
            for name, (t, v) in self.tree[path]["values"].items():
                out.append("    %s = %r" % (name or "(default)", v))
        return "\n".join(out)
