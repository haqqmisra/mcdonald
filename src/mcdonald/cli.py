"""`mcdonald <command>` — the command line.

Each subcommand is one question about a clip. They are deliberately separate:
the answers are not a pipeline yet, and a tool that cannot decide something
should say so rather than hand a number to the next stage.
"""
import sys

from . import __version__
from .clip import EXIT_CODES, EXIT_INPUT, EXIT_MISSING, EXIT_USAGE, MissingTool, NotAVideo, Stop, require_ffmpeg

COMMANDS = {
    "setup": ("run once after installing: is everything here, and what next?", "mcdonald.setup_cli"),
    "readme": ("print the technical README (for AI agents): every command, and how each step works", "mcdonald.readme_cli"),
    "run": ("every stage on one clip, into one case report", "mcdonald.run"),
    "batch": ("many videos with nobody looking: every frame searched, each lasting spot followed, measured and reported", "mcdonald.batch"),
    "look": ("see the clip with no window: an overview, a frame's candidates, a place enlarged", "mcdonald.look"),
    "edits": ("a video's pieces before anything is measured: cuts, title cards, replays, slowed stretches, drawn annotations",
              "mcdonald.edits"),
    "mark": ("say which spot is the object: in a window, or with --set and no window", "mcdonald.mark"),
    "stabilize": ("a screen filmed by a phone: hold the display still, and write the display's own video", "mcdonald.stabilize"),
    "layers": ("how does the background move, and in how many layers?", "mcdonald.layers"),
    "scene": ("does the scene move under the sensor's pattern? a reading of whole blocks of frames, for what `layers` holds still", "mcdonald.scene"),
    "stars": ("a night sky: does a point of light move against the stars, or hold still with them?", "mcdonald.stars"),
    "sky": ("what was in the sky for a time and place: the Sun, Moon, planets and bright stars; what lay near a direction", "mcdonald.sky"),
    "integrity": ("has the clip been altered, was the object added?", "mcdonald.integrity"),
    "tracksheet": ("every frame tiled, with the tracked object circled", "mcdonald.tracksheet"),
    "symbology": ("boresight, north pointer, corner brackets -- the overlay's own readings", "mcdonald.symbology"),
    "comotion": ("does the object move WITH the texture around it, or THROUGH it?", "mcdonald.comotion"),
    "groups": ("is the object several points, and do they keep their places?", "mcdonald.groups"),
    "flicker": ("does its brightness beat -- and is the beat the object's, or the video's?", "mcdonald.flicker"),
    "aspect": ("does it look the same from every side? its brightness and size against its heading (a sphere's do not follow it)", "mcdonald.aspect"),
    "tether": ("does something hang under the object -- a line, a payload -- and does it swing?", "mcdonald.tether"),
    "audio": ("what the sound track records: the codec, a supply's hum, a propeller -- and where each folds", "mcdonald.audio"),
    "capture": ("record a camera, a microphone or both, to a file measured like any other, with a record of how it was made",
                "mcdonald.capture"),
    "waves": ("the sea as a ruler: metres per pixel from the dispersion of its waves (no field of view, no range)", "mcdonald.waves"),
    "slew": ("k from the camera's own slew: the scene's shift against the north pointer's turn", "mcdonald.slew"),
    "zoom": ("the camera's zoom states: where its field changes in a burst of blank frames, and by how much", "mcdonald.zoom"),
    "phone": ("what a phone wrote down about its clip: the zoom and its shift on every frame, the lens, the file's history", "mcdonald.phone"),
    "focus": ("sharp means far: a floor on range from the object being as sharp as the scene's points", "mcdonald.focus"),
    "streak": ("the dash a fast object draws in one frame: the exposure, its centres and flux, and a flicker far above the frame rate", "mcdonald.streak"),
    "haze": ("the air as a ruler: a dark object's contrast in daytime haze bounds its range (no k, no motion)", "mcdonald.haze"),
    "horizon": ("the sea's horizon as a ruler: a range bound below it, a height above it (no motion, no known size)", "mcdonald.horizon"),
    "camera": ("what the camera did: a zoom inside the track, the rate's steps at its own events, a track let go", "mcdonald.camera"),
    "readout": ("a number the overlay prints, timed to the frame: its ticks, their rate, and what holding still cannot rule out", "mcdonald.readout"),
    "redact": ("black out boxes in a video and change nothing else: every other pixel, each frame's time, the sound; "
               "--check says what any copy changed", "mcdonald.redact"),
    "versions": ("several copies of one clip side by side: which keeps the most, where their frames differ", "mcdonald.versions"),
    "events": ("the overlay's own events, found: a readout's changes, a clock's ticks, the gate, the picture's steps", "mcdonald.events"),
    "kinematics": ("v_px -> omega -> what the motion permits (bounds, not a speed)", "mcdonald.kinematics_cli"),
    "drift": ("did it drift with the wind? its height, the winds, its beat; and other evidence: its pieces, its fall",
              "mcdonald.drift"),
    "report": ("a case's report again, from its _case.json: --i-looked once the track sheet is looked at", "mcdonald.case_cli"),
    "segments": ("the segments of a video with results, a folder each: what each report says, and where", "mcdonald.segments"),
    "clear": ("start a case over: what its results folder holds is set aside in a dated folder, and nothing is deleted", "mcdonald.clear"),
    "share": ("one file to send someone: a video's results, the part to look at, and the notes", "mcdonald.share"),
    "plant": ("write synthetic objects into a stretch of a video, with a table of where each is: a test of what the search can find",
              "mcdonald.plant"),
    "noise": ("what the background beside every object of a batch does: how often noise alone beats as strongly, and which beats stand",
              "mcdonald.noisemodel"),
    "rank": ("a batch's objects held against known classes: the record's defects first, then how unlike each class each one is",
             "mcdonald.rank"),
}

USAGE = f"""mcdonald {__version__} — measurement tools for single-sensor video of unidentified objects

For the graphical interface, type `mcdonald-gui`: it walks you through each
step of the analysis.

usage: mcdonald [--cpus N] [--gpu CARD] [--find-card WHEN] <command> [options] VIDEO

commands:
""" + "".join(f"  {n:<12} {d}\n" for n, (d, _) in COMMANDS.items()) + """
VIDEO is a path to any video file, or a PURSUE record id such as PR113 (the
video is downloaded the first time); MCDONALD_CATALOG names another catalog.
New here? `mcdonald setup` checks this computer and says what to do next.

Results go to a case directory: --out DIR, else ./<tag> -- for a segment named with
--n0/--n1, its own folder in it, ./<tag>/segment-<n0>-<n1> (`mcdonald segments VIDEO` lists them).
`mcdonald <command> --help` for a command's options; `mcdonald readme` for all
of it; `mcdonald readme method` for what the measurements mean and how each one
fails; `mcdonald readme agents` for doing the whole job from here with no window.

--cpus N (before or after the command) lets it use at most N of this computer's
CPU cores; the default is all of them (a batch job's allocation, not the
machine), to 32 on a larger computer, since more measure no sooner (a larger N
is used as given). MCDONALD_CPUS=N in the environment says the same.

--gpu CARD says which graphics card computes, where a step can use one: a
card's name or part of it, its number, or `none` for the CPU only. The default
is the first NVIDIA card found, if the add-on for it (CuPy) is installed:
`mcdonald setup --install-gpu` installs it. With no card every step runs on
the CPU and gives the same measurement. MCDONALD_GPU in the environment says
the same; `mcdonald setup` says which card is in use.

--find-card WHEN says where Find (`look --propose`, `batch`) searches the
frames when a graphics card is in use. Its list is the same either way, to the
last digit: only the time differs. `auto`, the default, uses the card where it
was measured to be faster: where a frame has at least 25,000 pixels for each CPU
core Find uses (with 32 cores, frames of 1280 by 720 and larger; with fewer
cores, smaller frames too). `yes` uses the card for frames of any size, and `no`
the CPU cores. MCDONALD_FIND_CARD in the environment says the same; `look
--propose` says where Find searched.

Every command takes --json: one object on stdout (command, inputs, clip, files,
results, no_power, needs, exit, error), and everything else on stderr. `results`
holds the command's findings as fields -- numbers, not sentences -- and what it
printed for a person beside them as `said`.

""" + EXIT_CODES


def utf8_streams():
    """Print in UTF-8 whatever the stream: a pipe or a redirected file on Windows is cp1252 by
    default, and the lines the commands print have → and θ in them. A terminal is unchanged."""
    for s in (sys.stdout, sys.stderr):
        if s is not None and (s.encoding or "").lower().replace("-", "") != "utf8":
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


def take_cpus(argv):
    """`--cpus N` or `--cpus=N`, wherever it is, taken out of `argv` (no command has an option of that
    name) and put where every pool of this process and its children will see it (`progress.limit_cpus`).
    The message of a ValueError says what was wrong with it."""
    from .progress import limit_cpus
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--cpus" or a.startswith("--cpus="):
            if a == "--cpus":
                if i + 1 >= len(argv):
                    raise ValueError("--cpus needs a number: the most CPU cores to use")
                value, i = argv[i + 1], i + 2
            else:
                value, i = a.split("=", 1)[1], i + 1
            if not value.strip().isdigit() or int(value) < 1:
                raise ValueError(f"--cpus needs a whole number above 0, not {value!r}")
            limit_cpus(int(value))
        else:
            rest.append(a)
            i += 1
    return rest


def take_gpu(argv):
    """`--gpu CARD` or `--gpu=CARD`, wherever it is, taken out of `argv` (no command has an option of that name) and
    put where this process and its children will see it (`gpu.choose`): a card's name or part of it, its number, or
    `none`. The message of a ValueError says what was wrong with it."""
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--gpu" or a.startswith("--gpu="):
            if a == "--gpu":
                if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
                    raise ValueError("--gpu needs a graphics card's name or number, or `none` for the CPU only")
                value, i = argv[i + 1], i + 2
            else:
                value, i = a.split("=", 1)[1], i + 1
            if not value.strip():
                raise ValueError("--gpu needs a graphics card's name or number, or `none` for the CPU only")
            from . import gpu
            gpu.choose(value)
        else:
            rest.append(a)
            i += 1
    return rest


def take_find_card(argv):
    """`--find-card WHEN` or `--find-card=WHEN`, wherever it is, taken out of `argv` (no command has an option of that
    name) and put where this process and its children will see it (`propose.choose_find_card`): `auto` (where the card
    is faster), `yes` or `no`. The message of a ValueError says what was wrong with it."""
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--find-card" or a.startswith("--find-card="):
            if a == "--find-card":
                if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
                    raise ValueError("--find-card takes auto, yes or no")
                value, i = argv[i + 1], i + 2
            else:
                value, i = a.split("=", 1)[1], i + 1
            from .propose import choose_find_card
            choose_find_card(value)
        else:
            rest.append(a)
            i += 1
    return rest


def main(argv=None):
    utf8_streams()
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        argv = take_find_card(take_gpu(take_cpus(argv)))
    except ValueError as e:
        print(f"mcdonald: {e}", file=sys.stderr)
        return EXIT_USAGE
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE, end="")
        return 0
    if argv[0] in ("-V", "--version"):
        print(__version__)
        return 0

    cmd = argv[0]
    if cmd not in COMMANDS:
        print(f"mcdonald: unknown command {cmd!r}\n", file=sys.stderr)
        print(USAGE, end="", file=sys.stderr)
        return EXIT_USAGE

    if cmd == "setup":                                    # it says what is missing, ffmpeg included: nothing is required first
        from . import setup_cli
        return setup_cli.main(argv[1:])
    if cmd == "readme":                                   # nor to read the documents
        from . import readme_cli
        return readme_cli.main(argv[1:])

    import importlib
    from . import update
    check = update.Check()                                # asked of GitHub while the command runs; said after it
    mod = importlib.import_module(COMMANDS[cmd][1])
    # Each tool parses sys.argv itself, so present it the command's own tail.
    sys.argv = [f"mcdonald {cmd}"] + argv[1:]
    code, error = _run(mod)
    if error and "--json" in argv[1:]:                    # it stopped before it could print its envelope
        from .report import emit, envelope
        emit(envelope(cmd, {"argv": argv[1:]}, exit_code=code, error=error))
    update.tell_cli(check)
    return code


def _run(mod):
    """(exit code, the sentence that went with it). An expected failure is a sentence and
    a code from clip.EXIT_CODES; anything else is a bug, and is left to raise."""
    try:
        require_ffmpeg()
        return (mod.main() or 0), None
    except MissingTool as e:
        code, error = EXIT_MISSING, str(e)
    except Stop as e:
        code, error = e.exit_code, str(e)
    except (NotAVideo, FileNotFoundError) as e:
        code, error = EXIT_INPUT, str(e)
    except SystemExit as e:                               # argparse's (a number), or a module's own message
        if not isinstance(e.code, str):
            return (e.code or 0), None
        code, error = (EXIT_MISSING if "window" in e.code or "display" in e.code else EXIT_INPUT), e.code
    print(f"mcdonald: {error}", file=sys.stderr)
    return code, error


if __name__ == "__main__":
    sys.exit(main())
