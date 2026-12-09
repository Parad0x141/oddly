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
                    if name.startswith('index') else 'run ' + name)
            with open(name, 'w', encoding='utf-8') as fh:
                fh.write(body)

    def make_gamefiles(self, gid='ao', names=None):
        """A source folder holding one game's file set (or a subset)."""
        g = package_web.GAMES[gid]
        os.makedirs(g['gamefiles'], exist_ok=True)
        for name in (names if names is not None else g['files']):
            with open(os.path.join(g['gamefiles'], name), 'wb') as fh:
                fh.write(b'x')
        return g['gamefiles']


class RequiredListTest(unittest.TestCase):
    """The GAMES file lists are the source of truth: guard their invariants."""

    def test_canonical_counts(self):
        self.assertEqual(len(package_web.REQUIRED_AO), 125)
        self.assertEqual(len(set(package_web.REQUIRED_AO)), 125, 'duplicate entry')
        self.assertEqual(sum(1 for n in package_web.REQUIRED_AO if n.endswith('.lvl')), 14)
        self.assertEqual(sum(1 for n in package_web.REQUIRED_AO if n.endswith('.ddv')), 111)
        self.assertEqual(len(package_web.REQUIRED_AE), 151)
        self.assertEqual(len(set(package_web.REQUIRED_AE)), 151, 'duplicate entry')
        self.assertEqual(sum(1 for n in package_web.REQUIRED_AE if n.endswith('.lvl')), 11)
        self.assertEqual(sum(1 for n in package_web.REQUIRED_AE if n.endswith('.ddv')), 139)

    def test_exoddus_needs_sounds_dat(self):
        # the audio engine opens it, without it the game runs silent
        self.assertIn('sounds.dat', package_web.REQUIRED_AE)
        self.assertNotIn('sounds.dat', package_web.REQUIRED_AO)

    def test_the_two_sets_are_named_by_their_own_markers(self):
        self.assertIn(package_web.GAMES['ao']['marker'], package_web.REQUIRED_AO)
        self.assertIn(package_web.GAMES['ae']['marker'], package_web.REQUIRED_AE)
        self.assertNotIn('st.lvl', package_web.REQUIRED_AO)
        self.assertNotIn('s1.lvl', package_web.REQUIRED_AE)

    def test_all_names_are_lowercase(self):
        for gid, g in package_web.GAMES.items():
            for name in g['files']:
                self.assertEqual(name, name.lower(), name)

    def test_the_two_sets_share_no_name(self):
        # what makes per name classification safe: a disc of one game can
        # never be mistaken for a disc of the other
        self.assertFalse(set(package_web.REQUIRED_AO) & set(package_web.REQUIRED_AE))

    def test_the_loader_config_matches(self):
        # the per page config in out/app.js must agree on the file names
        with open(os.path.join(ROOT, 'out', 'app.js'), encoding='utf-8') as fh:
            app = fh.read()
        for gid, g in package_web.GAMES.items():
            self.assertIn("manifest: '%s'" % g['manifest'], app, gid)
            self.assertIn("base: '%s/'" % g['gamefiles'], app, gid)

    def test_run_files_cover_the_loader(self):
        self.assertIn('index.html', package_web.RUN_FILES)
        self.assertIn('index2.html', package_web.RUN_FILES)
        self.assertIn('relive.wasm', package_web.RUN_FILES)
        self.assertIn('run_local_server.bat', package_web.RUN_FILES)  # the local runner

    def test_every_page_asset_is_a_run_file(self):
        # the pages only reference files of their own folder: every one of
        # them must be deployed or the page loads broken (the logo went
        # missing from www once, this is the guard)
        for page_name in ('index.html', 'index2.html'):
            with open(os.path.join(ROOT, 'out', page_name), encoding='utf-8') as fh:
                page = fh.read()
            refs = set(re.findall(r'(?:src|href)=["\']\./([^"\']+)["\']', page))
            refs.update(re.findall(r'(?:src|href)=["\']([^"\':/]+\.[a-z0-9]+)["\']', page))
            self.assertTrue(refs, page_name + ' must reference its assets')
            for name in sorted(refs):
                self.assertIn(name, package_web.RUN_FILES,
                              name + ' is used by ' + page_name + ' but not deployed')


class IsoListFilesTest(ChdirTest):
    """The ISO reader against the committed fixture (see tools/make_test_iso.py)."""

    @classmethod
    def setUpClass(cls):
        with open(FIXTURE_ISO, 'rb') as fh:
            cls.entries = package_web.iso_list_files(FIXTURE_ISO)

    def test_finds_exactly_the_game_files(self):
        self.assertEqual(sorted(self.entries),
                         ['abemorph.ddv', 'begin.ddv', 'd1p2p1.ddv', 's1.lvl', 'sounds.dat'])

    def test_sounds_dat_is_kept(self):
        # it is a game file (Abe's Exoddus audio), not junk
        self.assertEqual(self.entries['sounds.dat'][1], 64)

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


class ResolveSourcesTest(ChdirTest):
    def test_explicit_folder_path(self):
        # a mounted CD drive or any folder given on the command line
        self.make_gamefiles('ao')
        self.assertEqual(package_web.resolve_sources(['gamefiles']),
                         [('ao', [('dir', 'gamefiles')])])

    def test_explicit_iso_file_path(self):
        # an ISO is classified by its files, here a stub
        with open('elsewhere.iso', 'wb') as fh:
            fh.write(b'x')
        real = package_web.iso_list_files
        package_web.iso_list_files = lambda p: {'st.lvl': (0, 1)}
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        self.assertEqual(package_web.resolve_sources(['elsewhere.iso']),
                         [('ae', [('iso', 'elsewhere.iso')])])

    def test_explicit_path_must_exist(self):
        self.assertEqual(package_web.resolve_sources(['missing']), [])

    def test_a_folder_without_game_files_is_rejected(self):
        os.makedirs('junk')
        with open(os.path.join('junk', 'readme.txt'), 'w', encoding='utf-8') as fh:
            fh.write('x')
        self.assertEqual(package_web.resolve_sources(['junk']), [])

    def test_both_games_in_one_folder(self):
        self.make_gamefiles('ao')
        self.make_gamefiles('ae')
        merged = 'merged'
        os.makedirs(merged)
        for gid in ('ao', 'ae'):
            for name in package_web.GAMES[gid]['files']:
                os.replace(os.path.join(package_web.GAMES[gid]['gamefiles'], name),
                           os.path.join(merged, name))
        got = package_web.resolve_sources([merged])
        self.assertEqual(sorted(g[0] for g in got), ['ae', 'ao'])
        for gid, sources in got:
            self.assertEqual(sources, [('dir', merged)])

    def test_two_isos_of_a_multi_disc_set_merge(self):
        # a game spread over several discs: levels and sounds on one, the
        # movies on the other. Both are scanned and merged at build time
        real = package_web.iso_list_files
        sets = {'disc1.iso': {'st.lvl': (0, 1), 'sounds.dat': (0, 1)},
                'disc2.iso': {'backstry.ddv': (0, 1)}}
        package_web.iso_list_files = lambda p: sets[os.path.basename(p)]
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        for name in sets:
            with open(name, 'wb') as fh:
                fh.write(b'x')
        got = package_web.resolve_sources([])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0][0], 'ae')
        self.assertEqual([s[1] for s in got[0][1]], ['disc1.iso', 'disc2.iso'])

    def test_merged_files_first_source_wins(self):
        # the same file on two discs: the first source keeps it
        real = package_web.iso_list_files
        sets = {'a.iso': {'st.lvl': (1, 2)}, 'b.iso': {'st.lvl': (3, 4)}}
        package_web.iso_list_files = lambda p: sets[os.path.basename(p)]
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        for name in sets:
            with open(name, 'wb') as fh:
                fh.write(b'x')
        sources = [('iso', 'a.iso'), ('iso', 'b.iso')]
        self.assertEqual(package_web.merged_files(sources)['st.lvl'],
                         ('iso', 'a.iso', 1, 2))

    def test_guide_folder_is_not_a_source(self):
        # the guide folder is written for the user to fill in, this tool
        # never reads it back: only arguments, installs and ISOs count
        self.make_gamefiles('ao')
        self.assertEqual(package_web.resolve_sources([]), [])

    def test_iso_is_auto_detected(self):
        real = package_web.iso_list_files
        package_web.iso_list_files = lambda p: {'s1.lvl': (0, 1)}
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        with open('game.iso', 'wb') as fh:
            fh.write(b'x')
        self.assertEqual(package_web.resolve_sources([]), [('ao', [('iso', 'game.iso')])])

    def test_two_isos_one_per_game(self):
        real = package_web.iso_list_files
        sets = {'oddysee.iso': {'s1.lvl': (0, 1)}, 'exoddus.iso': {'st.lvl': (0, 1)}}
        package_web.iso_list_files = lambda p: sets[os.path.basename(p)]
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        for name in sets:
            with open(name, 'wb') as fh:
                fh.write(b'x')
        got = dict(package_web.resolve_sources([]))
        self.assertEqual(got['ao'], [('iso', 'oddysee.iso')])
        self.assertEqual(got['ae'], [('iso', 'exoddus.iso')])

    def test_no_source_at_all_is_an_error(self):
        self.assertEqual(package_web.resolve_sources([]), [])

    def test_default_install_folder_is_used(self):
        # a default GOG install, picked up without an argument
        os.makedirs('installed-ao')
        for name in package_web.GAMES['ao']['files']:
            with open(os.path.join('installed-ao', name), 'wb') as fh:
                fh.write(b'x')
        os.makedirs('installed-ae')
        for name in package_web.GAMES['ae']['files']:
            with open(os.path.join('installed-ae', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed-ao', 'installed-ae']
        got = dict(package_web.resolve_sources([]))
        self.assertEqual(got['ao'], [('dir', 'installed-ao')])
        self.assertEqual(got['ae'], [('dir', 'installed-ae')])

    def test_incomplete_install_folder_is_skipped(self):
        # a folder that only looks like an install must not be picked
        os.makedirs('installed')
        with open(os.path.join('installed', 's1.lvl'), 'wb') as fh:
            fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.assertEqual(package_web.resolve_sources([]), [])

    def test_install_files_win_over_iso_files(self):
        # precedence per file name: an install is the preferred source,
        # the images only complete it
        real = package_web.iso_list_files
        package_web.iso_list_files = lambda p: {'s1.lvl': (9, 9)}
        self.addCleanup(setattr, package_web, 'iso_list_files', real)
        with open('game.iso', 'wb') as fh:
            fh.write(b'x')
        os.makedirs('installed')
        for name in package_web.GAMES['ao']['files']:
            with open(os.path.join('installed', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        got = package_web.resolve_sources([])
        self.assertEqual([s[1] for s in got[0][1]], ['installed', 'game.iso'])
        merged = package_web.merged_files(got[0][1])
        self.assertEqual(merged['s1.lvl'][0], 'dir', 'the install keeps its files')

    def test_argument_wins_over_an_install(self):
        # an explicit folder, drive or image is a manual override
        os.makedirs('given')
        os.makedirs('installed')
        for name in package_web.GAMES['ao']['files']:
            with open(os.path.join('installed', name), 'wb') as fh:
                fh.write(b'x')
        package_web.install_dirs = lambda: ['installed']
        self.make_gamefiles('ao', ['s1.lvl'])          # marker in 'given' below
        os.replace('gamefiles/s1.lvl', 'given/s1.lvl')
        self.assertEqual(package_web.resolve_sources(['given']),
                         [('ao', [('dir', 'given')])])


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
        src = self.make_gamefiles('ao', ['s1.lvl'])
        code, out = self.run_main(src, '--check')
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(package_web.OUT_DIR), '--check must write nothing')

    def test_check_on_complete_set_ok(self):
        self.make_run_files()
        src = self.make_gamefiles('ao')
        code, out = self.run_main(src, '--check')
        self.assertEqual(code, 0)
        self.assertIn('OK', out)
        self.assertFalse(os.path.exists(package_web.OUT_DIR))

    def test_missing_run_files_is_an_error(self):
        src = self.make_gamefiles('ao')
        code, out = self.run_main(src)
        self.assertEqual(code, 1)
        self.assertIn('relive.wasm', out)

    def test_deployed_contains_everything_needed_to_run(self):
        self.make_run_files()
        g = package_web.GAMES['ao']
        src = self.make_gamefiles('ao', [n.upper() for n in g['files']])  # CD like case
        code, out = self.run_main(src)
        self.assertEqual(code, 0)

        deployed = package_web.OUT_DIR
        for name in package_web.RUN_FILES:
            self.assertTrue(os.path.isfile(os.path.join(deployed, name)), name)
        self.assertTrue(os.path.isfile('index.html'),
                        'the run files must be copied, out/ stays whole')
        self.assertTrue(os.path.isdir(g['gamefiles']),
                        'the game files source folder must be preserved')

        gamefiles = os.path.join(deployed, g['gamefiles'])
        self.assertEqual(sorted(os.listdir(gamefiles)),
                         sorted(g['files']),
                         'game files must be copied under lowercase names')

        with open(os.path.join(deployed, g['manifest']), encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest['base'], g['gamefiles'] + '/')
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

    def test_deployed_exoddus_carries_sounds_dat(self):
        # the audio engine opens sounds.dat, a set without it runs silent
        self.make_run_files()
        g = package_web.GAMES['ae']
        src = self.make_gamefiles('ae')
        code, out = self.run_main(src)
        self.assertEqual(code, 0)
        gamefiles = os.path.join(package_web.OUT_DIR, g['gamefiles'])
        self.assertEqual(sorted(os.listdir(gamefiles)), sorted(g['files']))
        self.assertTrue(os.path.isfile(os.path.join(gamefiles, 'sounds.dat')))
        with open(os.path.join(package_web.OUT_DIR, g['manifest']), encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest['base'], g['gamefiles'] + '/')
        self.assertEqual(manifest['count'], 151)
        self.assertEqual(manifest['totalSize'], 151)
        self.assertIn('sounds.dat', [f['name'] for f in manifest['files']])

    def test_both_games_deploy_side_by_side(self):
        # one www, two pages, two manifests, no cross talk
        self.make_run_files()
        src_ao = self.make_gamefiles('ao')
        src_ae = self.make_gamefiles('ae')
        code, out = self.run_main(src_ao, src_ae)
        self.assertEqual(code, 0)
        for gid in ('ao', 'ae'):
            g = package_web.GAMES[gid]
            self.assertTrue(os.path.isfile(os.path.join(package_web.OUT_DIR, g['manifest'])), gid)
            files = os.listdir(os.path.join(package_web.OUT_DIR, g['gamefiles']))
            self.assertEqual(sorted(files), sorted(g['files']), gid)

    def test_one_game_missing_gets_its_guide(self):
        # the page of the missing game still opens, in pick your files mode
        self.make_run_files()
        src = self.make_gamefiles('ao')
        code, out = self.run_main(src)
        self.assertEqual(code, 0)
        guide = os.path.join(package_web.OUT_DIR,
                             package_web.GAMES['ae']['gamefiles'], 'readme.txt')
        self.assertTrue(os.path.isfile(guide), 'the Exoddus guide must be created')

    def test_run_files_are_copied_not_consumed(self):
        # the run folder is the tracked loader plus the last build: it must
        # survive packaging so the next build starts from it
        self.make_run_files()
        src = self.make_gamefiles('ao')
        self.run_main(src)
        with open(os.path.join(package_web.OUT_DIR, 'app.js'), 'rb') as fh:
            self.assertEqual(fh.read(), b'run app.js')
        for name in package_web.RUN_FILES:
            self.assertTrue(os.path.exists(name), name + ' must stay in the source')

    def test_upload_safe_names_disguise_the_extensions(self):
        # for hosts that refuse .lvl or .ddv: the server name carries .bin,
        # the name the engine gets in memory stays real
        self.make_run_files()
        g = package_web.GAMES['ao']
        src = self.make_gamefiles('ao')
        code, out = self.run_main(src, '--upload-safe')
        self.assertEqual(code, 0)
        gamefiles = os.path.join(package_web.OUT_DIR, g['gamefiles'])
        names = sorted(os.listdir(gamefiles))
        self.assertTrue(all(n.endswith('.bin') for n in names), names[:3])
        with open(os.path.join(package_web.OUT_DIR, g['manifest']), encoding='utf-8') as fh:
            manifest = json.load(fh)
        first = manifest['files'][0]
        self.assertEqual(first['url'], first['name'] + '.bin')
        self.assertEqual(first['name'], g['files'][0])
        self.assertIn('naming', out)

    def test_build_number_is_stamped(self):
        self.make_run_files()
        g = package_web.GAMES['ao']
        src = self.make_gamefiles('ao')
        code, out = self.run_main(src, '--build', '42')
        self.assertEqual(code, 0)
        self.assertIn('build42', out)
        for page in ('index.html', 'index2.html'):
            with open(os.path.join(package_web.OUT_DIR, page), encoding='utf-8') as fh:
                self.assertIn('<title>Oddly [build42]</title>', fh.read())
        with open(os.path.join(package_web.OUT_DIR, g['manifest']), encoding='utf-8') as fh:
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
        src = self.make_gamefiles('ao')
        self.assertEqual(self.run_main(src)[0], 0)
        code, out = self.run_main(src)
        self.assertEqual(code, 0, 'the run files must still be there')
        self.assertTrue(os.path.isfile(os.path.join(package_web.OUT_DIR, 'app.js')))

    def test_no_source_leaves_the_guide_folders(self):
        # nothing to package: the user gets readable folders instead of an
        # empty error, holding the full file list and the legal note
        self.make_run_files()
        code, out = self.run_main()
        self.assertEqual(code, 1)
        for gid, g in package_web.GAMES.items():
            guide = os.path.join(package_web.OUT_DIR, g['gamefiles'], 'readme.txt')
            self.assertTrue(os.path.isfile(guide), 'guide for ' + gid)
            with open(guide, encoding='utf-8') as fh:
                text = fh.read()
            for name in g['files']:
                self.assertIn(name, text, name)
            self.assertIn(g['label'], text, 'the readme names its game')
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
        path = os.path.join(package_web.OUT_DIR, package_web.GAMES['ao']['gamefiles'])
        os.makedirs(path)
        keep = os.path.join(path, 's1.lvl')
        with open(keep, 'wb') as fh:
            fh.write(b'keep')
        self.assertIsNone(package_web.write_gamefiles_guide(package_web.OUT_DIR, 'ao'))
        with open(keep, 'rb') as fh:
            self.assertEqual(fh.read(), b'keep')


class DeployFromIsoTest(ChdirTest):
    @staticmethod
    def make_full_iso(path, names):
        iso = pycdlib.PyCdlib()
        iso.new(interchange_level=1, joliet=3, vol_ident='FULLSET')
        for name in names:
            data = b'y' * 2
            iso.add_fp(io.BytesIO(data), len(data),
                       '/' + name.upper() + ';1', joliet_path='/' + name.upper())
        iso.write(path)
        iso.close()

    @unittest.skipUnless(pycdlib, 'needs pycdlib (dev dependency)')
    def test_end_to_end_from_a_full_iso(self):
        # build a complete set ISO in the current directory
        g = package_web.GAMES['ao']
        self.make_full_iso('full.iso', g['files'])

        self.make_run_files()
        code, out = self.run_main('full.iso')
        self.assertEqual(code, 0)
        gamefiles = os.path.join(package_web.OUT_DIR, g['gamefiles'])
        self.assertEqual(sorted(os.listdir(gamefiles)), sorted(g['files']))
        self.assertTrue(os.path.isfile('full.iso'), 'the image is the archive, it stays')

    @unittest.skipUnless(pycdlib, 'needs pycdlib (dev dependency)')
    def test_auto_detected_iso_without_parameter(self):
        g = package_web.GAMES['ae']
        self.make_full_iso('auto.iso', g['files'])

        self.make_run_files()
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        gamefiles = os.path.join(package_web.OUT_DIR, g['gamefiles'])
        self.assertIn('sounds.dat', os.listdir(gamefiles))

    @unittest.skipUnless(pycdlib, 'needs pycdlib (dev dependency)')
    def test_multi_disc_set_merges(self):
        # Exoddus shipped on two discs sometimes: one holds the levels and
        # sounds, the other the movies. Both are read and merged into one
        # complete set.
        g = package_web.GAMES['ae']
        names = sorted(g['files'])
        half = len(names) // 2
        disc1, disc2 = names[:half], names[half:]
        self.make_full_iso('disc1.iso', disc1)
        self.make_full_iso('disc2.iso', disc2)

        self.make_run_files()
        code, out = self.run_main('disc1.iso', 'disc2.iso')
        self.assertEqual(code, 0, out)
        gamefiles = os.path.join(package_web.OUT_DIR, g['gamefiles'])
        self.assertEqual(sorted(os.listdir(gamefiles)), names)
        with open(os.path.join(package_web.OUT_DIR, g['manifest']), encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['count'], len(names))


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
