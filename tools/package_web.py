#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""package_web.py - Build a deployable web/ folder.

This is the single command to run after compiling the engine, before
uploading anything to a server. It:

  1. verifies the source folder contains EVERY required game file
     (14 .LVL + 111 .DDV, see REQUIRED below - the canonical list);
  2. recreates <web>/gamefiles/ as a real directory (never a junction);
  3. copies every file using its LOWERCASE name, so that the HTTP url and
     the MEMFS name are identical - the engine lowercases every path it
     opens (PSX_CD_Normalize_FileName_4FAD90) and MEMFS is case sensitive;
  4. writes <web>/manifest.json with base "gamefiles/";
  5. prints a report and exits non-zero if anything is missing.

Usage:
    python tools/package_web.py <game_files_dir> [--web-dir web]
    python tools/package_web.py <game_files_dir> --check      # verify only
    python tools/package_web.py <game_files_dir> --no-copy \
            --base /LevelFiles/                               # manifest only

Exit codes: 0 = complete and packaged, 1 = missing files / error.
"""
import argparse
import json
import os
import shutil
import stat
import sys

# ---------------------------------------------------------------------------
# Canonical list of files the engine needs. 14 levels + 111 cutscenes.
# This is the source of truth; keep README.md in sync.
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


def _is_reparse_point(path):
    """True for Windows junctions/symlinks (st_file_attributes is Win-only)."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, 'st_file_attributes', 0)
    return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def collect_sources(src_dir):
    """Map required lowercase name -> actual source path (case-insensitive)."""
    actual = {}
    for entry in os.listdir(src_dir):
        full = os.path.join(src_dir, entry)
        if os.path.isfile(full) and os.path.splitext(entry)[1].lower() in ('.lvl', '.ddv'):
            actual[entry.lower()] = full

    found = {name: actual[name] for name in REQUIRED if name in actual}
    missing = [name for name in REQUIRED if name not in actual]
    return found, missing


def main():
    ap = argparse.ArgumentParser(description='Package the web build for deployment.')
    ap.add_argument('src_dir', help='folder holding the original .LVL/.DDV files')
    ap.add_argument('--web-dir', default='web', help='output folder (default: web)')
    ap.add_argument('--base', default='gamefiles/',
                    help='URL base in manifest.json (default: gamefiles/)')
    ap.add_argument('--check', action='store_true',
                    help='only verify completeness, write nothing')
    ap.add_argument('--no-copy', action='store_true',
                    help='only write manifest.json, do not copy files')
    args = ap.parse_args()

    if not os.path.isdir(args.src_dir):
        print('ERROR: not a directory: %s' % args.src_dir, file=sys.stderr)
        return 1

    found, missing = collect_sources(args.src_dir)

    print('required : %d files (%d levels, %d cutscenes)'
          % (len(REQUIRED),
             sum(1 for n in REQUIRED if n.endswith('.lvl')),
             sum(1 for n in REQUIRED if n.endswith('.ddv'))))
    print('found    : %d' % len(found))

    if missing:
        print('\nMISSING %d file(s):' % len(missing), file=sys.stderr)
        for name in missing:
            print('  - %s' % name, file=sys.stderr)
        print('\nIncomplete set: the engine would silently skip missing cutscenes '
              'and break the intended order of levels/FMVs.', file=sys.stderr)
        return 1

    if args.check:
        print('OK: complete set.')
        return 0

    total = 0
    manifest_files = []

    if not args.no_copy:
        out_dir = os.path.join(args.web_dir, 'gamefiles')
        _remove_path(out_dir)                 # drop old dir or junction
        os.makedirs(out_dir)

        for name in REQUIRED:
            src = found[name]
            dst = os.path.join(out_dir, name)  # lowercase = HTTP url = MEMFS name
            shutil.copy2(src, dst)
            size = os.path.getsize(dst)
            total += size
            manifest_files.append({'url': name, 'name': name, 'size': size})
        print('copied   : %d files -> %s' % (len(manifest_files), out_dir))
    else:
        for name in REQUIRED:
            src = found[name]
            size = os.path.getsize(src)
            total += size
            manifest_files.append({'url': name, 'name': name, 'size': size})
        print('manifest : %d files (not copied, base=%s)' % (len(manifest_files), args.base))

    manifest = {
        'base': args.base,
        'count': len(manifest_files),
        'totalSize': total,
        'files': manifest_files,
    }
    os.makedirs(args.web_dir, exist_ok=True)
    manifest_path = os.path.join(args.web_dir, 'manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=1)

    print('manifest : %s' % manifest_path)
    print('total    : %.1f MiB' % (total / 1048576))
    print('READY: %s can be uploaded as-is.' % args.web_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())
