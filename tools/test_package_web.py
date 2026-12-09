#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""Tests for tools/package_web.py.

Standard library unittest only, no external dependency (the one end to end
ISO test needs pycdlib and is skipped when it is not installed).

Run with:
    python tools/test_package_web.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
FIXTURE_ISO = os.path.join(ROOT, 'out', 'tests', 'fixtures', 'test.iso')

sys.path.insert(0, TOOLS)
import package_web  # noqa: E402

try:
    import pycdlib
except ImportError:
    pycdlib = None


class ChdirTest(unittest.TestCase):
    """Runs each test inside a throwaway working directory."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.old_cwd = os.getcwd()
        self.addCleanup(os.chdir, self.old_cwd)
        os.chdir(self.tmp)
        # the install folder lookup must not depend on a game being
        # installed on the machine that runs the tests
        real = package_web.install_dirs
        package_web.install_dirs = lambda: []
        self.addCleanup(setattr, package_web, 'install_dirs', real)
        # same for the runtime lookup: it must never escape the throwaway
        # folder and pick up the real out/ of this checkout
        real_root = package_web.REPO_ROOT
        package_web.REPO_ROOT = self.tmp
        self.addCleanup(setattr, package_web, 'REPO_ROOT', real_root)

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

    def make_run_files(self):
        for name in package_web.RUN_FILES:
            body = ('<html><head><title>Oddly</title></head></html>'
                    if name == 'index.html' else 'run ' + name)
            with open(name, 'w', encoding='utf-8') as fh:
                fh.write(body)

    def make_gamefiles(self, names=None):
        os.makedirs(package_web.GAMEFILES_DIR, exist_ok=True)
        for name in (names if names is not None else package_web.REQUIRED):
            with open(os.path.join(package_web.GAMEFILES_DIR, name), 'wb') as fh:
                fh.write(b'x')
        return package_web.GAMEFILES_DIR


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

    def test_run_files_cover_the_loader(self):
        self.assertIn('index.html', package_web.RUN_FILES)
        self.assertIn('relive.wasm', package_web.RUN_FILES)
        self.assertIn('run_local_server.bat', package_web.RUN_FILES)  # the local runner

    def test_every_page_asset_is_a_run_file(self):
        # index.html only references files of its own folder: every one of
        # them must be deployed or the page loads broken (the logo went
        # missing from www once, this is the guard)
        with open(os.path.join(ROOT, 'out', 'index.html'), encoding='utf-8') as fh:
            page = fh.read()
        refs = set(re.findall(r'(?:src|href)=["\']\./([^"\']+)["\']', page))
        refs.update(re.findall(r'(?:src|href)=["\']([^"\':/]+\.[a-z0-9]+)["\']', page))
        self.assertTrue(refs, 'the page must reference its assets')
        for name in sorted(refs):
            self.assertIn(name, package_web.RUN_FILES,
                          name + ' is used by index.html but not deployed')


class IsoListFilesTest(ChdirTest):
    """The ISO reader against the committed fixture (see tools/make_test_iso.py)."""

    @classmethod
    def setUpClass(cls):
        with open(FIXTURE_ISO, 'rb') as fh:
            cls.entries = package_web.iso_list_files(FIXTURE_ISO)

    def test_finds_exactly_the_game_files(self):
        self.assertEqual(sorted(self.entries),
                         ['abemorph.ddv', 'begin.ddv', 'd1p2p1.ddv', 's1.lvl'])

    def test_non_game_files_are_ignored(self):
        self.assertNotIn('readme.txt', self.entries)

    def test_mixed_case_names_are_lowercased(self):
        self.assertIn('abemorph.ddv', self.entries)

    def test_iso_version_suffix_is_stripped(self):
        self.assertIn('d1p2p1.ddv', self.entries)

    def test_sub_directory_is_walked(self):
        self.assertIn('begin.ddv', self.entries)

    def test_sizes_are_read_from_directory_records(self):
        self.assertEqual(self.entries['abemorph.ddv'][1], 512)
        self.assertEqual(self.entries['s1.lvl'][1], 1024)
        self.assertEqual(self.entries['begin.ddv'][1], 128)

    def test_rejects_a_non_iso_file(self):
        with open('not-an.iso', 'wb') as fh:
            fh.write(b'hello')
        with self.assertRaises(ValueError):
            package_web.iso_list_files(os.path.join(os.getcwd(), 'not-an.iso'))


class FindGameSourceTest(ChdirTest):
    def test_explicit_folder_path(self):
        # a mounted CD drive or any folder given on the command line
        os.makedirs('D_drive')
        self.assertEqual(package_web.find_game_source('D_drive'), ('dir', 'D_drive'))

    def test_explicit_iso_file_path(self):
        with open('elsewhere.iso', 'wb') as fh:
            fh.write(b'x')
        self.assertEqual(package_web.find_game_source('elsewhere.iso'),
                         ('iso', 'elsewhere.iso'))

    def test_explicit_path_must_exist(self):
        self.assertIsNone(package_web.find_game_source('missing'))

    def test_gamefiles_folder_is_not_a_source(self):
        # the guide folder is written for the user to fill in, this tool
        # never reads it back: only an argument, an install or an ISO count
        self.make_gamefiles()
        self.assertIsNone(package_web.find_game_source(None))

    def test_iso_is_auto_detected(self):
        with open('game.iso', 'wb') as fh:
            fh.write(b'x')
        self.assertEqual(package_web.find_game_source(None), ('iso', 'game.iso'))

    def test_several_isos_without_parameter_is_an_error(self):
        for n in ('a.iso', 'b.iso'):
            with open(n, 'wb') as fh:
                fh.write(b'x')
        self.assertIsNone(package_web.find_game_source(None))

    def test_no_source_at_all_is_an_error(self):
        self.assertIsNone(package_web.find_game_source(None))

    def test_default_install_folder_is_used(self):
        # a default GOG or Steam install, picked up without an argument
        os.makedirs('installed')
        for name in package_web.REQUIRED:
            with open(os.path.join('installed', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.assertEqual(package_web.find_game_source(None), ('dir', 'installed'))

    def test_incomplete_install_folder_is_skipped(self):
        # a folder that only looks like an install must not be picked
        os.makedirs('installed')
        with open(os.path.join('installed', 's1.lvl'), 'wb') as fh:
            fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.assertIsNone(package_web.find_game_source(None))

    def test_install_folder_wins_over_gamefiles(self):
        # a default install is the preferred source, the working folder only
        # comes into play when no install is found
        self.make_gamefiles()
        os.makedirs('installed')
        for name in package_web.REQUIRED:
            with open(os.path.join('installed', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.assertEqual(package_web.find_game_source(None), ('dir', 'installed'))

    def test_argument_wins_over_an_install(self):
        # an explicit folder, drive or image is a manual override
        os.makedirs('given')
        os.makedirs('installed')
        for name in package_web.REQUIRED:
            with open(os.path.join('installed', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.assertEqual(package_web.find_game_source('given'), ('dir', 'given'))


class FindRunDirTest(ChdirTest):
    """The runtime folder lookup: out/ first, never outside the checkout."""

    def make_run_dir(self, path):
        os.makedirs(path, exist_ok=True)
        for name in package_web.RUN_FILES:
            with open(os.path.join(path, name), 'w', encoding='utf-8') as fh:
                fh.write('x')

    def test_out_under_the_current_folder_wins(self):
        self.make_run_dir(os.path.join('.', 'out'))
        self.make_run_dir('.')
        self.assertEqual(package_web.find_run_dir(), os.path.join('.', 'out'))

    def test_the_current_folder_is_used_when_run_from_inside_out(self):
        # run from within out/ itself: no out/out anywhere, . holds the set
        self.make_run_dir('.')
        self.assertEqual(package_web.find_run_dir(), '.')

    def test_the_checkouts_out_is_the_fallback(self):
        # run from anywhere else (the tools folder, a temp folder): the
        # out/ next to this script's checkout still resolves
        other = os.path.join(self.tmp, 'checkout')
        package_web.REPO_ROOT = other          # a checkout that is not cwd
        self.make_run_dir(os.path.join(other, 'out'))
        self.assertEqual(package_web.find_run_dir(),
                         os.path.join(other, 'out'))

    def test_an_incomplete_out_falls_through(self):
        # a half written out/ must not hide a complete folder further down
        os.makedirs('out')
        with open(os.path.join('out', 'index.html'), 'w', encoding='utf-8') as fh:
            fh.write('x')
        self.make_run_dir('.')
        self.assertEqual(package_web.find_run_dir(), '.')

    def test_nothing_complete_points_at_the_expected_folder(self):
        # for the error message: the place the build is supposed to write to
        os.makedirs('out')
        self.assertEqual(package_web.find_run_dir(), os.path.join('.', 'out'))


class DeployTest(ChdirTest):
    def test_check_on_incomplete_set_fails(self):
        self.make_run_files()
        src = self.make_gamefiles(['s1.lvl'])
        code, out = self.run_main(src, '--check')
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(package_web.OUT_DIR), '--check must write nothing')

    def test_check_on_complete_set_ok(self):
        self.make_run_files()
        src = self.make_gamefiles()
        code, out = self.run_main(src, '--check')
        self.assertEqual(code, 0)
        self.assertIn('OK', out)
        self.assertFalse(os.path.exists(package_web.OUT_DIR))

    def test_missing_run_files_is_an_error(self):
        src = self.make_gamefiles()
        code, out = self.run_main(src)
        self.assertEqual(code, 1)
        self.assertIn('relive.wasm', out)

    def test_deployed_contains_everything_needed_to_run(self):
        self.make_run_files()
        src = self.make_gamefiles([n.upper() for n in package_web.REQUIRED])  # CD like case
        code, out = self.run_main(src)
        self.assertEqual(code, 0)

        deployed = package_web.OUT_DIR
        for name in package_web.RUN_FILES:
            self.assertTrue(os.path.isfile(os.path.join(deployed, name)), name)
        self.assertTrue(os.path.isfile('index.html'),
                        'the run files must be copied, out/ stays whole')
        self.assertTrue(os.path.isdir(package_web.GAMEFILES_DIR),
                        'the game files source folder must be preserved')

        gamefiles = os.path.join(deployed, package_web.GAMEFILES_DIR)
        self.assertEqual(sorted(os.listdir(gamefiles)),
                         sorted(package_web.REQUIRED),
                         'game files must be copied under lowercase names')

        with open(os.path.join(deployed, 'manifest.json'), encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest['base'], 'gamefiles/')
        self.assertEqual(manifest['count'], 125)
        self.assertEqual(manifest['totalSize'], 125)  # one byte per file
        for entry in manifest['files']:
            self.assertEqual(entry['url'], entry['name'])
            self.assertEqual(entry['size'], 1)

        with open(os.path.join(deployed, 'run_local_server.bat'), 'rb') as fh:
            runner = fh.read()
        with open('run_local_server.bat', 'rb') as fh:
            self.assertEqual(runner, fh.read(),
                             'the runner must be the runtime one, copied as is')

    def test_run_files_are_copied_not_consumed(self):
        # the run folder is the tracked loader plus the last build: it must
        # survive packaging so the next build starts from it
        self.make_run_files()
        src = self.make_gamefiles()
        self.run_main(src)
        with open(os.path.join(package_web.OUT_DIR, 'app.js'), 'rb') as fh:
            self.assertEqual(fh.read(), b'run app.js')
        for name in package_web.RUN_FILES:
            self.assertTrue(os.path.exists(name), name + ' must stay in the source')

    def test_upload_safe_names_disguise_the_extensions(self):
        # for hosts that refuse .lvl or .ddv: the server name carries .bin,
        # the name the engine gets in memory stays real
        self.make_run_files()
        src = self.make_gamefiles()
        code, out = self.run_main(src, '--upload-safe')
        self.assertEqual(code, 0)
        gamefiles = os.path.join(package_web.OUT_DIR, package_web.GAMEFILES_DIR)
        names = sorted(os.listdir(gamefiles))
        self.assertTrue(all(n.endswith('.bin') for n in names), names[:3])
        with open(os.path.join(package_web.OUT_DIR, 'manifest.json'), encoding='utf-8') as fh:
            manifest = json.load(fh)
        first = manifest['files'][0]
        self.assertEqual(first['url'], first['name'] + '.bin')
        self.assertEqual(first['name'], package_web.REQUIRED[0])
        self.assertIn('naming', out)

    def test_build_number_is_stamped(self):
        self.make_run_files()
        src = self.make_gamefiles()
        code, out = self.run_main(src, '--build', '42')
        self.assertEqual(code, 0)
        self.assertIn('build42', out)
        with open(os.path.join(package_web.OUT_DIR, 'index.html'), encoding='utf-8') as fh:
            self.assertIn('<title>Oddly [build42]</title>', fh.read())
        with open(os.path.join(package_web.OUT_DIR, 'manifest.json'), encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['build'], '42')

    def test_build_number_falls_back_to_the_git_commit_count(self):
        num = package_web.build_number(None)
        # the tests run from a checkout: git knows the count
        self.assertIsNotNone(num)
        self.assertTrue(num.isdigit(), num)
        self.assertEqual(package_web.build_number('7'), '7', 'explicit wins')

    def test_second_run_works(self):
        # the run files are copied, not consumed: packaging twice is fine
        self.make_run_files()
        src = self.make_gamefiles()
        self.assertEqual(self.run_main(src)[0], 0)
        code, out = self.run_main(src)
        self.assertEqual(code, 0, 'the run files must still be there')
        self.assertTrue(os.path.isfile(os.path.join(package_web.OUT_DIR, 'app.js')))

    def test_no_source_leaves_the_guide_folder(self):
        # nothing to package: the user gets a readable folder instead of an
        # empty error, holding the full file list and the legal note
        self.make_run_files()
        code, out = self.run_main()
        self.assertEqual(code, 1)
        guide = os.path.join(package_web.OUT_DIR, package_web.GAMEFILES_DIR,
                             'readme.txt')
        self.assertTrue(os.path.isfile(guide), 'the guide folder must be created')
        with open(guide, encoding='utf-8') as fh:
            text = fh.read()
        for name in package_web.REQUIRED:
            self.assertIn(name, text, name)
        self.assertIn('own copy', text, 'the legal note must be there')
        self.assertIn('your own responsibility', text, 'the legal note must be there')
        self.assertIn('readme', out.lower(), 'the console must point at it')

    def test_check_writes_nothing_without_a_source(self):
        self.make_run_files()
        code, out = self.run_main('--check')
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(package_web.OUT_DIR),
                         '--check must write nothing')

    def test_guide_never_touches_existing_files(self):
        # a folder left by a previous run is never overwritten
        path = os.path.join(package_web.OUT_DIR, package_web.GAMEFILES_DIR)
        os.makedirs(path)
        keep = os.path.join(path, 's1.lvl')
        with open(keep, 'wb') as fh:
            fh.write(b'keep')
        self.assertIsNone(package_web.write_gamefiles_guide(package_web.OUT_DIR))
        with open(keep, 'rb') as fh:
            self.assertEqual(fh.read(), b'keep')


class DeployFromIsoTest(ChdirTest):
    @unittest.skipUnless(pycdlib, 'needs pycdlib (dev dependency)')
    def test_end_to_end_from_a_full_iso(self):
        # build a complete set ISO in the current directory
        iso = pycdlib.PyCdlib()
        iso.new(interchange_level=1, joliet=3, vol_ident='FULLSET')
        for name in package_web.REQUIRED:
            data = b'y' * 2
            iso.add_fp(io.BytesIO(data), len(data),
                       '/' + name.upper() + ';1', joliet_path='/' + name.upper())
        iso.write('full.iso')
        iso.close()

        self.make_run_files()
        code, out = self.run_main('full.iso')
        self.assertEqual(code, 0)
        gamefiles = os.path.join(package_web.OUT_DIR, package_web.GAMEFILES_DIR)
        self.assertEqual(sorted(os.listdir(gamefiles)), sorted(package_web.REQUIRED))
        self.assertTrue(os.path.isfile('full.iso'), 'the image is the archive, it stays')

    @unittest.skipUnless(pycdlib, 'needs pycdlib (dev dependency)')
    def test_auto_detected_iso_without_parameter(self):
        iso = pycdlib.PyCdlib()
        iso.new(interchange_level=1, joliet=3, vol_ident='FULLSET')
        for name in package_web.REQUIRED:
            data = b'y' * 2
            iso.add_fp(io.BytesIO(data), len(data),
                       '/' + name.upper() + ';1', joliet_path='/' + name.upper())
        iso.write('auto.iso')
        iso.close()

        self.make_run_files()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)


class RemovePathTest(ChdirTest):
    def test_removes_real_directory(self):
        os.makedirs(os.path.join('d'))
        with open(os.path.join('d', 'a.txt'), 'w') as fh:
            fh.write('x')
        package_web._remove_path('d')
        self.assertFalse(os.path.exists('d'))

    def test_removes_single_file(self):
        with open('f.bin', 'w') as fh:
            fh.write('x')
        package_web._remove_path('f.bin')
        self.assertFalse(os.path.exists('f.bin'))

    @unittest.skipUnless(sys.platform == 'win32', 'junctions are a Windows concept')
    def test_removing_junction_spares_the_target(self):
        # the safety property that motivated _remove_path: removing a
        # junction must NEVER delete the linked directory's content
        os.makedirs('target')
        with open(os.path.join('target', 'keep.txt'), 'w') as fh:
            fh.write('important')
        subprocess.run(['cmd', '/c', 'mklink', '/J', 'link', 'target'],
                       check=True, capture_output=True)
        package_web._remove_path('link')
        self.assertFalse(os.path.lexists('link'), 'the junction itself must be gone')
        self.assertTrue(os.path.exists(os.path.join('target', 'keep.txt')),
                        'the linked target content must survive')


if __name__ == '__main__':
    unittest.main(verbosity=2)
