#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""package_web.py: a self contained deployment tool.

It does not build anything: it takes the built runtime plus your own game
files, and produces a folder you can drop onto any HTTP server.

Contract: the runtime lives in the out/ folder of this checkout (the
loader, tracked by git, plus relive.js and relive.wasm written there by
the engine build). This script finds it on its own, wherever it is run
from. The game files come from:

  * a path given on the command line: the drive of your mounted CD image,
    a folder with the files, or the .ISO image itself (always wins), or
  * a default install of either game (GOG), or
  * the .ISO images in the current folder.

Both games are supported: Abe's Oddysee and Abe's Exoddus. Each source is
recognized by its marker file (s1.lvl or st.lvl), and one www folder
carries both: one game folder and one manifest per page.

With no source at all the tool still writes its www folder, with a
readme.txt inside each game folder instead of the game files: the readme
lists the files to drop there and the legal note, so a first run without a
source still tells the user exactly what to do.

When the runtime and the game files of a game are found and valid, the
tool writes them into the "www" folder, named like the document folders of
web servers so there is no way to get it wrong. Drag and drop the CONTENTS
of www onto your HTTP server and it works. run_local_server.bat serves it
locally instead.

Checks: the canonical files of each game (Abe's Oddysee: 125, Abe's
Exoddus: 151 including sounds.dat) must all be found, case insensitive. An
incomplete set is refused: the engine silently skips missing cutscenes and
would break the game order.

Usage:
    python tools/package_web.py                 # auto detected sources
    python tools/package_web.py "D:"            # mounted CD drive
    python tools/package_web.py "path/to/Abe.iso"   # the image itself
    python tools/package_web.py --check         # pre flight check only

The run files are COPIED into www: out/ stays whole, the next build
starts from it. The game files are COPIED out of their source, which may
be a read only mounted image.

Exit codes: 0 = www ready (or check ok), 1 = error.
"""
import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys

# ---------------------------------------------------------------------------
# Canonical lists of game files the engine needs, one per game. Abe's
# Oddysee: 14 levels + 111 cutscenes. Abe's Exoddus: 11 levels + 139
# cutscenes + sounds.dat, which the audio engine opens and without which
# the game runs silent. Validated file for file against the GOG copies.
# This is the source of truth; keep it in sync with the project README.
# ---------------------------------------------------------------------------
REQUIRED_AO = [
    'abemorph.ddv',
    'badend.ddv',
    'barrels.ddv',
    'begin.ddv',
    'c1.lvl',
    'd1.lvl',
    'd1p1p2.ddv',
    'd1p2p1.ddv',
    'd1p3p4.ddv',
    'd1p4p3.ddv',
    'd1p6p7.ddv',
    'd1p7p6.ddv',
    'd1p9d2.ddv',
    'd2.lvl',
    'd2p10d7.ddv',
    'd2p10p2.ddv',
    'd2p10p3.ddv',
    'd2p10p4.ddv',
    'd2p10p5.ddv',
    'd2p10p6.ddv',
    'd2p10p7.ddv',
    'd2p10p8.ddv',
    'd2p10p9.ddv',
    'd2p1p10.ddv',
    'd2p2p10.ddv',
    'd2p2p10b.ddv',
    'd2p3p10.ddv',
    'd2p3p10b.ddv',
    'd2p4p10.ddv',
    'd2p4p10b.ddv',
    'd2p5p10.ddv',
    'd2p5p10b.ddv',
    'd2p6p10.ddv',
    'd2p6p10b.ddv',
    'd2p7p10.ddv',
    'd2p7p10b.ddv',
    'd2p8p10.ddv',
    'd2p8p10b.ddv',
    'd2p9p10.ddv',
    'd2p9p10b.ddv',
    'd7.lvl',
    'd7c11c12.ddv',
    'd7c12c11.ddv',
    'drag.ddv',
    'e1.lvl',
    'e1p4c8.ddv',
    'e2.lvl',
    'e2p2r2.ddv',
    'f1.lvl',
    'f1p1p2.ddv',
    'f1p2p1.ddv',
    'f1p2p5.ddv',
    'f1p5p2.ddv',
    'f1p5p6.ddv',
    'f1p6p5.ddv',
    'f1p8p9.ddv',
    'f1p9f2.ddv',
    'f1p9p8.ddv',
    'f2.lvl',
    'f2p1p8.ddv',
    'f2p2p8.ddv',
    'f2p2p8b.ddv',
    'f2p3p8.ddv',
    'f2p3p8b.ddv',
    'f2p4p8.ddv',
    'f2p4p8b.ddv',
    'f2p5p8.ddv',
    'f2p5p8b.ddv',
    'f2p6p8.ddv',
    'f2p6p8b.ddv',
    'f2p7p8.ddv',
    'f2p7p8b.ddv',
    'f2p8f4.ddv',
    'f2p8p2.ddv',
    'f2p8p3.ddv',
    'f2p8p4.ddv',
    'f2p8p5.ddv',
    'f2p8p6.ddv',
    'f2p8p7.ddv',
    'f4.lvl',
    'f4c11c13.ddv',
    'f4c13c11.ddv',
    'gamebgn.ddv',
    'goodend.ddv',
    'gtddlogo.ddv',
    'halts.ddv',
    'l1.lvl',
    'l1p1c14.ddv',
    'l1p1p2.ddv',
    'l1p2p1.ddv',
    'l1p2p3.ddv',
    'l1p3p2.ddv',
    'l1p5c4.ddv',
    'l1p5p6.ddv',
    'l1p6e2.ddv',
    'l1p6p5.ddv',
    'li1p6e2.ddv',
    'logoint.ddv',
    'lp1c15c3.ddv',
    'lp1c16c3.ddv',
    'lp1c3c15.ddv',
    'lp1c3c16.ddv',
    'lp5c3c4.ddv',
    'lp5c4c3.ddv',
    'mollock.ddv',
    'moon.ddv',
    'paramite.ddv',
    'parscar.ddv',
    'r1.lvl',
    'r1p11p6.ddv',
    'r1p13p1.ddv',
    'r1p13p14.ddv',
    'r1p14p13.ddv',
    'r1p18p1.ddv',
    'r1p18p19.ddv',
    'r1p19p18.ddv',
    'r1p1p13.ddv',
    'r1p1p18.ddv',
    'r1p6p11.ddv',
    'r2.lvl',
    'r6.lvl',
    's1.lvl',
    'scrab.ddv',
    'scrscar.ddv',
    'xaosopen.ddv',
]

REQUIRED_AE = [
    'aslikexp.ddv',
    'aslikinf.ddv',
    'ba.lvl',
    'ba1114.ddv',
    'backstry.ddv',
    'bdending.ddv',
    'bm.lvl',
    'br.lvl',
    'brew.ddv',
    'brewcamt.ddv',
    'brp01c01.ddv',
    'brp01c02.ddv',
    'brp01c03.ddv',
    'brp01c04.ddv',
    'brp01c05.ddv',
    'brp01c06.ddv',
    'brp01c1r.ddv',
    'brp01c2r.ddv',
    'brp01c3r.ddv',
    'brp01c4r.ddv',
    'brp01c5r.ddv',
    'brp01c6r.ddv',
    'bw.lvl',
    'bwp3p4.ddv',
    'bwp3p4r.ddv',
    'confrnce.ddv',
    'cr.lvl',
    'ddlogo.ddv',
    'dripexp.ddv',
    'dripinf.ddv',
    'escape.ddv',
    'fd.lvl',
    'feeco.ddv',
    'gdending.ddv',
    'gtilogo.ddv',
    'infbooth.ddv',
    'ingrdnt.ddv',
    'intro.ddv',
    'logo.ddv',
    'm1018310.ddv',
    'm1018517.ddv',
    'm5171018.ddv',
    'mi.lvl',
    'mi122711.ddv',
    'mi218227.ddv',
    'mi221222.ddv',
    'mi221227.ddv',
    'mi222221.ddv',
    'mi227218.ddv',
    'mi227221.ddv',
    'mi313401.ddv',
    'mi404430.ddv',
    'mi410313.ddv',
    'mi419431.ddv',
    'mi420432.ddv',
    'mi422423.ddv',
    'mi422437.ddv',
    'mi426427.ddv',
    'mi430044.ddv',
    'mi431419.ddv',
    'mi437422.ddv',
    'mi711122.ddv',
    'mip01c03.ddv',
    'mp1c1c2.ddv',
    'mp1c2c1.ddv',
    'ne.lvl',
    'ne140601.ddv',
    'ne140604.ddv',
    'ne310033.ddv',
    'ne330309.ddv',
    'ne410404.ddv',
    'ne440401.ddv',
    'ne610104.ddv',
    'ne610602.ddv',
    'ne620603.ddv',
    'ne630604.ddv',
    'ne640401.ddv',
    'ne640601.ddv',
    'neblk201.ddv',
    'nep01c08.ddv',
    'nep01c09.ddv',
    'nep01c10.ddv',
    'nep01c8r.ddv',
    'nep02c01.ddv',
    'nep02c02.ddv',
    'nep1c10r.ddv',
    'option.ddv',
    'p1391314.ddv',
    'phlegexp.ddv',
    'phleginf.ddv',
    'prophecy.ddv',
    'pv.lvl',
    'pv107071.ddv',
    'pv114081.ddv',
    'pv12181r.ddv',
    'pv131452.ddv',
    'pv370801.ddv',
    'pv410801.ddv',
    'pv430402.ddv',
    'pv470801.ddv',
    'pv550801.ddv',
    'pv712101.ddv',
    'pv801901.ddv',
    'pv810301.ddv',
    'pv810401.ddv',
    'pv810501.ddv',
    'pv810901.ddv',
    'pv811101.ddv',
    'pv811201.ddv',
    'pv821301.ddv',
    'pv910801.ddv',
    'pvp01c5r.ddv',
    'reward.ddv',
    's1102n58.ddv',
    'sbp01c01.ddv',
    'sbp01c1r.ddv',
    'sounds.dat',
    'ssinfo.ddv',
    'st.lvl',
    'sv.lvl',
    'sv101112.ddv',
    'sv110703.ddv',
    'sv140106.ddv',
    'sv160703.ddv',
    'sv22073l.ddv',
    'sv36073r.ddv',
    'sv420405.ddv',
    'sv430703.ddv',
    'sv520504.ddv',
    'sv550507.ddv',
    'sv590703.ddv',
    'sv616618.ddv',
    'sv619622.ddv',
    'sv624063.ddv',
    'sv630609.ddv',
    'sv690613.ddv',
    'sv730101.ddv',
    'sv730202.ddv',
    'sv730306.ddv',
    'sv730401.ddv',
    'sv730502.ddv',
    'sv730801.ddv',
    'sv740904.ddv',
    'sv830703.ddv',
    'sv940704.ddv',
    'svp01c05.ddv',
    'train1.ddv',
    'train2.ddv',
    'train3.ddv',
    'v1a4s01.ddv',
    'vision.ddv',
]

# One entry per game: the marker file tells which game a source holds, the
# loader side names must match the per page config in out/app.js.
GAMES = {
    'ao': {
        'label': "Abe's Oddysee",
        'files': REQUIRED_AO,
        'marker': 's1.lvl',
        'gamefiles': 'gamefiles',
        'manifest': 'manifest.json',
        'counts': (14, 111),          # levels, cutscenes
    },
    'ae': {
        'label': "Abe's Exoddus",
        'files': REQUIRED_AE,
        'marker': 'st.lvl',
        'gamefiles': 'gamefiles-ae',
        'manifest': 'manifest-ae.json',
        'counts': (11, 139),
    },
}

# Guards against hand editing mistakes in the lists above.
for _gid, _g in GAMES.items():
    _files = _g['files']
    assert len(_files) == len(set(_files)), 'duplicate entry in ' + _gid
    assert all(n == n.lower() for n in _files), 'lowercase only in ' + _gid
    assert sum(1 for n in _files if n.endswith('.lvl')) == _g['counts'][0], _gid
    assert sum(1 for n in _files if n.endswith('.ddv')) == _g['counts'][1], _gid
assert len(REQUIRED_AO) == 125, 'REQUIRED_AO must list exactly 125 files'
assert len(REQUIRED_AE) == 151, 'REQUIRED_AE must list exactly 151 files'

# ---------------------------------------------------------------------------
# The run files: everything the page needs except the game files. They live
# in out/ next to this checkout (relive.js / relive.wasm land there from the
# engine build, the loader is tracked there), so the tool finds them on its
# own, whatever the current folder is.
# ---------------------------------------------------------------------------
RUN_FILES = ['index.html', 'index2.html', 'oddly-logo.webp', 'iso.js', 'app.js', 'relive.js', 'relive.wasm', 'run_local_server.py', 'run_local_server.bat']

RUN_DIR_NAME = 'out'
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = 'www'
ISO_SECTOR = 2048


def find_run_dir(candidates=None):
    """The folder holding the run files.

    Order: out/ under the current folder, the current folder itself (when
    run from inside out/), then the out/ of the checkout this script belongs
    to, so `python tools/package_web.py` works from anywhere. The first
    folder holding the whole set wins; without a complete set the first
    folder that exists is returned, so the error message can point at the
    place the build is expected to write to.
    """
    if candidates is None:
        candidates = [
            os.path.join('.', RUN_DIR_NAME),
            '.',
            os.path.join(REPO_ROOT, RUN_DIR_NAME),
        ]
    for path in candidates:
        if all(os.path.isfile(os.path.join(path, n)) for n in RUN_FILES):
            return path
    for path in candidates:
        if os.path.isdir(path):
            return path
    return candidates[0]


# ---------------------------------------------------------------------------
# Filesystem helpers
# ---------------------------------------------------------------------------
def _is_reparse_point(path):
    """True for Windows junctions/symlinks (st_file_attributes is Win-only)."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, 'st_file_attributes', 0)
    return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _remove_path(path):
    """Remove a file, directory, symlink or Windows junction.

    A junction must NOT be removed with rmtree(): that would recurse into the
    linked directory and delete its contents (the original game files).
    """
    if not os.path.lexists(path):
        return
    if os.path.islink(path) or _is_reparse_point(path):
        os.rmdir(path)          # removes the link only, not the target
    elif os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


# ---------------------------------------------------------------------------
# Minimal ISO9660 + Joliet reader (standard library only)
# ---------------------------------------------------------------------------
def _iso_name(raw, joliet):
    if joliet:
        return raw.decode('utf-16-be', 'replace')  # Joliet names are UCS-2 BE
    return raw.decode('ascii', 'replace')


def iso_list_files(iso_path):
    """Return {lowercase name: (lba, size)} for every .lvl/.ddv in the image."""
    files = {}
    with open(iso_path, 'rb') as fp:
        def read(offset, length):
            fp.seek(offset)
            return fp.read(length)

        # volume descriptors start at sector 16
        pvd = None
        joliet = False
        for i in range(16, 32):
            vd = read(i * ISO_SECTOR, ISO_SECTOR)
            if len(vd) < ISO_SECTOR or vd[1:6] != b'CD001':
                break
            if vd[0] == 2 and vd[88:91] in (b'%/@', b'%/C', b'%/E'):
                pvd = vd          # supplementary descriptor: Joliet names
                joliet = True
            elif vd[0] == 1 and pvd is None:
                pvd = vd
            elif vd[0] == 255:
                break
        if pvd is None:
            raise ValueError('not an ISO9660 image')

        def walk(rec, depth):
            if depth > 8:
                return
            lba = int.from_bytes(rec[2:6], 'little')
            size = int.from_bytes(rec[10:14], 'little')
            data = read(lba * ISO_SECTOR, size)
            off = 0
            while off < len(data):
                length = data[off]
                if length == 0:
                    off = (off // ISO_SECTOR + 1) * ISO_SECTOR  # next sector
                    continue
                entry = data[off:off + length]
                name_len = entry[32]
                raw = entry[33:33 + name_len]
                is_dir = (entry[25] & 0x02) != 0
                is_dot = name_len == 1 and raw[0] in (0, 1)      # "." and ".."
                if not is_dot:
                    name = _iso_name(raw, joliet)
                    name = re.sub(r';.*$', '', name)             # ";1" suffix
                    name = re.sub(r'\.$', '', name)
                    if is_dir:
                        walk(entry, depth + 1)
                    elif name.lower().endswith(('.lvl', '.ddv')) or name.lower() == 'sounds.dat':
                        files[name.lower()] = (
                            int.from_bytes(entry[2:6], 'little'),
                            int.from_bytes(entry[10:14], 'little'),
                        )
                off += length

        walk(pvd[156:190], 0)  # root directory record
    return files


# ---------------------------------------------------------------------------
# Build numbering
# ---------------------------------------------------------------------------
def build_number(explicit):
    """The build number: the given value, or the git commit count of the
    checkout this script belongs to. None when it cannot be determined."""
    if explicit:
        return str(explicit)
    for where in (os.path.dirname(os.path.abspath(__file__)), os.getcwd()):
        try:
            out = subprocess.run(['git', '-C', where, 'rev-list', '--count', 'HEAD'],
                                 capture_output=True, text=True, check=True)
            return out.stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    return None


# ---------------------------------------------------------------------------
# Game file sources
# ---------------------------------------------------------------------------
def gog_registry_dirs():
    """Install folders recorded by GOG in the registry (Windows only).

    The key name differs per game, so every path stored under the GOG games
    keys is collected here and filtered later by the file check: a wrong
    guess simply falls through to the next candidate.
    """
    try:
        import winreg
    except ImportError:                 # not on Windows
        return []
    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for subkey in ('SOFTWARE\\WOW6432Node\\GOG\\Games', 'SOFTWARE\\GOG\\Games'):
            try:
                base = winreg.OpenKey(hive, subkey)
            except OSError:
                continue
            with base:
                try:
                    count = winreg.QueryInfoKey(base)[0]
                except OSError:
                    continue
                for i in range(count):
                    try:
                        game = winreg.OpenKey(base, winreg.EnumKey(base, i))
                    except OSError:
                        continue
                    with game:
                        for value in ('path', 'install', 'installdir'):
                            try:
                                path = winreg.QueryValueEx(game, value)[0]
                            except OSError:
                                continue
                            if isinstance(path, str) and path:
                                found.append(path)
    return found


def install_dirs():
    """Where a copy of the game is usually installed: GOG.

    The default folder first, then whatever GOG wrote in the registry, for
    an install moved away from it. Only the folder is returned, the caller
    checks it holds every required file before picking it, so a wrong guess
    simply falls through. No disk scanning, no network, nothing slow."""
    candidates = [
        r"C:\GOG Games\Abe's Oddysee",
        r"C:\GOG Games\Abe's Exoddus",
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'GOG Games', "Abe's Oddysee"),
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'GOG Games', "Abe's Exoddus"),
    ]
    candidates += gog_registry_dirs()
    seen = set()
    out = []
    for path in candidates:
        key = os.path.normcase(os.path.normpath(path))
        if key in seen:
            continue
        seen.add(key)
        if os.path.isdir(path):
            out.append(path)
    return out


def classify_files(files):
    """Which game a name set holds: the marker file, or any file of the
    game's set. The two sets share no name, so a disc that only holds the
    movies of a multi disc release still finds its game."""
    return [gid for gid, g in GAMES.items()
            if g['marker'] in files or any(n in files for n in g['files'])]


def source_files(source):
    """Map lowercase name -> reader info for one source (dir or .ISO)."""
    if source[0] == 'dir':
        return collect_from_dir(source[1])
    return iso_list_files(source[1])


def merged_files(sources):
    """Map lowercase name -> ('dir', path) or ('iso', path, lba, size) over
    every source of one game, first source winning a name. A game split
    over several discs comes together here."""
    out = {}
    for source in sources:
        for name, info in source_files(source).items():
            if name not in out:
                if source[0] == 'dir':
                    out[name] = ('dir', info)
                else:
                    out[name] = ('iso', source[1], info[0], info[1])
    return out


def resolve_sources(source_args):
    """Resolve every game files source. Returns a list of (game id,
    [sources]), one entry per game found, several sources when a game is
    split over several discs.

    The arguments win when given: each may be a mounted drive, any folder,
    or a .ISO image, and its files say which game it belongs to. Without
    arguments: default installs of the games (GOG), then the .ISO images in
    this folder, all of them, since a multi disc release spreads one game
    over several images. An empty list means nothing was found, which the
    caller turns into the guide folders."""
    found = {}                         # game id -> list of sources

    def add(gid, source):
        found.setdefault(gid, []).append(source)

    if source_args:
        for arg in source_args:
            if os.path.isdir(arg):
                source = ('dir', arg)
            elif os.path.isfile(arg):
                source = ('iso', arg)
            else:
                print('ERROR: no such path: %s' % arg, file=sys.stderr)
                return []
            try:
                games = classify_files(source_files(source))
            except (OSError, ValueError) as e:
                print('ERROR: could not read %s: %s' % (arg, e), file=sys.stderr)
                return []
            if not games:
                print('ERROR: %s holds no known game file (no %s)'
                      % (arg, ' or '.join(g['marker'] for g in GAMES.values())),
                      file=sys.stderr)
                return []
            for gid in games:
                add(gid, source)
        return [(gid, found[gid]) for gid in GAMES if gid in found]

    # default installs of the games: the sets this tool is developed and
    # tested against, so a complete one wins over loose images
    for folder in install_dirs():
        try:
            files = collect_from_dir(folder)
        except OSError:
            continue
        for gid in classify_files(files):
            if gid not in found and all(n in files for n in GAMES[gid]['files']):
                add(gid, ('dir', folder))

    # then every .ISO image in this folder: a game can be spread over
    # several of them (levels on one disc, movies on another), so they all
    # contribute and the merge happens at build time
    for name in sorted(n for n in os.listdir('.') if n.lower().endswith('.iso')):
        try:
            games = classify_files(iso_list_files(name))
        except (OSError, ValueError) as e:
            print('note: skipping %s (%s)' % (name, e))
            continue
        for gid in games:
            add(gid, ('iso', name))

    return [(gid, found[gid]) for gid in GAMES if gid in found]


# ---------------------------------------------------------------------------
# The guide folder, written when no source was found for a game
# ---------------------------------------------------------------------------
# The loader fetches its game files from the game folder of the page, so
# that is also the name of the folder this tool creates to tell the user
# what to put there.
def gamefiles_guide(g):
    """The readme text for one game: what the folder is for, the legal
    note, and the exact list of files to drop in it."""
    levels, cutscenes = g['counts']
    extra = ' and sounds.dat' if 'sounds.dat' in g['files'] else ''
    return """ODDLY: YOUR GAME FILES ({label})
======================

This folder is empty because no source of game files was found for
{label}.

WHAT THIS IS FOR
----------------
This is the folder the loader downloads the game files from. Put your own
copy of the game's files here, then serve this whole folder over HTTP: the
loader fetches them once and keeps them in the browser cache, so the next
visit starts instantly.

YOU MUST OWN THE GAME
---------------------
This project ships no game data at all, and none is downloaded for you.
You are responsible for what you place in this folder: you must own your
own copy of {label}. The files you put here and any server you run
with them are for your own use only. Redistributing them, or letting
anyone else download them from your server, is your own responsibility.

FILES REQUIRED ({total}: {levels} levels and {cutscenes} cutscenes{extra})
--------------------------------------------------
""".format(label=g['label'], total=len(g['files']), levels=levels,
           cutscenes=cutscenes, extra=extra)


def write_gamefiles_guide(out_dir, gid):
    """Create the empty game folder with the readme that tells the user
    what to drop in it. Returns the readme path, or None when the folder
    already holds game files, which must never be touched."""
    path = os.path.join(out_dir, GAMES[gid]['gamefiles'])
    if os.path.isdir(path) and os.listdir(path):
        return None
    os.makedirs(path, exist_ok=True)
    guide = os.path.join(path, 'readme.txt')
    with open(guide, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(gamefiles_guide(GAMES[gid]))
        for name in GAMES[gid]['files']:
            fh.write('  %s\n' % name)
    return guide


def collect_from_dir(path):
    """Map lowercase name -> source path for every game file (top level):
    .lvl levels, .ddv cutscenes, and sounds.dat for Abe's Exoddus."""
    found = {}
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if not os.path.isfile(full):
            continue
        low = entry.lower()
        if os.path.splitext(low)[1] in ('.lvl', '.ddv') or low == 'sounds.dat':
            found[low] = full
    return found


# ---------------------------------------------------------------------------
# Deployment
# ---------------------------------------------------------------------------


def check_run_files(run_dir):
    missing = [n for n in RUN_FILES if not os.path.isfile(os.path.join(run_dir, n))]
    return missing


def build_deployed(game_sources, out_dir, run_dir, num=None, upload_safe=False):
    """Create the www deployment folder.

    The run files are copied out of run_dir, which stays whole: it is the
    tracked loader folder plus the last engine build, and the next build
    starts from it. The game files are copied out of their source, which may
    be a read only mounted image: one game folder and one manifest per game,
    named for the page that reads them. A game without a source keeps its
    folder empty, the caller drops the guide readme in it. With upload_safe
    the server names get a .bin suffix so picky hosts that refuse .lvl or
    .ddv still accept them: the manifest keeps both names, the loader fetches
    the url and stores the name in memory."""
    _remove_path(out_dir)             # old dir or junction, never its target
    os.makedirs(out_dir)

    # 1. the run files are copied in
    for name in RUN_FILES:
        src = os.path.join(run_dir, name)
        dst = os.path.join(out_dir, name)
        if name.startswith('index') and name.endswith('.html') and num:
            # stamp the build number into the page title
            with open(src, encoding='utf-8') as fh:
                page = fh.read()
            page = re.sub(r'<title>Oddly([^<]*)</title>',
                          lambda m: '<title>Oddly%s [build%s]</title>' % (m.group(1), num),
                          page, count=1)
            with open(dst, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(page)
        else:
            shutil.copy2(src, dst)

    # 2. per game: the files under their lowercase names, then the manifest
    total = 0
    for gid, g in GAMES.items():
        gdir = os.path.join(out_dir, g['gamefiles'])
        os.makedirs(gdir, exist_ok=True)
        sources = game_sources.get(gid)
        if sources is None:
            continue                  # empty folder, filled by the caller
        files = merged_files(sources)
        manifest_files = []
        for name in g['files']:
            # the manifest separates the server name (url) from the name the
            # engine expects in memory: with upload_safe the files travel as
            # .bin, so hosts that refuse .lvl or .ddv still accept them
            server_name = name + '.bin' if upload_safe else name
            dst = os.path.join(gdir, server_name)   # lowercase = memfs name
            info = files[name]
            if info[0] == 'dir':
                shutil.copy2(info[1], dst)
            else:
                _, iso_path, lba, size = info
                with open(iso_path, 'rb') as fp:
                    fp.seek(lba * ISO_SECTOR)
                    data = fp.read(size)
                with open(dst, 'wb') as fp:
                    fp.write(data)
            size = os.path.getsize(dst)
            total += size
            manifest_files.append({'url': server_name, 'name': name, 'size': size})

        # 3. the manifest the loader of this page reads
        manifest = {
            'base': g['gamefiles'] + '/',
            'count': len(manifest_files),
            'totalSize': sum(f['size'] for f in manifest_files),
            'files': manifest_files,
        }
        if num:
            manifest['build'] = num
        with open(os.path.join(out_dir, g['manifest']), 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh, indent=1)

    return total


def main():
    ap = argparse.ArgumentParser(description='Build a self contained www deployment folder.')
    ap.add_argument('source', nargs='*',
                    help='where the game files are: a mounted CD drive, a folder, '
                         'or a .ISO image, one per game, always winning when '
                         'passed (otherwise default GOG installs, then the .ISO '
                         'images in this folder; each game without a source gets '
                         'its gamefiles guide folder)')
    ap.add_argument('--check', action='store_true',
                    help='pre flight check only, write nothing')
    ap.add_argument('--build', help='build number to stamp into www (default: the '
                                    'git commit count of this checkout)')
    ap.add_argument('--upload-safe', action='store_true',
                    help='name the game files with a .bin suffix on the server, '
                         'for hosts that refuse .lvl or .ddv (the loader keeps '
                         'the real names in memory)')
    args = ap.parse_args()

    num = build_number(args.build)
    if num:
        print('build number: %s' % num)
    else:
        print('note: no build number (no git checkout found), pass --build N to stamp one')

    run_dir = find_run_dir()

    sources = resolve_sources(args.source)
    if not sources:
        if args.check:
            print('ERROR: no game files source: pass the folder, the mounted '
                  'CD drive or the .ISO image to use.', file=sys.stderr)
            return 1
        # leave something to read instead of an empty error: the guide
        # folders land in the www folder this tool would have written, so
        # the readme sits in the very folder to upload, and the game files
        # go in the subfolder of their page
        for gid, g in GAMES.items():
            guide = write_gamefiles_guide(OUT_DIR, gid)
            if guide:
                print('no game files source found for %s.' % g['label'])
                print('created %s' % guide)
        print('put your own game files in them, then read the readmes: they '
              'list every file the loader expects.')
        return 1

    game_sources = {}
    for gid, sources in sources:
        g = GAMES[gid]
        for source in sources:
            print('game files source: %s (%s) %s' % (g['label'], source[0], source[1]))
        available = merged_files(sources)
        missing = [n for n in g['files'] if n not in available]
        print('required : %d files (%d levels, %d cutscenes%s)'
              % (len(g['files']), g['counts'][0], g['counts'][1],
                 ', sounds.dat' if 'sounds.dat' in g['files'] else ''))
        print('found    : %d' % sum(1 for n in g['files'] if n in available))
        if missing:
            print('\nMISSING %d file(s) for %s:' % (len(missing), g['label']),
                  file=sys.stderr)
            for name in missing:
                print('  - %s' % name, file=sys.stderr)
            print('\nIncomplete set: the engine would silently skip missing cutscenes '
                  'and break the intended order of levels/FMVs.', file=sys.stderr)
            return 1
        game_sources[gid] = sources

    run_missing = check_run_files(run_dir)
    if run_missing:
        print('\nMISSING built file(s) in %s:' % run_dir, file=sys.stderr)
        for name in run_missing:
            print('  - %s' % name, file=sys.stderr)
        print('\nRun the engine build first: it writes relive.js and '
              'relive.wasm into %s.' % run_dir, file=sys.stderr)
        return 1

    if args.check:
        print('OK: complete set, ready to deploy.')
        return 0

    total = build_deployed(game_sources, OUT_DIR, run_dir, num, args.upload_safe)
    print('created  : %s/' % OUT_DIR)
    if num:
        print('  build     : build%s (stamped in the page titles and manifests)' % num)
    if args.upload_safe:
        print('  naming    : game files are *.lvl.bin / *.ddv.bin on the server')
    print('  run files : %s (copied from %s)' % (', '.join(RUN_FILES), run_dir))
    for gid, g in GAMES.items():
        if gid in game_sources:
            print('  gamefiles : %d files -> %s/%s + %s'
                  % (len(g['files']), OUT_DIR, g['gamefiles'], g['manifest']))
        else:
            guide = write_gamefiles_guide(OUT_DIR, gid)
            print('  guide     : %s (no source for %s)'
                  % (guide or 'skipped, the folder already holds files', g['label']))
    print('  runner    : %s/run_local_server.bat (local play)' % OUT_DIR)
    print('total    : %.1f MiB' % (total / 1048576))
    print('READY: drag and drop the CONTENTS of %s onto your HTTP server, '
          'or run %s/run_local_server.bat to play locally.' % (OUT_DIR, OUT_DIR))
    return 0


if __name__ == '__main__':
    sys.exit(main())
