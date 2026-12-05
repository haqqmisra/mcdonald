"""Why the Record page's view (CP8) gave 12 pictures a second on the Mac CI runner (run 166): measurements.

Strand s062-macpreview, 2026-12-05. Runs on arthur (through Slurm) and on a CI runner alike.
Usage: python diag_preview.py OUTDIR [SECONDS] [REPEAT] [HOGS] [VARIANTS]
HOGS busy loops (`yes`) run beside it, a loaded computer; VARIANTS a comma list (default all but fps4).

Variants, each one ffmpeg run of the test pattern at 640x360, 30 a second (capture.TEST_VIDEO):
  record    capture.record with the preview, exactly as test_capture's check, and its watcher (stat every 3 ms)
  plain     Plan.command() run directly (no record(), no Python threads but the watcher), -update 1, watched
  numbered  Plan.command() with the preview written as numbered files (no -update): what ffmpeg writes, and when
  nox264    numbered, the preview output alone (the recording's x264 output taken out): is the encoder the cost?
  x264t1    numbered, x264 given one thread
  fps4      0.6.1's view put back (`fps=4`, no passthrough), watched: the mutant
Prints one line a variant and writes OUTDIR/diag.json.
"""
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

try:
    import resource
except ImportError:                     # Windows
    resource = None

from mcdonald import capture

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("diag-out")
SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
REPEAT = int(sys.argv[3]) if len(sys.argv) > 3 else 2
HOGS = int(sys.argv[4]) if len(sys.argv) > 4 else 0
VARIANTS = sys.argv[5].split(",") if len(sys.argv) > 5 else ["record", "plain", "numbered", "nox264", "x264t1"]
OUT.mkdir(parents=True, exist_ok=True)


def qs(xs, ps=(0.1, 0.5, 0.9)):
    if not xs:
        return [None] * len(ps)
    s = sorted(xs)
    return [s[min(len(s) - 1, int(p * len(s)))] for p in ps]


def ms(x):
    return None if x is None else round(1000 * x, 1)


def cpu_children():
    if resource is None:
        return None
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def sleep_test(dt=0.003, n=300):
    got = []
    for _ in range(n):
        t = time.monotonic()
        time.sleep(dt)
        got.append(time.monotonic() - t)
    return [ms(x) for x in qs(got, (0.5, 0.9, 0.99))] + [ms(max(got))]


class Watcher:
    """test_capture's watcher, also keeping when each of its own looks was and the file's time at each change."""

    def __init__(self, view):
        self.view, self.done = Path(view), threading.Event()
        self.loops, self.new = [], []            # monotonic of every look; (mono, wall, ino, mtime_ns, size) a change
        self.th = threading.Thread(target=self.run, daemon=True)

    def run(self):
        last = None
        while not self.done.is_set():
            now = time.monotonic()
            self.loops.append(now)
            try:
                s = self.view.stat()
                at = (s.st_ino, s.st_mtime_ns, s.st_size)
            except OSError:
                at = None
            if at is not None and at != last:
                self.new.append((now, time.time(), *at))
                last = at
            time.sleep(0.003)

    def __enter__(self):
        self.th.start()
        return self

    def __exit__(self, *a):
        self.done.set()
        self.th.join(5)

    def summary(self):
        t = [n[0] for n in self.new]
        steps = [b - a for a, b in zip(t, t[1:])]
        loops = [b - a for a, b in zip(self.loops, self.loops[1:])]
        mt = [n[3] / 1e9 for n in self.new]
        msteps = [b - a for a, b in zip(mt, mt[1:])]
        lag = [n[1] - n[3] / 1e9 for n in self.new]
        rate = (len(t) - 1) / (t[-1] - t[0]) if len(t) > 2 else 0.0
        return dict(seen=len(t), span_s=round(t[-1] - t[0], 2) if len(t) > 1 else 0, rate=round(rate, 1),
                    step_ms_p10_50_90=[ms(x) for x in qs(steps)],
                    look_ms_p50_90_99_max=[ms(x) for x in qs(loops, (0.5, 0.9, 0.99))] + [ms(max(loops)) if loops else None],
                    looks=len(self.loops),
                    mtime_step_ms_p10_50_90=[ms(x) for x in qs(msteps)],
                    seen_after_mtime_ms_p10_50_90=[ms(x) for x in qs(lag)],
                    inodes=len({n[2] for n in self.new}))


def files_summary(d, rate=30.0):
    """What ffmpeg wrote as numbered files: how many, how often, in bursts or evenly, and how far behind time."""
    fs = sorted(d.glob("v*.jpg"))
    mt = [f.stat().st_mtime_ns / 1e9 for f in fs]
    steps = [b - a for a, b in zip(mt, mt[1:])]
    if len(mt) < 3:
        return dict(written=len(mt))
    behind = [m - mt[0] - i / rate for i, m in enumerate(mt)]
    return dict(written=len(mt), span_s=round(mt[-1] - mt[0], 2), rate=round((len(mt) - 1) / (mt[-1] - mt[0]), 1),
                step_ms_p10_50_90=[ms(x) for x in qs(steps)],
                under_5ms=round(sum(s < 0.005 for s in steps) / len(steps), 2),
                behind_ms_last_max=[ms(behind[-1]), ms(max(behind))])


def preview_parts(cmd):
    """Indices in Plan.command(): where the recording's output starts (first -map) and the preview's (last -map)."""
    maps = [i for i, a in enumerate(cmd) if a == "-map"]
    return maps[0], maps[-1]


def run_direct(cmd, seconds, log):
    cmd = [cmd[0], "-benchmark", *cmd[1:]]
    c0, w0 = cpu_children(), time.monotonic()
    with open(log, "wb") as err:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
        time.sleep(seconds)
        try:
            p.stdin.write(b"q")
            p.stdin.flush()
            p.stdin.close()
        except OSError:
            pass
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    wall = time.monotonic() - w0
    c1 = cpu_children()
    text = Path(log).read_text("utf-8", "replace")
    speeds = [ln.split("=", 1)[1].strip() for ln in text.splitlines() if ln.startswith("speed=")]
    frames = [ln.split("=", 1)[1].strip() for ln in text.splitlines() if ln.startswith("frame=")]
    bench = [ln.strip() for ln in text.splitlines() if "bench:" in ln]
    warn = [ln.strip() for ln in text.splitlines() if ln and "=" not in ln[:20] and "bench" not in ln][:6]
    return dict(code=p.returncode, wall_s=round(wall, 2),
                cores=round((c1 - c0) / wall, 2) if c0 is not None else None,
                speed_last=speeds[-1] if speeds else None, speeds=speeds[-4:], frame_last=frames[-1] if frames else None,
                bench=bench, said=warn)


def variant(name, k):
    tmp = Path(tempfile.mkdtemp(prefix=f"diag-{name}-"))
    view = tmp / "view.jpg"
    try:
        plan = capture.Plan(capture.TEST_VIDEO, None, save=str(tmp / "viewed.mkv"), seconds=3, preview=view)
        if name == "record":
            c0, w0 = cpu_children(), time.monotonic()
            with Watcher(view) as w:
                rec = capture.record(plan)
            wall = time.monotonic() - w0
            c1 = cpu_children()
            v = rec.get("video") or {}
            return dict(variant=name, k=k, wall_s=round(wall, 2),
                        cores=round((c1 - c0) / wall, 2) if c0 is not None else None,
                        file_frames=v.get("frames"), gaps=v.get("gaps"), seconds=rec.get("seconds"), **w.summary())
        cmd = plan.command()
        first, last = preview_parts(cmd)
        if name in ("plain", "fps4"):
            if name == "fps4":              # 0.6.1's view: fps=4, each picture held for a later frame, no passthrough
                j = cmd.index("-vf", last)
                cmd[j + 1] = "fps=4,scale=" + cmd[j + 1].split(",scale=", 1)[1]
                f = cmd.index("-fps_mode", last)
                del cmd[f:f + 2]
            with Watcher(view) as w:
                r = run_direct(cmd, SECONDS, OUT / f"{name}-{k}.log")
            return dict(variant=name, k=k, **r, **w.summary())
        # the preview's output without -update 1 and -atomic_writing 1, into numbered files
        pre, skip = [], False
        for a in cmd[last:]:
            if skip:
                skip = False
                continue
            if a in ("-update", "-atomic_writing"):
                skip = True
                continue
            pre.append(a)
        (tmp / "n").mkdir()
        pre[-1] = str(tmp / "n" / "v%05d.jpg")
        if name == "numbered":
            c = cmd[:last] + pre
        elif name == "nox264":
            c = cmd[:first] + pre
        elif name == "x264t1":
            body = cmd[:last]
            j = body.index("libx264")
            c = body[:j + 1] + ["-threads", "1"] + body[j + 1:] + pre
        else:
            raise SystemExit(name)
        r = run_direct(c, SECONDS, OUT / f"{name}-{k}.log")
        return dict(variant=name, k=k, **r, **files_summary(tmp / "n"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    env = dict(python=sys.version.split()[0], platform=platform.platform(), machine=platform.machine(),
               cpu_count=os.cpu_count(),
               affinity=len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
               load=os.getloadavg() if hasattr(os, "getloadavg") else None,
               ffmpeg=subprocess.run(["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True).stdout.splitlines()[0],
               atomic=capture._image2_atomic(), queue=list(capture.input_queue()),
               sleep3ms_p50_90_99_max=sleep_test())
    if sys.platform == "darwin":
        for key in ("machdep.cpu.brand_string", "hw.ncpu", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu",
                    "kern.timer.coalescing_enabled", "kern.timer_coalesce_bg_scale", "hw.cpufrequency"):
            env[key] = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True).stdout.strip()
        env["taskinfo"] = subprocess.run(["ps", "-o", "pid,ni,pri,command", "-p", str(os.getpid())],
                                         capture_output=True, text=True).stdout.strip()
    env["hogs"] = HOGS
    print("env", json.dumps(env), flush=True)
    hogs = [subprocess.Popen(["yes"], stdout=subprocess.DEVNULL) for _ in range(HOGS)]
    rows = []
    try:
        for k in range(REPEAT):
            for name in VARIANTS:
                r = variant(name, k)
                r["hogs"] = HOGS
                rows.append(r)
                print(json.dumps(r), flush=True)
    finally:
        for h in hogs:
            h.kill()
            h.wait()
    env["sleep3ms_after"] = sleep_test()
    print("sleep after", env["sleep3ms_after"], flush=True)
    (OUT / "diag.json").write_text(json.dumps(dict(env=env, rows=rows), indent=1))


if __name__ == "__main__":
    main()
