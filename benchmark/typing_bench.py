import json, os, pathlib, subprocess, sys, tempfile, time
import psutil
import os
S = os.environ['NT_BENCH']  # folder holding nt\ (source), venv\ and rel\ (original exe)
PY = S + r"\venv\Scripts\python.exe"; B = S + r"\bench" + "\\"
env = dict(os.environ, APPDATA=S + r"\appdata3")
PROSE = "The quick brown fox jumps over the lazy dog, then it naps. "
RUNS = {
    "defaults_95wpm": dict(wpm=95, err=4, realism=True, code=True, hook=True, text="First line here.\nSecond line.\n\nNew paragraph, with a comma. " + PROSE),
    "max_300wpm": dict(wpm=300, err=0, realism=False, code=False, hook=True, text=PROSE * 5),
    "max_300wpm_no_hotkey_hook": dict(wpm=300, err=0, realism=False, code=False, hook=False, text=PROSE * 5),
}


def kill(p):
    try:
        for c in psutil.Process(p.pid).children(recursive=True) + [psutil.Process(p.pid)]:
            c.kill()
    except psutil.NoSuchProcess:
        pass


for name, cfg in RUNS.items():
    d = tempfile.mkdtemp(dir=S)
    a = subprocess.Popen([PY, B + "drive.py", d, json.dumps(cfg)], env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    pid = int(a.stdout.readline().split()[1]); p = psutil.Process(pid)
    time.sleep(1)
    t = subprocess.Popen([PY, B + "target.py", d], env=env)
    a.stdout.readline()
    c0, t0 = sum(p.cpu_times()[:2]), time.perf_counter()
    end = json.loads(a.stdout.readline()[4:])
    c1, t1 = sum(p.cpu_times()[:2]), time.perf_counter(); m = p.memory_full_info()
    time.sleep(0.4); (pathlib.Path(d) / "stop").touch(); time.sleep(0.8)
    got = pathlib.Path(d, "text").read_text(encoding="utf-8") if pathlib.Path(d, "text").exists() else None
    el = t1 - t0
    print(json.dumps({"run": name, "secs": round(el, 1), "cpu_pct_one_core": round(100 * (c1 - c0) / el, 2),
                      "rss_mb": round(m.rss / 2**20, 1), "uss_mb": round(m.uss / 2**20, 1), "set_wpm": cfg["wpm"],
                      "real_wpm": round(end["typed"] / 5 / (el / 60)), "end": end, "text_matches": got == cfg["text"]}))
    if got != cfg["text"]:
        print("  expected:", repr(cfg["text"][:90])); print("  got:     ", repr((got or "")[:90]))
    kill(a); kill(t)

