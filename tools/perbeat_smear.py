"""The smear table in `mcdonald.perbeat`, measured: what a fitted width reads of a rod that trails a fading tail.

A bolometer has no shutter. Each pixel answers with a time constant tau, so a moving object leaves a tail that fades
behind it, with a length scale of its speed in the picture times tau; it is not an even blur over one frame. Here a
rod of length L lies along the travel, a tail of scale s trails it, and the camera's blur is small. The stamp is
drawn finely and binned, centred on its light, and fitted by `aspect.gauss_fit`, the elliptical Gaussian the flyer
widths come from. The fitted long axis (FWHM, 2.355 sigma) over the rod's alone is G(s / L), and G depends on s / L
only, so the rod is drawn as large as the fit allows: smaller drawings move G by under 1.3 % up to s / L = 2.

    python3 tools/perbeat_smear.py          # prints the table perbeat.SMEAR holds, and the drawn cross

The second part draws a cross, a rod across the travel (the span) and one along it (the body), with no smear, and
compares its fitted long axis with the body's alone. That is the check behind the note in `perbeat.limits`.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald.aspect import gauss_fit  # noqa: E402

FINE = 8          # each pixel is drawn as FINE x FINE
GRID = (0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0)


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


def main():
    print("perbeat.SMEAR: s / L, and G")
    for u in GRID:
        print(f"  {u:5.2f}  {growth(u):.4f}")
    print("\na cross with no smear: its fitted long axis over the body's alone (A across the travel, L along it)")
    for blur in (0.5, 1.0, 1.5, 2.0):
        out = []
        for span, L in ((6, 6), (10, 6), (16, 7), (12, 4), (20, 8)):
            w, along = fitted(stamp(L, 0.0, span=span, blur=blur))
            out.append(f"{span}/{L} {w / fitted(stamp(L, 0.0, blur=blur))[0]:.2f}{'L' if along else 'A'}")
        print(f"  blur {blur} px:  " + "   ".join(out))


if __name__ == "__main__":
    main()
