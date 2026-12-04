#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""package_web.py - build a self contained deployment folder.

Contract: run this from the folder that holds everything.

Expected in the current directory:

  * the built run files: index.html, iso.js, app.js, relive.js,
    relive.wasm and serve.py;
  * the game files, either:
      - an original CD .ISO image (auto detected here, or pointed to with
        --iso when it lives somewhere else), or
      - a folder named "gamefiles" holding the .LVL/.DDV files.
    A "gamefiles" folder wins when both are present; pass --iso to force
    the image.

Produced:

  * ./deployed/ containing the run files, gamefiles/ (the 125 game files
    under their lowercase names), manifest.json and run.bat (which starts
    the HTTP server). Deploy or zip that folder and it runs.

Checks: the 125 canonical files (14 levels + 111 cutscenes) must all be
found, case insensitive. An incomplete set is refused: the engine
silently skips missing cutscenes and would break the game order.

Usage:
    python package_web.py            # build ./deployed
    python package_web.py --check    # pre flight check only
    python package_web.py --iso "path/to/Abe.iso"   # image elsewhere

Exit codes: 0 = deployment ready (or check ok), 1 = error.
"""
import argparse
import json
import os
import re
import shutil
import stat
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

# Guards against hand-editing mistakes in the list above.
assert len(REQUIRED) == len(set(REQUIRED)), 'duplicate entry in REQUIRED'
assert len(REQUIRED) == 125, 'REQUIRED must list exactly 125 files'
assert sum(1 for n in REQUIRED if n.endswith('.lvl')) == 14, 'REQUIRED must list 14 levels'
assert sum(1 for n in REQUIRED if n.endswith('.ddv')) == 111, 'REQUIRED must list 111 cutscenes'

# ---------------------------------------------------------------------------
# The built run files, expected in the current directory. Any folder holding
# this set works: this tool never assumes a particular build layout.
# ---------------------------------------------------------------------------
RUN_FILES = ['index.html', 'iso.js', 'app.js', 'relive.js', 'relive.wasm', 'serve.py']

OUT_DIR = 'deployed'
GAMEFILES_DIR = 'gamefiles'
ISO_SECTOR = 2048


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
# Game file sources
# ---------------------------------------------------------------------------
def find_game_source(iso_arg):
    """Resolve where the game files come from. Returns ('iso', path) or
    ('dir', path)."""
    if iso_arg:
        if not os.path.isfile(iso_arg):
            print('ERROR: no such ISO image: %s' % iso_arg, file=sys.stderr)
            return None
        return ('iso', iso_arg)

    gamefiles = os.path.join('.', GAMEFILES_DIR)
    if os.path.isdir(gamefiles):
        images = sorted(n for n in os.listdir('.') if n.lower().endswith('.iso'))
        if images:
            print('note: ./%s found, using it (pass --iso "%s" to force the image)'
                  % (GAMEFILES_DIR, images[0]))
        return ('dir', gamefiles)

    images = sorted(n for n in os.listdir('.') if n.lower().endswith('.iso'))
    if len(images) == 1:
        return ('iso', images[0])
    if len(images) > 1:
        print('ERROR: several ISO images here (%s): pick one with --iso'
              % ', '.join(images), file=sys.stderr)
        return None

    print('ERROR: no game files source: provide an ISO image in this folder '
          '(or --iso <image>), or a "%s" folder with the .LVL/.DDV files.'
          % GAMEFILES_DIR, file=sys.stderr)
    return None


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
    'python serve.py 8080\r\n'
)


def check_run_files():
    missing = [n for n in RUN_FILES if not os.path.isfile(os.path.join('.', n))]
    return missing


def build_deployed(entries, out_dir):
    """Create the self contained deployment folder."""
    _remove_path(out_dir)             # old dir or junction, never its target
    os.makedirs(os.path.join(out_dir, GAMEFILES_DIR))

    # 1. the run files, straight copies
    for name in RUN_FILES:
        shutil.copy2(os.path.join('.', name), os.path.join(out_dir, name))

    # 2. the game files, under their lowercase names
    manifest_files = []
    total = 0
    for name in REQUIRED:
        dst = os.path.join(out_dir, GAMEFILES_DIR, name)  # lowercase url = memfs name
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
        manifest_files.append({'url': name, 'name': name, 'size': size})

    # 3. the manifest the loader reads
    manifest = {
        'base': GAMEFILES_DIR + '/',
        'count': len(manifest_files),
        'totalSize': total,
        'files': manifest_files,
    }
    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=1)

    # 4. the runner
    with open(os.path.join(out_dir, 'run.bat'), 'w', encoding='utf-8', newline='') as fh:
        fh.write(RUN_BAT)

    return total


def main():
    ap = argparse.ArgumentParser(description='Build a self contained deployment folder.')
    ap.add_argument('--iso', help='path to the game CD .ISO image (auto detected in '
                                 'the current folder otherwise)')
    ap.add_argument('--check', action='store_true',
                    help='pre flight check only, write nothing')
    args = ap.parse_args()

    source = find_game_source(args.iso)
    if not source:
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

    run_missing = check_run_files()
    if run_missing:
        print('\nMISSING built file(s) in %s:' % os.getcwd(), file=sys.stderr)
        for name in run_missing:
            print('  - %s' % name, file=sys.stderr)
        print('\nRun the engine build first, or run this from the folder that '
              'holds the built files.', file=sys.stderr)
        return 1

    if args.check:
        print('OK: complete set, ready to deploy.')
        return 0

    total = build_deployed(entries, OUT_DIR)
    print('deployed : %s/' % OUT_DIR)
    print('  run files : %s' % ', '.join(RUN_FILES))
    print('  gamefiles : %d files -> %s/%s' % (len(REQUIRED), OUT_DIR, GAMEFILES_DIR))
    print('  manifest  : %s/manifest.json' % OUT_DIR)
    print('  runner    : %s/run.bat' % OUT_DIR)
    print('total    : %.1f MiB' % (total / 1048576))
    print('READY: run %s/run.bat and open http://localhost:8080' % OUT_DIR)
    return 0


if __name__ == '__main__':
    sys.exit(main())
