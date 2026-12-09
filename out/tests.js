// Copyright (c) 2026 Cyril Bouvier (parad0x141)
// SPDX-License-Identifier: MIT
// Zero dependency unit tests for iso.js (the ISO reader).
// Open out/tests.html in a browser (via run_local_server.py), results render here.
(async function () {
  var out = document.getElementById('out');
  var summary = document.getElementById('summary');
  var passed = 0, failed = 0;

  function assert(name, cond, detail) {
    var div = document.createElement('div');
    div.className = cond ? 'ok' : 'fail';
    div.textContent = (cond ? 'PASS ' : 'FAIL ') + name + (cond || !detail ? '' : ' — ' + detail);
    out.appendChild(div);
    if (cond) passed++; else failed++;
  }

  out.textContent = '';

  // ---------------------------------------------------------- isoName
  var ucs2 = new Uint8Array([0x00, 0x41, 0x00, 0x42, 0x00, 0x43]); // "ABC" in Joliet
  assert('isoName decodes Joliet UCS-2 big endian', isoName(ucs2, true) === 'ABC',
         'got "' + isoName(ucs2, true) + '"');
  var plain = new Uint8Array([0x41, 0x42, 0x43]); // "ABC" plain ISO9660
  assert('isoName decodes plain ISO9660 names', isoName(plain, false) === 'ABC');

  // ---------------------------------------------------------- isoListFiles
  var entries;
  try {
    var resp = await fetch('tests/fixtures/test.iso');
    if (!resp.ok) throw new Error('fixture fetch: HTTP ' + resp.status);
    var blob = await resp.blob();
    entries = await isoListFiles(new File([blob], 'test.iso'));
  } catch (e) {
    assert('isoListFiles runs', false, String(e));
    summary.textContent = 'FAILED (could not read the fixture)';
    summary.className = 'fail';
    return;
  }

  var names = Object.keys(entries).sort();
  assert('finds exactly the 5 game files', names.length === 5,
         'got ' + names.length + ': ' + names.join(', '));
  assert('README.TXT is ignored', names.indexOf('readme.txt') === -1);
  assert('sounds.dat is kept, it is a game file', !!entries['sounds.dat'],
         'missing sounds.dat');
  assert('mixed case name is lowercased', !!entries['abemorph.ddv'],
         'missing abemorph.ddv');
  assert('already lowercase name is kept', !!entries['s1.lvl']);
  assert('ISO ;1 suffix is stripped', !!entries['d1p2p1.ddv'],
         'missing d1p2p1.ddv');
  assert('sub directory is walked', !!entries['begin.ddv'],
         'missing begin.ddv from SUB/');
  assert('sizes are read from the directory records',
         entries['abemorph.ddv'] && entries['abemorph.ddv'].size === 512 &&
         entries['s1.lvl'] && entries['s1.lvl'].size === 1024 &&
         entries['begin.ddv'] && entries['begin.ddv'].size === 128);

  summary.textContent = failed === 0
    ? 'ALL TESTS PASSED (' + passed + ')'
    : failed + ' FAILED, ' + passed + ' passed';
  summary.className = failed === 0 ? 'ok' : 'fail';
  window.__testsDone = failed === 0 ? 'passed' : 'failed';
})();
