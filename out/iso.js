// Copyright (c) 2026 Cyril Bouvier (parad0x141)
// SPDX-License-Identifier: MIT
// Minimal ISO9660 + Joliet reader (pure functions, no DOM): extracted
// here so it can be unit tested, see out/tests.html.
    function isoSlice(file, offset, length) {
      return new Promise(function (res, rej) {
        var fr = new FileReader();
        fr.onload = function () { res(new Uint8Array(fr.result)); };
        fr.onerror = function () { rej(fr.error || new Error('read failed')); };
        fr.readAsArrayBuffer(file.slice(offset, offset + length));
      });
    }

    function isoName(bytes, joliet) {
      var s = '';
      if (joliet) {
        // Joliet names are big endian UCS-2
        for (var i = 0; i + 1 < bytes.length; i += 2) {
          s += String.fromCharCode((bytes[i] << 8) | bytes[i + 1]);
        }
      } else {
        for (var j = 0; j < bytes.length; j++) {
          s += String.fromCharCode(bytes[j]);
        }
      }
      return s;
    }

    async function isoListFiles(file) {
      var SEC = 2048;
      var pvd = null, joliet = false;
      // volume descriptors start at sector 16
      for (var i = 16; i < 32; i++) {
        var vd = await isoSlice(file, i * SEC, SEC);
        if (vd[1] !== 0x43 || vd[2] !== 0x44 || vd[3] !== 0x30 ||
            vd[4] !== 0x30 || vd[5] !== 0x31) {
          break; // no "CD001" magic
        }
        if (vd[0] === 2) {
          // supplementary descriptor: Joliet keeps the real file names
          var esc = String.fromCharCode(vd[88], vd[89], vd[90]);
          if (esc === '%/@' || esc === '%/C' || esc === '%/E') {
            pvd = vd;
            joliet = true;
          }
        } else if (vd[0] === 1 && !pvd) {
          pvd = vd;
        } else if (vd[0] === 255) {
          break;
        }
      }
      if (!pvd) throw new Error('not an ISO9660 image');

      var files = Object.create(null);

      async function walk(rec, depth) {
        if (depth > 8) return;
        var lba = rec[2] | (rec[3] << 8) | (rec[4] << 16) | (rec[5] << 24);
        var size = rec[10] | (rec[11] << 8) | (rec[12] << 16) | (rec[13] << 24);
        var data = await isoSlice(file, lba * SEC, size);
        var off = 0;
        while (off < data.length) {
          var len = data[off];
          if (len === 0) {
            off = (Math.floor(off / SEC) + 1) * SEC; // padding to next sector
            continue;
          }
          var entry = data.subarray(off, off + len);
          var nameLen = entry[32];
          var raw = entry.subarray(33, 33 + nameLen);
          var isDir = (entry[25] & 0x02) !== 0;
          var isDot = nameLen === 1 && (raw[0] === 0 || raw[0] === 1);
          if (!isDot) {
            var name = isoName(raw, joliet).replace(/;.*$/, '').replace(/\.$/, '');
            if (isDir) {
              await walk(entry, depth + 1);
            } else if (/\.(lvl|ddv)$/i.test(name) || /^sounds\.dat$/i.test(name)) {
              files[name.toLowerCase()] = {
                lba: entry[2] | (entry[3] << 8) | (entry[4] << 16) | (entry[5] << 24),
                size: entry[10] | (entry[11] << 8) | (entry[12] << 16) | (entry[13] << 24)
              };
            }
          }
          off += len;
        }
      }

      await walk(pvd.subarray(156, 190), 0); // root directory record
      return files;
    }
