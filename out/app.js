// Copyright (c) 2026 Cyril Bouvier (parad0x141)
// SPDX-License-Identifier: MIT
// Oddly loader: game file staging (folder, .ISO or server cache),
// UI, canvas guard and display filters.
    // ============================================================
    //  which game this page runs: index.html is Abe's Oddysee,
    //  index2.html is Abe's Exoddus (window.ODDLY_GAME, set by the
    //  page before this script). Everything below is scoped by it:
    //  the manifest, the local cache database (game files AND saves,
    //  two games on one origin must never share them), the expected
    //  file counts, and the engine start argument.
    // ============================================================
    var GAME = (window.ODDLY_GAME === 'ae') ? 'ae' : 'ao';
    var GAME_CFG = {
      ao: {
        label: "Abe's Oddysee",
        manifest: 'manifest.json',
        base: 'gamefiles/',
        db: 'relive-gamefiles-ao',
        levels: 14,
        cutscenes: 111,
        startArgs: ['AO'],
        // The cheat ids come from Source/relive/OddlyCheats.cpp. The labels
        // live here, where every other word the player reads lives.
        cheatGame: 0,
        cheatLabels: {
          1: 'Fart gas',
          2: 'Voice locks',
          3: 'Movie select',
          4: 'Level select'
        }
      },
      ae: {
        label: "Abe's Exoddus",
        manifest: 'manifest-ae.json',
        base: 'gamefiles-ae/',
        db: 'relive-gamefiles-ae',
        levels: 11,
        cutscenes: 139,
        startArgs: ['AE'],
        cheatGame: 1,
        cheatLabels: {
          5: 'Movie select',
          6: 'Level select'
        }
      }
    };
    var CFG = GAME_CFG[GAME];
    // ============================================================
    //  status
    // ============================================================
    var statusEl = document.getElementById('status');
    var btnFetch = document.getElementById('btnFetch');
    var btnPick = document.getElementById('btnPick');
    var btnPlay = document.getElementById('btnPlay');
    var btnClear = document.getElementById('btnClearCache');
    var fileInput = document.getElementById('fileInput');

    function setStatus(t, cls) {
      statusEl.textContent = t;
      statusEl.className = cls || '';
      console.log('[status]', t);
    }

    // ============================================================
    //  progress bar
    // ============================================================
    var progressWrap = document.getElementById('progressWrap');
    var progressFill = document.getElementById('progressFill');
    var progressText = document.getElementById('progressText');

    function showProgress(text) {
      progressWrap.style.display = 'flex';
      progressText.textContent = text;
    }
    function setProgress(done, total, text) {
      var pct = total > 0 ? (done / total * 100) : 0;
      progressFill.style.width = pct.toFixed(1) + '%';
      progressText.textContent =
        (text ? text + ': ' : '') +
        (done / 1048576).toFixed(1) + ' / ' + (total / 1048576).toFixed(1) + ' MB (' + pct.toFixed(0) + '%)';
    }
    function hideProgress() { progressWrap.style.display = 'none'; }

    // ============================================================
    //  side drawer: the page panel holding the game file actions and
    //  the page tools. Only the display filters live around the game
    //  frame, everything else waits in the drawer.
    // ============================================================
    var drawerEl = document.getElementById('drawer');
    var drawerScrim = document.getElementById('drawerScrim');

    function drawerOpen() { return drawerEl.classList.contains('open'); }

    function openDrawer() {
      drawerEl.classList.add('open');
      drawerScrim.hidden = false;
      refreshCheats();
    }

    function closeDrawer() {
      drawerEl.classList.remove('open');
      drawerScrim.hidden = true;
    }

    document.getElementById('btnMenu').addEventListener('click', function () {
      if (drawerOpen()) closeDrawer(); else openDrawer();
    });
    document.getElementById('btnDrawerClose').addEventListener('click', closeDrawer);
    drawerScrim.addEventListener('click', closeDrawer);
    openDrawer();  // choosing the game files is always the first thing to do

    // ============================================================
    //  log buffer + detached console window
    // ============================================================
    var MAX_LINES = 5000;
    var logLines = [];
    var sentIdx = 0;

    function log(t) {
      logLines.push(t);
      if (logLines.length > MAX_LINES) {
        var drop = logLines.length - MAX_LINES;
        logLines.splice(0, drop);
        sentIdx = Math.max(0, sentIdx - drop);
      }
      console.log('[relive]', t);
    }

    var consoleWin = null;
    var btnConsole = document.getElementById('btnConsole');

    var CONSOLE_HTML =
      '<!DOCTYPE html><html><head><meta charset="utf-8">' +
      '<title>R.E.L.I.V.E.: console</title><style>' +
      'html,body{margin:0;background:#0c0c10;color:#9a9ab0;}' +
      'body{font:12px/1.45 Consolas,Monaco,monospace;padding:8px;}' +
      '#out div{white-space:pre-wrap;word-break:break-word;}' +
      '#out div.err{color:#ff7a7a;}#out div.warn{color:#e0c060;}' +
      '</style></head><body><div id="out"></div></body></html>';

    function consoleBody() {
      return (consoleWin && !consoleWin.closed)
        ? consoleWin.document.getElementById('out') : null;
    }

    function flushConsole() {
      if (consoleWin && consoleWin.closed) {
        consoleWin = null;
        sentIdx = 0;
        updateConsoleBtn();
        return;
      }
      var body = consoleBody();
      if (!body || sentIdx >= logLines.length) return;
      var frag = consoleWin.document.createDocumentFragment();
      for (var i = sentIdx; i < logLines.length; i++) {
        var line = logLines[i];
        var div = consoleWin.document.createElement('div');
        div.textContent = line;
        if (/ERROR|ABORT|Error:/i.test(line)) div.className = 'err';
        else if (/WARNING/i.test(line)) div.className = 'warn';
        frag.appendChild(div);
      }
      body.appendChild(frag);
      sentIdx = logLines.length;
      consoleWin.scrollTo(0, consoleWin.document.body.scrollHeight);
    }
    setInterval(flushConsole, 250);

    function updateConsoleBtn() {
      var open = !!(consoleWin && !consoleWin.closed);
      btnConsole.textContent = open ? '🖥 Close console' : '🖥 Console';
      btnConsole.className = open ? 'on' : '';
    }

    function toggleConsole() {
      if (consoleWin && !consoleWin.closed) {
        consoleWin.close();
        consoleWin = null;
        sentIdx = 0;
        updateConsoleBtn();
        return;
      }
      var w = window.open('', 'relive-console',
                          'width=820,height=560,menubar=no,toolbar=no,location=no,status=no');
      if (!w) {
        setStatus('Popup blocked by the browser. See the devtools console (F12).', 'err');
        updateConsoleBtn();
        return;
      }
      w.document.open();
      w.document.write(CONSOLE_HTML);
      w.document.close();
      consoleWin = w;
      sentIdx = 0;
      updateConsoleBtn();
      flushConsole();
    }

    btnConsole.addEventListener('click', toggleConsole);

    // ============================================================
    //  fullscreen (scale visually, never resize the CSS box:
    //  SDL3 derives its render buffer from that box)
    // ============================================================
    var stage = document.getElementById('stage');
    var canvas = document.getElementById('canvas');
    var screenWrap = document.getElementById('screenWrap');
    var btnFs = document.getElementById('btnFullscreen');

    function applyFullscreenScale() {
      // Scale the wrapper (game canvas + filter canvas) instead of the canvas
      // itself: the filtered output must scale with the game image.
      if (!document.fullscreenElement) {
        screenWrap.style.transform = '';
        return;
      }
      var k = Math.min(window.innerWidth / 640, window.innerHeight / 480);
      screenWrap.style.transform = 'scale(' + k + ')';
    }

    function toggleFullscreen() {
      var p;
      if (document.fullscreenElement) {
        p = document.exitFullscreen();
      } else if (stage.requestFullscreen) {
        p = stage.requestFullscreen();
      } else {
        setStatus('Fullscreen is not supported by this browser.', 'err');
        return;
      }
      if (p && p.catch) p.catch(function (e) { setStatus('Fullscreen refused: ' + e, 'err'); });
    }

    btnFs.addEventListener('click', toggleFullscreen);
    document.addEventListener('fullscreenchange', function () {
      var on = !!document.fullscreenElement;
      btnFs.textContent = on ? '⛶ Exit fullscreen' : '⛶ Fullscreen';
      btnFs.className = on ? 'on' : '';
      applyFullscreenScale();
    });
    window.addEventListener('resize', applyFullscreenScale);

    // ============================================================
    //  display filters: WebGL post processing over the SDL canvas.
    //  Original shaders, no third party code: Native (no WebGL at all,
    //  zero overhead), Smooth (bilinear), Scanlines and CRT (curvature +
    //  scanlines + vignette). The choice is persisted in localStorage.
    //  #screen overlays #canvas; SDL keeps rendering into #canvas untouched.
    // ============================================================
    var screenCanvas = document.getElementById('screen');
    var btnFilter = document.getElementById('btnFilter');

    // Create the GL context up front for the SDL canvas with preserveDrawingBuffer
    // and hand it to the engine (Module.preinitializedWebGLContext, the
    // supported Emscripten hook). SDL's own context would clear its drawing
    // buffer after every present, so the filter's texture reads would return
    // random black frames (flicker). If the hook is compiled out, this still
    // works: canvas.getContext('webgl') below returns this existing context.
    var sdlGL = null;
    try {
      sdlGL = canvas.getContext('webgl', {
        alpha: true, depth: true, stencil: true, antialias: false,
        premultipliedAlpha: true, preserveDrawingBuffer: true
      });
    } catch (e) { log('pre-init GL context failed: ' + e); }

    var FILTERS = [
      { id: 'native', name: 'Native' },
      { id: 'smooth', name: 'Smooth' },
      { id: 'scanlines', name: 'Scanlines' },
      { id: 'crt', name: 'CRT' }
    ];
    var filterIndex = 0;
    try {
      filterIndex = parseInt(localStorage.getItem('relive-filter') || '0', 10) || 0;
      if (filterIndex < 0 || filterIndex >= FILTERS.length) filterIndex = 0;
    } catch (e) {}

    var gl = null, glReady = false, glTex = null, glQuad = null, glPrograms = {};

    var VS_SRC =
      'attribute vec2 aPos;varying vec2 vUv;' +
      'void main(){vUv=vec2(aPos.x*0.5+0.5,0.5-aPos.y*0.5);gl_Position=vec4(aPos,0.0,1.0);}';

    var FS_SMOOTH =
      'precision mediump float;varying vec2 vUv;uniform sampler2D uTex;' +
      'void main(){gl_FragColor=texture2D(uTex,vUv);}';

    var FS_SCANLINES =
      'precision mediump float;varying vec2 vUv;uniform sampler2D uTex;uniform float uRows;' +
      'void main(){vec4 c=texture2D(uTex,vUv);' +
      'float s=sin(vUv.y*uRows*3.14159265);float line=0.72+0.28*s*s;' +
      'vec2 d=abs(vUv-0.5)*2.0;float vig=1.0-0.32*dot(d,d);' +
      'gl_FragColor=vec4(c.rgb*line*vig,1.0);}';

    var FS_CRT =
      'precision mediump float;varying vec2 vUv;uniform sampler2D uTex;uniform float uRows;' +
      'vec2 curve(vec2 uv){uv=uv*2.0-1.0;vec2 off=abs(uv.yx)/vec2(5.0,4.0);' +
      'uv=uv+uv*off*off;return uv*0.5+0.5;}' +
      'void main(){vec2 uv=curve(vUv);' +
      'if(uv.x<0.0||uv.x>1.0||uv.y<0.0||uv.y>1.0){gl_FragColor=vec4(0.0,0.0,0.0,1.0);return;}' +
      'vec4 c=texture2D(uTex,uv);' +
      'float s=sin(uv.y*uRows*3.14159265);float line=0.68+0.32*s*s;' +
      'vec2 d=abs(uv-0.5)*2.0;float vig=1.0-0.45*dot(d,d);' +
      'vec3 rgb=c.rgb*line*vig+c.rgb*0.08*(1.0-line);' +
      'gl_FragColor=vec4(rgb,1.0);}';

    function compileShader(type, src) {
      var sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        log('filter shader error: ' + gl.getShaderInfoLog(sh));
        return null;
      }
      return sh;
    }

    function makeProgram(fsrc) {
      var vs = compileShader(gl.VERTEX_SHADER, VS_SRC);
      var fs = compileShader(gl.FRAGMENT_SHADER, fsrc);
      if (!vs || !fs) return null;
      var p = gl.createProgram();
      gl.attachShader(p, vs);
      gl.attachShader(p, fs);
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
        log('filter link error: ' + gl.getProgramInfoLog(p));
        return null;
      }
      // A linked program never moves its uniforms again: the three
      // locations are looked up once here instead of on every frame.
      return {
        handle: p,
        aPos: gl.getAttribLocation(p, 'aPos'),
        uTex: gl.getUniformLocation(p, 'uTex'),
        uRows: gl.getUniformLocation(p, 'uRows')
      };
    }

    function initGL() {
      if (glReady) return true;
      try {
        gl = screenCanvas.getContext('webgl', { antialias: false, depth: false, alpha: false });
      } catch (e) {}
      if (!gl) { log('WebGL unavailable: display filters disabled'); return false; }
      glQuad = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, glQuad);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      glTex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, glTex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      glPrograms.smooth = makeProgram(FS_SMOOTH);
      glPrograms.scanlines = makeProgram(FS_SCANLINES);
      glPrograms.crt = makeProgram(FS_CRT);
      glReady = true;
      return true;
    }

    function sizeScreenCanvas() {
      // Output backing follows the current display scale so the filtered
      // image stays crisp in fullscreen (the wrapper scales it with a transform).
      var k = 1;
      if (document.fullscreenElement) {
        k = Math.min(window.innerWidth / 640, window.innerHeight / 480);
      }
      var dpr = window.devicePixelRatio || 1;
      var w = Math.max(640, Math.round(640 * k * dpr));
      var h = Math.max(480, Math.round(480 * k * dpr));
      if (screenCanvas.width !== w || screenCanvas.height !== h) {
        screenCanvas.width = w;
        screenCanvas.height = h;
      }
    }

    function drawFilterFrame() {
      var f = FILTERS[filterIndex].id;
      if (f === 'native' || !glReady) return;
      var entry = glPrograms[f];
      if (!entry) return;
      sizeScreenCanvas();
      gl.viewport(0, 0, screenCanvas.width, screenCanvas.height);
      gl.useProgram(entry.handle);
      gl.bindBuffer(gl.ARRAY_BUFFER, glQuad);
      gl.enableVertexAttribArray(entry.aPos);
      gl.vertexAttribPointer(entry.aPos, 2, gl.FLOAT, false, 0, 0);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, glTex);
      // read the current SDL canvas as a texture, every drawn frame
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
      gl.uniform1i(entry.uTex, 0);
      if (entry.uRows) gl.uniform1f(entry.uRows, canvas.height);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    var filterLoopActive = false;
    // Nothing tells this loop when the engine has presented a frame, so the
    // redraw is capped instead: the raw loop would push the picture to the
    // GPU at the refresh rate of the screen, twice as often as a 144 Hz
    // monitor needs and many times over when the game holds a still frame.
    // Every push uploads the whole 640x480 canvas again.
    var FILTER_FRAME_MS = 13.8;
    var lastFilterFrame = 0;
    function filterLoop() {
      if (!filterLoopActive) return;
      var now = performance.now();
      if (now - lastFilterFrame >= FILTER_FRAME_MS) {
        lastFilterFrame = now;
        drawFilterFrame();
      }
      requestAnimationFrame(filterLoop);
    }

    function updateFilterButtons() {
      var t = '🎨 Filter: ' + FILTERS[filterIndex].name;
      btnFilter.textContent = t;
    }

    function setFilter(idx) {
      filterIndex = ((idx % FILTERS.length) + FILTERS.length) % FILTERS.length;
      try { localStorage.setItem('relive-filter', String(filterIndex)); } catch (e) {}
      updateFilterButtons();
      if (FILTERS[filterIndex].id === 'native') {
        screenCanvas.hidden = true;
        filterLoopActive = false;
      } else {
        if (!initGL()) {
          filterIndex = 0;
          updateFilterButtons();
          setStatus('WebGL is not available: display filters disabled.', 'err');
          return;
        }
        screenCanvas.hidden = false;
        if (!filterLoopActive) {
          filterLoopActive = true;
          requestAnimationFrame(filterLoop);
        }
      }
    }

    btnFilter.addEventListener('click', function () { setFilter(filterIndex + 1); });
    // The choice lives in localStorage: apply it on the way in. Without this
    // the button announces a filter that is not running, and the first click
    // steps past it to the next one instead of turning it on.
    setFilter(filterIndex);

    // ============================================================
    //  game bootstrap
    // ============================================================
    var Module = {
      canvas: canvas,
      preinitializedWebGLContext: sdlGL,
      print: function (t) { log(t); },
      printErr: function (t) { log(t); },
      onAbort: function (what) { setStatus('ABORT: ' + what, 'err'); log('ABORT: ' + what); },
      onRuntimeInitialized: function () {
        setStatus('Runtime ready. Choose a source of game files.', '');
        updateFetchBtn();
        renderCheats();
      }
    };

    // Nothing can touch FS before the runtime is up.
    btnFetch.disabled = true;
    btnPick.disabled = true;
    btnPlay.disabled = true;
    btnClear.disabled = true;

    updateConsoleBtn();

    // ============================================================
    //  cheats: the drawer turns the original cheat flags on and off
    //  without replaying a key sequence. The engine bridge in
    //  Source/relive/OddlyCheats.cpp owns the ids and the flags, this
    //  side only draws the buttons and shows what the engine says.
    // ============================================================
    var cheatsHost = document.querySelector('.cheats');
    var cheatsRow = document.getElementById('cheats');
    var cheatApi = null;

    function cheatApiGet() {
      if (!cheatApi && Module && Module.cwrap) {
        cheatApi = {
          count: Module.cwrap('Oddly_CheatCount', 'number', []),
          idAt: Module.cwrap('Oddly_CheatIdAt', 'number', ['number']),
          game: Module.cwrap('Oddly_CheatGame', 'number', ['number']),
          available: Module.cwrap('Oddly_CheatAvailable', 'number', ['number']),
          active: Module.cwrap('Oddly_CheatActive', 'number', ['number']),
          toggle: Module.cwrap('Oddly_CheatToggle', 'number', ['number'])
        };
      }
      return cheatApi;
    }

    function refreshCheats() {
      var api = cheatApiGet();
      if (!api || !cheatsHost || !cheatsHost.open) return;
      var buttons = cheatsRow.getElementsByTagName('button');
      for (var i = 0; i < buttons.length; i++) {
        var id = parseInt(buttons[i].getAttribute('data-cheat'), 10);
        // Everything stays grey until the game is running, and after that a
        // cheat the engine would refuse stays grey too, so no button ever
        // promises a click that would do nothing.
        buttons[i].disabled = !started || api.available(id) === 0;
        if (api.active(id)) {
          buttons[i].classList.add('on');
        } else {
          buttons[i].classList.remove('on');
        }
      }
    }

    function onCheatClick(e) {
      var api = cheatApiGet();
      if (!api) return;
      api.toggle(parseInt(e.currentTarget.getAttribute('data-cheat'), 10));
      refreshCheats();
    }

    // The list comes from the engine, so the page cannot show a cheat the
    // build does not have. The labels are ours, keyed by the same ids. The
    // block itself stays folded until the player asks for it.
    function renderCheats() {
      var api = cheatApiGet();
      if (!api || cheatsRow.childNodes.length) return;
      for (var i = 0; i < api.count(); i++) {
        var id = api.idAt(i);
        if (api.game(id) !== CFG.cheatGame) continue;
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.setAttribute('data-cheat', String(id));
        btn.textContent = CFG.cheatLabels[id] || ('Cheat ' + id);
        btn.addEventListener('click', onCheatClick);
        cheatsRow.appendChild(btn);
      }
      cheatsHost.hidden = false;
    }

    cheatsHost.addEventListener('toggle', function () {
      if (cheatsHost.open) refreshCheats();
    });

    // The menu cheats only work on the camera the engine expects, and that
    // moves while the game runs, so the buttons are read again on a slow
    // tick, and only while the drawer is open on the cheats.
    setInterval(function () {
      if (drawerOpen() && cheatsHost.open) refreshCheats();
    }, 1000);

    // ============================================================
    //  IndexedDB cache  (the "disk cache": survives reloads, so the
    //  619 MB are downloaded once per browser profile, not per visit)
    // ============================================================
    var DB_NAME = CFG.db;
    var STORE = 'files';
    var SAVE_STORE = 'saves';
    var idbConn = null;   // single shared connection, closed before deleting

    function idbOpen() {
      if (idbConn) return Promise.resolve(idbConn);
      return new Promise(function (res, rej) {
        var rq = indexedDB.open(DB_NAME, 2);
        rq.onupgradeneeded = function () {
          var db = rq.result;
          if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: 'name' });
          if (!db.objectStoreNames.contains(SAVE_STORE)) db.createObjectStore(SAVE_STORE, { keyPath: 'name' });
        };
        rq.onsuccess = function () {
          idbConn = rq.result;
          // if another tab closes it, drop our handle
          idbConn.onclose = function () { idbConn = null; };
          idbConn.onversionchange = function () { idbConn.close(); idbConn = null; };
          res(idbConn);
        };
        rq.onerror = function () { rej(rq.error); };
      });
    }

    function idbClose() {
      if (idbConn) {
        try { idbConn.close(); } catch (e) { /* already closed */ }
        idbConn = null;
      }
    }

    function idbGetAllNames() {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(STORE, 'readonly');
          var rq = tx.objectStore(STORE).getAllKeys();
          rq.onsuccess = function () {
            var set = Object.create(null);
            rq.result.forEach(function (k) { set[k] = true; });
            res(set);
          };
          rq.onerror = function () { rej(rq.error); };
        });
      });
    }

    function idbPut(rec) {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(STORE, 'readwrite');
          tx.objectStore(STORE).put(rec);
          tx.oncomplete = function () { res(); };
          tx.onerror = function () { rej(tx.error); };
          tx.onabort = function () { rej(tx.error); };
        });
      });
    }

    function idbGet(name) {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(STORE, 'readonly');
          var rq = tx.objectStore(STORE).get(name);
          rq.onsuccess = function () { res(rq.result); };
          rq.onerror = function () { rej(rq.error); };
        });
      });
    }

    function idbClearStore(store) {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(store, 'readwrite');
          tx.objectStore(store).clear();
          tx.oncomplete = function () { res(); };
          tx.onerror = function () { rej(tx.error); };
          tx.onabort = function () { rej(tx.error); };
        });
      });
    }

    function idbSavePut(rec) {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(SAVE_STORE, 'readwrite');
          tx.objectStore(SAVE_STORE).put(rec);
          tx.oncomplete = function () { res(); };
          tx.onerror = function () { rej(tx.error); };
          tx.onabort = function () { rej(tx.error); };
        });
      });
    }

    function idbSaveGetAll() {
      return idbOpen().then(function (db) {
        return new Promise(function (res, rej) {
          var tx = db.transaction(SAVE_STORE, 'readonly');
          var rq = tx.objectStore(SAVE_STORE).getAll();
          rq.onsuccess = function () { res(rq.result || []); };
          rq.onerror = function () { rej(rq.error); };
        });
      });
    }

    // ============================================================
    //  download helpers
    // ============================================================
    function fetchWithProgress(url, onBytes) {
      return fetch(url).then(function (resp) {
        if (!resp.ok) throw new Error(url + ' -> HTTP ' + resp.status);
        var len = parseInt(resp.headers.get('content-length') || '0', 10);
        if (!resp.body || !resp.body.getReader) {
          // no streaming: fall back to a single blob
          return resp.arrayBuffer().then(function (ab) {
            onBytes(ab.byteLength, ab.byteLength);
            return new Uint8Array(ab);
          });
        }
        var reader = resp.body.getReader();
        var chunks = [], got = 0;
        // When the server announces a size, one buffer of exactly that size
        // and every chunk lands straight in it: the data is read once instead
        // of being copied again at the end. The announced size can be wrong,
        // so the moment a chunk would not fit, what is already in the buffer
        // goes back to the list and the rest is collected the slow way.
        var whole = len > 0 ? new Uint8Array(len) : null;
        return (function pump() {
          return reader.read().then(function (r) {
            if (r.done) {
              if (whole) {
                if (got === whole.byteLength) return whole;
                return whole.slice(0, got);   // announced size was wrong
              }
              var out = new Uint8Array(got), off = 0;
              chunks.forEach(function (c) { out.set(c, off); off += c.length; });
              return out;
            }
            if (whole) {
              if (got + r.value.length <= whole.byteLength) {
                whole.set(r.value, got);
                got += r.value.length;
                onBytes(r.value.length, len);
                return pump();
              }
              chunks.push(whole.subarray(0, got));
              whole = null;
            }
            chunks.push(r.value);
            got += r.value.length;
            onBytes(r.value.length, len);
            return pump();
          });
        })();
      });
    }

    // ============================================================
    //  MEMFS staging
    // ============================================================
    function ensureGameDir() {
      var FS = Module.FS;
      try { FS.mkdirTree('/game'); } catch (e) { /* exists */ }
      FS.chdir('/game');
    }

    // The engine lowercases every path it opens (PSX_CD_Normalize_FileName)
    // and MEMFS is case sensitive, so files are always written lowercase.
    function writeGameFile(name, bytes) {
      ensureGameDir();          // idempotent: /game may not exist yet
      Module.FS.writeFile('/game/' + name, bytes);
    }

    function clearGameDir() {
      if (!Module.FS) return;
      var names;
      try { names = Module.FS.readdir('/game'); } catch (e) { return; }
      names.forEach(function (n) {
        if (n === '.' || n === '..') return;
        try { Module.FS.unlink('/game/' + n); } catch (e) { /* best effort */ }
      });
    }

    // ============================================================
    //  remote mode: download everything, then start. No streaming, no
    //  partial start: a missing .DDV would be skipped silently by the
    //  engine and break the intended order of cutscenes/levels.
    // ============================================================
    var manifest = null;
    var serverFilesProbe = null;
    var started = false;

    function fmtMiB(n) { return (n / 1048576).toFixed(0) + ' MB'; }

    function loadManifest() {
      if (manifest) return Promise.resolve(manifest);
      return fetch(CFG.manifest, { cache: 'no-store' }).then(function (r) {
        if (!r.ok) throw new Error(CFG.manifest + ' -> HTTP ' + r.status);
        return r.json();
      }).then(function (m) { manifest = m; return m; });
    }

    // How many of the required files are already in the local cache?
    function countCached() {
      return loadManifest().then(function (m) {
        return idbGetAllNames().then(function (names) {
          var have = 0;
          m.files.forEach(function (f) { if (names[f.name]) have++; });
          return { have: have, total: m.count, complete: have === m.count };
        });
      });
    }

    // The manifest is a list of what should be there, not the proof that it
    // is: it ships with the release whether the game files do or not. So
    // before the download is offered, the files themselves are asked for. A
    // few of them, spread through the list, are enough: when one is missing
    // the folder is only partly filled, so the download would stop halfway
    // anyway.
    function fileIsOnServer(url) {
      // A HEAD is all it takes and it moves no payload. A host that refuses
      // HEAD is asked for the first byte of the file instead.
      return fetch(url, { method: 'HEAD', cache: 'no-store' }).then(function (r) {
        if (r.status !== 405 && r.status !== 501) {
          return r.ok;
        }
        return fetch(url, {
          method: 'GET',
          headers: { Range: 'bytes=0-0' },
          cache: 'no-store'
        }).then(function (r2) {
          if (r2.body && r2.body.cancel) { r2.body.cancel(); }
          return r2.ok || r2.status === 206;
        });
      }).catch(function () { return false; });
    }

    function serverHasGameFiles() {
      // The answer is memoized: updateFetchBtn runs again after every button
      // event, and the content of the server does not change under the page.
      if (serverFilesProbe) return serverFilesProbe;
      serverFilesProbe = loadManifest().then(function (m) {
        if (!m.files || !m.files.length) {
          return false;
        }
        var base = m.base || CFG.base;
        var picks = [m.files[0],
                     m.files[Math.floor(m.files.length / 2)],
                     m.files[m.files.length - 1]];
        return Promise.all(picks.map(function (f) {
          return fileIsOnServer(base + f.url);
        })).then(function (oks) {
          return oks.indexOf(false) === -1;
        });
      }).catch(function () {
        return false;             // no manifest: same answer as no files
      });
      return serverFilesProbe;
    }

    function updateFetchBtn() {
      if (started) {
        btnFetch.disabled = true;
        btnPick.disabled = true;
        btnPlay.hidden = true;
        btnClear.disabled = true;
        return;
      }
      if (!Module.FS) return;             // runtime not up yet

      countCached().then(function (c) {
        if (started) return;
        if (c.complete) {
          // Everything is already on disk locally: downloading a second time
          // is pointless and forbidden.
          btnFetch.disabled = true;
          btnFetch.textContent = 'Local cached files detected';
          btnPick.disabled = false;
          btnPlay.hidden = false;
          btnPlay.disabled = false;
          btnClear.disabled = false;
          setStatus('Local cached files detected. Press Play.', '');
          return;
        }
        // The manifest is not enough to offer the download: ask the server
        // for the files themselves first. The button stays grey until the
        // answer is in, so it never promises something the server cannot do.
        btnFetch.disabled = true;
        return serverHasGameFiles().then(function (have) {
          if (started) return;
          if (!have) {
            btnFetch.disabled = true;
            btnFetch.textContent = '⬇ Download game files from server';
            btnPick.disabled = false;
            btnPlay.hidden = true;
            btnClear.disabled = c.have === 0;
            setStatus('No game files are present on this server. Provide your own copy: select a game folder or a CD .ISO image.', 'err');
            return;
          }
          if (c.have > 0) {
            btnFetch.disabled = false;
            btnFetch.textContent = '⬇ Download game files from server (' +
              fmtMiB(manifest.totalSize) + ', ' + c.have + '/' + c.total + ' cached)';
            btnPick.disabled = false;
            btnPlay.hidden = true;
            btnClear.disabled = false;
            setStatus('Partial local cache (' + c.have + '/' + c.total + '). Resume the download.', 'busy');
          } else {
            btnFetch.disabled = false;
            btnFetch.textContent = '⬇ Download game files from server (' + fmtMiB(manifest.totalSize) + ')';
            btnPick.disabled = false;
            btnPlay.hidden = true;
            btnClear.disabled = false;
          }
        });
      }).catch(function () {
        // No manifest at all: there is no list to download from, so the
        // button cannot promise anything. A cache from an earlier visit is
        // still there to be given back, so Clear stays available for it.
        btnFetch.disabled = true;
        btnPick.disabled = false;
        btnPlay.hidden = true;
        btnFetch.textContent = '⬇ Download game files from server';
        setStatus('No game files are present on this server. Provide your own copy: select a game folder or a CD .ISO image.', 'err');
        idbGetAllNames().then(function (names) {
          btnClear.disabled = Object.keys(names).length === 0;
        }).catch(function () {
          btnClear.disabled = true;
        });
      });
    }

    // Stage every cached file into MEMFS. Used by the Play button.
    function loadFromCache() {
      var m, total, done = 0;
      return loadManifest().then(function (mm) {
        m = mm;
        total = m.totalSize;
        setStatus('Loading from local cache…', 'busy');
        showProgress('Cache');
        setProgress(0, total, 'Cache');

        var chain = Promise.resolve();
        m.files.forEach(function (f) {
          chain = chain.then(function () {
            return idbGet(f.name).then(function (rec) {
              if (!rec || !rec.data || rec.data.byteLength !== f.size) {
                throw new Error('missing or corrupt cache entry: ' + f.name);
              }
              writeGameFile(f.name, new Uint8Array(rec.data));
              done += f.size;
              setProgress(done, total, 'Cache');
            });
          });
        });
        return chain;
      }).then(function () {
        setProgress(total, total, 'Done');
      });
    }

    function downloadAll() {
      var m, cached, done = 0, total, reused = 0;

      return loadManifest()
        .then(function (mm) {
          m = mm;
          total = m.totalSize;
          return idbGetAllNames();
        })
        .then(function (names) {
          cached = names;
          setStatus('Checking the local cache…', 'busy');
          showProgress('Starting');
          setProgress(0, total, 'Starting');

          // sequential: keeps memory flat (one file buffer at a time) and
          // makes the progress bar meaningful
          var chain = Promise.resolve();
          m.files.forEach(function (f) {
            chain = chain.then(function () {
              if (started) return;
              var have = cached[f.name] === true;

              function stage(bytes) {
                if (bytes.length !== f.size) {
                  throw new Error('size mismatch for ' + f.url +
                                  ' (' + bytes.length + ' != ' + f.size + ')');
                }
                writeGameFile(f.name, bytes);
                done += f.size;
                setProgress(done, total, have ? 'From cache' : 'Downloading');
              }

              if (have) {
                return idbGet(f.name).then(function (rec) {
                  if (rec && rec.data && rec.data.byteLength === f.size) {
                    reused++;
                    stage(new Uint8Array(rec.data));
                  } else {
                    return downloadOneWithRetry(f).then(stage);
                  }
                });
              }
              return downloadOneWithRetry(f).then(stage);
            });
          });
          return chain;
        })
        .then(function () {
          if (started) return;
          setProgress(total, total, 'Done');
          setStatus('All files ready (' + reused + ' from cache, ' +
                    (m.count - reused) + ' downloaded). Starting…', 'busy');
          startGame();
        });
    }

    function downloadOneWithRetry(f) {
      // free hosts like to drop long transfers: try again before giving up
      var attempts = 3;
      function tryOnce(n) {
        return downloadOne(f).catch(function (e) {
          if (n >= attempts) { throw e; }
          log('[download] retrying ' + f.name + ' (' + n + '/' + attempts + '): ' + e);
          return new Promise(function (res) { setTimeout(res, 1000); })
            .then(function () { return tryOnce(n + 1); });
        });
      }
      return tryOnce(1);
    }

    function downloadOne(f) {
      var base = manifest ? manifest.base : CFG.base;
      return fetchWithProgress(base + f.url, function () { /* global bar only */ })
        .then(function (bytes) {
          // cache for next time; failure here is not fatal. The view covers
          // its whole buffer, so the buffer is stored as it is: a slice here
          // would copy every downloaded byte a second time for nothing.
          var buffer = (bytes.byteOffset === 0 &&
                        bytes.byteLength === bytes.buffer.byteLength)
            ? bytes.buffer
            : bytes.buffer.slice(bytes.byteOffset,
                                 bytes.byteOffset + bytes.byteLength);
          return idbPut({ name: f.name, size: f.size, data: buffer })
            .catch(function (e) { log('Local cache write failed: ' + e); })
            .then(function () { return bytes; });
        });
    }

    // ============================================================
    //  ISO mode: read the original CD image and extract the game
    //  files from it. Minimal ISO9660 + Joliet reader (own code):
    //  only the needed 2048 byte sectors are read, the image is
    //  never loaded into memory. Every .LVL/.DDV found is staged
    //  into MEMFS with its lowercase name (see the engine note
    //  above: the engine lowercases every path it opens).
    // ============================================================
    function loadFromISO(isoFile) {
      setStatus('Reading CD image ' + isoFile.name + '…', 'busy');
      showProgress('ISO');
      isoListFiles(isoFile).then(async function (entries) {
        var names = Object.keys(entries);
        if (!names.length) {
          throw new Error('no .LVL/.DDV files found in this ISO');
        }
        var total = 0, done = 0;
        names.forEach(function (n) { total += entries[n].size; });
        setProgress(0, total, 'ISO');
        for (var i = 0; i < names.length; i++) {
          var n = names[i];
          var e = entries[n];
          var bytes = await isoSlice(isoFile, e.lba * 2048, e.size);
          writeGameFile(n, bytes);
          done += e.size;
          setProgress(done, total, 'ISO');
        }

        // completeness check: against the manifest when the server has one,
        // else against the counts this game is known to ship
        var warn = '';
        if (manifest) {
          var missing = manifest.files.map(function (f) { return f.name; })
            .filter(function (n) { return !entries[n]; });
          if (missing.length) {
            warn = ' WARNING: ' + missing.length + ' file(s) missing: ' +
                   missing.slice(0, 5).join(', ') + (missing.length > 5 ? '…' : '') + '.';
            log('[iso] missing: ' + missing.join(', '));
          }
        } else {
          var nLvl = names.filter(function (n) { return /\.lvl$/.test(n); }).length;
          var nDdv = names.filter(function (n) { return /\.ddv$/.test(n); }).length;
          if (nLvl !== CFG.levels || nDdv !== CFG.cutscenes) {
            warn = ' WARNING: found ' + nLvl + ' level(s) and ' + nDdv +
                   ' cutscene(s), expected ' + CFG.levels + ' and ' + CFG.cutscenes +
                   ': this copy may be incomplete.';
            log('[iso]' + warn);
          }
        }
        if (GAME === 'ae' && names.indexOf('sounds.dat') < 0) {
          warn += ' WARNING: sounds.dat is missing, the game would run silent.';
          log('[iso] sounds.dat missing');
        }
        setProgress(total, total, 'Done');
        setStatus(names.length + ' file(s) extracted from the ISO.' + warn + ' Starting…', 'busy');
        startGame();
      }).catch(function (e) {
        setStatus('Could not read the ISO: ' + e, 'err');
        log('ISO error: ' + e);
      });
    }

    // ============================================================
    //  local mode: user picks the files/folders themselves
    // ============================================================
    btnPick.addEventListener('click', function () { fileInput.click(); });

    fileInput.addEventListener('change', function (ev) {
      var all = Array.prototype.slice.call(ev.target.files);
      var isos = all.filter(function (f) { return /\.iso$/i.test(f.name); });
      if (isos.length) {
        loadFromISO(isos[0]);
        return;
      }
      var files = all.filter(function (f) {
        return /\.(lvl|ddv)$/i.test(f.name) || /^sounds\.dat$/i.test(f.name);
      });
      if (!files.length) {
        setStatus('No .LVL/.DDV/.ISO file selected.', 'err');
        return;
      }
      setStatus('Loading ' + files.length + ' file(s)…', 'busy');
      showProgress('Reading from disk');
      var done = 0, total = 0;
      files.forEach(function (f) { total += f.size; });
      setProgress(0, total, 'Reading from disk');

      var chain = Promise.resolve();
      files.forEach(function (f) {
        chain = chain.then(function () {
          return f.arrayBuffer().then(function (ab) {
            writeGameFile(f.name.toLowerCase(), new Uint8Array(ab));
            done += f.size;
            setProgress(done, total, 'Reading from disk');
          });
        });
      });
      chain.then(function () {
        setProgress(total, total, 'Done');
        setStatus(files.length + ' file(s) loaded. Starting…', 'busy');
        startGame();
      }).catch(function (e) {
        setStatus('Error: ' + e, 'err');
        log('Error: ' + e);
      });
    });

    // ============================================================
    //  saves persistence. The engine writes <name>.sav files into
    //  MEMFS (/game) through plain fopen, and MEMFS does not survive a
    //  reload. They are mirrored into IndexedDB and restored before the
    //  engine starts, so saves survive page reloads. Save names are kept
    //  exactly as the game writes them (the load menu enumerates them).
    // ============================================================
    var saveStamps = Object.create(null);   // name -> 'mtime:size' already stored

    function persistSaves() {
      if (!started || !Module.FS) return;
      var names;
      try { names = Module.FS.readdir('/game'); } catch (e) { return; }
      names.forEach(function (n) {
        if (!/\.sav$/i.test(n)) return;
        try {
          var st = Module.FS.stat('/game/' + n);
          var stamp = String(st.mtime.getTime()) + ':' + st.size;
          if (saveStamps[n] === stamp) return;
          var data = Module.FS.readFile('/game/' + n);
          idbSavePut({
            name: n,
            stamp: stamp,
            data: data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength)
          }).then(function () {
            saveStamps[n] = stamp;
            log('[saves] stored in the local database: ' + n);
          }).catch(function (e) {
            log('[saves] could not store ' + n + ': ' + e);
          });
        } catch (e) { /* file vanished during the scan */ }
      });
    }

    function restoreSaves() {
      return idbSaveGetAll().then(function (recs) {
        var restored = 0;
        recs.forEach(function (rec) {
          try {
            writeGameFile(rec.name, new Uint8Array(rec.data));
            saveStamps[rec.name] = rec.stamp;
            restored++;
          } catch (e) {
            log('[saves] could not restore ' + rec.name + ': ' + e);
          }
        });
        if (restored) log('[saves] restored ' + restored + ' save(s) from the local database');
      }).catch(function (e) {
        log('[saves] restore failed: ' + e);
      });
    }

    // saves are tiny (8 KiB), a one second poll keeps the loss window minimal
    setInterval(persistSaves, 1000);
    window.addEventListener('pagehide', persistSaves);
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') persistSaves();
    });

    // ============================================================
    //  start: only ever called once, only with every file in place
    // ============================================================
    function startGame() {
      if (started) return;
      started = true;
      btnFetch.disabled = true;
      btnPick.disabled = true;
      btnPlay.hidden = true;
      btnClear.disabled = true;      // MEMFS is in use by the running game
      ensureGameDir();
      hideProgress();
      closeDrawer();                  // the page steps aside for the game
      setStatus('Game running.', '');
      restoreSaves().then(function () {
        try {
          Module.callMain(CFG.startArgs);
        } catch (e) {
          setStatus('Startup error: ' + e, 'err');
          log('Startup error: ' + e);
        }
      });
    }

    btnFetch.addEventListener('click', function () {
      btnFetch.disabled = true;
      btnPick.disabled = true;
      downloadAll().catch(function (e) {
        setStatus('Download interrupted: ' + e, 'err');
        log('Download interrupted: ' + e);
        updateFetchBtn();
      });
    });

    // Play straight from the local cache (only enabled when it is complete).
    btnPlay.addEventListener('click', function () {
      btnPlay.disabled = true;
      btnFetch.disabled = true;
      btnPick.disabled = true;
      loadFromCache()
        .then(function () { startGame(); })
        .catch(function (e) {
          setStatus('Could not load from cache: ' + e, 'err');
          log('Could not load from cache: ' + e);
          updateFetchBtn();
        });
    });

    // ============================================================
    //  clear cache: wipes the IndexedDB download cache and the files
    //  already staged in MEMFS, so a fresh download becomes possible
    // ============================================================
    btnClear.addEventListener('click', function () {
      if (started) return;
      btnClear.disabled = true;
      btnFetch.disabled = true;
      btnPick.disabled = true;
      btnPlay.disabled = true;
      setStatus('Clearing the local cache…', 'busy');

      try { clearGameDir(); } catch (e) { log('MEMFS clear failed: ' + e); }

      idbClearStore(STORE)
        .then(function () {
          setStatus('Game files cache cleared. Saves are kept.', '');
          log('Game files cache cleared. Saves are kept.');
          updateFetchBtn();
        })
        .catch(function (e) {
          setStatus('Could not clear the cache: ' + e, 'err');
          log('Could not clear the cache: ' + e);
          updateFetchBtn();
        });
    });

    // ============================================================
    //  Esc priority: while the drawer (page chrome) is open, Esc closes
    //  it and never reaches the game. Otherwise Esc belongs to the game
    //  alone: it drives the game's own pause menu, untouched.
    // ============================================================
    window.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && drawerOpen()) {
        if (!ev.repeat) closeDrawer();
        ev.stopImmediatePropagation();
        ev.preventDefault();
      }
      // F5 is the quicksave key in game and the reload key in the
      // browser, F6 is the quickload key and a focus stealer. While the
      // game runs they belong to the game alone: reloading the page
      // would throw away the quicksave slot, which lives in memory like
      // on PC. Ctrl+R and the reload button still reload on purpose.
      if (started && (ev.key === 'F5' || ev.key === 'F6')) {
        ev.preventDefault();
      }
    }, true);

    // ============================================================
    //  canvas size guard: build 2026-12-04
    //  SDL3's Emscripten backend writes inline style width/height on the
    //  canvas ("1px" when SDL_CreateRenderer destroys/recreates the window
    //  on HiDPI). The stylesheet !important rule should win, but this guard
    //  reasserts 640x480 as INLINE !important: the highest possible
    //  priority: so the canvas can never collapse to a dot, and logs every
    //  attempt to the console ("[canvas-guard]") for diagnosis.
    // ============================================================
    (function () {
      var guardLog = [];
      window.__canvasGuardLog = guardLog;
      function enforce(reason) {
        // Only write when something actually moved the box: the check above
        // was a log guard, and an unconditional set on every tick and every
        // mutation is work the page does not need, plus a setter that fires
        // the observer that calls it again.
        if (canvas.style.width === '640px' && canvas.style.height === '480px') {
          return;
        }
        var msg = reason + ': size was "' + canvas.style.width + ' x ' +
                  canvas.style.height + '" -> reasserted 640x480';
        guardLog.push(msg);
        console.warn('[canvas-guard] ' + msg);
        log('[canvas-guard] ' + msg);
        canvas.style.setProperty('width', '640px', 'important');
        canvas.style.setProperty('height', '480px', 'important');
      }
      enforce('startup');
      new MutationObserver(function () { enforce('mutation'); })
        .observe(canvas, { attributes: true, attributeFilter: ['style'] });
      setInterval(function () { enforce('interval'); }, 500);
    })();

    updateFetchBtn();
