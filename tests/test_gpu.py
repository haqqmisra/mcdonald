"""Checks for computing on a graphics card (`mcdonald.gpu`): the choice of a card, the rules for when one is used, and
the card's arithmetic held to the CPU's, which is the reference.

The card's versions of the band-pass, the shift field and the spot detector are written against three modules a
`gpu.Card` carries (an array module, its FFT, its filters). On a card those are CuPy's; here they are also run with
NumPy's and SciPy's in their place (`gpu.stand_in`), so that the same code is checked on a computer with no card, which
is every one of GitHub's runners. Where this process has a real card (an NVIDIA one, CuPy installed, and inside a batch
job only if the job was given it: `sbatch --gres=gpu:1`), every comparison is made on it too; where it has none, one
line says so.

What "the same" means, and why it is not "to the last bit": the correlations are single precision on the CPU and on the
card, by different transforms in a different order, so the maps differ by a few 1e-7. A template whose peak is nearly
flat along a streak turns that into 1e-3 px along the streak, where its own error is a thousand times larger. The
checks hold what a measurement is made of: the same templates keep their rows, each shift within a hundredth of its
own error and of a pixel, and the agreed shift of a pair within a thousandth of a pixel. Portable: no video data.

    python3 tests/test_gpu.py
"""
import contextlib
import importlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
from mcdonald import cli, forensics as vf, gpu, progress  # noqa: E402

RNG = np.random.default_rng(20261112)
FAIL = []
SHIFT_PX = 0.01         # a template's shift on the card against the CPU's, px ...
SHIFT_SIGMA = 0.01      # ... and in units of the template's own error
AGREED_PX = 1e-3        # a pair's agreed shift (the consensus of its templates)


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def isotropic(h, w, scale=3.0, rng=RNG):
    from scipy import ndimage
    return (ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), scale) * 400 + 128).astype(np.float32)


def striated(h, w, rng=RNG):
    from scipy import ndimage
    return (ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), (1.0, 9.0)) * 700 + 128).astype(np.float32)


def roll(a, dx, dy):
    return np.roll(np.roll(a, dy, axis=0), dx, axis=1)


@contextlib.contextmanager
def environment(**values):
    """The environment with these set (None: unset), and the card asked for again; both put back after."""
    old = {k: os.environ.get(k) for k in values}
    try:
        for k, v in values.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        gpu.forget()
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        gpu.forget()


@contextlib.contextmanager
def on(card):
    """Inside the block `card` is this process's card (None: it has none), whatever it would choose itself, and the
    routines with a card version compute on it, as inside a stage's pass (`gpu.on`); its own choice after."""
    gpu.use(card)
    try:
        with gpu.on(card):
            yield card
    finally:
        gpu.forget()


@contextlib.contextmanager
def find_on(card):
    """`on(card)` with Find asked to search on the card whatever the frame's size (MCDONALD_FIND_CARD=yes): the drawn
    clips are small enough that the rule (`propose.card_faster`) would search them on the CPUs' pool."""
    from mcdonald import propose
    with environment(**{propose.FIND_CARD_VAR: "yes"}), on(card):
        yield card


def cards():
    """The cards the comparisons are made on: the stand-in always, and this process's own card where it has a real one."""
    out = [gpu.stand_in()]
    gpu.forget()
    c = gpu.card()
    if c is not None and c.real:
        out.append(c)
    gpu.forget()
    return out


CARDS = None


def the_cards():
    global CARDS
    if CARDS is None:
        CARDS = cards()
        if len(CARDS) == 1:
            with environment():
                gpu.card()
                print(f"  NOTE  no graphics card in this process ({gpu.why()}): the card's arithmetic is checked with the stand-in only")
    return CARDS


def fields_agree(ref, got):
    """(same rows kept, worst shift difference in px, worst in the template's own error, worst peak difference) for two
    fields of `shift_field`."""
    if ref.shape != got.shape or not np.array_equal(ref[:, :3], got[:, :3]):
        return False, np.inf, np.inf, np.inf
    if not len(ref):
        return True, 0.0, 0.0, 0.0
    d = np.abs(ref[:, 3:5] - got[:, 3:5])
    sigma = 1 / np.sqrt(np.maximum(ref[:, 10:12], 1e-12))
    return True, float(d.max()), float((d / sigma).max()), float(np.abs(ref[:, 5:7] - got[:, 5:7]).max())


def bits_equal(a, b):
    """Two results the same to the bit: dicts, lists and tuples item by item, arrays and floats exactly (NaN as NaN)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(bits_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(bits_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        a, b = np.asarray(a), np.asarray(b)
        return a.shape == b.shape and np.array_equal(a, b, equal_nan=a.dtype.kind == "f")
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (a != a and b != b)
    return type(a) is type(b) and a == b


def agreed(f):
    c = vf.layers_of(f)["all"]
    return None if c is None else (np.array(c[0], float), c[1])


# ---------------------------------------------------------------- the choice
def test_the_choice_is_read_from_the_environment():
    """MCDONALD_GPU, which `mcdonald --gpu` and Preferences set: none, the first card, or a card by name or number."""
    print("\nthe choice of a card")
    said = {}
    for value in ("none", "OFF", "cpu", "No"):
        with environment(MCDONALD_GPU=value):
            said[value] = (gpu.asked(), gpu.card(), gpu.why())
    check(all(a == gpu.NONE and c is None and "CPU only" in w for a, c, w in said.values()),
          "none, off, cpu and no all mean the CPU only, and no card is opened", str({k: v[0] for k, v in said.items()}))
    with environment(MCDONALD_GPU=None):
        first = gpu.asked()
    with environment(MCDONALD_GPU="Auto"):
        auto = gpu.asked()
    with environment(MCDONALD_GPU="GeForce RTX 5070"):
        name = gpu.asked()
    check(first == "" and auto == "" and name == "geforce rtx 5070", "unset or auto is the first card; a name is kept, in lower case",
          f"{first!r}, {auto!r}, {name!r}")
    two = ["NVIDIA GeForce RTX 5070 Ti", "NVIDIA GeForce RTX 5070 Ti", "NVIDIA RTX A2000"]
    got = [gpu.pick(c, two) for c in ("", "1", "nvidia geforce rtx 5070 ti", "NVIDIA GeForce RTX 5070 Ti (2)", "a2000", "5070", "radeon", "7")]
    check(got == [0, 1, 0, 1, 2, 0, None, None],
          "of the cards CUDA lists: the first; a number; a name; \"name (2)\" the second so named; part of a name; and none "
          "for a name that is not there -- 5070 is part of a name, not the 5,071st card", str(got))
    check(gpu.pick("", []) is None, "with no cards there is none to pick")
    with environment(MCDONALD_GPU=gpu.STAND_IN):
        c = gpu.card()
        check(c is not None and not c.real and c.xp is np and "stand-in" in gpu.said(),
              "stand-in puts NumPy in the card's place, and `said` names it", gpu.said())
    with environment(MCDONALD_GPU=None):
        gpu.choose("none")
        chosen = (os.environ.get(gpu.GPU_VAR), gpu.card())
        gpu.choose("")
        cleared = os.environ.get(gpu.GPU_VAR)
    check(chosen == ("none", None) and cleared is None, "`choose` puts the choice in the environment, for this process and "
          "those it starts, and an empty choice takes it out again", f"{chosen}, {cleared}")


def test_a_batch_job_uses_a_card_only_if_it_was_given_one():
    """As `progress.cpus` is the allocation and not the machine: inside a Slurm job a card is used only where the job
    asked for one, which is what sets CUDA_VISIBLE_DEVICES. A job that did not ask could otherwise compute on a card
    that was given to another."""
    print("\na batch job's allocation, not the machine")
    with environment(SLURM_JOB_ID=None, CUDA_VISIBLE_DEVICES=None):
        outside = gpu.given()
    with environment(SLURM_JOB_ID="123", CUDA_VISIBLE_DEVICES=None, MCDONALD_GPU=None):
        without = (gpu.given(), gpu.card(), gpu.why())
    with environment(SLURM_JOB_ID="123", CUDA_VISIBLE_DEVICES="0"):
        with_one = gpu.given()
    with environment(SLURM_JOB_ID="123", CUDA_VISIBLE_DEVICES="NoDevFiles"):
        none_named = gpu.given()
    check(outside and with_one, "outside a batch job a card may be used, and inside one that was given a card")
    check(without[0] is False and without[1] is None and "--gres=gpu:1" in without[2] and none_named is False,
          "inside a job that was given none, no card is opened, and `why` says what to ask the scheduler for", without[2])
    with environment(SLURM_JOB_ID="123", CUDA_VISIBLE_DEVICES=None, MCDONALD_GPU=gpu.STAND_IN):
        check(gpu.card() is not None, "the stand-in is no card: it runs anywhere")


def _asked_in_a_worker(_):
    from mcdonald import gpu as g
    return g.card() is None, g.why()


def test_a_pools_worker_never_computes_on_the_card():
    """Each process that computes on a card holds its own state there, a few hundred MB, and they take turns: a pool
    of workers on one card is slower than one process, and can fill it. `card()` is None in a worker."""
    print("\na pool's worker computes on the CPU")
    with environment(MCDONALD_GPU=gpu.STAND_IN):
        mine = gpu.card()
        pool = progress.new_pool(1)
        try:
            none, why = pool.map(_asked_in_a_worker, [0])[0]
        finally:
            pool.terminate()
            pool.join()
    check(mine is not None and none, "this process has the card it asked for; its pool's worker has none", why)


def test_the_command_line_takes_gpu():
    print("\n--gpu on the command line")
    with environment(MCDONALD_GPU=None):
        rest = cli.take_gpu(["layers", "--gpu", "none", "PR113", "--k", "5"])
        first = os.environ.get(gpu.GPU_VAR)
        rest2 = cli.take_gpu(["--gpu=RTX 5070", "setup"])
        second = os.environ.get(gpu.GPU_VAR)
        errors = []
        for argv in (["layers", "--gpu"], ["--gpu", "--json", "layers"], ["--gpu=", "layers"]):
            try:
                cli.take_gpu(argv)
            except ValueError as e:
                errors.append(str(e))
    check(rest == ["layers", "PR113", "--k", "5"] and first == "none" and rest2 == ["setup"] and second == "RTX 5070",
          "--gpu X and --gpu=X are taken out wherever they are, and put in the environment", f"{rest}, {first!r}, {second!r}")
    check(len(errors) == 3 and all("--gpu needs" in e for e in errors), "with no card named, it says what it needs", str(errors[:1]))
    env = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""), MCDONALD_HOME=tempfile.gettempdir())
    env.pop(gpu.GPU_VAR, None)
    r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "--gpu", gpu.STAND_IN, "setup", "--offline", "--no-desktop"],
                       capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=300)
    line = next((ln for ln in (r.stdout + r.stderr).splitlines() if "graphics card" in ln), "")
    check("stand-in" in line, "`mcdonald --gpu stand-in setup` says which card computes", line.strip()[:160])
    r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "--gpu", "none", "setup", "--offline", "--no-desktop"],
                       capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=300)
    line = next((ln for ln in (r.stdout + r.stderr).splitlines() if "graphics card" in ln), "")
    check("CPU only" in line, "and with --gpu none, that the CPU only was chosen", line.strip()[:160])


def test_the_cards_found_say_which_mcdonald_can_use():
    """`found`'s cards say whether they can compute at all and whether mcdonald can compute on them (an NVIDIA card with
    CUDA's library); Preferences offers the second kind."""
    print("\nwhich cards mcdonald can compute on")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ids = td / "pci.ids"
        ids.write_text("10de  NVIDIA Corporation\n\t2c05  GB203 [GeForce RTX 5070 Ti]\n1002  Advanced Micro Devices, Inc. [AMD/ATI]\n"
                       "\t744c  Navi 31 [Radeon RX 7900 XT]\n", encoding="utf-8")
        for slot, vendor, device, driver in (("0000_62_00.0", "0x10de", "0x2c05", "nvidia"), ("0000_04_00.0", "0x1002", "0x744c", "amdgpu")):
            dev = td / "pci" / slot
            dev.mkdir(parents=True)
            (dev / "class").write_text("0x030000\n")
            (dev / "vendor").write_text(vendor + "\n")
            (dev / "device").write_text(device + "\n")
            (dev / "uevent").write_text(f"DRIVER={driver}\n")
        vk = [dict(vendor="10de", device="2c05", name="NVIDIA GeForce RTX 5070 Ti"), dict(vendor="1002", device="744c", name="AMD Radeon RX 7900 XT")]
        both = gpu.linux(str(td / "pci"), [str(ids)], ask=lambda: vk, cuda=lambda: True)
        no_cuda = gpu.linux(str(td / "pci"), [str(ids)], ask=lambda: vk, cuda=lambda: False)
    by = {c["name"]: c for c in both}
    check(by["NVIDIA GeForce RTX 5070 Ti"]["cuda"] and by["NVIDIA GeForce RTX 5070 Ti"]["compute"]
          and by["AMD Radeon RX 7900 XT"]["compute"] and not by["AMD Radeon RX 7900 XT"]["cuda"],
          "an NVIDIA card with CUDA's library is one mcdonald can use; an AMD card computes, but not for mcdonald", str(both))
    check([c["name"] for c in gpu.usable(both)] == ["NVIDIA GeForce RTX 5070 Ti"] and gpu.usable(no_cuda) == [],
          "`usable` is the NVIDIA card with CUDA, and nothing where CUDA's library is not there")
    check(by["NVIDIA GeForce RTX 5070 Ti"].get("slot") == "0000_62_00.0", "a card keeps where it sits, to be matched with CUDA's list")
    macs = gpu.mac({"SPDisplaysDataType": [{"sppci_model": "Apple M2", "spdisplays_vendor": "sppci_vendor_Apple (0x106b)",
                                           "spdisplays_mtlgpufamilysupport": "spdisplays_metal3"}]})
    wins = gpu.windows([{"Name": "NVIDIA GeForce RTX 4070", "PNPDeviceID": "PCI\\VEN_10DE&DEV_2786&SUBSYS_1"}], ask=lambda: [], cuda=lambda: True)
    check(macs and macs[0]["compute"] and not macs[0]["cuda"] and gpu.usable(macs) == [] and wins and wins[0]["cuda"],
          "a Mac's card computes and is not yet one mcdonald can use; an NVIDIA card on Windows with CUDA's library is")
    check(isinstance(gpu.installed(), bool), "whether CuPy is installed is asked without importing it", str(gpu.installed()))


# ---------------------------------------------------------------- the add-on, installed for the person
# pip, stood in for: no test installs anything or uses the network. It is started as pip is (`addon.PIP`), prints what
# pip prints, and keeps the arguments it was given. Its first two arguments are the test's: how it should end, and a
# folder to write in. "ok" leaves a file there named installed, as pip leaves a package; "slow" downloads for a minute.
PIP_STAND_IN = r"""
import json, sys, time
from pathlib import Path
mode, folder, args = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
(folder / "args.json").write_text(json.dumps(args), encoding="utf-8")
c = args[args.index("--constraint") + 1] if "--constraint" in args else ""
(folder / "constraints.txt").write_text(Path(c).read_text(encoding="utf-8") if c else "", encoding="utf-8")
say = lambda *a: print(*a, flush=True)
say("Collecting " + args[-1])
say("  Downloading stand_in-14.2.0-py3-none-any.whl.metadata (6.6 kB)")
if mode == "offline":
    say("WARNING: Retrying (Retry(total=0, connect=None, read=None, redirect=None, status=None)) after connection broken by "
        "'NewConnectionError(\"HTTPSConnection(host='pypi.org', port=443): Failed to establish a new connection: "
        "[Errno -3] Temporary failure in name resolution\")': /simple/stand-in/")
    say("ERROR: Could not find a version that satisfies the requirement " + args[-1] + " (from versions: none)")
    say("ERROR: No matching distribution found for " + args[-1])
    sys.exit(1)
if mode == "conflict":
    say("ERROR: Cannot install stand-in because these package versions have conflicting dependencies.")
    say("The conflict is caused by:")
    say("    stand-in 14.2.0 depends on numpy<2.6 and >=2.0")
    say("    The user requested (constraint) numpy==1.26.4")
    say("ERROR: ResolutionImpossible: for help visit https://pip.pypa.io/en/latest/topics/dependency-resolution/")
    sys.exit(1)
for name, size in (("stand_in-14.2.0-py3-none-any.whl", 300_000_000), ("stand_in_libraries-13.5-py3-none-any.whl", 500_000_000)):
    say(f"Downloading {name} ({size / 1e6:.1f} MB)")
    for k in range(-1, 4):
        say(f"Progress {size * (k + 1) // 4} of {size}")
        time.sleep(15 if mode == "slow" and k >= 0 else 0.02)
say("Installing collected packages: stand-in-libraries, stand-in")
time.sleep(0.2)
(folder / "installed").write_text("yes", encoding="utf-8")
say("Successfully installed stand-in-14.2.0 stand-in-libraries-13.5")
"""


def pip_stand_in(folder, mode):
    """What `addon.PIP` is set to for a test: this Python running the stand-in, which will end as `mode` says."""
    folder = Path(folder)
    (folder / "pip_stand_in.py").write_text(PIP_STAND_IN, encoding="utf-8")
    return [sys.executable, str(folder / "pip_stand_in.py"), mode, str(folder)]


def test_the_add_on_for_this_computers_driver():
    """Which of the two add-ons a computer takes (`addon.which`), from what its driver says (`gpu.cuda`): CUDA 13's
    only where the driver runs CUDA 13 and every card is one CUDA 13's libraries still run."""
    print("\nthe add-on: which one this computer takes")
    from mcdonald import addon
    took = {name: addon.which(seen)[0] for name, seen in (
        ("the driver did not say", None), ("an old card on CUDA 12's driver", dict(driver=(12, 4), cards=[(6, 1)])),
        ("a GTX 1080 on a 580 driver, which reports CUDA 13", dict(driver=(13, 0), cards=[(6, 1)])),
        ("a new card on CUDA 12's driver", dict(driver=(12, 9), cards=[(8, 9)])),
        ("an old card beside a new one", dict(driver=(13, 5), cards=[(12, 0), (6, 1)])),
        ("CUDA 13's driver, the cards not listed", dict(driver=(13, 0), cards=[])))}
    check(set(took.values()) == {"gpu"}, "CUDA 12's add-on wherever CUDA 13's libraries might not run a card here: an older "
          "driver, an older card (whatever its driver reports), or a card the driver did not list", str(took))
    new = [addon.which(dict(driver=d, cards=c))[0] for d, c in (((13, 5), [(12, 0)]), ((13, 0), [(7, 5)]), ((14, 1), [(8, 6), (7, 5)]))]
    check(new == ["gpu-cuda13"] * 3, "CUDA 13's add-on where the driver runs CUDA 13 and every card is of the RTX 2000 "
          "series or later (compute capability 7.5 and up)", str(new))
    none, why = addon.which(dict(driver=(11, 4), cards=[(6, 1)]))
    check(none is None and "11.4" in why and "driver" in why, "a driver older than CUDA 12 takes neither, and it says so", why)
    check(gpu.cuda(ask=lambda: dict(driver=13050, cards=[[12, 0]])) == dict(driver=(13, 5), cards=[(12, 0)])
          and gpu.cuda(ask=lambda: dict(driver=12040, cards=[])) == dict(driver=(12, 4), cards=[])
          and gpu.cuda(ask=lambda: dict(driver=None, cards=[])) == dict(driver=None, cards=[])
          and gpu.cuda(ask=lambda: None) is None and gpu.cuda(ask=lambda: "?") is None,
          "the driver's answer is read as CUDA's version and each card's compute capability, and no answer is no answer")
    real = gpu.cuda()
    check(real is None or (set(real) == {"driver", "cards"} and (real["driver"] is None or real["driver"] >= (1, 0))),
          "and this computer's own driver is asked without a toolkit, in a process of its own", str(real))


def test_the_add_on_is_installed_without_touching_what_is_here():
    """`addon.install` runs pip for the add-on's own requirement, with every installed package pinned, and says how it
    went; `addon.offer` is what the window and `mcdonald setup` read. pip is stood in for: nothing is installed."""
    print("\nthe add-on: installed by pip, with nothing replaced")
    from mcdonald import addon, update
    nvidia = [dict(name="NVIDIA GeForce RTX 5070 Ti", vendor="10de", compute=True, cuda=True)]
    keep = gpu.installed, gpu.found, addon.PIP, addon.shutil.disk_usage
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        try:
            gpu.installed = lambda: False
            addon.PIP = pip_stand_in(td, "ok")        # from here on, the pip there is to run
            o = addon.offer(nvidia, seen=dict(driver=(13, 5), cards=[(12, 0)]))
            o12 = addon.offer(nvidia, seen={})
            check(o and o["extra"] == "gpu-cuda13" and o["requires"] == ["cupy-cuda13x[ctk]>=14"] and o["card"] == nvidia[0]["name"]
                  and not o["cannot"] and o["command"] == [sys.executable, "-m", "pip", "install", "cupy-cuda13x[ctk]>=14"]
                  and o12["extra"] == "gpu" and o12["command"][-1] == "cupy-cuda12x[ctk]>=14" and o["download_mb"] < o12["download_mb"],
                  "where an NVIDIA card waits for CuPy, the offer names the card, the add-on for its driver, its size and "
                  "the command to type by hand: the add-on's own requirement, never mcdonald itself", str(o and o["command"][-1]))
            check(update.said(o["command"]).endswith(' -m pip install "cupy-cuda13x[ctk]>=14"'),
                  "the command is said with its requirement in quotes, as a shell needs it (brackets and >)", update.said(o["command"])[-60:])
            old = addon.offer(nvidia, seen=dict(driver=(11, 4), cards=[(6, 1)]))
            check(old and "driver" in old["cannot"] and "11.4" in old["cannot"],
                  "a driver too old for it is said before anything is downloaded", old and old["cannot"])
            check(addon.offer([dict(name="AMD Radeon RX 7900", vendor="1002", compute=True, cuda=False)], seen={}) is None
                  and addon.offer([], seen={}) is None, "nothing is offered where there is no NVIDIA card with CUDA")
            gpu.installed = lambda: True
            check(addon.offer(nvidia, seen={}) is None, "nor where CuPy is installed already")
            gpu.installed = lambda: False

            pins = addon.pinned()
            check(f"numpy=={np.__version__}" in pins and all("==" in ln and " " not in ln for ln in pins) and len(pins) == len(set(pins)),
                  "every package installed here is pinned at the version it has, each once", f"{len(pins)} packages")

            states, lines = [], []
            addon.PIP = pip_stand_in(td, "ok")
            r = addon.install("gpu-cuda13", progress=states.append, said=lines.append)
            args = json.loads((td / "args.json").read_text(encoding="utf-8"))
            check(r["ok"] and r["code"] == 0 and not r["why"] and (td / "installed").exists() and abs(r["mb"] - 800) < 1,
                  "pip is run and waited for, and the megabytes it downloaded are counted", f"{r['mb']:.0f} MB in {r['seconds']:.1f} s")
            check(args[0] == "install" and args[-1] == "cupy-cuda13x[ctk]>=14" and not any(a.startswith("mcdonald") or a == "." for a in args)
                  and "--upgrade" not in args and "-U" not in args and "-e" not in args
                  and {"--no-input", "--only-binary=:all:", "--no-cache-dir", "--constraint"} <= set(args),
                  "pip is given the add-on's own requirement and nothing of mcdonald's: no upgrade, wheels only, no "
                  "questions, nothing kept in its cache", " ".join(a for a in args if not Path(a).exists()))
            check(f"numpy=={np.__version__}" in (td / "constraints.txt").read_text(encoding="utf-8").split(),
                  "and a constraints file that pins what is installed, so that pip can add packages and replace none")
            phases = list(dict.fromkeys(s["phase"] for s in states))
            mbs = [s["mb"] for s in states]
            check(phases == ["looking", "downloading", "installing"] and mbs == sorted(mbs) and all(s["of"] >= s["mb"] for s in states)
                  and states[-1]["of"] == addon.download_mb("gpu-cuda13") and any(0 < s["mb"] < 800 for s in states),
                  "its progress is told as it goes: looking, downloading megabyte by megabyte over all the files, then "
                  "putting it in place", f"{phases}, {len(states)} times")
            check(lines and "pip_stand_in" in lines[0] and not any(ln.startswith("Progress") for ln in lines)
                  and any(ln.startswith("Successfully installed") for ln in lines),
                  "what pip prints is passed on line by line, the command first, without its counts", f"{len(lines)} lines")

            addon.PIP = pip_stand_in(td, "offline")
            r = addon.install("gpu")
            check(not r["ok"] and r["code"] == 1 and "internet" in r["why"] and "pypi.org" in r["why"]
                  and r["pip"] and all(ln.startswith("ERROR") for ln in r["pip"]) and r["command"][-1] == "cupy-cuda12x[ctk]>=14",
                  "with no network it says so in plain words, keeps pip's own errors, and gives the command to type by hand",
                  r["why"])
            addon.PIP = pip_stand_in(td, "conflict")
            r = addon.install("gpu")
            check(not r["ok"] and "replaces nothing" in r["why"] and any("ResolutionImpossible" in ln for ln in r["pip"]),
                  "where the add-on would need an installed package replaced, pip stops before it changes anything, and "
                  "that is said", r["why"])
            (td / "installed").unlink()
            addon.PIP = pip_stand_in(td, "slow")
            stop, t0 = threading.Event(), time.monotonic()
            threading.Timer(1.0, stop.set).start()
            r = addon.install("gpu", stop=stop)
            check(r["stopped"] and not r["ok"] and not (td / "installed").exists() and time.monotonic() - t0 < 10 and "stopped" in r["why"],
                  "stopped while it downloads, pip is ended at once and nothing is installed", f"{time.monotonic() - t0:.1f} s")
            addon.PIP = [str(td / "no-such-program")]
            r = addon.install("gpu")
            check(not r["ok"] and r["code"] is None and "could not be started" in r["why"], "a pip that cannot be started is a "
                  "failure said, not a crash", r["why"])
            addon.shutil.disk_usage = lambda path: type("Usage", (), dict(free=2e9))()
            addon.PIP = pip_stand_in(td, "ok")
            r = addon.install("gpu")
            check(not r["ok"] and r["code"] is None and "free disk space" in r["why"] and "2.0 GB are free" in r["why"]
                  and not (td / "installed").exists(),
                  "with too little room on the disk nothing is downloaded, and it says how much the add-on needs", r["why"])
        finally:
            gpu.installed, gpu.found, addon.PIP, addon.shutil.disk_usage = keep
    for extra, text in (("gpu", "network is unreachable"), ("gpu", "OSError: [Errno 28] No space left on device"),
                        ("gpu", "error: externally-managed-environment"), ("gpu", "ERROR: Could not install packages due to an OSError: [Errno 13] Permission denied"),
                        ("gpu", "ERROR: No matching distribution found for cupy-cuda12x>=14"), ("gpu", "something else")):
        why = addon.explain([text], extra)
        check(why.endswith(".") and len(why.split()) <= 30 and "Errno" not in why, f"pip's failure in plain words: {text[:40]!r}", why)


def test_the_add_on_is_used_without_starting_again():
    """After pip, the same process finds CuPy (`gpu.installed` looks without importing) and opens the card
    (`addon.use_now`): here a package named cupy is put where Python looks only after the process has started."""
    print("\nthe add-on: used by the process that installed it")
    from mcdonald import addon
    had = gpu.installed()
    with tempfile.TemporaryDirectory() as td, environment(MCDONALD_GPU=None):
        sys.path.append(td)
        try:
            gpu.installed()                           # Python has looked in the folder, and found it empty
            (Path(td) / "cupy" / "_core").mkdir(parents=True)
            (Path(td) / "cupy" / "__init__.py").write_text("", encoding="utf-8")
            (Path(td) / "cupy" / "_core" / f"core{EXTENSION_SUFFIXES[0]}").write_bytes(b"")     # whole (`gpu.whole`)
            card, why, again = addon.use_now()
            check(gpu.installed() and not again, "a package pip has just put in place is found by the process that was "
                  "already running" + (" (CuPy was here before: the folder made for this adds nothing)" if had else ""))
            check((card is None) == bool(why) and (card is not None or gpu.card() is None),
                  "and the card is asked for again: in use, or said why not", card or why)
        finally:
            sys.path.remove(td)
            if not had:
                sys.modules.pop("cupy", None)
            importlib.invalidate_caches()
    gpu.forget()
    keep = gpu.installed
    try:
        gpu.installed = lambda: False
        card, why, again = addon.use_now()
        check(card is None and again and "opened again" in why, "where pip put it out of this process's sight, it says "
              "that mcDonald has to be opened again", why)
    finally:
        gpu.installed = keep
        gpu.forget()



def test_a_half_installed_cupy_is_not_taken_for_a_whole_one():
    """`gpu.installed` (what Preferences says beside the card's choice, and what `card` asks first) takes a CuPy that
    pip left half way for none: a folder named cupy is not enough (until 2026-11-14 it was). Whole is the compiled
    core there for this Python and, among installed packages, pip's record of it (`gpu.whole`)."""
    print("\na CuPy that pip left half way is not taken for a whole one")
    with tempfile.TemporaryDirectory() as td:
        site = Path(td) / "site-packages"

        def lay(core=True, info=True, record=True, others=True):
            shutil.rmtree(site, ignore_errors=True)
            (site / "cupy" / "_core").mkdir(parents=True)
            (site / "cupy" / "__init__.py").write_text("", encoding="utf-8")
            if core:
                (site / "cupy" / "_core" / f"core{EXTENSION_SUFFIXES[0]}").write_bytes(b"")
            if info:
                d = site / "cupy_cuda13x-14.2.0.dist-info"
                d.mkdir()
                (d / "METADATA").write_text("Name: cupy-cuda13x\nVersion: 14.2.0\n", encoding="utf-8")
                if record:
                    (d / "RECORD").write_text("cupy/__init__.py,,\n", encoding="utf-8")
            if others:
                (site / "numpy-2.3.4.dist-info").mkdir()
            return site / "cupy"

        check(gpu.whole(lay()), "a CuPy that pip put in place to the end (its record written) is whole")
        check(not gpu.whole(lay(record=False)), "one whose record pip has not written is not")
        check(not gpu.whole(lay(info=False)), "nor one among installed packages with no record of its own at all "
              "(pip stopped before the end of the wheel, where the record is)")
        check(not gpu.whole(lay(core=False)), "nor one without its compiled core for this Python")
        check(gpu.whole(lay(info=False, others=False)), "a CuPy built in a folder of its own, with no installed packages "
              "beside it, is whole by its compiled core")
        said = {}
        for name, how in (("half", dict(record=False)), ("whole", {})):
            lay(**how)
            r = subprocess.run([sys.executable, "-c", "import sys; sys.path[:0] = sys.argv[1:3]; from mcdonald import gpu; "
                                "print(gpu.installed())", str(site), str(SRC)], capture_output=True, text=True, timeout=60)
            said[name] = r.stdout.strip() or r.stderr.strip()[-200:]
        check(said == dict(half="False", whole="True"), "and `installed` asks it of the CuPy Python would import", str(said))
    here = importlib.util.find_spec("cupy") is not None
    check(not here or gpu.installed(), "the CuPy installed here, if there is one, is whole", f"found: {here}")

def test_setup_installs_the_add_on_from_the_command_line():
    """`mcdonald setup --install-gpu`, the same install for an agent or a person at a terminal (the two audiences), and
    setup's own "graphics card" line, which names it. pip is stood in for."""
    print("\nthe add-on: `mcdonald setup --install-gpu`")
    from mcdonald import addon, setup_cli
    nvidia = [dict(name="NVIDIA GeForce RTX 5070 Ti", vendor="10de", compute=True, cuda=True)]
    keep = gpu.installed, gpu.found, gpu.cuda, addon.PIP, addon.room

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()
    with tempfile.TemporaryDirectory() as td, environment(MCDONALD_GPU=None, XDG_DATA_HOME=td, DISPLAY=":0"):
        td = Path(td)
        try:
            gpu.found, gpu.cuda, addon.room = (lambda: nvidia), (lambda: dict(driver=(13, 5), cards=[(12, 0)])), (lambda extra, **k: "")
            gpu.installed = lambda: (td / "installed").exists()
            addon.PIP = pip_stand_in(td, "ok")
            ok, found, fix = setup_cli._graphics_card()
            check(ok is None and "RTX 5070 Ti" in found and "not installed" in found and "mcdonald setup --install-gpu" in fix
                  and 'pip install "cupy-cuda13x[ctk]>=14"' in fix and "mcdonald[gpu]" not in fix,
                  "setup's graphics card line says how to install the add-on: its own command, and by hand the build for "
                  "this computer's driver", fix)
            gpu.cuda = lambda: dict(driver=(11, 4), cards=[(6, 1)])
            ok, found, fix = setup_cli._graphics_card()
            code, out, err = run("--install-gpu", "--json")
            d = json.loads(out)["install_gpu"]
            check("cannot be installed" in fix and "driver" in fix and "11.4" in fix and code == 3 and not d["ok"] and "driver" in d["why"]
                  and not (td / "args.json").exists(),
                  "with a driver too old for it, both say so, and pip is not run", fix)
            gpu.cuda = lambda: dict(driver=(13, 5), cards=[(12, 0)])
            addon.PIP = pip_stand_in(td, "offline")
            code, out, err = run("--install-gpu")
            check(code == 3 and not out and "was not installed" in err and "internet" in err and "by hand:" in err
                  and 'pip install "cupy-cuda13x[ctk]>=14"' in err and "ERROR: No matching distribution" in err,
                  "a failure exits 3, with the reason in plain words, what pip said and the command by hand on stderr",
                  err.strip().splitlines()[-2][:120])
            addon.PIP = pip_stand_in(td, "ok")
            os.environ[gpu.GPU_VAR] = gpu.STAND_IN    # the card that answers once the add-on is in place
            code, out, err = run("--install-gpu", "--json")
            d = json.loads(out)
            check(code == 0 and d["command"] == "setup" and d["install_gpu"]["ok"] and d["install_gpu"]["installed"]
                  and "stand-in" in d["install_gpu"]["card"] and d["install_gpu"]["mb"] == 800.0
                  and "CUDA 13.5" in err and "cupy-cuda13x[ctk]>=14" in err and "Successfully installed" in err,
                  "installed, it exits 0 and says which card computes; --json is one object on stdout, pip's words on stderr",
                  str(d["install_gpu"])[:150])
            check(not (td / "applications").exists(), "and it does nothing else of setup: no entry in the applications menu")
            code, out, err = run("--install-gpu")
            check(code == 0 and "already installed" in err, "asked again, it says the add-on is installed already", err.strip()[-90:])
            (td / "installed").unlink()
            gpu.found = lambda: [dict(name="AMD FirePro 2270", vendor="1002", compute=False, cuda=False)]
            code, out, err = run("--install-gpu")
            check(code == 3 and "nothing to install it for" in err and "AMD FirePro 2270" in err and not (td / "installed").exists(),
                  "with no NVIDIA card there is nothing to install it for, and nothing is downloaded", err.strip()[-110:])
        finally:
            gpu.installed, gpu.found, gpu.cuda, addon.PIP, addon.room = keep
    r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "setup", "--help"], capture_output=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", "")), timeout=300)
    check(r.returncode == 0 and "--install-gpu" in r.stdout, "`mcdonald setup --help` lists it")


# ---------------------------------------------------------------- the arithmetic
def test_a_card_computes_only_where_a_stage_says_so():
    """Having a card computes nothing by itself. The routines with a card version use it inside `with gpu.on(card):`,
    which a stage enters for a whole pass; anywhere else they are the CPU's arithmetic, to the bit. Otherwise a stage
    run in this process would take its spots from the card and the same stage on a pool from the CPU, and the suites
    hold many stages to "the same on a pool as in one process" (2026-11-12, `groups`, on the first run on a card)."""
    print("\na card computes only where a stage says so")
    scene = isotropic(420, 640)
    ga, gb = scene[20:380, 30:510].copy(), scene[14:374, 41:521].copy()
    none = np.zeros(ga.shape, bool)
    ref = vf.shift_field(ga, gb, none, none, reach=60), vf.bandpass(ga), vf.spot_response(ga, 9.0)
    c = gpu.stand_in()
    gpu.use(c)
    try:
        outside = (gpu.card() is c, gpu.active())
        got = vf.shift_field(ga, gb, none, none, reach=60), vf.bandpass(ga), vf.spot_response(ga, 9.0)
        kept = vf.bandpass_kept(ga)
        with gpu.on(c):
            inside = gpu.active() is c
            with gpu.on(None):
                cpu_inside = gpu.active()
            back = gpu.active() is c
            on_card = vf.shift_field(ga, gb, none, none, reach=60)
            with setting(EXACT=False):
                on_card_maps = vf.shift_field(ga, gb, none, none, reach=60)
        after = gpu.active()
        with setting(EXACT=False):
            ref_maps = vf.shift_field(ga, gb, none, none, reach=60)
    finally:
        gpu.forget()
    check(outside == (True, None) and all(np.array_equal(r, g) for r, g in zip(ref, got)) and isinstance(kept, np.ndarray),
          "a process with a card, outside a stage's pass: the shift field, the band-pass and the spot detector are the "
          "CPU's, to the bit")
    check(inside and cpu_inside is None and back and after is None,
          "inside `gpu.on(card)` the card is the one computing; `gpu.on(None)` inside it is the CPU again; after it, the CPU")
    check(not np.array_equal(on_card_maps, ref_maps) and fields_agree(ref_maps, on_card_maps)[1] <= SHIFT_PX
          and np.array_equal(on_card, ref[0]),
          "and inside it the field is the card's: with the maps' own values the CPU's within the tolerance, by other "
          "arithmetic; with the peak's numbers exact (G9.2), the CPU's to the bit")
    gpu.begin()
    before = gpu.computed_on()
    gpu.use(c)
    try:
        vf.shift_field(ga, gb, none, none, reach=60)
        unused = gpu.computed_on()
        with gpu.on(c):
            vf.shift_field(ga, gb, none, none, reach=60)
        used = gpu.computed_on()
    finally:
        gpu.forget()
    gpu.begin()
    check(before is None and unused is None and used is not None and "stand-in" in used and gpu.computed_on() is None,
          "`computed_on` names the card once it has done arithmetic, for a case to keep; None while the CPU did it all", str(used))


def test_the_cards_band_pass_is_the_cpus():
    """The band-pass on a card is SciPy's own arithmetic there: along each axis the sums in double, the result kept in
    the frame's precision. So it is the CPU's to the last bit, and everything read from a filtered frame starts equal.
    Until G9.2 (0.6.0) a few pixels of a million were a last bit apart (CuPy's filter in double, its sums in another
    order); now a real card filters by Find's code for it (`propose._gaussian_on`), and every pixel is the CPU's."""
    print("\nthe band-pass")
    g = isotropic(360, 480) + RNG.normal(0, 3, (360, 480)).astype(np.float32)
    with on(None):
        ref = vf.bandpass(g)
    for c in the_cards():
        with on(c):
            h = vf.bandpass(g)
            kept = vf.bandpass_kept(g)
            back = c.run(c.down, kept)
        differ = int((h != ref).sum())
        check(h.dtype == ref.dtype and differ == 0,
              f"{c.name}: the CPU's, to the last bit, every pixel (since G9.2 a real card filters by Find's code for it, "
              "SciPy's sums step for step)", f"{differ} of {ref.size} pixels differ, by at most {np.abs(h - ref).max():.1e}")
        check(np.array_equal(back, h) and (c.holds(kept) or not c.real),
              f"{c.name}: `bandpass_kept` is the same frame, left on the card for `shift_field`")


def test_the_cards_shift_field_is_the_cpus():
    """Every template of a pair matched in one batch on the card, against one template at a time on the CPU: the same
    templates keep their rows, the shifts agree to within a hundredth of each template's own error, and the pair's
    agreed shift to a thousandth of a pixel. On cloud and on streaks, with masks, near the frame's edges, with the zone
    about zero left out and allowed, with a reach larger than the frame, with small templates and with some rows only."""
    print("\nthe shift field")
    h, w = 420, 640
    scenes = {"cloud": isotropic(h + 80, w + 80), "streaks": striated(h + 80, w + 80)}
    bad_a = np.zeros((h, w), bool)
    bad_a[150:190, 300:420] = True                                # a block over the picture: some templates are not clear of it
    bad_b = bad_a.copy()
    bad_b[:6], bad_b[-6:], bad_b[:, :6], bad_b[:, -6:] = True, True, True, True
    cases = [("the usual search", dict(reach=60), (17, -9)),
             ("a shift near the reach", dict(reach=40), (38, 12)),
             ("a shift past the reach", dict(reach=24), (40, 0)),
             ("a reach larger than the frame", dict(reach=900, stride=144), (-31, 22)),
             ("64-px templates", dict(reach=60, tpl=64, stride=48), (11, 7)),
             ("two rows of templates only", dict(reach=60, only=[16, 208]), (17, -9)),
             ("a scene held still", dict(reach=60), (0, 0))]
    for c in the_cards():
        worst = dict(px=0.0, sigma=0.0, pk=0.0, agreed=0.0)
        lost, rows, truths, apart, maps_apart, moved = [], 0, 0, 0, 0, 0.0
        for name, scene in scenes.items():
            for what, kw, (dx, dy) in cases:
                ga = scene[40:40 + h, 40:40 + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                gb = scene[40 - dy:40 - dy + h, 40 - dx:40 - dx + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                with on(None), setting(EXACT=False):
                    ref = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
                with on(None):
                    exact = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
                with on(c), setting(EXACT=False):
                    got = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
                    one = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zero=4, **kw)
                with on(c):
                    got_exact = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
                    one_exact = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zero=4, **kw)
                if not np.array_equal(one, got[0]) or not np.array_equal(one_exact, got_exact[0]):
                    lost.append(f"{name}, {what}: one zone is not the first of two")
                apart += sum(not np.array_equal(r, g) for r, g in zip(exact, got_exact))
                maps_apart += sum(not np.array_equal(r, g) for r, g in zip(ref, got))
                moved = max([moved] + [float(np.abs(r[:, 3:5] - g[:, 3:5]).max()) for r, g in zip(ref, exact)
                                       if r.shape == g.shape and len(r) and np.array_equal(r[:, :3], g[:, :3])])
                for r, g in zip(ref, got):
                    same, px, sigma, pk = fields_agree(r, g)
                    rows += len(r)
                    if not same:
                        lost.append(f"{name}, {what}: {len(r)} rows on the CPU, {len(g)} on the card")
                        continue
                    worst.update(px=max(worst["px"], px), sigma=max(worst["sigma"], sigma), pk=max(worst["pk"], pk))
                    cr, cg = agreed(r), agreed(g)
                    if (cr is None) != (cg is None) or (cr is not None and cr[1] != cg[1]):
                        lost.append(f"{name}, {what}: the agreed shift has other members")
                    elif cr is not None:
                        worst["agreed"] = max(worst["agreed"], float(np.abs(cr[0] - cg[0]).max()))
                        if name == "cloud" and what in ("the usual search", "a reach larger than the frame", "64-px templates"):
                            truths += int(np.abs(cg[0] - (dx, dy)).max() < 0.5) if np.hypot(dx, dy) > 6 else 0
        check(not lost and rows > 300, f"{c.name}: the same templates keep their rows, in every case ({rows} rows)", "; ".join(lost[:3]))
        check(worst["px"] <= SHIFT_PX and worst["sigma"] <= SHIFT_SIGMA,
              f"{c.name}: each template's shift within {SHIFT_PX} px and {SHIFT_SIGMA} of its own error",
              f"worst {worst['px']:.1e} px, {worst['sigma']:.1e} of its error; peaks within {worst['pk']:.1e}")
        check(worst["agreed"] <= AGREED_PX, f"{c.name}: a pair's agreed shift within {AGREED_PX} px", f"worst {worst['agreed']:.1e} px")
        check(truths >= 3, f"{c.name}: and it is the drawn shift", f"{truths} of the cases with one")
        check(apart == 0 and maps_apart > 0,
              f"{c.name}: with the peak's numbers exact (G9.2) every field is the CPU's to the bit; with the maps' own "
              "values, not", f"fields apart: {apart} exact, {maps_apart} of {2 * len(scenes) * len(cases)} by the maps; "
              f"exact against the maps' values on the CPU, shifts within {moved:.1e} px")


@contextlib.contextmanager
def setting(**values):
    """forensics' constants set for the block (FLAT, EXACT, ROUNDING), and put back after."""
    old = {k: getattr(vf, k) for k in values}
    try:
        for k, v in values.items():
            setattr(vf, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(vf, k, v)


def test_a_box_with_no_picture_is_no_place_to_look():
    """IDEAS.md G9 (2026-11-18): where a box of the second frame has no picture in it -- a constant sky, a black border,
    a picture clipped at 255 -- its correlation is the transforms' rounding over next to nothing, anything from 0.1 to
    1.0, and a card and a CPU round differently (PR49: a template's best match was such a place in 6 % of the templates,
    and the two found different ones). Such a box is left out of the search as a masked one is (`forensics.FLAT`), and
    a template with no picture is not placed. A pair whose second frame is half a constant, and whose templates have no
    true match anywhere (every peak a weak one): no template is found on the constant, the templates on it are not
    placed, and the card keeps the CPU's templates. Without the floor the CPU finds templates' best matches on it."""
    print("\na box with no picture in it")
    h, w = 300, 640
    rng = np.random.default_rng(20261118)
    ga = isotropic(h, w, rng=rng)                                    # two textures: no template has a true match ...
    gb = (isotropic(h, w, rng=rng) - 128) * 10 + 128                 # ... and the second's contrast high, as beside sky
    ga[:, 340:], gb[:, 300:] = 200.0, 200.0                          # a constant: flat templates in a, flat boxes in b
    none = np.zeros((h, w), bool)
    with on(None):
        ha, hb = vf.bandpass(ga), vf.bandpass(gb)
    norm, _ = vf.placed(vf.integral(hb), vf.integral(hb.astype(np.float64) ** 2), vf.integral(none), h, w, 128)

    def on_flat(f):
        """The rows whose best match is a box with no picture (its band-passed spread under FLAT's floor)."""
        at = [(int(round(r[2] - 64 + r[4])), int(round(r[1] - 64 + r[3]))) for r in f]
        return sum(norm[y, x] / 128 < 1e-3 for y, x in at)
    with on(None):
        got = vf.shift_field(ga, gb, none, none, reach=245, zeros=(4, -1), ha=ha, hb=hb)
        with setting(FLAT=0.0, EXACT=False):            # the maps as they were read before the floor: every flat box
            before = vf.shift_field(ga, gb, none, none, reach=245, zeros=(4, -1), ha=ha, hb=hb)   # would be a candidate
    flat_tpl = [x for x in range(16, w - 128 - 16, 96) if x >= 340 + 48]     # the band-pass reaches 48 px
    with on(None):
        still = np.full((300, 300), 100.0, np.float32)
        speck = still.copy()
        speck[150, 150] += 1.0
        hs, h0 = vf.bandpass(speck), vf.bandpass(still)
    check(vf.flat(h0[86:214, 86:214]) and not vf.flat(hs[86:214, 86:214]) and not vf.flat(hs[150:278, 150:278]),
          "a constant has no picture; a box with one grey level more in one pixel, in its middle or at its corner, has",
          f"spreads {hs[86:214, 86:214].std():.1e}, {hs[150:278, 150:278].std():.1e} against FLAT {vf.FLAT:g}")
    check(sum(on_flat(f) for f in before) > 0, "without the floor the CPU finds some templates' best matches on the constant",
          f"{[on_flat(f) for f in before]} of {[len(f) for f in before]} rows")
    check(all(on_flat(f) == 0 for f in got) and not any(r[1] - 64 in flat_tpl for f in got for r in f) and len(got[1]) >= 4,
          "with it, no template is found on a box with no picture, and a template with none is not placed",
          f"{[len(f) for f in got]} rows; templates on the constant: {flat_tpl}")
    for c in the_cards():
        with on(c):
            card = vf.shift_field(ga, gb, none, none, reach=245, zeros=(4, -1), ha=ha, hb=hb)
        agree = [fields_agree(r, g) for r, g in zip(got, card)]
        check(all(a[0] for a in agree) and max(a[1] for a in agree) <= SHIFT_PX,
              f"{c.name}: the card keeps the CPU's templates, each where the CPU finds it",
              f"worst {max(a[1] for a in agree):.1e} px")


def _five_templates(alpha, rng=np.random.default_rng(5)):
    """A pair whose scene moved 10 px, matched on one row of five templates (`only`) over a search as tall as the
    usual (700 x 600: the usual reach's transforms, whose rounding is the usual): the middle template's match carries
    noise of `alpha` grey levels, the other four's so much that none is sure. So the middle template alone decides
    whether the scene moved (`moved`: a fifth of five)."""
    if not hasattr(_five_templates, "drawn"):
        base = isotropic(700, 640, rng=rng)
        _five_templates.drawn = (base[:, 20:620].copy(), base[:, 10:610].copy(), rng.normal(0, 1, (700, 600)).astype(np.float32))
    ga, shifted, noise = _five_templates.drawn
    loud = np.full(600, 400.0, np.float32)
    loud[200:360] = alpha                                                # the middle template's match, and around it
    return ga, (shifted + noise * loud[None, :]).astype(np.float32)


def test_the_card_decides_as_the_cpu_where_a_number_sits_at_its_threshold():
    """IDEAS.md G9 and G9.2: a number the card reads from its map of matches agrees with the CPU's to about 1e-7, so a
    decision taken on it can fall the other way where the number sits within that of its threshold (PR49 2680-2930: a
    pair held still on the CPU and moved on the card, and the report said 22 pixels a second on one and 15 on the
    other). Drawn: a pair whose verdict -- held still or moved -- turns on one template's peak, the peak placed by
    bisection so that, read from the maps (EXACT off), the CPU's lies on one side of PK_MIN and the card's on the other.
    Then the two verdicts differ. With the peak's numbers exact (G9.2) the card reads the CPU's numbers for that
    template, to the bit, and so decides as it does, with no template matched again."""
    print("\na number at its threshold")
    none = np.zeros((700, 600), bool)
    for c in the_cards():
        def read(alpha, card, exact=False):
            ga, gb = _five_templates(alpha)
            with on(None):
                ha, hb = vf.bandpass(ga), vf.bandpass(gb)
            with on(card), setting(EXACT=exact):
                fields = vf.shift_field(ga, gb, none, none, reach=245, zeros=(4, -1), ha=ha, hb=hb, only=[16])
            mid = [f[f[:, 1] == 208 + 64] for f in fields]
            return fields, float(mid[0][0, 5]) if len(mid[0]) else np.nan, mid
        lo, hi = 0.0, 2000.0                                             # the middle peak falls from 1 as the noise grows
        for _ in range(80):
            m = (lo + hi) / 2
            s = np.nan_to_num(read(m, None)[1]) + np.nan_to_num(read(m, c)[1])     # no row: no match good enough
            lo, hi = (m, hi) if s > 2 * vf.PK_MIN else (lo, m)
        placed, pc, pk = None, np.nan, np.nan
        for alpha in [lo, hi] + [lo * (1 + j * 1e-12) for j in range(-200, 201, 7)]:   # about the root, for a place
            (cf, pc, cm), (kf, pk, _) = read(alpha, None), read(alpha, c)              # where the two fall either side
            if (pc - vf.PK_MIN) * (pk - vf.PK_MIN) < 0:
                placed = alpha
                break
        check(placed is not None, f"{c.name}: the middle template's peak placed across PK_MIN, the CPU's map on one side "
              "and the card's on the other", f"CPU {pc!r}, card {pk!r}")
        if placed is None:
            continue
        verdict = lambda fs: vf.moved(fs[0], len(fs[1]))
        (ce, pe, cme), (ke, pke, kme) = read(placed, None, exact=True), read(placed, c, exact=True)
        check(verdict(cf) != verdict(kf), f"{c.name}: from the maps the card's verdict is not the CPU's (held still on "
              "one, moved on the other)", f"CPU moved {verdict(cf)}, card {verdict(kf)}")
        check(verdict(ke) == verdict(ce) and all(np.array_equal(a, b) for a, b in zip(ce, ke))
              and all(np.array_equal(a, b) for a, b in zip(cme, kme)),
              f"{c.name}: with the peak's numbers exact the card decides as the CPU does, every row the CPU's to the bit",
              f"moved {verdict(ke)}; the middle peak {pe!r} on both")


def test_the_peak_is_the_exact_best_whatever_the_maps_rounding():
    """`forensics._best` (G9.2): the place of a map's best match is the one whose exact value is the highest among
    the placements whose map value could reach the least the best can be, and so it does not depend on how the map
    rounded. Drawn: exact values with a ridge of near-equal ones (a peak along a streak, PR099's 0.99997 beside
    0.99996) and a second hill as high (a runner-up), the map each time the exact values plus rounding of up to the
    bound (rho / a box's norm), a box flat enough to round by 1e-2 among them: in every draw `_best` finds the exact
    best, where the map's own best is elsewhere in most; and the first of two equal values, in the map's order."""
    print("\nthe peak, whatever the map's rounding")
    rng = np.random.default_rng(20261128)
    H, W = 60, 80
    yy, xx = np.mgrid[0:H, 0:W]
    exact = 0.99997 - 1e-6 * ((xx - 40.3) ** 2) / 50 - 0.2 * ((yy - 30) / 10.0) ** 2   # a ridge along x
    exact = np.maximum(exact, 0.99996 - 0.05 * np.hypot(yy - 10, xx - 70) ** 2)      # a hill nearly as high
    norm = np.full((H, W), 100.0)
    norm[50, 5] = 0.15                                                               # a box nearly flat
    exact[50, 5] = 0.99
    out = np.zeros((H, W), bool)
    out[:2] = True
    rho = 1e-6 * 3000.0
    want = np.unravel_index(np.argmax(np.where(out, -2.0, exact)), exact.shape)
    found, elsewhere = 0, 0
    for _ in range(200):
        c = exact + rng.uniform(-1, 1, (H, W)) * rho / norm
        c[out] = -1.0
        got = vf._best(c, out, norm, rho, rho / 0.128, lambda py, px: exact[py, px])
        found += got is not None and (got[0], got[1]) == tuple(int(v) for v in want) and got[2] == exact[want]
        elsewhere += np.unravel_index(np.argmax(c), c.shape) != want
    check(found == 200 and elsewhere > 100, "the exact best in every draw, where the map's own best is elsewhere in most",
          f"{found} of 200; the map's best elsewhere in {elsewhere}")
    tie = np.zeros((5, 5))
    tie[1, 3] = tie[3, 1] = 0.9
    got = vf._best(tie + 0.0, np.zeros((5, 5), bool), np.ones((5, 5)), 1e-3, 1e-3, lambda py, px: tie[py, px])
    check(got[:2] == (1, 3), "of two equal exact values, the first in the map's order (the frame's)", str(got))
    check(vf._best(np.full((5, 5), -1.0), np.ones((5, 5), bool), np.ones((5, 5)), 1e-3, 1e-3, None) is None,
          "and none where every placement is left out")


def test_the_exact_values_are_the_same_everywhere():
    """`forensics._exact_values` and `_exact_template` (G9.2): each box's correlation with its template in double, its
    sums by halves in an order fixed by the shape (`_exact_sum`), so the same to the bit on the card as on the CPU and
    whatever boxes are computed beside it; within 1e-12 of the correlation by `math.fsum` (a sum rounded once)."""
    print("\nthe exact values")
    import math
    rng = np.random.default_rng(1128)
    t = rng.normal(0, 20, (3, 128, 128)).astype(np.float32)
    boxes = (0.7 * np.repeat(t, 4, axis=0) + rng.normal(0, 10, (12, 128, 128))).astype(np.float32)
    idx = np.repeat(np.arange(3), 4)
    tz, e = vf._exact_template(np, t)
    v = vf._exact_values(np, tz[idx], e[idx], boxes)
    one = np.array([vf._exact_values(np, tz[i:i + 1], e[i:i + 1], boxes[k:k + 1])[0] for k, i in enumerate(idx)])

    def fsum(a, b):
        a, b = a.astype(np.float64).ravel(), b.astype(np.float64).ravel()
        a, b = a - math.fsum(a) / a.size, b - math.fsum(b) / b.size
        return math.fsum(a * b) / math.sqrt(math.fsum(a * a) * math.fsum(b * b))
    ref = np.array([fsum(t[i], boxes[k]) for k, i in enumerate(idx)])
    odd = rng.normal(0, 1, (2, 77, 45))
    check(np.array_equal(v, one) and float(np.abs(v - ref).max()) < 1e-12
          and abs(vf._exact_sum(odd)[1] - math.fsum(odd[1].ravel())) < 1e-12,
          "the same value alone as beside others, within 1e-12 of a sum rounded once, any shape",
          f"worst {np.abs(v - ref).max():.1e}")
    for c in the_cards():
        got = c.run(lambda: c.down(vf._exact_values(c.xp, *(c.up(x) for x in (tz[idx], e[idx], boxes)))))
        gt = c.run(lambda: [c.down(x) for x in vf._exact_template(c.xp, c.up(t))])
        check(np.array_equal(got, v) and np.array_equal(gt[0], tz) and np.array_equal(gt[1], e),
              f"{c.name}: the card's values and norms are the CPU's to the bit")


def test_a_wider_bound_chooses_the_same_peaks():
    """G9.2: the bound on a map's rounding (ROUNDING) only says which placements are worth an exact value; once it
    holds the rounding, a wider one gives the same peaks. With ROUNDING ten thousand times wider (a hundredth of a
    correlation: the peak's neighbours become candidates), on the CPU and on each card, every field of a pair with masks,
    a constant and both zones is the same to the bit, more values computed."""
    print("\na wider bound, the same peaks")
    h, w = 320, 600
    rng = np.random.default_rng(3)
    scene = isotropic(h + 40, w + 40, rng=rng)
    ga, gb = scene[20:20 + h, 20:20 + w].copy(), scene[13:13 + h, 31:31 + w].copy()
    gb[:, 520:] = 90.0
    bad_a, bad_b = np.zeros((h, w), bool), np.zeros((h, w), bool)
    bad_a[100:150, 200:260], bad_b[:8] = True, True
    with on(None):
        ha, hb = vf.bandpass(ga), vf.bandpass(gb)
        ref = vf.shift_field(ga, gb, bad_a, bad_b, reach=60, zeros=(4, -1), ha=ha, hb=hb)
    for c in [None] + the_cards():
        before = dict(vf.EXACTLY)
        with on(c):
            usual = vf.shift_field(ga, gb, bad_a, bad_b, reach=60, zeros=(4, -1), ha=ha, hb=hb)
        mid = dict(vf.EXACTLY)
        with on(c), setting(ROUNDING=vf.ROUNDING * 1e4):
            wide = vf.shift_field(ga, gb, bad_a, bad_b, reach=60, zeros=(4, -1), ha=ha, hb=hb)
        n0, n1 = mid["values"] - before["values"], vf.EXACTLY["values"] - mid["values"]
        check(all(np.array_equal(r, g) for r, g in zip(ref, wide)) and all(np.array_equal(r, g) for r, g in zip(ref, usual))
              and len(ref[0]) >= 5 and n1 > n0,
              f"{'the CPU' if c is None else c.name}: the same fields to the bit", f"{[len(f) for f in ref]} rows; "
              f"exact values computed {n0}, with the wider bound {n1}")
    # the CPU's narrowing of many candidates by a map in double (`_finer`): with it on every search, and with the bound
    # wide too (so that it has many to narrow), the same fields to the bit, fewer values computed
    with on(None), setting(ROUNDING=vf.ROUNDING * 1e4):
        before = dict(vf.EXACTLY)
        wide = vf.shift_field(ga, gb, bad_a, bad_b, reach=60, zeros=(4, -1), ha=ha, hb=hb)
        mid = dict(vf.EXACTLY)
        with setting(FINER_FROM=0):
            narrowed = vf.shift_field(ga, gb, bad_a, bad_b, reach=60, zeros=(4, -1), ha=ha, hb=hb)
    n0, n1 = mid["values"] - before["values"], vf.EXACTLY["values"] - mid["values"]
    check(all(np.array_equal(r, g) for r, g in zip(ref, narrowed)) and n1 < n0 and vf.EXACTLY["finer"] > mid["finer"],
          "the CPU, every search narrowed by its map in double first: the same fields to the bit",
          f"exact values computed {n0}, narrowed {n1}")


def test_the_fused_pass_is_the_plain_pass_to_the_bit():
    """G3 (2026-11-13): on a real card the templates' matches are read by the card's own code, which never makes the
    maps of matches (`forensics._peaks_fused`, and since G9.2 `_FusedMaps`), where the plain pass makes them and goes
    over them a dozen times. The arithmetic of a match is the same and a tie goes to the same placement, so every field
    is the plain pass's to the last bit, with the peak's numbers exact and with the maps' own: on cloud and on streaks,
    with masks, near the edges, with the zone left out and allowed, with a reach larger than the frame, small
    templates, some rows only. NumPy cannot stand in for the card's own code: the
    stand-in takes the plain pass, and so does a card that will not take the code."""
    print("\nthe fused pass (the card's own code)")
    check(vf._fused_kernels(gpu.stand_in()) is None, "the stand-in takes the plain pass: NumPy cannot run the card's own code")
    real = [c for c in the_cards() if c.real]
    if not real:
        print("  NOTE  no graphics card in this process: the fused pass runs on a real card only, and is not checked here")
        return
    h, w = 420, 640
    scenes = {"cloud": isotropic(h + 80, w + 80), "streaks": striated(h + 80, w + 80)}
    bad_a = np.zeros((h, w), bool)
    bad_a[150:190, 300:420] = True
    bad_b = bad_a.copy()
    bad_b[:6], bad_b[-6:], bad_b[:, :6], bad_b[:, -6:] = True, True, True, True
    cases = [("the usual search", dict(reach=60), (17, -9)), ("a shift near the reach", dict(reach=40), (38, 12)),
             ("a shift past the reach", dict(reach=24), (40, 0)), ("a reach larger than the frame", dict(reach=900, stride=144), (-31, 22)),
             ("64-px templates", dict(reach=60, tpl=64, stride=48), (11, 7)), ("two rows of templates only", dict(reach=60, only=[16, 208]), (17, -9)),
             ("a scene held still", dict(reach=60), (0, 0)), ("a flat frame", dict(reach=60), None)]
    was = vf.FUSED
    try:
        for c in real:
            apart, rows = [], 0
            for name, scene in scenes.items():
                for what, kw, shift in cases:
                    if shift is None:                              # nothing to match: every template flat
                        ga = gb = np.full((h, w), 90.0, np.float32)
                    else:
                        dx, dy = shift
                        ga = scene[40:40 + h, 40:40 + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                        gb = scene[40 - dy:40 - dy + h, 40 - dx:40 - dx + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                    for exact in (True, False):                     # the peak's numbers exact (G9.2), and the maps' own
                        got = {}
                        for fused in (True, False):
                            vf.FUSED = fused
                            with on(c), setting(EXACT=exact):
                                got[fused] = vf.shift_field(ga, gb, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
                        rows += sum(len(f) for f in got[True])
                        if not all(np.array_equal(x, y, equal_nan=True) for x, y in zip(got[True], got[False])):
                            apart.append(f"{name}, {what}{'' if exact else ', the maps own values'}")
            vf.FUSED = True
            check(not isinstance(vf._fused.get(id(c)), str) and vf._fused_kernels(c) is not None,
                  f"{c.name} takes the card's own code", str(vf._fused.get(id(c)))[:160])
            check(not apart and rows > 300, f"{c.name}: every field of the fused pass is the plain pass's to the last bit ({rows} rows)",
                  "; ".join(apart[:4]))
            # a card that will not take the code: said once, the plain pass does the work, the same field
            source, kept = vf._FUSED_SOURCE, dict(vf._fused)
            ga = scenes["cloud"][40:40 + h, 40:40 + w].copy()
            gb = scenes["cloud"][49:49 + h, 23:23 + w].copy()
            with on(c):
                ref = vf.shift_field(ga, gb, bad_a, bad_b, a=7, reach=60)
            err = io.StringIO()
            try:
                vf._FUSED_SOURCE, sys.stderr = "this is not the card's language", err
                vf._fused.clear()
                with on(c):
                    plain = vf.shift_field(ga, gb, bad_a, bad_b, a=7, reach=60)
                    again = vf.shift_field(ga, gb, bad_a, bad_b, a=7, reach=60)
            finally:
                vf._FUSED_SOURCE, sys.stderr = source, sys.__stderr__
                vf._fused.clear()
                vf._fused.update(kept)
            check(np.array_equal(ref, plain) and np.array_equal(ref, again) and err.getvalue().count("would not take the fused pass") == 1
                  and not c.stopped,
                  f"{c.name}: code the card refuses is said once, the plain pass does the work with the same field, and the card is still in use",
                  err.getvalue().strip()[:120])
    finally:
        vf.FUSED = was


def test_the_add_on_says_its_own_systems_download():
    """The add-on's download is said and counted in its own system's size: PyPI's wheels for Windows are a little
    smaller than Linux's (2026-11-13: until then the bar counted to Linux's on Windows too, and stopped near 95 %)."""
    print("\nthe add-on's download, by system")
    from mcdonald import addon
    check(addon.download_mb("gpu-cuda13", "linux") == 1350 and addon.download_mb("gpu", "linux") == 1820
          and addon.download_mb("gpu-cuda13", "win32") == 1303 and addon.download_mb("gpu", "win32") == 1727
          and addon.download_mb("gpu") == (addon.DOWNLOAD_MB_WINDOWS if sys.platform == "win32" else addon.DOWNLOAD_MB)["gpu"],
          "Linux's wheels on Linux, Windows's on Windows, and this system's by default",
          f"{addon.download_mb('gpu')} MB here ({sys.platform})")


def test_the_peaks_read_at_once_are_the_peaks_read_one_by_one():
    """2026-11-13: on the card's path every peak of a pair is read at once (`forensics._peak_read_many`), where the CPU
    reads each with `_peak_read`, the reference. The batch does `_peak_read`'s arithmetic in its order with the same
    LAPACK routines, so its numbers are the same; held here on drawn peaks of every kind (sharp, flat along an axis,
    a saddle, a tie between neighbours, a runner-up as high as the peak, which is read across the line to it), and
    on whole fields with the switch on and off."""
    print("\nthe peaks read at once")
    rng = np.random.default_rng(20261113)
    N = 4000
    yy, xx = np.mgrid[-1:2, -1:2]
    n9 = np.empty((N, 3, 3))
    for i in range(N):
        a_, b_, c_ = rng.uniform(0.001, 0.2), rng.uniform(0.0, 0.2), rng.uniform(-0.05, 0.05)
        sx, sy = rng.uniform(-0.4, 0.4, 2)
        n9[i] = rng.uniform(0.2, 0.999) - a_ * (xx - sx) ** 2 - b_ * (yy - sy) ** 2 - c_ * (xx - sx) * (yy - sy)
    n9[::7] = np.round(n9[::7], 2)                         # ties between neighbours, and exact zeros in the differences
    n9[::11, 1, 0], n9[::11, 1, 2] = n9[::11, 1, 1], n9[::11, 1, 1]      # flat along x: no curvature there
    dx, dy = rng.integers(-60, 61, N), rng.integers(-60, 61, N)
    pk2 = n9[:, 1, 1] - rng.choice([0.0, 0.005, 0.02, 0.2, 0.5], N)      # some runner-ups as high as the peak
    qdx, qdy = rng.integers(-200, 201, N), rng.integers(-200, 201, N)
    qdx[::13], qdy[::13] = 0, 0                            # a runner-up at the peak's own place: no line to it
    many = vf._peak_read_many(n9, dx, dy, pk2, qdx, qdy, 128)
    one = np.array([vf._peak_read(n9[i], int(dx[i]), int(dy[i]), float(pk2[i]), (int(qdx[i]), int(qdy[i])), 128) for i in range(N)])
    exact = int(sum(np.array_equal(a_, b_, equal_nan=True) for a_, b_ in zip(many, one)))
    with np.errstate(invalid="ignore", divide="ignore"):
        apart = np.abs(many - one) / np.maximum(np.abs(one), 1e-12)
    worst = float(np.nanmax(np.where(np.isfinite(one) & np.isfinite(many), apart, 0.0)))
    check(many.shape == one.shape and np.array_equal(np.isfinite(many), np.isfinite(one)) and worst <= 1e-9
          and int((one[:, 9] > 0).sum()) > 200,
          f"{N} drawn peaks: every number read at once is the one read by `_peak_read`, to a part in a billion",
          f"{exact} of {N} rows the same to the last bit, the farthest {worst:.1e}; {int((one[:, 9] > 0).sum())} read across the line to a runner-up")
    check(vf._peak_read_many(n9[:0], dx[:0], dy[:0], pk2[:0], qdx[:0], qdy[:0], 128).shape == (0, 10), "and no peaks are no rows")
    h, w = 420, 640
    was = vf.BATCH_READ
    try:
        for c in the_cards():
            rows, same, far = 0, 0, 0.0
            for scene, shift in ((isotropic(h + 80, w + 80), (17, -9)), (striated(h + 80, w + 80), (38, 12)), (striated(h + 80, w + 80), (0, 0))):
                ga = scene[40:40 + h, 40:40 + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                gb = scene[40 - shift[1]:40 - shift[1] + h, 40 - shift[0]:40 - shift[0] + w] + RNG.normal(0, 2, (h, w)).astype(np.float32)
                none = np.zeros((h, w), bool)
                got = {}
                for at_once in (True, False):
                    vf.BATCH_READ = at_once
                    with on(c):
                        got[at_once] = vf.shift_field(ga, gb, none, none, a=7, reach=60, zeros=(4, -1))
                for x, y in zip(got[True], got[False]):
                    rows += len(y)
                    if x.shape != y.shape:
                        far = np.inf
                        continue
                    same += int(sum(np.array_equal(p_, q_, equal_nan=True) for p_, q_ in zip(x, y)))
                    if len(y):
                        far = max(far, float(np.nanmax(np.abs(x - y) / np.maximum(np.abs(y), 1e-12))))
            check(rows > 50 and far <= 1e-9, f"{c.name}: a pair's field with its peaks read at once is the field with each read by `_peak_read`",
                  f"{same} of {rows} rows the same to the last bit, the farthest {far:.1e}")
    finally:
        vf.BATCH_READ = was


def test_the_card_takes_the_filtered_frames_it_left_there():
    """`shift_field` given the two frames band-passed already (`ha`, `hb`) -- the CPU's arrays, or the card's own left by
    `bandpass_kept` -- reads the same field as when it filters them itself; `shift_field_auto` and its verdict too."""
    print("\nfiltered frames handed over")
    scene = isotropic(500, 700)
    ga, gb = scene[40:400, 40:520].copy(), scene[36:396, 51:531].copy()
    none = np.zeros(ga.shape, bool)
    with on(None):
        ref, still_ref = vf.shift_field_auto(ga, gb, none, none, a=3, reach=60)
    for c in the_cards():
        with on(c):
            own = vf.shift_field(ga, gb, none, none, a=3, reach=60)
            cpus = vf.shift_field(ga, gb, none, none, a=3, reach=60, ha=vf.bandpass(ga), hb=vf.bandpass(gb))
            kept = vf.shift_field(ga, gb, none, none, a=3, reach=60, ha=vf.bandpass_kept(ga), hb=vf.bandpass_kept(gb))
            auto, still = vf.shift_field_auto(ga, gb, none, none, a=3, reach=60)
        same, px, sigma, _ = fields_agree(ref, auto)
        check(np.array_equal(own, cpus) and np.array_equal(own, kept), f"{c.name}: the same field whoever filtered the frames")
        check(same and px <= SHIFT_PX and still == still_ref, f"{c.name}: `shift_field_auto` reads the CPU's field and its verdict",
              f"{len(auto)} rows, worst {px:.1e} px, held still {still}")


def test_the_cards_batches_change_nothing():
    """A card with little memory free takes a pair's templates in several batches; one that runs out while computing
    halves what it sends and goes on. Either way each template's numbers are what one batch gives."""
    print("\nbatches")
    scene = isotropic(520, 760)
    ga, gb = scene[40:460, 40:680].copy(), scene[33:453, 52:692].copy()
    none = np.zeros(ga.shape, bool)
    with on(gpu.stand_in()):
        ref = vf.shift_field(ga, gb, none, none, reach=60, zeros=(4, -1))

    class Small(gpu.Card):
        """The stand-in with room for a few templates at a time, and an FFT that fails when given more than `most`."""
        most, sent = 6, []

        def room(self):
            return int(self.less * 40e6)

    small = gpu.stand_in()
    small.__class__ = Small

    class Fft:
        def __init__(self, fft):
            self.fft = fft

        def rfftn(self, x, s=None, axes=None):
            if x.ndim == 3 and x.shape[1] == 128:                 # the templates of a batch
                Small.sent.append(x.shape[0])
                if x.shape[0] > Small.most:
                    raise MemoryError("out of memory (a drawn one)")
            return self.fft.rfftn(x, s=s, axes=axes)

        def irfftn(self, x, s=None, axes=None):
            return self.fft.irfftn(x, s=s, axes=axes)
    small.fft, small.errors = Fft(small.fft), (MemoryError, RuntimeError)
    with on(small):
        got = vf.shift_field(ga, gb, none, none, reach=60, zeros=(4, -1))
        still_on = gpu.card() is small and gpu.active() is small
    check(all(np.array_equal(r, g) for r, g in zip(ref, got)) and len(ref[0]) >= 12,
          "several batches give each template the numbers one batch does, to the bit", f"batches of {Small.sent}")
    check(still_on and small.less < 1.0 and max(Small.sent) > Small.most and Small.sent[-1] <= Small.most,
          "out of memory halves what is sent at once, and the card is kept", f"room now {small.less:g} of what it was")



def test_several_processes_share_the_card_each_within_its_part():
    """Where several processes compute on one card (`mcdonald batch --pool N` in a job given it), each is told how many
    (MCDONALD_CARD_SHARED) and plans its batches within its part of the card's memory (`gpu.part`), not on half of
    whatever is free when it asks: in a pool of 8 videos on a 16 GB card the first to ask took 8.3 GB, and the eight
    together 15.5 GB of the 15.9 (job 2456). A part changes how much is sent at once, never a number."""
    print("\nseveral processes on one card, each within its part")
    gb = 2 ** 30
    total = 16303 * 2 ** 20                                   # an RTX 5070 Ti
    p8, p4 = gpu.part(total, 8), gpu.part(total, 4)
    check(gpu.part(total, 1) is None and abs(p8 / gb - 1.50) < 0.01 and abs(p4 / gb - 3.29) < 0.01
          and 8 * (p8 + gpu.CONTEXT) <= gpu.SHARED_ROOM * total + 8 and gpu.part(2 * gb, 16) == gpu.PART_LEAST,
          "a part is the card's room, less each process's own, divided among them; one alone plans as ever",
          f"8: {p8 / gb:.2f} GB, 4: {p4 / gb:.2f} GB")
    with environment(MCDONALD_CARD_SHARED=None):
        alone = gpu.sharers()
    with environment(MCDONALD_CARD_SHARED="8"):
        eight = gpu.sharers()
    with environment(MCDONALD_CARD_SHARED="eight"):
        said = gpu.sharers()
    check((alone, eight, said) == (1, 8, 1), "how many share it is read from the environment; nothing or nonsense is one",
          str((alone, eight, said)))
    scene = isotropic(520, 760)
    ga, gb_ = scene[40:460, 40:680].copy(), scene[33:453, 52:692].copy()
    none = np.zeros(ga.shape, bool)
    with on(gpu.stand_in()):
        ref = vf.shift_field(ga, gb_, none, none, reach=60, zeros=(4, -1))
    small = gpu.stand_in()
    small.part, small.shared = int(40e6), 8
    with on(small):
        got = vf.shift_field(ga, gb_, none, none, reach=60, zeros=(4, -1))
    check(small.room() == int(40e6) and small.batch(10e6, 50) == 4
          and all(np.array_equal(r, g) for r, g in zip(ref, got)) and len(ref[0]) >= 12,
          "a process plans within its part, and its batches give each template the numbers one batch does, to the bit")
    real = [c for c in the_cards() if c.real]
    if not real:
        print("  NOTE  no graphics card here: a part on a real card is not checked")
        return
    code = ("from mcdonald import gpu; c = gpu.card(); total = c.run(lambda: c.xp.cuda.Device(c.index).mem_info[1]); "
            "print(c.shared, c.part, gpu.part(total, c.shared), c.room() <= (c.part or gpu.SHARE * total), gpu.said())")
    out = {}
    for n in ("8", None):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        env.pop("MCDONALD_CARD_SHARED", None)
        if n:
            env["MCDONALD_CARD_SHARED"] = n
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
        out[n] = (r.stdout.strip() or r.stderr.strip()[-300:]).split(" ", 4)
    e, a = out["8"], out[None]
    check(len(e) == 5 and e[0] == "8" and e[1] == e[2] and e[3] == "True" and "shared by 8" in e[4]
          and len(a) == 5 and a[0] == "1" and a[1] == a[2] == "None" and "shared" not in a[4],
          "on the card: a process told it is one of 8 plans within its part and says so; one alone has the card",
          f"{' '.join(e[:4])} / {' '.join(a[:4])}")

def test_a_card_that_stops_hands_over_to_the_cpu():
    """Never required, and never a crash: when the card refuses, it is said once, the CPU computes what was asked, and
    the process computes on the CPU from then on. The numbers are the CPU's own, to the bit."""
    print("\na card that stops")
    scene = isotropic(520, 760)
    ga, gb = scene[40:460, 40:680].copy(), scene[33:453, 52:692].copy()
    none = np.zeros(ga.shape, bool)
    with on(None):
        ref = vf.shift_field(ga, gb, none, none, reach=60)
        ref_h, ref_r = vf.bandpass(ga), vf.spot_response(ga, 9.0)

    class Broken:
        def __getattr__(self, name):
            def fail(*a, **kw):
                raise RuntimeError("cuFFT_INTERNAL_ERROR (a drawn one)")
            return fail

    def broken():
        c = gpu.stand_in()
        c.fft, c.errors = Broken(), (MemoryError, RuntimeError)
        return c
    err = io.StringIO()
    gpu._told = False
    with contextlib.redirect_stderr(err):
        with on(broken()):
            kept = vf.bandpass_kept(ga)                           # made while the card still answered
            got = vf.shift_field(ga, gb, none, none, reach=60, ha=kept)
            after, why = gpu.card(), gpu.why()
            again = vf.shift_field(ga, gb, none, none, reach=60)
        with on(broken()):
            resp = vf.spot_response(ga, 9.0)
    said = err.getvalue()
    check(np.array_equal(got, ref) and np.array_equal(again, ref), "the field is the CPU's, to the bit, then and afterwards")
    check(after is None and "stopped" in why, "from then on this process computes on the CPU, and `why` says the card stopped", why[:90])
    check(np.array_equal(resp, ref_r), "the spot detector likewise")
    check(said.count("the graphics card stopped") == 1 and "The CPU does the rest" in said, "said once on stderr, in a sentence",
          said.strip()[:140])
    gpu._told = False

    class BadFilter:
        def gaussian_filter1d(self, *a, **kw):
            raise RuntimeError("the filter failed (a drawn failure)")
    c = gpu.stand_in()
    c.ndimage, c.errors = BadFilter(), (MemoryError, RuntimeError)
    with contextlib.redirect_stderr(io.StringIO()):
        with on(c):
            h = vf.bandpass(ga)
    check(np.array_equal(h, ref_h), "and the band-pass")
    gpu._told = False


def test_the_cards_spot_detector_is_the_cpus():
    """The spot detector's response (a disc less a ring about it) by FFT on the card at every size, in double: the direct
    sum's numbers, which the CPU makes directly under 9 px and by a single-precision FFT from there. The same spots come
    out, in the same order, at the same places."""
    print("\nthe spot detector")
    from scipy import ndimage
    h, w = 400, 560
    g = (60 + RNG.normal(0, 3, (h, w))).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    spots = [(120.3, 90.6, 5.0, 150), (300.2, 210.9, 9.0, 120), (410.7, 330.1, 21.0, 90), (200.5, 60.2, 9.0, 60)]
    for x, y, size, amp in spots:
        g += (amp * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (size / 2.355) ** 2))).astype(np.float32)
    bad = np.zeros((h, w), bool)
    for c in the_cards():
        worst, same_spots, moved = 0.0, True, 0.0
        for size in (5.0, 9.0, 21.0):
            exact = ndimage.correlate(g.astype(np.float64), vf._kernel(size), mode="nearest")
            with on(None):
                ref = vf.source_candidates(g, bad, size=size, n_max=None, min_resp=12.0)
            with on(c):
                resp = vf.spot_response(g, size)
                got = vf.source_candidates(g, bad, size=size, n_max=None, min_resp=12.0)
            worst = max(worst, float(np.abs(resp - exact).max()))
            same_spots = same_spots and len(ref) == len(got) and len(ref) >= 1
            if len(ref) == len(got) and ref:
                moved = max(moved, float(np.abs(np.array(ref) - np.array(got))[:, :2].max()))
        check(resp.dtype == g.dtype and worst < 1e-4, f"{c.name}: the response is the direct sum's, in the frame's precision",
              f"worst {worst:.1e} of a grey level")
        check(same_spots and moved < 1e-3, f"{c.name}: the same spots, in the same order, at the same places", f"worst {moved:.1e} px")


def test_one_thread_talks_to_the_card_and_nothing_collects_elsewhere():
    """CuPy keeps its FFT plans in a cache of each thread's own, and that cache runs Python's cycle collector when it is
    cleared and when its thread ends. The window runs the collector in its own thread and nowhere else (a widget freed
    in Measure's thread is a crash), and its suite caught the card's first version collecting in Measure's thread. So
    every routine on a card is handed to one thread that never ends (`Card.run`), and letting the plans go
    (`Card.tidy`) collects nothing. Here a pass is made as the window makes one: in a thread of its own, automatic
    collection off, the thread ended after."""
    print("\none thread talks to the card")
    import gc
    import threading
    scene = isotropic(420, 640)
    ga, gb = scene[20:380, 30:510].copy(), scene[14:374, 41:521].copy()
    none = np.zeros(ga.shape, bool)
    for c in the_cards():
        seen, where, made = [], [], []

        def watch(phase, info):
            if phase == "start" and threading.current_thread() is not threading.main_thread():
                seen.append(threading.current_thread().name)

        def a_pass():
            with gpu.on(c):
                made.append(vf.shift_field_auto(ga, gb, none, none, reach=60))
                made.append(vf.shift_field(ga, gb, none, none, reach=40, stride=48))      # another size: another plan
                made.append(vf.spot_response(ga, 21.0))
                where.append(c.run(lambda: threading.current_thread().name))
            c.tidy()
        was = gc.isenabled()
        gc.collect()
        gc.disable()
        gc.callbacks.append(watch)
        try:
            for _ in range(2):                                    # twice: the second thread finds the first one's plans
                t = threading.Thread(target=a_pass, name="a-stage")
                t.start()
                t.join()
            gc.collect()
        finally:
            gc.callbacks.remove(watch)
            if was:
                gc.enable()
        check(len(made) == 6 and len(made[0][0]) >= 8, f"{c.name}: two passes, each in a thread of its own that then ends")
        check(where == (["mcdonald-card"] * 2 if c.real else ["a-stage"] * 2),
              f"{c.name}: the arithmetic is done in " + ("the one thread that talks to the card, whichever thread asks" if c.real
                                                         else "the asking thread (NumPy needs no thread of its own)"), str(where))
        check(not seen, f"{c.name}: and the cycle collector ran in no thread but the main one, through the passes, the "
              "plans let go and the threads' ends", str(seen))


# ---------------------------------------------------------------- the stages
def test_frames_are_read_ahead_in_any_order():
    """`progress.Ahead`: threads read what a loop in this process will ask for, in its order and as often as it will ask;
    each read is made once, a result is let go after its last asking, and a key nobody foresaw is read there and then."""
    print("\nreading ahead")
    import threading
    reads, lock = [], threading.Lock()

    def read(n):
        with lock:
            reads.append(n)
        return n * n
    asks = [n for a in range(1, 41) for n in (a, a + 5)]
    with progress.Ahead(read, asks, threads=4) as ahead:
        got = [ahead.get(n) for n in asks]
        held = len(ahead.out)
        extra = ahead.get(999), ahead.get(3)                      # not foreseen; and asked once more than was said
    check(got == [n * n for n in asks], "every asking gets its frame, in the loop's order")
    check(sorted(reads[:-2]) == sorted(set(asks)) and extra == (999 * 999, 9) and reads[-2:] == [999, 3],
          "each frame is read once however often it is asked for; one nobody foresaw is read there and then",
          f"{len(reads)} reads for {len(asks)} askings")
    check(held == 0, "and nothing is held once the last asking is answered", str(held))
    with progress.Ahead(read, list(range(100, 140)), threads=2, depth=4) as ahead:
        first = ahead.get(100)
        waiting = len(ahead.out)
    check(first == 10000 and waiting <= 4, "no more than `depth` frames are read ahead of the loop", str(waiting))
    asks = [n for a in range(200, 230) for n in (a, a + 5)]
    with progress.Ahead(read, asks, threads=1, depth=2) as ahead:      # one thread: still two frames ahead, with six held for
        got = [ahead.get(n) for n in asks[:20]]                          # their second asking
        ahead_now, held = len(ahead.fresh), len(ahead.out)
    check(got == [n * n for n in asks[:20]] and ahead_now == 2 and held > ahead_now,
          "frames held for a second asking do not count against the reads ahead", f"{ahead_now} ahead, {held} held")
    ahead = progress.Ahead(read, [1, 2, 3], threads=2)
    ahead.close()
    check(ahead.get(2) == 4, "after `close`, a frame is read where it is asked for")


def _square(n):
    return n, n * n


def _nothing():
    pass


def _stops_at_5(n):
    """A job during which the card stops, at the sixth: in this process, as `gpu.gave_up` leaves things."""
    c = gpu.active()
    if n == 5 and c is not None:
        c.stopped = "a drawn stop"
    return _square(n)


def test_a_stage_whose_card_stops_goes_on_in_a_pool():
    """`forensics.pooled_or_on_card`: with no card it is `pooled`; with one, the jobs run in this process; and when the
    card stops part-way the jobs not yet done go to a pool of CPUs."""
    print("\na stage on a card, and when the card stops")
    jobs = list(range(12))
    said = []
    with on(None):
        cpu = vf.pooled_or_on_card({}, _square, [], 2, _square, jobs, _nothing, ())
    G = {}
    with on(gpu.stand_in()):
        here = vf.pooled_or_on_card(G, lambda n: n, [], 2, _square, jobs, _nothing, (), progress=lambda *a: said.append(a))
    check(cpu == here == [(n, n * n) for n in jobs] and "ahead" not in G and said[0] == ("", 0, 12) and said[-1] == ("", 12, 12),
          "the same results in the same order from the pool and in this process, the progress counted to the end")

    said = []
    with on(gpu.stand_in()):
        mixed = vf.pooled_or_on_card({}, lambda n: n, [], 2, _stops_at_5, jobs, _nothing, (), progress=lambda *a: said.append(a))
    check(mixed == [(n, n * n) for n in jobs] and said[-1] == ("", 12, 12),
          "a card that stops at the sixth job: the other six come from the pool, and the count goes on to the end", str(said[-1]))

    def halts():
        return len(said) >= 3
    said = []
    try:
        with on(gpu.stand_in()):
            vf.pooled_or_on_card({}, lambda n: n, [], 2, _square, jobs, _nothing, (), progress=lambda *a: said.append(a), stop=halts)
        stopped = False
    except progress.Stopped:
        stopped = True
    check(stopped, "and it stops when asked, between jobs")


def _sliding_clip(td, v, name, frames=36, h=420, w=640):
    """A lossless clip of a cloud-like scene sliding by v px a frame, with noise new in every frame, and its Clip."""
    from PIL import Image
    from scipy import ndimage
    from mcdonald import clip as clipmod
    rng = np.random.default_rng(1112)
    src = Path(td) / f"src-{name}"
    src.mkdir()
    big = ndimage.gaussian_filter(rng.normal(0, 1, (h + 80, w + 300)), 3.0)
    big = 30.0 * big / big.std()
    for n in range(1, frames + 1):
        scene = ndimage.shift(big, (v[1] * n, v[0] * n), order=1, mode="wrap")[40:40 + h, 150:150 + w]
        Image.fromarray(np.clip(120.0 + scene + rng.normal(0, 1.0, (h, w)), 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
    video = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray",
                    str(video)], check=True)
    return clipmod.Clip(video, Path(td) / f"frames-{name}")


def test_layers_and_integrity_on_the_card_are_the_cpus():
    """The two slow checks of a Measure, whole: `layers` (both its rounds: every pair, and the pairs held still measured
    again over a second) and `integrity`'s background motion, on a drawn clip, by the CPU and by the card's code in this
    process with the frames read ahead. The same pairs are read the same way, and the rates agree."""
    print("\nlayers and integrity, whole")
    import shutil
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from mcdonald import integrity, layers
    with tempfile.TemporaryDirectory() as td:
        clips = {"a scene sliding 3 px a frame": _sliding_clip(td, (3.0, 1.0), "moving"),
                 "a scene sliding 0.3 px a frame": _sliding_clip(td, (0.3, 0.1), "slow")}
        for what, clip in clips.items():
            none = np.zeros((clip.H, clip.W), bool)
            masks = dict(blocks=none, graphics=none, colour=True, tinted=False)

            def run(card):
                with on(card):
                    found = layers.measure(clip, masks, procs=0, fresh=True, say=lambda *a: None)
                    cache = max(clip.dir.glob("bg_layers_k5_*.npz"), key=lambda p: p.stat().st_mtime_ns)
                    tpl = np.load(cache)["tpl"]
                    bg, note = integrity.per_frame_background(clip, masks, None, None, set(), procs=0)
                return found.fields, tpl, bg, note
            f0, t0, b0, n0 = run(None)
            for c in the_cards():
                f1, t1, b1, n1 = run(c)
                same = t0.shape == t1.shape and np.array_equal(t0[:, [0, 1, 2, -2, -1]], t1[:, [0, 1, 2, -2, -1]])
                d = float(np.abs(t0[:, 3:5] - t1[:, 3:5]).max()) if same and len(t0) else np.inf
                check(same and len(t0) > 100 and d <= SHIFT_PX,
                      f"{c.name}, layers, {what}: the same templates of the same pairs, read the same way (moved, again or still)",
                      f"{len(t0)} rows, worst shift difference {d:.1e} px; held still in {f0['held_still']['share_of_pairs']:.0%} of pairs")
                r0, r1 = f0["px_per_s"]["all"], f1["px_per_s"]["all"]
                check(f0["held_still"] == f1["held_still"] and (r0 is None) == (r1 is None)
                      and (r0 is None or abs(r0["median"] - r1["median"]) <= 0.01),
                      f"{c.name}, layers, {what}: the same share held still, and the scene's rate within 0.01 px/s",
                      "no rate: the window is under a second" if r0 is None else f"{r0['median']:.3f} and {r1['median']:.3f} px/s")
                both = sorted(set(b0) & set(b1))
                db = max((float(np.abs(np.array(b0[n][0]) - np.array(b1[n][0])).max()) for n in both), default=np.inf)
                check(sorted(b0) == sorted(b1) and all(b0[n][1] == b1[n][1] for n in both) and db <= AGREED_PX and n0 == n1,
                      f"{c.name}, integrity, {what}: the same pairs read on the same layer, each shift within {AGREED_PX} px",
                      f"{len(both)} pairs, worst {db:.1e} px")
                check(np.array_equal(t0, t1) and bits_equal(f0, f1) and bits_equal(b0, b1),
                      f"{c.name}, {what}: and since G9.2, with the peak's numbers exact, every template's row, every field of "
                      "layers and every pair of integrity the CPU's to the bit")
        moving = clips["a scene sliding 3 px a frame"]
        none = np.zeros((moving.H, moving.W), bool)
        with on(gpu.stand_in()):
            found = layers.measure(moving, dict(blocks=none, graphics=none, colour=True, tinted=False), procs=0, fresh=True, say=lambda *a: None)
        v = found.fields["px_per_s"]["all"]
        check(v is not None and abs(v["median"] - 30 * np.hypot(3.0, 1.0)) < 2.0, "and the rate is the drawn one",
              f"{v['median']:.1f} px/s against {30 * np.hypot(3.0, 1.0):.1f}" if v else "none")
        check("ahead" not in layers._G and "filtered" not in layers._G and "ahead" not in integrity._G,
              "nothing of the card's round is left behind: no reading threads, no frames kept on the card")
        kept = sorted(p.name for p in moving.dir.glob("bg_layers_k5_*.npz"))
        said = []
        gpu.begin()
        with on(None):
            layers.measure(moving, dict(blocks=none, graphics=none, colour=True, tinted=False), procs=0, say=said.append)
            from_cpu = gpu.computed_on()
        with on(gpu.stand_in()):
            layers.measure(moving, dict(blocks=none, graphics=none, colour=True, tinted=False), procs=0, say=said.append)
            from_card = gpu.computed_on()
        gpu.begin()
        check(len(kept) == 2 and sum("measured earlier" in x for x in said) == 2 and from_cpu is None and "stand-in" in str(from_card),
              "the card's templates are kept beside the frames apart from the CPU's: a run on the CPU reads its own back, "
              "a run on the card its own, and that one still says a card took part", f"{kept}; {from_card}")


class _Shaken:
    """A textured scene of 150 frames, the whole picture moved `jitter` px along x at 6 Hz (a cooler's or a gimbal's
    shake) and sliding `pan` px a frame, with one bright point on it: what `flicker.scene_shift` registers."""
    W, H, fps, n0, n1 = 320, 240, 30.0, 1, 150

    def __init__(self, jitter, pan=0.0):
        from scipy import ndimage
        self.jitter, self.pan = jitter, pan
        big = ndimage.gaussian_filter(np.random.default_rng(3).normal(0, 1, (self.H, self.W + 200)), 2.5)
        self.scene = np.clip(big * 80 + 60, 20, 110)
        self.cache = {}

    def at(self, n):
        return 90.0 + 0.37 * n, 80.0 + 0.21 * n

    def rgb(self, n):
        if n not in self.cache:
            from scipy import ndimage
            dx = self.jitter * np.sin(2 * np.pi * 6.0 * n / self.fps) + self.pan * n
            g = ndimage.shift(self.scene, (0, dx), order=3, mode="nearest")[:, :self.W] + np.random.default_rng(n).normal(0, 1.0, (self.H, self.W))
            x, y = self.at(n)
            yy, xx = np.mgrid[:self.H, :self.W]
            g = g + 120 * (1 + 0.25 * np.sin(2 * np.pi * 6.0 * n / self.fps)) * np.exp(-((xx - x - dx) ** 2 + (yy - y) ** 2) / 2.0)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.float32)
        return self.cache[n]


def test_flickers_shake_pass_on_the_card_is_the_cpus():
    """`flicker`'s camera-shake pass (`scene_shift`, 2026-11-13): every frame registered against the stretch's mean
    frame, or against the frame before where the scene pans, by least squares on the gradient with three Fourier warps
    (`lk_shift`), and again with a small shift planted at the beat. On a card the same in this process, the frames read
    ahead: the same way of registering, each number of the reading within a ten-thousandth of a pixel."""
    print("\nflicker's camera-shake pass")
    from mcdonald import flicker
    for what, clip in (("a picture shaken 0.3 px at the beat", _Shaken(0.3)), ("the same, sliding 1.2 px a frame", _Shaken(0.3, pan=1.2))):
        ns = list(range(1, 151))
        tracks = {"object": {n: clip.at(n) for n in ns}}

        def run(card):
            with on(card):
                return flicker.scene_shift(clip, ns, tracks, {"object": 6.0}, procs=0)
        cpu = run(None)
        check(cpu["scene"]["power"] and cpu["scene"]["registered"] == ("frame to frame" if clip.pan else "against the mean frame")
              and 0.2 <= cpu["object"]["at_beat_px"] <= 0.4,
              f"on the CPU, {what}: registered {cpu['scene']['registered']}, and the shake read at about its size",
              f"{cpu['object']['at_beat_px']:.3f} px at the beat, a planted {flicker.SHIFT_PLANT} px recovered {cpu['object']['recovered']:.2f}")
        for c in the_cards():
            got = run(c)
            a, b, sa, sb = cpu["object"], got["object"], cpu["scene"], got["scene"]
            far = max(abs(a[k] - b[k]) for k in ("at_beat_px", "recovered"))
            check(sa["registered"] == sb["registered"] and sa["power"] == sb["power"] and a["moves"] == b["moves"]
                  and abs(sa["step_px"] - sb["step_px"]) <= 1e-4 and abs(sa["texture"] - sb["texture"]) <= 1e-4 * sa["texture"]
                  and abs(a["at_beat_px"] - b["at_beat_px"]) <= 1e-4 and abs(a["recovered"] - b["recovered"]) <= 1e-3
                  and abs(a["stands"] - b["stands"]) <= 1e-3 * a["stands"] and abs(a["local"] - b["local"]) <= 1e-3 * a["local"],
                  f"{c.name}, {what}: registered the same way, the shake at the beat within 0.0001 px, the same verdict",
                  f"{b['at_beat_px']:.6f} against {a['at_beat_px']:.6f} px; farthest of the shake and the planted share {far:.1e}")
        check("ahead" not in flicker._S and "ref_on" not in flicker._S, f"{what}: nothing of the card's round is left behind")


def test_tethers_stroke_mask_on_the_card_is_the_cpus():
    """`tether` masks the overlay's thin bright strokes on every frame it reads (`tether.stroke_mask`: three grey
    openings). Since 2026-11-14 on the card where the stage has one, handed to the card's thread from the threads that
    read the frames. An opening only picks minima and maxima, so the mask is the CPU's to the pixel: a reticle's arms
    and a gate's edge masked, a dark line and a wide bright blob not, on frames in single precision and in double; and
    a frame reader given the card gives every frame's grey and mask as one without it."""
    print("\ntether's stroke mask")
    from mcdonald import tether
    rng = np.random.default_rng(14)
    g = rng.normal(80, 3, (240, 320))
    g[118:121, 40:200] = 200                       # a reticle's arm
    g[60:160, 250:252] = 190                       # a gate's edge
    g[200:202, 20:300] = 10                        # a dark line
    yy, xx = np.mgrid[:240, :320]
    g += 120 * (np.hypot(xx - 120, yy - 190) < 14)  # a bright blob wider than a stroke
    frames = {"double": g, "single": g.astype(np.float32).astype(np.float64)}
    cpu = {k: tether.stroke_mask(v) for k, v in frames.items()}
    check(cpu["double"][119, 100] and cpu["double"][100, 250] and not cpu["double"][201, 150] and not cpu["double"][190, 120],
          "on the CPU: the arm and the gate's edge are masked, the dark line and the blob not")
    for c in the_cards():
        got = {k: tether.stroke_mask(v, card=c) for k, v in frames.items()}
        check(all(np.array_equal(got[k], cpu[k]) for k in frames),
              f"{c.name}: the same mask to the pixel, on a frame in double and one in single precision",
              f"{int(cpu['double'].sum())} pixels masked")

        class Drawn:
            n0, n1, H, W, fps = 1, 6, 240, 320, 30.0

            def rgb(self, n):
                return np.repeat(np.roll(frames["single"], n, axis=1).astype(np.float32)[:, :, None], 3, 2)
        clip, none = Drawn(), np.zeros((240, 320), bool)
        masks = dict(blocks=none, graphics=none, colour=True)
        track = {n: (150.0 + n, 120.0) for n in range(1, 7)}
        plain = tether.Frames(clip, masks, track, 200, cache=False, procs=2)
        carded = tether.Frames(clip, masks, track, 200, cache=False, procs=2, card=c)
        a_, b_ = list(plain.each(range(1, 7))), list(carded.each(range(1, 7)))
        check(all(np.array_equal(x[1], y[1]) and np.array_equal(x[2], y[2]) for x, y in zip(a_, b_)) and len(b_) == 6
              and any(x[2].any() for x in b_),
              f"{c.name}: a frame reader given the card gives every frame's grey and mask as one without it")


def test_the_dense_field_on_the_card_is_the_cpus():
    """`layers --dense` (IDEAS.md A14, method section 65), whose work the card is for: on a drawn clip, by the CPU and by
    the card's code in this process with the frames read ahead. The same pairs and the same templates of each, the pair's
    and its two empty pairs', shifts within SHIFT_PX and peaks within 1e-4; so the same floor, and every kept template in
    the same layer."""
    print("\nlayers' dense field")
    import csv as csvmod
    import shutil
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from mcdonald import layers
    with tempfile.TemporaryDirectory() as td:
        clip = _sliding_clip(td, (3.0, 1.0), "dense", frames=24)
        none = np.zeros((clip.H, clip.W), bool)
        masks = dict(blocks=none, graphics=none, colour=True, tinted=False)

        def run(card, name):
            with on(card):
                found = layers.measure(clip, masks, procs=0, fresh=True, say=lambda *a: None, dense=3, out=str(Path(td) / name))
                cache = max(clip.dir.glob("bg_dense_k5_*.npz"), key=lambda p: p.stat().st_mtime_ns)
                with np.load(cache) as z:
                    kept = {key: z[key] for key in z.files}
            with open(Path(td) / f"{name}_dense_map.csv", encoding="utf-8") as fh:
                labels = [(r[0], r[1], r[2], r[6]) for r in csvmod.reader(fh)]
            return found.fields["dense"], kept, labels
        d0, z0, l0 = run(None, "cpu")
        for c in the_cards():
            d1, z1, l1 = run(c, c.name.split()[0])
            reals = [fields_agree(z0[key], z1[key]) for key in sorted(z0) if key.startswith("real_")]
            peaks = [float(np.abs(z0[key] - z1[key]).max()) if z0[key].shape == z1[key].shape else np.inf
                     for key in sorted(z0) if key.startswith(("turned_", "other_"))]
            check(sorted(z0) == sorted(z1) and np.array_equal(z0["jobs"], z1["jobs"]) and len(reals) == 3
                  and all(r[0] for r in reals) and max(r[1] for r in reals) <= SHIFT_PX and max(peaks) <= 1e-4,
                  f"{c.name}: the same pairs and templates, the pair's and its empty pairs', each shift within {SHIFT_PX} px",
                  f"{len(reals)} pairs, worst shift {max(r[1] for r in reals):.1e} px, worst empty peak {max(peaks):.1e}")
            check(d1["floor"] == d0["floor"] and l1 == l0 and len(l0) > 1000,
                  f"{c.name}: the same floor, and every kept template in the same layer", f"floor {d0['floor']}, {len(l0) - 1} kept")


def test_the_third_pass_of_layers_on_the_card_is_the_cpus():
    """`layers`' third pass (2026-11-13): where a pattern on the sensor holds the templates at zero, each pixel's mean
    over a block is taken out and the block's pairs are matched again (`layers._mean_out`). On a card the same blocks
    in the stage's own process, the pairs matched on the card and the frames read ahead: the same blocks, the same
    pairs read, the scene's velocity within a hundredth of a pixel a frame."""
    print("\nlayers' third pass, the scene under a sensor's pattern")
    import json
    import shutil
    import subprocess
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from PIL import Image
    from scipy import ndimage
    from mcdonald import clip as clipmod, layers
    v, frames, h, w = (6.0, 1.5), 70, 480, 640
    with tempfile.TemporaryDirectory() as td:
        rng = np.random.default_rng(113)         # test_measurement's breathing clip: a scene behind a pattern four times as strong
        src = Path(td) / "src"
        src.mkdir()
        big = ndimage.gaussian_filter(rng.normal(0, 1, (h + 80, w + 700)), 3.0)
        big = 5.0 * big / big.std()
        pattern = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 1.5)
        pattern = 20.0 * pattern / pattern.std()
        for n in range(1, frames + 1):
            scene = ndimage.shift(big, (v[1] * n, v[0] * n), order=1, mode="wrap")[40:40 + h, 350:350 + w]
            g = 110.0 + scene + (1.0 + 0.25 * np.sin(2 * np.pi * n / 23.0)) * pattern + rng.normal(0, 1.0, (h, w))
            Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
        video = Path(td) / "breathes.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray", str(video)], check=True)
        clip = clipmod.Clip(video, src)
        none = np.zeros((clip.H, clip.W), bool)
        masks = dict(blocks=none, graphics=none, colour=True, tinted=False)

        def run(card):
            with on(card):
                layers.measure(clip, masks, k=5, procs=0, fresh=True, say=lambda *a: None, scene=True)
                cache = max(clip.dir.glob("bg_scene_k5_*.npz"), key=lambda p: p.stat().st_mtime_ns)
                z = np.load(cache)
                return json.loads(str(z["blocks"])), z["tpl"]
        b0, t0 = run(None)
        read0 = [(b["start"], b["tpl_pairs_read"], b["tpl_pairs_tried"]) for b in b0]
        check(len(t0) > 20 and any(r for _, r, _ in read0)
              and all(np.hypot(b["tpl_vx"] - v[0], b["tpl_vy"] - v[1]) < 0.3 for b in b0 if b["tpl_vx"] is not None),
              "on the CPU the third pass reads the drawn scene under the pattern", f"{len(t0)} rows; blocks (start, read, tried) {read0}")
        for c in the_cards():
            b1, t1 = run(c)
            read1 = [(b["start"], b["tpl_pairs_read"], b["tpl_pairs_tried"]) for b in b1]
            same = t0.shape == t1.shape and np.array_equal(t0[:, [0, 1, 2, -2, -1]], t1[:, [0, 1, 2, -2, -1]])
            d = float(np.abs(t0[:, 3:5] - t1[:, 3:5]).max()) if same and len(t0) else np.inf
            dv = max((np.hypot(x["tpl_vx"] - y["tpl_vx"], x["tpl_vy"] - y["tpl_vy"]) for x, y in zip(b0, b1) if x["tpl_vx"] is not None and y["tpl_vx"] is not None),
                     default=np.inf)
            check(read0 == read1 and same and d <= SHIFT_PX and dv <= 0.01,
                  f"{c.name}, the third pass: the same blocks and pairs read, the same templates, the scene's velocity within 0.01 px a frame",
                  f"{len(t1)} rows, worst shift difference {d:.1e} px, velocity {dv:.1e} px/frame")
        check("ahead" not in layers._G, "and no reading threads are left behind")


def test_a_case_says_what_computed_it_and_is_measured_again_that_way():
    """A card's numbers agree with the CPU's to about a part in a million, and `mcdonald share rerun` holds a case file
    to one in a billion. So a case keeps what computed it (`computed_on`), its report says so, a case the CPU measured
    is measured again on the CPU (also on a computer with a card: every reference case from before 2026-11-12 reruns
    as it did), and a case a card took part in is held to the card's agreement, said in the comparison."""
    print("\na case says what computed it")
    import json
    from mcdonald import report, rerun
    case = report.Case("drawn", "drawn.mp4")
    plain = json.loads(case.json())
    case.computed_on = "NVIDIA GeForce RTX 5070 Ti (CuPy 14.2.0, CUDA 13.2)"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "drawn_case.json"
        path.write_text(case.json(), encoding="utf-8")
        back = report.Case.load(path)
    check(plain["computed_on"] is None and back.computed_on == case.computed_on,
          "a case keeps the card that took part in it, and None where the CPU measured alone; it is read back with the case")
    line = case.computed_on_said()
    check("graphics card" in line and "RTX 5070 Ti" in line and "--gpu none" in line and "part in a million" in line
          and "the card's numbers are the CPU's exactly" in line
          and "In tests on 33 objects, the card's reports showed the same words, verdicts and numbers as the CPU's. Numbers "
              "kept in the case file can differ slightly." in line,
          "its report says so under the heading: which card, how far a card agrees with the CPU, that its matching of "
          "patches is the CPU's exactly (method section 133), the tests' census in the maintainer's "
          "words (2026-11-19), and how to measure on the CPU", line[:120])
    check("computed_on" in rerun.VOLATILE, "what computed a case is the case's own, not a measurement to compare")
    gpu.begin()
    plain_env = report.envelope("layers", {})
    gpu.took_part(gpu.stand_in())
    card_env = report.envelope("layers", {})
    gpu.begin()
    check(plain_env["notes"] == [] and len(card_env["notes"]) == 1 and "stand-in" in card_env["notes"][0]
          and "--gpu none" in card_env["notes"][0] and set(plain_env) == set(card_env),
          "a command's own --json says so too, among its notes, where a card took part; the envelope's fields are the "
          "same either way", str(card_env["notes"])[:120])
    cpu, card = dict(computed_on=None), dict(computed_on="NVIDIA GeForce RTX 5070 Ti (CuPy 14.2.0, CUDA 13.2)")
    check(rerun.held_to(cpu, cpu) == (rerun.REL, 0.0, None) and rerun.held_to({}, {}) == (rerun.REL, 0.0, None)
          and rerun.held_to(cpu, card)[:2] == (rerun.CARD_REL, rerun.CARD_ABS) and rerun.held_to(card, cpu)[2] == card["computed_on"],
          "two cases the CPU measured are held to one part in a billion, as ever (a case from before this had no such "
          "line); where a card took part in either, to the card's agreement", f"{rerun.REL:g}, {rerun.CARD_REL:g}")
    old = dict(median=0.002164694845058817, rate=2.5843046420297098, pairs=265, said="median 103 px/s (16-84 %: 90-110)", tiny=3.1e-9)
    new = dict(median=0.002164666917630358, rate=2.584304664447357, pairs=265, said="median 103 px/s (16-84 %: 90-110)", tiny=2.2e-9)
    strict, loose, other = [], [], []
    rerun._same(old, new, "fields", strict)
    rerun._same(old, new, "fields", loose, rerun.CARD_REL, rerun.CARD_ABS)
    rerun._same(dict(old, pairs=266, said="median 104 px/s (16-84 %: 90-110)", rate=2.59), new, "fields", other, rerun.CARD_REL, rerun.CARD_ABS)
    check(sorted(w for w, _, _ in strict) == ["fields.median", "fields.rate", "fields.tiny"] and loose == [],
          "PR135's own differences between the CPU and the card (1.3 parts in 100,000 at the most) fail one part in a "
          "billion and pass the card's agreement", str([w for w, _, _ in strict]))
    check(sorted(w for w, _, _ in other) == ["fields.pairs", "fields.rate", "fields.said"],
          "a count, a sentence or a rate that moved by more is a difference still", str([w for w, _, _ in other]))
    seen = {}

    def fake_run(cmd, **kw):
        seen["env"] = (kw.get("env") or {}).get(gpu.GPU_VAR, "<unset>")
        raise RuntimeError("stop here: only the environment is wanted")
    keep = subprocess.run
    with tempfile.TemporaryDirectory() as td, environment(MCDONALD_GPU=None):
        folder = Path(td) / "object-1"
        folder.mkdir()
        for name, on_card, want in (("the CPU", None, gpu.NONE), ("a card", case.computed_on, "<unset>")):
            c = report.Case("drawn", "drawn.mp4")
            c.commands, c.computed_on = ["mcdonald run drawn.mp4 --track drawn_track.csv"], on_card
            (folder / "drawn_case.json").write_text(c.json(), encoding="utf-8")
            subprocess.run = fake_run
            try:
                rerun.rerun_object(folder, "drawn.mp4", Path(td) / "out", say=lambda *a: None)
            except RuntimeError:
                pass
            finally:
                subprocess.run = keep
            check(seen.get("env") == want, f"a case that {name} measured is measured again "
                  + ("on the CPU, whatever card this computer has" if on_card is None else "by this computer's own choice of card"),
                  f"MCDONALD_GPU for the run: {seen.get('env')}")


# ---------------------------------------------------------------- Find's search on the card (docs/method.md, section 81)
class _PanClip:
    """Find's search, drawn: a textured scene sliding a fraction of a pixel a frame (so `onto` moves the neighbours, and
    linear interpolation's every weight is used), new noise in every frame, a bright spot and a dark one crossing it, in
    single precision as a clip's grey is. Module level: the CPU's pool takes it by pickle."""
    W, H, n0, fps = 320, 240, 1, 30.0
    SPOTS = ((30.0, 60.0, 7.0, 2.5, 90.0), (290.0, 200.0, -5.0, -3.0, -70.0))

    def __init__(self, v=(0.85, -0.35), n1=36, seed=5):
        from scipy import ndimage
        rng = np.random.default_rng(seed)
        self.v, self.n1 = v, n1
        big = ndimage.gaussian_filter(rng.normal(0, 1, (self.H + 80, self.W + 80)), 2.5)
        self._big = 40.0 * big / big.std() + 110.0
        self._noise = rng.normal(0, 1.5, (n1 + 1, self.H, self.W))
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def grey(self, n):
        from scipy import ndimage
        g = ndimage.shift(self._big, (self.v[1] * n, self.v[0] * n), order=1, mode="wrap")[40:40 + self.H, 40:40 + self.W]
        g = g + self._noise[n]
        yy, xx = self._yx
        for x0, y0, vx, vy, amp in self.SPOTS:
            g = g + amp * np.exp(-0.5 * ((xx - x0 - vx * n) ** 2 + (yy - y0 - vy * n) ** 2) / 2.5 ** 2)
        return g.astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class _StillClip(_PanClip):
    """The still-scene case (Galileo flyer 1's): a sky that holds still at 60 frames a second, with a sensor's fixed
    pattern and new noise in every frame, and a faint spot crawling a third of a pixel a frame, which only the still pass
    (half a second either side) sees."""
    fps = 60.0

    def __init__(self, n1=90):
        super().__init__(v=(0.0, 0.0), n1=n1, seed=9)
        rng = np.random.default_rng(10)
        self._big = self._big * 0.3 + rng.normal(0, 3.0, self._big.shape) + np.tile(rng.normal(0, 2.0, self._big.shape[1]), (self._big.shape[0], 1))

    SPOTS = ((120.0, 110.0, 0.3, 0.1, 30.0), (250.0, 20.0, -0.25, 0.0, 25.0))   # the second 20 px from the top: only
    # where the scene holds still is a residual believed so near the edge (EDGE_STILL; flyer 1's second bird)


class _DriftClip:
    """A scene drifting a third of a pixel a frame behind a pattern that stays on the sensor (PR135's trap, drawn as in
    test_measurement): held still over k frames, its speed found again over a second (`still_again`), and a spot crossing
    it."""
    H, W, n0, n1, fps = 480, 720, 1, 40, 30.0
    V = (-0.30, -0.14)

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(1119)
        scene = ndimage.gaussian_filter(rng.normal(0, 1, (self.H + 80, self.W + 80)), 4.0)
        self._scene = (scene * 400 + 128) * 0.15
        self._pattern = rng.normal(0, 1, (self.H, self.W)) * 6 + np.tile(rng.normal(0, 1, self.W) * 4, (self.H, 1))
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def grey(self, n):
        from scipy import ndimage
        g = ndimage.shift(self._scene, (self.V[1] * n, self.V[0] * n), order=3)[40:40 + self.H, 40:40 + self.W] + self._pattern
        yy, xx = self._yx
        return (g + 60 * np.exp(-0.5 * ((xx - 100 - 3.0 * n) ** 2 + (yy - 300 + 1.0 * n) ** 2) / 2.5 ** 2)).astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class _SlowPanClip:
    """A camera that follows its target pans a tenth of a pixel a frame (method section 95): a textured shore with sharp
    lights on it, a faint sensor pattern and new noise every frame, and a bird crossing. Lost at k and in a second's peak
    at zero, the pan is measured over the long reach, tested, and the still pass's frames are carried by it."""
    W, H, n0, n1, fps = 320, 240, 1, 100, 30.0
    PAN = (0.1, 0.0)
    LIGHTS = ((70.0, 70.0), (110.0, 170.0), (170.0, 120.0), (230.0, 60.0), (240.0, 190.0))

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(23)
        H, W = self.H, self.W + 60
        scene = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 3.0) * 120 + 90
        yy, xx = np.mgrid[0:H, 0:W]
        for x, y in self.LIGHTS:
            scene = scene + 200 * np.exp(-0.5 * ((xx - x - 30) ** 2 + (yy - y) ** 2) / 1.2 ** 2)
        self._scene = scene
        self._pattern = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 1.0) * 3
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def grey(self, n):
        from scipy import ndimage
        g = ndimage.shift(self._scene, (self.PAN[1] * (n - 1), self.PAN[0] * (n - 1)), order=3, mode="nearest")[:, 30:30 + self.W]
        yy, xx = self._yx
        g = g + self._pattern + np.random.default_rng(1000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 60 * np.exp(-0.5 * ((xx - 60 - 0.6 * n) ** 2 + (yy - 140 + 0.15 * n) ** 2) / 2.0 ** 2)).astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class _PanSpeedsUpClip(_SlowPanClip):
    """`_SlowPanClip`'s shore and lights under a pan of 0.1 px a frame that speeds up to (0.6, 0.3) at frame P: before P
    the long reach's pan is the average of the two, and each half's is measured too (method section 148)."""
    n1, P, FAST = 130, 80, (0.6, 0.3)

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(23)
        H, W = self.H + 120, self.W + 160
        scene = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 3.0) * 120 + 90
        yy, xx = np.mgrid[0:H, 0:W]
        for x, y in self.LIGHTS:
            scene = scene + 200 * np.exp(-0.5 * ((xx - x - 120) ** 2 + (yy - y - 60) ** 2) / 1.2 ** 2)
        self._scene = scene
        self._pattern = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 1.0) * 3
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def grey(self, n):
        from scipy import ndimage
        s, f = min(n, self.P) - 1, max(0, n - self.P)
        ox, oy = self.PAN[0] * s + self.FAST[0] * f, self.PAN[1] * s + self.FAST[1] * f
        g = ndimage.shift(self._scene, (oy, ox), order=3, mode="nearest")[60:60 + self.H, 120:120 + self.W]
        yy, xx = self._yx
        g = g + self._pattern + np.random.default_rng(1000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 60 * np.exp(-0.5 * ((xx - 60 - 0.6 * n) ** 2 + (yy - 140 + 0.15 * n) ** 2) / 2.0 ** 2)).astype(np.float32)


class _LoneTargetClip(_SlowPanClip):
    """A bare sky held still, a sensor's pattern, new noise every frame, and one bright target drifting 0.17 px a frame:
    over the long reach the registration finds the target, and the test refuses it as the background (method 95)."""

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(29)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 30.0) * 600 + 60
        self._pattern = (rng.normal(0, 3.0, (self.H, self.W)) + ndimage.gaussian_filter(rng.normal(0, 1.0, (self.H, self.W)), 2.0) * 12.0
                         + np.tile(rng.normal(0, 2.0, self.W), (self.H, 1)))
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def grey(self, n):
        yy, xx = self._yx
        g = self._sky + self._pattern + np.random.default_rng(2000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 120 * np.exp(-0.5 * ((xx - 120 - 0.17 * n) ** 2 + (yy - 110 - 0.03 * n) ** 2) / 2.5 ** 2)).astype(np.float32)


def _find_video(td, drawn, name):
    """A lossless video of a drawn clip's frames in 8 bits, and its Clip: frames read from disk as a person's are."""
    from PIL import Image
    from mcdonald import clip as clipmod
    src = Path(td) / f"src-{name}"
    src.mkdir()
    for n in range(drawn.n0, drawn.n1 + 1):
        Image.fromarray(np.clip(np.round(drawn.grey(n)), 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
    video = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", str(drawn.fps), "-i", str(src / "f%05d.png"), "-c:v", "ffv1",
                    "-pix_fmt", "gray", str(video)], check=True)
    return clipmod.Clip(video, Path(td) / f"frames-{name}")


def _find_cases(td):
    """(what, clip) for Find's search on the card: two drawn clips, and where ffmpeg is here the first as a video, read
    from its frames' bytes (`Clip.rgb8`, which the card makes grey itself)."""
    out = [("a scene sliding under the camera", _PanClip()), ("a still scene and a crawler", _StillClip()),
           ("a scene drifting behind a fixed pattern", _DriftClip()),
           ("a pan too slow for a second, measured over the long reach", _SlowPanClip()),
           ("a lone target in a bare sky, not the background", _LoneTargetClip()),
           ("a slow pan that speeds up, measured on the half of the reach that holds", _PanSpeedsUpClip())]
    if shutil.which("ffmpeg") is not None:
        out.append(("its frames on disk, their bytes sent to the card", _find_video(td, _PanClip(), "find")))
    return out


def test_finds_frames_on_the_card_are_the_cpus():
    """Find's search of each frame on the card (`propose._OnCard`: the card's grey, warps, residuals, smoothing, medians
    and the order of the maxima; the CPU's threads beside it for the background's phase correlations) gives every
    frame's peaks, the background's speed and whether the still pass looked, the same to the bit as `propose._frame`;
    and `find`'s list, row for row, as on the CPUs' pool."""
    print("\nFind's search on the card")
    from mcdonald import propose
    with tempfile.TemporaryDirectory() as td:
        for what, clip in _find_cases(td):
            masks = vf.static_masks(clip)
            bad, bad_still = propose.not_scene(clip, masks), propose.not_scene(clip, masks, propose.EDGE_STILL)
            frames = list(range(clip.n0 + propose.K, clip.n1 - propose.K + 1))
            with on(None):
                propose._init(clip, bad, propose.K, bad_still, True)
                ref = [propose._frame(n) for n in frames]
                rows = [p.to_dict() for p in propose.find(clip, masks, procs=2)]
            still = sum(r[3] for r in ref)
            again = sum(1 for n, r in zip(frames, ref) if abs(r[2][0] - (-0.30)) < 0.05)
            if isinstance(clip, _DriftClip):
                check(again > 0, "the drifting scene's speed is found again over a second on some frames", f"{again} frames")
            if isinstance(clip, (_SlowPanClip, _LoneTargetClip)):
                slow = type(clip) in (_SlowPanClip, _PanSpeedsUpClip)
                vx, vy = (0.1, 0.0) if slow else (0.17, 0.03)            # the pan; the lone target's own motion
                panned = sum(1 for r in ref if r[3] and abs(r[2][0] - vx) < 0.015 and abs(r[2][1] - vy) < 0.015)
                check(panned >= 30 if slow else panned == 0,
                      f"{what}: " + ("the pan is the background's speed on the frames the still pass looked at" if slow
                                     else "the target's motion is the background's on no frame"), f"{panned} frames")
            for c in the_cards():
                with find_on(c):
                    got = list(propose._card_frames(c, clip, frames, bad, bad_still, propose.K, 2, None, None, None, ""))
                    gpu.begin()
                    card_rows = [p.to_dict() for p in propose.find(clip, masks, procs=2)]
                    said, where = gpu.computed_on(), propose.searched_on()
                check(where == f"on the graphics card, {c.name}, as asked (--find-card yes)",
                      f"{c.name}, {what}: Find searched on the card, as asked", where)
                check(said is None, f"{c.name}, {what}: a case does not say a card took part, as its numbers are the CPU's",
                      str(said))
                same = sum(a == b for a, b in zip(ref, got))
                check(len(got) == len(ref) and same == len(ref), f"{c.name}, {what}: every frame's peaks and speed are the CPU's",
                      f"{same} of {len(ref)} frames; {sum(len(r[1]) for r in ref)} peaks; the still pass on {still}; "
                      f"the background's speed from `still_again` on {again}")
                check(card_rows == rows and len(rows) > 0, f"{c.name}, {what}: the list is the CPU pool's, row for row",
                      f"{len(card_rows)} rows against {len(rows)}")


def test_finds_peaks_on_the_card_are_the_cpus():
    """`propose._peaks_on` against `peaks` on residuals drawn to catch what its way of finding the maxima could get wrong:
    two maxima of exactly one value (the first in the frame's order is taken first), more than ten, maxima 21 to 32 px
    apart (a window reaches into the square set to zero about the one kept before), one at a corner, a plateau thousands
    of pixels over the threshold, an even and an odd count of pixels for the medians, and nothing above the floor."""
    print("\nFind's peaks on the card")
    from mcdonald import propose
    rng = np.random.default_rng(81)
    H, W = 200, 300
    yy, xx = np.mgrid[-8:9, -8:9]
    blob = (60 * np.exp(-0.5 * (xx ** 2 + yy ** 2) / 2.0 ** 2)).astype(np.float32)
    img = rng.normal(0, 0.8, (H, W)).astype(np.float32)
    for y, x in ((40, 50), (40, 150), (90, 74), (90, 100), (115, 128), (150, 40), (150, 160), (170, 220), (60, 240), (20, 270),
                 (180, 280), (130, 200)):
        img[y - 8:y + 9, x - 8:x + 9] += blob
    img[32:49, 42:59] += 0.5 * blob                               # the brightest two, (40, 50) and (40, 150) ...
    img[20:61, 130:171] = img[20:61, 30:71]                       # ... of the same values to the bit
    img[0:9, 0:9] += blob[8:, 8:]                                 # a maximum in the corner
    plateau = img.copy()
    plateau[100:170, 220:290] += 45.0
    bad = np.zeros((H, W), bool)
    bad[:5], bad[-5:], bad[:, :5], bad[:, -5:] = True, True, True, True
    odd = bad.copy()
    odd[60, 60] = True
    cases = {"twelve maxima, two of one value": (img, bad), "the medians of an odd count": (img, odd),
             "a plateau over the threshold": (plateau, bad), "nothing above the floor": (rng.normal(0, 0.3, (H, W)).astype(np.float32), bad)}
    thr = np.concatenate([rng.uniform(4.0, 300.0, 4000), np.float32(rng.uniform(4.0, 300.0, 1000)).astype(np.float64)])
    near = [(t, v) for t in thr for v in (np.float32(t), np.nextafter(np.float32(t), np.float32(-np.inf)),
                                           np.nextafter(np.float32(t), np.float32(np.inf)))]
    agree = all((v >= propose._at_least(t)) == (float(v) >= t) for t, v in near)
    check(agree, "a value in single precision is at or above the least single at or above a threshold exactly when it is at "
          "or above the threshold itself", f"{len(near)} values next to {len(thr)} thresholds")
    for c in the_cards():
        rows = rng.normal(0, 1, (3, 1001)).astype(np.float32)
        got = c.run(lambda: propose._medians_on(c, c.up(rows)) + propose._medians_on(c, c.up(rows[:, 1:])))
        ref = [np.median(r) for r in rows] + [np.median(r[1:]) for r in rows]
        check(all(a.dtype == b.dtype and a == b for a, b in zip(got, ref)), f"{c.name}: the medians are NumPy's, of an odd "
              "and an even count", str([float(x) for x in got[3:]]))
    tie = propose.peaks(img, bad)
    check(sum(1 for p in tie if p[1] == 40.0 or abs(p[1] - 40.0) < 1.0) == 2 and len({p[2] for p in tie if abs(p[1] - 40.0) < 1.0}) == 1,
          "the drawn residual has two maxima of one value among the ten", str([(round(p[0]), round(p[1]), p[2]) for p in tie][:4]))
    for c in the_cards():
        for what, (r, b) in cases.items():
            ref = propose.peaks(r, b)
            got = c.run(lambda: propose._peaks_on(c, [c.up(r)], c.up(b), c.up(np.flatnonzero(~b.ravel())))[0])
            check(got == ref, f"{c.name}: {what}", f"{len(ref)} peaks")


def test_finds_card_arithmetic_is_scipys_to_the_bit():
    """The card's own code for Find's frame is SciPy's arithmetic step for step, so its numbers are SciPy's to the last
    bit on every pixel: the Gaussian filter of a single-precision frame (each axis summed in double, as SciPy's symmetric
    branch pairs its taps, and kept in single), the linear shift with the nearest edge (each place and weight in double,
    the four products in SciPy's order), and the grey of a frame's bytes. NumPy stands in with SciPy itself, so this
    holds only a real card."""
    print("\nthe card's arithmetic for Find, to the bit")
    from scipy import ndimage
    from mcdonald import propose
    from mcdonald.clip import grey_of
    real = [c for c in the_cards() if c.real]
    if not real:
        print("  SKIP  no graphics card in this process: the stand-in's arithmetic is SciPy's own")
        return
    rng = np.random.default_rng(1118)
    frames = [rng.normal(100, 30, (H, W)).astype(np.float32) for H, W in ((37, 53), (240, 320), (1080, 1920), (12, 200))]
    frames.append(np.clip(frames[2] - 100, 0, None))                 # a residual: most of it zero
    # The same code in double precision, which SciPy keeps a double frame in: its sums are SciPy's before any rounding,
    # which single precision's one rounding at the end can hide (a sum taken in another order changes a last bit of a
    # double often, of a single seldom).
    frames += [rng.normal(100, 30, (240, 320)), np.clip(rng.normal(0, 30, (480, 640)), 0, None)]
    shifts = ((0.0, 0.0), (0.3, -0.7), (-12.25, 5.5), (100.6, -3.1), (-0.0001, 2e-9), (1.0, -1.0))
    for c in real:
        worst = {}
        for g in frames:
            for sigma in (0.8, 2.0, 6.0):
                got = c.run(lambda: c.down(propose._gaussian_on(c, c.up(g), sigma)))
                ref = ndimage.gaussian_filter(g, sigma)
                worst["gauss"] = worst.get("gauss", 0) + int(np.count_nonzero(got.view(np.uint8) != ref.view(np.uint8)))
            for dx, dy in shifts:
                got = c.run(lambda: c.down(propose._shift_on(c, c.up(g), dx, dy)))
                ref = ndimage.shift(g, (-dy, -dx), order=1, mode="nearest")
                worst["shift"] = worst.get("shift", 0) + int(np.count_nonzero(got.view(np.uint8) != ref.view(np.uint8)))
        rgb = rng.integers(0, 256, (1080, 1920, 3), dtype=np.uint8)
        got = c.run(lambda: c.down(propose._grey_on(c, c.up(rgb))))
        worst["grey"] = int(np.count_nonzero(got.view(np.uint32) != grey_of(rgb.astype(np.float32)).view(np.uint32)))
        pixels = sum(g.size for g in frames)
        check(worst["gauss"] == 0, f"{c.name}: the Gaussian filter is SciPy's on every pixel, in single precision and in double",
              f"{worst['gauss']} bytes of {3 * pixels} pixels differ (sigma 0.8, 2, 6; a frame shorter than the radius by SciPy)")
        check(worst["shift"] == 0, f"{c.name}: the shift is SciPy's on every pixel, in single precision and in double",
              f"{worst['shift']} bytes of {len(shifts) * pixels} pixels differ")
        check(worst["grey"] == 0, f"{c.name}: the grey of a frame's bytes is `grey_of`'s", f"{worst['grey']} of {rgb.shape[0] * rgb.shape[1]}")


def test_finds_search_on_the_card_as_it_goes_and_stopped():
    """The window's Find on the card: its list made as it goes (a list after each block, what the frame says of a peak
    asked as each list is made) ends with the list made once on the CPUs, row for row; and Stop ends it between frames,
    the card's threads ended."""
    print("\nFind on the card, as the window runs it")
    from mcdonald import propose
    clip = _PanClip()
    masks = vf.static_masks(clip)
    with on(None):
        rows = [p.to_dict() for p in propose.find(clip, masks, procs=2)]
    for c in the_cards():
        with find_on(c):
            lists = list(propose.search(clip, masks, procs=2, block=8, show=0.0))
        check(len(lists) >= 2 and [p.to_dict() for p in lists[-1][2]] == rows,
              f"{c.name}: lists as it goes, and the last is the CPU's", f"{len(lists)} lists")
        seen = []
        before = threading.active_count()
        try:
            with find_on(c):
                list(propose.search(clip, masks, procs=2, block=8, show=False, progress=lambda *a: seen.append(a),
                                    stop=lambda: len(seen) > 12))
            stopped = False
        except progress.Stopped:
            stopped = True
        time.sleep(0.2)
        check(stopped and threading.active_count() <= before, f"{c.name}: Stop ends it, and its threads with it",
              f"threads {before} before, {threading.active_count()} after")


def test_finds_card_that_stops_hands_over_to_the_cpus():
    """A card that refuses part-way through Find's search: said once, and the frames not yet searched go to a pool of
    CPUs, so the list is the CPU's, row for row."""
    print("\nFind on a card that stops")
    from mcdonald import propose
    clip = _PanClip()
    masks = vf.static_masks(clip)
    with on(None):
        rows = [p.to_dict() for p in propose.find(clip, masks, procs=2)]
    c = gpu.stand_in()
    c.errors = (MemoryError, RuntimeError)
    calls = [0]
    plain = c.run

    def failing(fn, *a, **kw):
        calls[0] += 1
        if calls[0] == 30:
            raise RuntimeError("CUDA_ERROR_LAUNCH_FAILED (a drawn one)")
        return plain(fn, *a, **kw)
    c.run = failing
    err = io.StringIO()
    gpu._told = False
    with contextlib.redirect_stderr(err), find_on(c):
        got = [p.to_dict() for p in propose.find(clip, masks, procs=2)]
    said = err.getvalue()
    check(got == rows and calls[0] >= 30, "the list is the CPU's, row for row", f"the card stopped at its call {calls[0] if calls[0] < 30 else 30}")
    check(said.count("the graphics card stopped") == 1, "said once", said.strip()[:120])
    gpu._told = False


# The crossover grid the rule was drawn from (docs/method.md, section 82.1; jobs 12893, 12894, 12895, 12949): frame width,
# height, the pool's workers, and how many times as fast the card made Find's whole list as the pool did (the pool's
# time over the card's, each the mean of two runs, CPU, card, card, CPU in one job step), a row a clip: IR_BIRD_005 and
# IR_DRONE_001, V_AIRPLANE_031 and flyer 5 1-400, PR051 1-300 and PR135 200-500, PR149 1-120, PR113 348-471, PR144 300-500.
FIND_GRID = (
    (320, 256, 2, 1.22), (320, 256, 2, 1.65), (320, 256, 4, 0.94), (320, 256, 4, 0.96), (320, 256, 8, 0.65),
    (320, 256, 8, 0.60), (320, 256, 12, 0.54), (320, 256, 12, 0.48), (320, 256, 16, 0.49), (320, 256, 16, 0.41),
    (320, 256, 24, 0.46), (320, 256, 24, 0.38), (320, 256, 32, 0.41), (320, 256, 32, 0.33), (320, 256, 64, 0.42),
    (320, 256, 64, 0.38), (640, 512, 2, 3.48), (640, 512, 2, 4.33), (640, 512, 4, 2.46), (640, 512, 4, 3.08),
    (640, 512, 8, 1.43), (640, 512, 8, 1.72), (640, 512, 12, 1.12), (640, 512, 12, 1.34), (640, 512, 16, 0.87),
    (640, 512, 16, 0.97), (640, 512, 24, 0.68), (640, 512, 24, 0.77), (640, 512, 32, 0.57), (640, 512, 32, 0.60),
    (640, 512, 64, 0.51), (640, 512, 64, 0.49), (1280, 720, 2, 2.51), (1280, 720, 2, 2.84), (1280, 720, 4, 2.23),
    (1280, 720, 4, 2.54), (1280, 720, 8, 1.74), (1280, 720, 8, 1.82), (1280, 720, 12, 1.50), (1280, 720, 12, 1.50),
    (1280, 720, 16, 1.27), (1280, 720, 16, 1.26), (1280, 720, 24, 1.11), (1280, 720, 24, 1.08),
    (1280, 720, 32, 0.95), (1280, 720, 32, 0.87), (1280, 720, 64, 0.85), (1280, 720, 64, 0.76),
    (1920, 1028, 2, 2.64), (1920, 1028, 4, 2.43), (1920, 1028, 8, 2.10), (1920, 1028, 12, 1.78),
    (1920, 1028, 16, 1.56), (1920, 1028, 24, 1.45), (1920, 1028, 32, 1.17), (1920, 1028, 64, 1.02),
    (1920, 1080, 2, 3.10), (1920, 1080, 2, 2.55), (1920, 1080, 4, 2.88), (1920, 1080, 4, 2.37),
    (1920, 1080, 8, 2.29), (1920, 1080, 8, 1.98), (1920, 1080, 12, 1.97), (1920, 1080, 12, 1.69),
    (1920, 1080, 16, 1.66), (1920, 1080, 16, 1.46), (1920, 1080, 24, 1.48), (1920, 1080, 24, 1.29),
    (1920, 1080, 32, 1.22), (1920, 1080, 32, 1.08), (1920, 1080, 64, 1.08), (1920, 1080, 64, 1.00),
)
FIND_GRID_CLOSE = 0.05      # a cell within this of even may fall on either side of the line: two runs of one kind were
                            # a median 1.1 % apart, and 5.6 % at the 90th percentile
# Cells the line is known to get wrong, and why: 1280 x 720 at 32 workers, where the card is chosen and PR135's pool was
# 13 % faster (PR051's 5 %). Any line high enough to send them to the pool (over 28,800 pixels a worker) sends 640 x 512
# at 12 workers there too, where the card was 12 % (V_AIRPLANE_031) and 34 % (flyer 5) faster.
FIND_GRID_KNOWN = {(1280, 720, 32)}


def _find_grid_loss(rule):
    """How much longer than the faster of the two each cell of FIND_GRID takes where `rule` (pixels, workers) chooses:
    the worst over the cells."""
    worst = 0.0
    for w, h, n, x in FIND_GRID:
        card = rule(w * h, n)
        worst = max(worst, 1 / x - 1 if card and x < 1 else x - 1 if not card and x > 1 else 0.0)
    return worst


def test_find_searches_where_it_was_measured_faster():
    """Where Find searches when a person has not said (`propose.card_faster`): on every cell of the crossover grid where
    one of the two was clearly faster, the faster one; and the line only moves one way, the card taken for a larger
    frame and left for more CPUs."""
    print("\nwhere Find searches: the one measured faster")
    from mcdonald import propose
    wrong = [(w, h, n, x) for w, h, n, x in FIND_GRID
             if abs(x - 1) > FIND_GRID_CLOSE and propose.card_faster(w * h, n) != (x > 1) and (w, h, n) not in FIND_GRID_KNOWN]
    known = [(w, h, n, x) for w, h, n, x in FIND_GRID if (w, h, n) in FIND_GRID_KNOWN and propose.card_faster(w * h, n) != (x > 1)]
    close = sum(1 for *_, x in FIND_GRID if abs(x - 1) <= FIND_GRID_CLOSE)
    check(len(FIND_GRID) > 0 and not wrong, "the rule takes the faster of the card and the CPUs' pool on every cell of the "
          f"measured grid where one was faster by more than {FIND_GRID_CLOSE:.0%}, but the cells known not to fit a line",
          f"{len(FIND_GRID) - close} cells clear, {close} close; wrong: {wrong[:4]}; known: {known}")
    worst = _find_grid_loss(propose.card_faster)
    least = min(_find_grid_loss(lambda p, n, per=per: p >= per * max(n, 1)) for per in range(5_000, 100_001, 250))
    check(worst <= least + 1e-9 and worst < 0.15, "and no line of its form (the card where a frame has so many pixels for "
          "each worker) loses less on its worst cell", f"worst {worst:.1%}, the least of any line {least:.1%}")
    sizes, counts = [w * h for w, h in ((160, 128), (320, 256), (640, 512), (1280, 720), (1920, 1080), (3840, 2160))], (0, 1, 2, 4, 8, 16, 32, 64, 88)
    grows = all(propose.card_faster(b, n) >= propose.card_faster(a, n) for n in counts for a, b in zip(sizes, sizes[1:]))
    falls = all(propose.card_faster(p, m) <= propose.card_faster(p, n) for p in sizes for n, m in zip(counts, counts[1:]))
    check(grows and falls, "a larger frame is never taken from the card, nor more CPUs given it",
          "; ".join(f"{n}: {sum(propose.card_faster(p, n) for p in sizes)} of {len(sizes)} sizes" for n in (1, 4, 16, 32, 64)))


def test_a_search_goes_where_the_rule_says():
    """A search left to the rule (`search_on` in `propose.search`) on a drawn clip of 320 x 240 (76,800 pixels): with
    one worker it searches on the card (76,800 >= 25,000), with four on the pool (under 100,000), and the list is the
    same, row for row; with the card asked for, on the card at four workers too."""
    print("\nwhere Find searches, in a search")
    from mcdonald import propose
    clip = _PanClip()
    masks = vf.static_masks(clip)
    with on(None):
        rows = [p.to_dict() for p in propose.find(clip, masks, procs=4)]
    got = {}
    for c in the_cards():
        for procs, asked in ((1, None), (4, None), (4, "yes")):
            with environment(**{propose.FIND_CARD_VAR: asked}), on(c):
                listed = [p.to_dict() for p in propose.find(clip, masks, procs=procs)]
                got[(c.name, procs, asked)] = (propose.searched_on(), listed == rows)
        one, four, yes = (got[(c.name, 1, None)], got[(c.name, 4, None)], got[(c.name, 4, "yes")])
        n = progress.workers(4, clip.W * clip.H)              # four, where this computer has them (a Mac runner has 3)
        check(one[0] == f"on the graphics card, {c.name}, which on frames this size is faster than 1 CPU core"
              and four[0] == (f"on {n} CPU cores, which on frames this size are faster than a graphics card" if n >= 4 else
                              f"on the graphics card, {c.name}, which on frames this size is faster than {n} CPU core{'s' if n != 1 else ''}")
              and yes[0] == f"on the graphics card, {c.name}, as asked (--find-card yes)",
              f"{c.name}: the card with one worker, the pool with four, the card with four where it is asked for",
              f"{one[0]!r}; {four[0]!r}")
        check(one[1] and four[1] and yes[1] and len(rows) > 0, f"{c.name}: the same list each way, row for row",
              f"{len(rows)} rows")


def test_a_persons_choice_of_where_find_searches_comes_first():
    """--find-card yes puts Find on the card where the rule would not, --find-card no and --gpu none on the CPUs where it
    would; with no card in use, or propose.ON_CARD off, the CPUs; and each says where, and why, for the log."""
    print("\nwhere Find searches: a person's choice first")
    from mcdonald import propose
    c = gpu.stand_in()
    big, small = 3840 * 2160, 64 * 48                 # the card's on any CPUs; the CPUs' on any
    got = {}
    for asked in (None, "yes", "no", "auto", "always", "never", "maybe"):
        with environment(**{propose.FIND_CARD_VAR: asked}), on(c):
            got[asked] = (propose.find_card_asked(), propose.search_on(big, 32) is c, propose.searched_on(),
                          propose.search_on(small, 4) is c, propose.searched_on())
    check([got[a][:2] + got[a][3:4] for a in (None, "auto", "maybe")] == [("auto", True, False)] * 3,
          "by default (and for a word it does not know) the rule: the card for a large frame, the CPUs for a small one",
          f"{got[None][2]!r}; {got[None][4]!r}")
    check(got["yes"][:2] + got["yes"][3:4] == ("yes", True, True) and got["always"][0] == "yes"
          and got["yes"][4] == f"on the graphics card, {c.name}, as asked (--find-card yes)",
          "--find-card yes: the card for any frame", got["yes"][4])
    check(got["no"][:2] + got["no"][3:4] == ("no", False, False) and got["never"][0] == "no"
          and got["no"][2] == "on 32 CPU cores, as asked (--find-card no)", "--find-card no: the CPUs for any frame", got["no"][2])
    with environment(**{propose.FIND_CARD_VAR: "yes", gpu.GPU_VAR: gpu.NONE}):
        none = (propose.search_on(big, 8), propose.searched_on())
    with environment(**{propose.FIND_CARD_VAR: "yes", gpu.GPU_VAR: None}), on(None):
        no_card = (propose.search_on(big, 8), propose.searched_on())
    was = propose.ON_CARD
    try:
        propose.ON_CARD = False
        with on(c):
            off = propose.search_on(big, 8)
    finally:
        propose.ON_CARD = was
    check(none == (None, "on 8 CPU cores: the CPU only was chosen (--gpu none)") and no_card[0] is None
          and no_card[1].startswith("on 8 CPU cores: no graphics card in use") and off is None,
          "--gpu none, no card in use, or ON_CARD off: the CPUs, whatever was asked of Find", f"{none[1]!r}; {no_card[1]!r}")
    with environment(**{propose.FIND_CARD_VAR: None}):
        errors = []
        for v in ("maybe", "2"):
            try:
                propose.choose_find_card(v)
            except ValueError as e:
                errors.append(str(e))
        propose.choose_find_card("no")
        set_no = os.environ.get(propose.FIND_CARD_VAR)
        propose.choose_find_card("auto")
        unset = propose.FIND_CARD_VAR not in os.environ
        rest = cli.take_find_card(["look", "PR113", "--find-card", "yes", "--propose"])
        by_cli = os.environ.get(propose.FIND_CARD_VAR)
        rest2 = cli.take_find_card(["--find-card=no", "batch"])
        by_cli2 = os.environ.get(propose.FIND_CARD_VAR)
        for argv in (["look", "--find-card"], ["--find-card", "--json", "look"], ["--find-card=sometimes", "look"]):
            try:
                cli.take_find_card(argv)
            except ValueError as e:
                errors.append(str(e))
    check(set_no == "no" and unset and rest == ["look", "PR113", "--propose"] and by_cli == "yes" and rest2 == ["batch"]
          and by_cli2 == "no", "--find-card WHEN and --find-card=WHEN are taken out wherever they are, and put in the "
          "environment; auto leaves it unset", f"{rest}, {by_cli!r}, {by_cli2!r}")
    check(len(errors) == 5 and all("--find-card takes auto, yes or no" in e for e in errors),
          "a word it does not know is refused, saying which it knows", errors[0] if errors else "")


def test_zz_the_summed_area_tables_are_the_same_on_the_card():
    """2026-11-19 (method section 94): the summed-area tables (`forensics.integral`) are made in one array, in place: the
    same tables to the bit as the plain cumulative sums of a padded copy. And since G9.2 (0.6.0) the card's tables are
    the CPU's to the bit too (`_integral_on`: the two cumulative sums in NumPy's order, by the card's own code), so each
    placement's norm, and whether a box is flat, are the same on both. Named to sort last; its own draws."""
    print("\nthe summed-area tables")
    rng = np.random.default_rng(20261119)
    old = lambda a: np.cumsum(np.cumsum(np.pad(np.asarray(a, dtype=np.float64), ((1, 0), (1, 0))), 0), 1)
    arrays = [rng.normal(0, 30, (1080, 1920)).astype(np.float32), rng.normal(5, 1e4, (37, 53)), rng.random((61, 47)) < 0.2,
              rng.integers(0, 255, (1, 9)).astype(np.uint8), rng.normal(0, 1, (7, 1)).astype(np.float32)]
    same = lambda x, y: x.shape == y.shape and x.dtype == y.dtype and bool((x.view(np.int64) == y.view(np.int64)).all())
    check(all(same(vf.integral(a), old(a)) for a in arrays)
          and all(same(vf.integral(a, square=True), old(np.asarray(a, dtype=np.float64) ** 2)) for a in arrays[:2] + arrays[3:]),
          "a summed-area table made in place is the plain one to the last bit: a 1080p frame, large values, a mask, bytes, "
          "a row and a column, and each one's square")
    for c in the_cards():
        got = [c.run(lambda a=a, sq=sq: c.down(vf._integral_on(c, c.up(a), square=sq))) for a in arrays for sq in (False, True)
               if not (sq and a.dtype == bool)]
        want = [vf.integral(a, square=sq) for a in arrays for sq in (False, True) if not (sq and a.dtype == bool)]
        check(all(same(g, w) for g, w in zip(got, want)), f"{c.name}: the card's tables are the CPU's to the last bit, each one")


def main():
    print("mcDonald UAP Toolkit — computing on a graphics card")
    for name in sorted(name for name, fn in globals().items() if name.startswith("test_") and callable(fn)):
        globals()[name]()
    gpu.forget()
    print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED: ' + ', '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252
        _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
