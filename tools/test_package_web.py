#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""Tests for tools/package_web.py.

Standard library unittest only, no external dependency.

Run with:
    python tools/test_package_web.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import package_web  # noqa: E402


def make_files(root, names, content=b'x'):
    os.makedirs(root, exist_ok=True)
    for name in names:
        with open(os.path.join(root, name), 'wb') as fh:
            fh.write(content)
    return root


class RequiredListTest(unittest.TestCase):
    """The REQUIRED list is the source of truth: guard its invariants."""

    def test_canonical_counts(self):
        self.assertEqual(len(package_web.REQUIRED), 125)
        self.assertEqual(len(set(package_web.REQUIRED)), 125, 'duplicate entry')
        self.assertEqual(sum(1 for n in package_web.REQUIRED if n.endswith('.lvl')), 14)
        self.assertEqual(sum(1 for n in package_web.REQUIRED if n.endswith('.ddv')), 111)

    def test_all_names_are_lowercase(self):
        for name in package_web.REQUIRED:
            self.assertEqual(name, name.lower(), name)


class CollectSourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_case_insensitive_match(self):
        # the original CD mixes cases: Begin.ddv must satisfy begin.ddv
        make_files(self.tmp, ['Begin.ddv', 'S1.LVL'])
        found, missing = package_web.collect_sources(self.tmp)
        self.assertIn('begin.ddv', found)
        self.assertIn('s1.lvl', found)
        self.assertEqual(len(missing), 123)

    def test_ignores_installer_junk(self):
        make_files(self.tmp, ['SETUP.EXE', 'data1.cab', 'dsetup.dll', 's1.lvl'])
        found, _ = package_web.collect_sources(self.tmp)
        self.assertEqual(sorted(found), ['s1.lvl'])

    def test_empty_dir_means_everything_missing(self):
        found, missing = package_web.collect_sources(self.tmp)
        self.assertEqual(found, {})
        self.assertEqual(len(missing), 125)


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = os.path.join(self.tmp, 'src')
        self.web = os.path.join(self.tmp, 'web')
        os.makedirs(self.src)

    def run_main(self, *argv):
        old_argv = sys.argv
        sys.argv = ['package_web.py'] + list(argv)
        buf = io.StringIO()
        try:
            with redirect_stdout(buf), redirect_stderr(buf):
                code = package_web.main()
        finally:
            sys.argv = old_argv
        return code, buf.getvalue()

    def test_check_on_incomplete_set_fails(self):
        make_files(self.src, ['s1.lvl'])
        code, _ = self.run_main(self.src, '--check', '--web-dir', self.web)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.web), '--check must write nothing')

    def test_check_on_complete_set_ok(self):
        make_files(self.src, package_web.REQUIRED)
        code, out = self.run_main(self.src, '--check', '--web-dir', self.web)
        self.assertEqual(code, 0)
        self.assertIn('OK', out)

    def test_package_writes_lowercase_files_and_manifest(self):
        # uppercase names on disk, exactly like the original CD
        make_files(self.src, [n.upper() for n in package_web.REQUIRED])
        code, _ = self.run_main(self.src, '--web-dir', self.web)
        self.assertEqual(code, 0)

        gamefiles = os.path.join(self.web, 'gamefiles')
        copied = sorted(os.listdir(gamefiles))
        self.assertEqual(copied, sorted(package_web.REQUIRED), 'files must be copied lowercase')

        with open(os.path.join(self.web, 'manifest.json'), encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest['base'], 'gamefiles/')
        self.assertEqual(manifest['count'], 125)
        self.assertEqual(len(manifest['files']), 125)
        self.assertEqual(manifest['totalSize'], 125)  # one byte per file
        for entry in manifest['files']:
            self.assertEqual(entry['url'], entry['name'])
            self.assertEqual(entry['name'], entry['name'].lower())
            self.assertEqual(entry['size'], 1)

    def test_no_copy_writes_manifest_only(self):
        make_files(self.src, package_web.REQUIRED)
        code, _ = self.run_main(self.src, '--web-dir', self.web, '--no-copy', '--base', '/LevelFiles/')
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.web, 'gamefiles')))
        with open(os.path.join(self.web, 'manifest.json'), encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest['base'], '/LevelFiles/')
        self.assertEqual(manifest['count'], 125)

    def test_missing_files_reported(self):
        make_files(self.src, ['s1.lvl', 'r1.lvl'])
        code, _ = self.run_main(self.src, '--check', '--web-dir', self.web)
        self.assertEqual(code, 1)


class RemovePathTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_removes_real_directory(self):
        make_files(os.path.join(self.tmp, 'd'), ['a.txt'])
        package_web._remove_path(os.path.join(self.tmp, 'd'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'd')))

    def test_removes_single_file(self):
        make_files(self.tmp, ['f.bin'])
        package_web._remove_path(os.path.join(self.tmp, 'f.bin'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'f.bin')))

    @unittest.skipUnless(sys.platform == 'win32', 'junctions are a Windows concept')
    def test_removing_junction_spares_the_target(self):
        # the safety property that motivated _remove_path: removing a
        # junction must NEVER delete the linked directory's content
        target = os.path.join(self.tmp, 'target')
        make_files(target, ['keep.txt'], b'important')
        link = os.path.join(self.tmp, 'link')
        subprocess.run(['cmd', '/c', 'mklink', '/J', link, target],
                       check=True, capture_output=True)
        package_web._remove_path(link)
        self.assertFalse(os.path.lexists(link), 'the junction itself must be gone')
        self.assertTrue(os.path.exists(os.path.join(target, 'keep.txt')),
                        'the linked target content must survive')


if __name__ == '__main__':
    unittest.main(verbosity=2)
