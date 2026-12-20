"""Startup time + idle RAM/CPU of an app, measured from outside the process."""
import ctypes, json, os, subprocess, sys, time
from ctypes import wintypes
import psutil

import os
S = os.environ['NT_BENCH']  # folder holding nt\ (source), venv\ and rel\ (original exe)
TARGETS = {
    "source": [S + r"\venv\Scripts\python.exe", S + r"\nt\main.py"],
    "exe": [S + r"\rel\NotchType-Windows.exe"],
}
u = ctypes.WinDLL("user32")
PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def visible(pids):
    hit = []
    def cb(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(h, b, 64)
            if b.value == "NotchType":
                hit.append(h)
        return True
    u.EnumWindows(PROC(cb), 0)
    return bool(hit)


def tree(p):
    try:
        return [p] + p.children(recursive=True)
    except psutil.NoSuchProcess:
        return []


def cpu(ps):
    return sum(sum(p.cpu_times()[:2]) for p in ps)


def launch(cmd):
    env = dict(os.environ, APPDATA=S + r"\appdata")
    t = time.perf_counter()
    p = psutil.Process(subprocess.Popen(cmd, env=env).pid)
    while time.perf_counter() - t < 40:
        if visible({x.pid for x in tree(p)}):
            return p, time.perf_counter() - t
        time.sleep(0.01)
    raise SystemExit("window never appeared")


def kill(p):
    for x in reversed(tree(p)):
        try:
            x.kill()
        except psutil.NoSuchProcess:
            pass
    time.sleep(0.8)


name = sys.argv[1]
starts = []
for i in range(4):
    p, s = launch(TARGETS[name])
    starts.append(round(s, 2))
    if i < 3:
        kill(p)
time.sleep(5)
ps = tree(p)
c0, t0 = cpu(ps), time.perf_counter()
time.sleep(20)
c1, t1 = cpu(ps), time.perf_counter()
out = {"target": name, "startup_s": starts, "idle_cpu_pct_one_core": round(100 * (c1 - c0) / (t1 - t0), 3), "procs": []}
for x in ps:
    m = x.memory_full_info()
    out["procs"].append({"name": x.name(), "rss_mb": round(m.rss / 2**20, 1), "uss_mb": round(m.uss / 2**20, 1),
                         "private_mb": round(m.private / 2**20, 1), "threads": x.num_threads(), "dlls": len(x.memory_maps())})
kill(p)
print(json.dumps(out, indent=1))
