"""Code from other projects, kept here unchanged so that mcdonald needs no download to use it.

- `astronomy.py`: Astronomy Engine by Don Cross (https://github.com/cosinekitty/astronomy), its Python edition,
  version 2.1.19 as released on PyPI (`astronomy-engine`, the wheel's `astronomy/astronomy.py`), MIT licence (the
  notice is at the top of the file). SHA-256 of the file:
  5f3a17c0b14290d084eeb0d29b00b3139cd1703a8d30fa5eb141398a24719261. It imports only the standard library. mcdonald's
  `sky` module is the one place that calls it. See THIRD_PARTY_NOTICES.md.
- `sgp4/`: Brandon Rhodes' `sgp4` (https://github.com/brandon-rhodes/python-sgp4), version 2.27 as released on PyPI (the
  sdist `sgp4-2.27.tar.gz`, SHA-256 06d37247c6985739b707b8b39b6b83e06e8af783b2531e31965501ba983985f9), MIT licence
  (`sgp4/LICENSE`): its pure-Python modules (no C++ extension) and the verification set it ships (SGP4-VER.TLE,
  tcppver.out). Unchanged but for 11 import lines in five files, `from sgp4.X import` made `from .X import`, so that the
  copy imports itself and never an installed sgp4. mcdonald's `satellites` module is the one place that calls it.
  See THIRD_PARTY_NOTICES.md.
"""
