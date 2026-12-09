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
  * a default install of the game (GOG), or
  * a lone .ISO image in the current folder.

With no source at all the tool still writes its www folder, with a
gamefiles/readme.txt inside instead of the game files: the readme lists
the 125 files to drop there and the legal note, so a first run without a
source still tells the user exactly what to do.

When everything is there (runtime complete, and the 125 game files found
and valid), the tool writes a "www" folder, named like the document
folders of web servers so there is no way to get it wrong. It holds the
runtime and the game files the loader needs. Drag and drop the CONTENTS
of www onto your HTTP server and it works. run.bat is also generated to
play locally.

Checks: the 125 canonical files (14 levels + 111 cutscenes) must all be
found, case insensitive. An incomplete set is refused: the engine
silently skips missing cutscenes and would break the game order.

Usage:
    python tools/package_web.py                 # auto detected source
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
# Canonical list of game files the engine needs. 14 levels + 111 cutscenes.
# This is the source of truth; keep it in sync with the project README.
# ---------------------------------------------------------------------------
REQUIRED = [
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

# Guards against hand editing mistakes in the list above.
assert len(REQUIRED) == len(set(REQUIRED)), 'duplicate entry in REQUIRED'
assert len(REQUIRED) == 125, 'REQUIRED must list exactly 125 files'
assert sum(1 for n in REQUIRED if n.endswith('.lvl')) == 14, 'REQUIRED must list 14 levels'
assert sum(1 for n in REQUIRED if n.endswith('.ddv')) == 111, 'REQUIRED must list 111 cutscenes'

# ---------------------------------------------------------------------------
# The run files: everything the page needs except the game files. They live
# in out/ next to this checkout (relive.js / relive.wasm land there from the
# engine build, the loader is tracked there), so the tool finds them on its
# own, whatever the current folder is.
# ---------------------------------------------------------------------------
RUN_FILES = ['index.html', 'oddly-logo.webp', 'iso.js', 'app.js', 'relive.js', 'relive.wasm', 'run_local_server.py']

RUN_DIR_NAME = 'out'
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = 'www'
GAMEFILES_DIR = 'gamefiles'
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
                    elif name.lower().endswith(('.lvl', '.ddv')):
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
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'GOG Games', "Abe's Oddysee"),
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


def find_game_source(source_arg):
    """Resolve where the game files come from. Returns ('iso', path) or
    ('dir', path). The argument may be a mounted drive, any folder, or a
    .ISO image, and it wins when given. Without one: a default install of
    the game (GOG first), then a lone .ISO image in this folder. None when
    nothing is found, which the caller turns into the guide folder."""
    if source_arg:
        if os.path.isdir(source_arg):
            return ('dir', source_arg)
        if os.path.isfile(source_arg):
            return ('iso', source_arg)
        print('ERROR: no such path: %s' % source_arg, file=sys.stderr)
        return None

    # a default install of the game: the set this tool is developed and
    # tested against, so it wins over whatever else is lying around
    for folder in install_dirs():
        if all(name in collect_from_dir(folder) for name in REQUIRED):
            return ('dir', folder)

    images = sorted(n for n in os.listdir('.') if n.lower().endswith('.iso'))
    if len(images) == 1:
        return ('iso', images[0])
    if len(images) > 1:
        print('ERROR: several ISO images here (%s): pass the one to use'
              % ', '.join(images), file=sys.stderr)
        return None

    return None


# ---------------------------------------------------------------------------
# The guide folder, written when no source was found
# ---------------------------------------------------------------------------
# The loader fetches its game files from "gamefiles/", so that is also the
# name of the folder this tool creates to tell the user what to put there.
GAMEFILES_GUIDE = """ODDLY: YOUR GAME FILES
======================

This folder is empty because no source of game files was found.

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
own copy of Abe's Oddysee. The files you put here and any server you run
with them are for your own use only. Redistributing them, or letting
anyone else download them from your server, is your own responsibility.

FILES REQUIRED (125: 14 levels and 111 cutscenes)
--------------------------------------------------
"""


def write_gamefiles_guide(out_dir):
    """Create the empty gamefiles folder with the readme that tells the user
    what to drop in it. Returns the readme path, or None when the folder
    already holds game files, which must never be touched."""
    path = os.path.join(out_dir, GAMEFILES_DIR)
    if os.path.isdir(path) and os.listdir(path):
        return None
    os.makedirs(path, exist_ok=True)
    guide = os.path.join(path, 'readme.txt')
    with open(guide, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(GAMEFILES_GUIDE)
        for name in REQUIRED:
            fh.write('  %s\n' % name)
    return guide


def collect_from_dir(path):
    """Map lowercase name -> source path for every .lvl/.ddv (top level)."""
    found = {}
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if os.path.isfile(full) and os.path.splitext(entry)[1].lower() in ('.lvl', '.ddv'):
            found[entry.lower()] = full
    return found


def collect_game_files(source):
    """Map lowercase name -> reader info for the complete game file set."""
    if source[0] == 'dir':
        return {'dir': collect_from_dir(source[1])}, []
    try:
        return {'iso': iso_list_files(source[1])}, []
    except (OSError, ValueError) as e:
        print('ERROR: could not read %s: %s' % (source[1], e), file=sys.stderr)
        return None, []


# ---------------------------------------------------------------------------
# Deployment
# ---------------------------------------------------------------------------
RUN_BAT = (
    '@echo off\r\n'
    'rem Copyright (c) 2026 Cyril Bouvier (parad0x141)\r\n'
    'rem SPDX-License-Identifier: MIT\r\n'
    'cd /d "%~dp0"\r\n'
    'echo Serving %CD% on http://localhost:8080\r\n'
    'python run_local_server.py 8080\r\n'
)


def check_run_files(run_dir):
    missing = [n for n in RUN_FILES if not os.path.isfile(os.path.join(run_dir, n))]
    return missing


def build_deployed(entries, out_dir, run_dir, num=None, upload_safe=False):
    """Create the www deployment folder.

    The run files are copied out of run_dir, which stays whole: it is the
    tracked loader folder plus the last engine build, and the next build
    starts from it. The game files are copied out of their source, which may
    be a read only mounted image. With upload_safe the server names get a
    .bin suffix so picky hosts that refuse .lvl or .ddv still accept them:
    the manifest keeps both names, the loader fetches the url and stores the
    name in memory."""
    _remove_path(out_dir)             # old dir or junction, never its target
    os.makedirs(os.path.join(out_dir, GAMEFILES_DIR))

    # 1. the run files are copied in
    for name in RUN_FILES:
        src = os.path.join(run_dir, name)
        dst = os.path.join(out_dir, name)
        if name == 'index.html' and num:
            # stamp the build number into the page title
            with open(src, encoding='utf-8') as fh:
                page = fh.read()
            page = re.sub(r'<title>Oddly[^<]*</title>',
                          '<title>Oddly [build%s]</title>' % num, page, count=1)
            with open(dst, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(page)
        else:
            shutil.copy2(src, dst)

    # 2. the game files, copied under their lowercase names
    manifest_files = []
    total = 0
    for name in REQUIRED:
        # the manifest separates the server name (url) from the name the
        # engine expects in memory: with upload_safe the files travel as
        # .bin, so hosts that refuse .lvl or .ddv still accept them
        server_name = name + '.bin' if upload_safe else name
        dst = os.path.join(out_dir, GAMEFILES_DIR, server_name)  # lowercase = memfs name
        if 'dir' in entries:
            shutil.copy2(entries['dir'][name], dst)
        else:
            lba, size = entries['iso'][name]
            with open(entries['iso_path'], 'rb') as fp:
                fp.seek(lba * ISO_SECTOR)
                data = fp.read(size)
            with open(dst, 'wb') as fp:
                fp.write(data)
        size = os.path.getsize(dst)
        total += size
        manifest_files.append({'url': server_name, 'name': name, 'size': size})

    # 3. the manifest the loader reads
    manifest = {
        'base': GAMEFILES_DIR + '/',
        'count': len(manifest_files),
        'totalSize': total,
        'files': manifest_files,
    }
    if num:
        manifest['build'] = num
    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=1)

    # 4. the runner
    with open(os.path.join(out_dir, 'run.bat'), 'w', encoding='utf-8', newline='') as fh:
        fh.write(RUN_BAT)

    return total


def main():
    ap = argparse.ArgumentParser(description='Build a self contained www deployment folder.')
    ap.add_argument('source', nargs='?',
                    help='where the game files are: a mounted CD drive, a folder, '
                         'or a .ISO image, which always wins when passed '
                         '(otherwise a default GOG install, then a lone .ISO '
                         'in this folder; with nothing found, the gamefiles '
                         'guide folder is created)')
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

    source = find_game_source(args.source)
    if not source:
        if args.check:
            print('ERROR: no game files source: pass the folder, the mounted '
                  'CD drive or the .ISO image to use.', file=sys.stderr)
            return 1
        # leave something to read instead of an empty error: the guide
        # lands in the www folder this tool would have written, so the
        # readme sits in the very folder to upload, and the game files go
        # in its gamefiles/ subfolder
        guide = write_gamefiles_guide(OUT_DIR)
        if guide:
            print('no game files source found.')
            print('created %s' % guide)
            print('put your own game files in it, then read the readme: it '
                  'lists every file the loader expects.')
        else:
            print('ERROR: no game files source, and %s already holds files.'
                  % os.path.join(OUT_DIR, GAMEFILES_DIR), file=sys.stderr)
            print('pass the folder, the mounted CD drive or the .ISO image '
                  'to use.', file=sys.stderr)
        return 1

    print('game files source: %s (%s)' % (source[0], source[1]))
    entries, _ = collect_game_files(source)
    if entries is None:
        return 1
    if source[0] == 'iso':
        entries['iso_path'] = source[1]

    available = entries['dir'] if 'dir' in entries else entries['iso']
    missing = [n for n in REQUIRED if n not in available]
    print('required : %d files (%d levels, %d cutscenes)'
          % (len(REQUIRED),
             sum(1 for n in REQUIRED if n.endswith('.lvl')),
             sum(1 for n in REQUIRED if n.endswith('.ddv'))))
    print('found    : %d' % sum(1 for n in REQUIRED if n in available))
    if missing:
        print('\nMISSING %d file(s):' % len(missing), file=sys.stderr)
        for name in missing:
            print('  - %s' % name, file=sys.stderr)
        print('\nIncomplete set: the engine would silently skip missing cutscenes '
              'and break the intended order of levels/FMVs.', file=sys.stderr)
        return 1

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

    total = build_deployed(entries, OUT_DIR, run_dir, num, args.upload_safe)
    print('created  : %s/' % OUT_DIR)
    if num:
        print('  build     : build%s (stamped in the page title and manifest)' % num)
    if args.upload_safe:
        print('  naming    : game files are *.lvl.bin / *.ddv.bin on the server')
    print('  run files : %s (copied from %s)' % (', '.join(RUN_FILES), run_dir))
    print('  gamefiles : %d files copied -> %s/%s' % (len(REQUIRED), OUT_DIR, GAMEFILES_DIR))
    print('  manifest  : %s/manifest.json' % OUT_DIR)
    print('  runner    : %s/run.bat (local play)' % OUT_DIR)
    print('total    : %.1f MiB' % (total / 1048576))
    print('READY: drag and drop the CONTENTS of %s onto your HTTP server, '
          'or run %s/run.bat to play locally.' % (OUT_DIR, OUT_DIR))
    return 0


if __name__ == '__main__':
    sys.exit(main())
