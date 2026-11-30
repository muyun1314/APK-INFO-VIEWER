# -*- coding: utf-8 -*-
"""窗口定位: 第一个居中, 多个依次错开, 全关后再开回正中间。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_200 import windows  # noqa: E402

ROOT = r"F:\WorkSpace\apksee"
PY = r"C:\Users\D\AppData\Local\Programs\Python\Python312\pythonw.exe"
ENTRY = os.path.join(ROOT, "ApkSee", "apksee.pyw")
APK1 = os.path.join(ROOT, "samples", "newpipe.apk")
APK2 = os.path.join(ROOT, "samples", "app-release.apk")
u = ctypes.windll.user32
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class RECT(wintypes.RECT):
    pass


def rect(h):
    r = RECT()
    u.GetWindowRect(wintypes.HWND(h), ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def our_windows():
    return [h for h, _t in windows() if _t.startswith("APK INFO VIEWER 2.0.3")]


def wait_for(n, timeout=12):
    end = time.time() + timeout
    while time.time() < end:
        ws = our_windows()
        if len(ws) >= n:
            return ws
        time.sleep(0.2)
    return our_windows()


def first_visible_rect(timeout=12):
    """高频轮询, 抓窗口第一次可见时的位置, 用来验证没有左上角闪现。"""
    end = time.time() + timeout
    while time.time() < end:
        ws = our_windows()
        if ws:
            return ws[0], rect(ws[0])
        time.sleep(0.005)
    return 0, None


def close_all(procs):
    for h in our_windows():
        u.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)
    time.sleep(1.2)
    for p in procs:
        if p.poll() is None:
            p.terminate()
        try:
            p.wait(timeout=6)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    # 先清掉上一轮可能残留的本程序窗口, 保证从"零个窗口"开始测
    close_all([])
    time.sleep(0.5)
    procs = []
    try:
        p1 = subprocess.Popen([PY, ENTRY, APK1], cwd=ROOT)
        procs.append(p1)
        _h, first_rect = first_visible_rect()
        assert first_rect, "第一个窗口没出现"
        time.sleep(0.8)
        r1 = rect(our_windows()[0])
        no_flash = first_rect[:2] == r1[:2]
        print("first_visible =", first_rect[:2], "settled =", r1[:2])
        print("no_left_top_flash:", "PASS" if no_flash else "FAIL")

        p2 = subprocess.Popen([PY, ENTRY, APK2], cwd=ROOT)
        procs.append(p2)
        ws = wait_for(2)
        assert len(ws) >= 2, "第二个窗口没出现"
        time.sleep(0.8)
        ws = our_windows()
        # 按 x 排序, 小的先开
        rs = sorted(rect(h) for h in ws[:2])
        dx = rs[1][0] - rs[0][0]
        dy = rs[1][1] - rs[0][1]
        print("window1 =", r1[:2], "window2 =", rs[1][:2], "offset =", (dx, dy))
        ok_offset = (dx == 28 and dy == 24)
        print("multi_window_offset:", "PASS" if ok_offset else "FAIL")

        sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        cx, cy = (sw - rs[0][2]) // 2, (sh - rs[0][3]) // 2
        # GetWindowRect 含标题栏/边框, 而 Tk geometry 用的是客户区尺寸, 会有几十像素偏差
        ok_center = abs(rs[0][0] - cx) <= 60 and abs(rs[0][1] - cy) <= 60
        print("expected_center =", (cx, cy), "actual =", rs[0][:2])
        print("first_window_center:", "PASS" if ok_center else "FAIL")

        close_all(procs)
        procs = []
        time.sleep(1.0)
        assert not our_windows(), "关闭后仍有残留窗口: %r" % our_windows()
        p3 = subprocess.Popen([PY, ENTRY, APK1], cwd=ROOT)
        procs.append(p3)
        ws = wait_for(1)
        time.sleep(0.8)
        rs2 = sorted(rect(h) for h in our_windows()[:1])
        x, y = rs2[0][0], rs2[0][1]
        ok_back = (x, y) == (r1[0], r1[1])
        print("reopen_after_close =", (x, y))
        print("reopen_back_to_center:", "PASS" if ok_back else "FAIL")

        ok = no_flash and ok_offset and ok_center and ok_back
        print("RESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        close_all(procs)


if __name__ == "__main__":
    sys.exit(main())
