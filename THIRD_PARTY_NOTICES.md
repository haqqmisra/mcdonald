# Third-party code and data in mcdonald

mcdonald itself is under the BSD 3-Clause licence (`LICENSE`). It ships the following from other projects, unchanged
except as said.

## Astronomy Engine (code)

- File: `src/mcdonald/_vendor/astronomy.py`, unchanged.
- What: Astronomy Engine by Don Cross, its Python edition, version 2.1.19, as released on PyPI (`astronomy-engine`,
  the wheel `astronomy_engine-2.1.19-py3-none-any.whl`, SHA-256
  232ba7dd2bbf42225c48be6721b676e8c6c079dbd4588d2781dfa68adcb6f67f; the file's own SHA-256
  5f3a17c0b14290d084eeb0d29b00b3139cd1703a8d30fa5eb141398a24719261). Project: https://github.com/cosinekitty/astronomy
- Licence: MIT. The notice is at the top of the file, and here:

```
MIT License

Copyright (c) 2019-2023 Don Cross <cosinekitty@gmail.com>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## sgp4 (code and test data)

- Folder: `src/mcdonald/_vendor/sgp4/`: `__init__.py`, `alpha5.py`, `api.py`, `earth_gravity.py`, `ext.py`,
  `functions.py`, `io.py`, `model.py`, `omm.py`, `propagation.py`, `LICENSE`, and the verification set the package
  ships, `SGP4-VER.TLE` and `tcppver.out` (Vallado, Crawford, Hujsak and Kelso 2006, "Revisiting Spacetrack Report
  #3", AIAA 2006-6753).
- What: Brandon Rhodes' `sgp4`, the SGP4 satellite propagator in Python after David Vallado's C++, version 2.27 as
  released on PyPI (the sdist `sgp4-2.27.tar.gz`, SHA-256
  06d37247c6985739b707b8b39b6b83e06e8af783b2531e31965501ba983985f9). Project: https://github.com/brandon-rhodes/python-sgp4
  Its pure-Python modules only: the C++ extension (`extension/`, `wrapper.py`) and `conveniences.py`, `exporter.py`,
  `tests.py` and `wulfgar.py` are not vendored.
- Changed: 11 import lines in five files, `from sgp4.X import` made `from .X import` (`earth_gravity.py` 1, `io.py` 3,
  `model.py` 5, `omm.py` 1, `propagation.py` 1), so that the copy imports itself and never another installed sgp4. Their
  SHA-256 as released: earth_gravity.py 70057a3a1ed33c96b8c191c28c4012b4d2fdbd55b5775ec9bdaaabf78f418879, io.py
  8adb8030c909d0bce36c2ea22dd96fbe8eaff19415afb3da22872df62ff8302e, model.py
  8725b573ea25f33497022dcab447a139d3ee3eb71e0894da52658877ce6cc324, omm.py
  4945d86c08ee94e28f2ca561519497d6892b231caf12409e770a0b16410e88e6, propagation.py
  fa851ca7d8710eb54d684de61bc84cc8a3687241518e4ee4cfe8249e0fb33a92; every vendored file's SHA-256 as it is here is held
  in tests/test_satellites.py. The other files are byte for byte as released.
- License: MIT, in `src/mcdonald/_vendor/sgp4/LICENSE`, and here:

```
The MIT License (MIT)
Copyright © 2012–2016 Brandon Rhodes

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

## Orbital elements (data, not shipped)

mcdonald ships no orbital elements. `mcdonald sky --elements` fetches them at run time into the person's storage folder:
CelesTrak's GP data (https://celestrak.org, no account; its usage rule, the same data no more than once in about two
hours, is kept), and Space-Track's (https://www.space-track.org, an account; its user agreement limits passing the
data on, so the cached sets never go into a case's share file, a test or a published package). The element sets
written into tests/test_satellites.py are the ISS's as CelesTrak published it on 2026-11-22, and drawn ones.

## The Yale Bright Star Catalogue (data)

- File: `src/mcdonald/bright_stars.csv`, columns chosen and rounded from the source (method section 114).
- What: The Bright Star Catalogue, 5th Revised Edition (Preliminary Version), Hoffleit, D. and Warren, W. H. Jr.,
  Astronomical Data Center, NSSDC/ADC (1991); CDS catalogue V/50. Read from the ADC ASCII copy at the Smithsonian
  Telescope Data Center (http://tdc-www.harvard.edu/catalogs/ybsc5.gz, SHA-256
  3dc44b1e90be8fbe5bcc7656032560f51275f985c7e3f783c9028e1838ec7bed), every entry with a J2000 position and a V
  magnitude (9,096 stars).
- Terms: a NASA/ADC compilation distributed without restriction.

## The IAU Catalog of Star Names (data)

- Column `name` of `src/mcdonald/bright_stars.csv`: the proper names approved by the IAU Working Group on Star Names
  (WGSN), from its list IAU-CSN of 2022-04-04 (https://www.pas.rochester.edu/~emamajek/WGSN/IAU-CSN.txt; the
  official list is at https://www.iau.org/public/themes/naming_stars/), joined to the catalogue on HR, else HD numbers.
- Terms: IAU products are released under Creative Commons Attribution; this is the attribution.
