# -*- coding: utf-8 -*-
# 独立子进程里跑完整解析: 全新解释器有自己独立的 GIL, 不阻塞 GUI 主线程绘制。
import sys, os


def _syspath_init(base):
    if base and base not in sys.path:
        sys.path.insert(0, base)


def _noop():
    return None


def parse_full(path):
    from apkparse import ApkReader
    return ApkReader(path).read()
