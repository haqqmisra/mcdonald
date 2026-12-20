"""The smear table in `mcdonald.perbeat`, measured: what a fitted width reads of a rod that trails a fading tail.

A bolometer has no shutter. Each pixel answers with a time constant tau, so a moving object leaves a tail that fades
behind it, with a length scale of its speed in the picture times tau; it is not an even blur over one frame. Here a
rod of length L lies along the travel, a tail of scale s trails it, and the camera's blur is small. The stamp is
drawn finely and binned, centred on its light, and fitted by `aspect.gauss_fit`, the elliptical Gaussian the flyer
widths come from. The fitted long axis (FWHM, 2.355 sigma) over the rod's alone is G(s / L), and G depends on s / L
only, so the rod is drawn as large as the fit allows: smaller drawings move G by under 1.3 % up to s / L = 2.

    python3 tools/perbeat_smear.py          # prints the table perbeat.SMEAR holds
    python3 tools/perbeat_smear.py --cross  # prints the table perbeat.LEAST holds (about 20 minutes)

The second part draws a cross, a rod across the travel (the span) and one along it (the body), and compares its fitted
long axis with the body's alone. A cross is rounder than a rod, so the fit can read less than the body: the least is
what `perbeat.limits` takes for the top of the band. The wings are drawn from as bright as the body to a tenth as
bright, the body 4 to 16 px long, and the blur 0.5 to 2 px. With a fading tail behind the cross the fit reads more of
the body and not less (drawn for tails of 0.2 to 2 body lengths), so the table without a tail is the least.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald.aspect import gauss_fit  # noqa: E402
from mcdonald.perbeat import SMEAR  # noqa: E402

FINE = 8          # each pixel is drawn as FINE x FINE
GRID = (0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0)
WINGS = (0.1, 0.25, 0.5, 0.75, 1.0)                       # the wings' brightness over the body's
RATIOS = (0.25, 0.5, 0.75, 0.9, 1.0, 1.25, 1.5, 2.0, 4.0)  # the span that shows over the body that shows
BODIES, BLURS = (4, 6, 8, 12, 16), (0.5, 0.75, 1.0, 1.5, 2.0)


def stamp(length, smear, span=0.0, blur=0.5, n=121):
    """A rod of `length` px along x and one of `span` px across it, a fading tail of scale `smear` px trailing along
    x, and a Gaussian blur of `blur` px (sigma): drawn finely, binned to n x n pixels, centred on its light."""
    N = n * FINE
    x = (np.arange(N) - N / 2 + 0.5) / FINE
    X, Y = np.meshgrid(x, x)
    img = np.zeros((N, N))
    thin = 0.5 / FINE
    img[(abs(Y) <= thin) & (abs(X) <= length / 2)] = 1.0
    if span:
        img[(abs(X) <= thin) & (abs(Y) <= span / 2)] = 1.0
    if smear > 0:
        d = np.arange(0, min(int(12 * smear * FINE) + 1, N)) / FINE
        k = np.exp(-d / smear)
        k /= k.sum()
        kernel = np.zeros(2 * N)
        kernel[:len(k)] = k
        img = np.fft.irfft(np.fft.rfft(img, n=2 * N, axis=1) * np.fft.rfft(kernel), axis=1)[:, :N]
    g = np.exp(-0.5 * (np.arange(-4 * blur * FINE, 4 * blur * FINE + 1) / (blur * FINE)) ** 2)
    g /= g.sum()
    img = np.apply_along_axis(lambda r: np.convolve(r, g, "same"), 1, img)
    img = np.apply_along_axis(lambda r: np.convolve(r, g, "same"), 0, img)
    out = img.reshape(n, FINE, n, FINE).sum((1, 3))
    cx = (out.sum(0) * np.arange(n)).sum() / out.sum() - (n - 1) / 2
    return np.roll(out, -int(round(cx)), axis=1)


def fitted(img):
    """The fitted long axis (FWHM, px) and whether it lies along the travel."""
    f = gauss_fit(img * 100 / img.max())
    return 2.355 * f["s1"], abs(f["ang"]) < np.pi / 4


def growth(u, largest=20.0):
    """G(u): the fitted long axis of a rod with a tail of scale u times its length, over the rod's alone."""
    def axis(v):
        L = min(16.0, largest / (0.85 * (1 + 1.4 * v)))
        return fitted(stamp(L, v * L))[0] / L
    return axis(u) / axis(0.0)


def crossed(length, ratio, wings, blur, smear=0.0, n=121):
    """The fitted long axis of a cross over its body's alone: a body of `length` px, a span `ratio` times the body as it
    reads (its tail included), and wings `wings` times as bright as the body."""
    grown = np.interp(smear / length, *np.array(SMEAR).T)
    body = stamp(length, smear, blur=blur, n=n)
    both = stamp(length, smear, span=ratio * grown * length, blur=blur, n=n)
    return fitted(body + wings * (both - body))[0] / fitted(body)[0]


def least():
    """{wings: the least of `crossed` over the bodies and blurs drawn, at each of RATIOS or any smaller one}."""
    got = {}
    for w in WINGS:
        at = [min(crossed(L, q, w, blur) for L in BODIES for blur in BLURS if q * L <= 64) for q in RATIOS]
        got[w] = np.minimum.accumulate(np.minimum(at, 1.0))
        print(f"  {w:4.2f}  " + "  ".join(f"{v:.3f}" for v in got[w]), flush=True)
    return got


def main():
    if "--cross" in sys.argv[1:]:
        print("perbeat.LEAST: the wings' brightness, and the least at a span over body of "
              + ", ".join(f"{q:g}" for q in RATIOS) + " or less")
        least()
        return
    print("perbeat.SMEAR: s / L, and G")
    for u in GRID:
        print(f"  {u:5.2f}  {growth(u):.4f}")


if __name__ == "__main__":
    main()
