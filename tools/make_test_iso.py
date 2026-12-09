#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""Generate the tiny ISO fixture used by out/tests.html.

Development only: requires pycdlib (pip install pycdlib). The generated
image is committed, so contributors only need this script when changing
the fixture itself.

The fixture contains the cases the ISO reader must handle:
  * mixed case Joliet names (ABEMORPH.ddv)   -> abemorph.ddv
  * already lowercase names (s1.lvl)         -> s1.lvl
  * ISO9660 version suffix (;1)              -> stripped
  * a file inside a sub directory (SUB/)     -> found by recursion
  * sounds.dat (Abe's Exoddus audio)         -> kept, it is a game file
  * a non game file (README.TXT)             -> ignored

Usage:
    python tools/make_test_iso.py
"""
import io
import os
import sys

import pycdlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'out', 'tests', 'fixtures', 'test.iso')

FILES = [
    ('/ABEMORPH.DDV;1', '/ABEMORPH.ddv', b'A' * 512),
    ('/S1.LVL;1', '/s1.lvl', b'B' * 1024),
    ('/D1P2P1.DDV;1', '/D1P2P1.ddv', b'C' * 256),
    ('/SUB/BEGIN.DDV;1', '/SUB/begin.ddv', b'D' * 128),
    ('/SOUNDS.DAT;1', '/sounds.dat', b'F' * 64),
    ('/README.TXT;1', '/README.TXT', b'E' * 64),
]


def main():
    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=1, joliet=3, vol_ident='ODDLY_TEST')
    iso.add_directory('/SUB', joliet_path='/SUB')
    for iso_path, joliet_path, content in FILES:
        iso.add_fp(io.BytesIO(content), len(content), iso_path, joliet_path=joliet_path)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    iso.write(OUT)
    iso.close()
    print('written:', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
