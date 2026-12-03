"""Write the corpus noise model's table that ships inside the package, from a model's folder.

A report quotes a beat's centile against the backgrounds beside objects in the other PURSUE videos (docs/method.md
section 132; open question C4, answered 2026-11-28). Someone who installs mcdonald has no data folder, so the reading
cannot need the model of record (`noise/` in the reference-data folder, method section 63). `src/mcdonald/
noise_backgrounds.npz` is what the package knows without it: every background aperture the model keeps, with its video,
the four inputs of its stratum and its strongest share in each half-hertz bin over its whole stretch and in each 2-s
window (`noisemodel.ship`, which says what it keeps, drops and how it codes a share). Its `meta` records the model's
files by their SHA-256, the date the model was made and the videos it was made on.

    python3 tools/ship_noise.py                    # from $MCDONALD_DATA/noise (the model of record)
    python3 tools/ship_noise.py MODEL_DIR [--out FILE]

Run it when the model of record is made again. tests/test_noise.py holds the shipped table to the data folder's model
where the folder is there: made again, the same arrays; read, the same centiles to within the code's step.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent / "tests"))

from mcdonald import noisemodel  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model", nargs="?", help="the model's folder (default: the reference-data folder's noise/)")
    ap.add_argument("--out", default=str(noisemodel.PACKAGED), help="the table to write (default: the package's own)")
    a = ap.parse_args(argv)
    if a.model:
        d = Path(a.model)
    else:
        import reference_data
        d = reference_data.root() / "noise"
    if not (d / noisemodel.MODEL).exists():
        sys.exit(f"{d}: no {noisemodel.MODEL} here")
    noisemodel.ship(d, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
