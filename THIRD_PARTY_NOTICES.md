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
