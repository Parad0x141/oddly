# LOADER_PATCHES

Everything Oddly adds on the browser side: `out/` and `tools/`, 12 files, about 3 200 lines. The engine only sees files in MEMFS and an ordinary `main()` call. For the engine changes see [RELIVE_PATCHES.md](RELIVE_PATCHES.md), for the canvas bug story see [EMSCRIPTEN.md](EMSCRIPTEN.md).

## The pieces

| # | File | What it does |
|---|---|---|
| 1 | `out/index.html` | Canvas size enforced with `!important` |
| 2 | `out/app.js` | Canvas guard (reasserts the size, logs attempts) |
| 3 | `out/app.js` | Save persistence across reloads |
| 4 | `out/app.js` | WebGL context pre initialization (kills the filter flicker) |
| 5 | `out/app.js` | IndexedDB cache for the game files, one database per game |
| 6 | `out/iso.js` | ISO9660 + Joliet reader, folder or CD image input |
| 7 | `out/index.html` + `out/app.js` | Display filters (Native, Smooth, Scanlines, CRT) |
| 8 | `out/run_local_server.py` | Static server with cache revalidation headers |
| 9 | `tools/package_web.py` | Deployment tool producing a `www` folder with build numbering |
| 10 | `out/index.html` + `out/index2.html` | One page per game: Abe's Oddysee, Abe's Exoddus |

## 1 and 2: defending the canvas size

The engine bug (see [EMSCRIPTEN.md](EMSCRIPTEN.md)) makes SDL write inline CSS `1px` on the canvas. Two loader layers keep the box at 640x480 whatever SDL does:

* the stylesheet rule `width: 640px !important` beats any non important inline style;
* the canvas guard reasserts `640px` and `480px` as inline `!important` on every style mutation, and logs each attempt as `[canvas-guard]` so a regression shows up in the console instead of silently shrinking the picture.

## 3: save persistence

Saves survive a page reload as of `9fc0183c3`, without a single engine change.

**The problem.** `SaveGame::SaveToFile_45A110` writes a relative path (`fopen("name.sav", "wb")`), and `app.js` does `FS.chdir('/game')`: the save lands in MEMFS, which is volatile by construction. Reloading the page used to lose it.

**How it works.** A second IndexedDB store, `saves`, in the database bumped to version 2. `persistSaves()` scans `/game` for `*.sav` and mirrors each changed file (an `mtime:size` stamp decides what changed). `restoreSaves()` writes every record back into `/game` before the engine starts, so the in game load menu finds them. The mirror runs every second, plus on `pagehide` and `visibilitychange`, which keeps the loss window small.

**Isolation.** The Clear cache button wipes only the game files store: saves always survive it.

**Why not IDBFS.** `FS.syncfs()` has no path filter. Mounting IDBFS on `/game` would push 619 MB of game data through the sync on every flush. The store per purpose approach keeps writes bounded to the few kilobytes a save occupies.

## 4: WebGL context pre initialization

The display filters sample the SDL canvas as a texture every frame. SDL creates its GL context with `preserveDrawingBuffer: false`, so the buffer can be cleared before the sample, which produced random black frames.

The loader creates the canvas context first with `preserveDrawingBuffer: true` and hands it to the engine through `Module.preinitializedWebGLContext`, the supported Emscripten hook. The engine adopts the context instead of creating its own, and the flicker is gone.

## 5 and 6: game files in, once

The game files arrive as a folder or as an original CD `.ISO` image. `out/iso.js` is a small ISO9660 + Joliet reader (standard library of the browser only) that extracts the game files (`.LVL`, `.DDV`, and `sounds.dat` for Abe's Exoddus) by 2048 byte sectors, never loading the image into memory. Whatever the source, the files are staged into MEMFS under lowercase names, and the engine folds every path it opens to lowercase on the way in (patch 8 in [RELIVE_PATCHES.md](RELIVE_PATCHES.md)), because MEMFS is case sensitive while the engine's own tables use uppercase. The download path stores them once in IndexedDB so a second visit starts instantly.

`sounds.dat` travels with the rest because the audio engine opens it (`SsVabTransBody_4FC840`): without it the game boots but every note is muted, `sSoundDatIsNull` turns the sound calls into no ops.

## 7: display filters

A second canvas on top of the game canvas renders the frame through a small fragment shader: Native (no WebGL at all), Smooth (bilinear), Scanlines and CRT (curvature, scanlines, vignette). The shaders are original code. The choice is kept in `localStorage`.

## 8: serving without stale pages

`python -m http.server` sends no `Cache-Control`, so browsers apply heuristic caching and can serve a stale `index.html` or `.wasm` for hours after a rebuild. `run_local_server.py` sends `no-cache, must-revalidate` instead: the browser always revalidates, gets cheap `304` answers, and never runs an old build.

## 9: the deployment tool

`tools/package_web.py` finds the runtime in `out/` on its own (the tracked loader plus `relive.js` / `relive.wasm` from the engine build), wherever it is run from, then checks the game files of every game it found (Abe's Oddysee: 125 files, Abe's Exoddus: 151 including `sounds.dat`, case insensitive, an incomplete set is refused), then writes a `www` folder: the runtime (including `run_local_server.bat`, the local runner), one game folder and one manifest per game. The run files are copied, `out/` stays whole for the next build, the game files are copied out of their source, which may be a read only mounted image. It stamps a build number (the git commit count, or `--build N`) into the page titles and the manifests.

The sources are arguments (a folder, a mounted CD drive, a `.ISO` image, as many as needed), then default installs of the games (the GOG folders, then whatever GOG wrote in the registry), then the `.ISO` images in the working folder. Arguments always win when passed. A source is recognized by its game files (the marker file `s1.lvl` or `st.lvl`, or any file of the set: the two sets share no name), and a game split over several discs comes together at build time, the first source winning a file name. Every install candidate is checked against the required list before being picked, so a folder that only looks like an install falls through to the next one, and the log always prints which source won for which game.

When no source is found for a game the tool writes `www/<game folder>/readme.txt` instead of failing cold. `www/` is the folder to upload and the game folder is what the loader of its page fetches from, so the readme sits exactly where the user has to act: it lists the required files, explains that dropping them there lets the loader cache them for the next visit, and states that the user must own the game and is responsible for whatever their own server delivers. The console points at that readme. A `--check` run still writes nothing at all.

## 10: one page per game

`callMain` runs once per WebAssembly instance, so two games mean two pages: `out/index.html` (Abe's Oddysee) and `out/index2.html` (Abe's Exoddus). The pages are the same design, and each carries a link card to the other one. Before loading `app.js`, the page sets `window.ODDLY_GAME`, and one shared `app.js` is configured from it: the manifest to fetch (`manifest.json` / `manifest-ae.json`), the game folder to fall back to (`gamefiles/` / `gamefiles-ae/`), the expected file counts, and the engine start argument (`AO` / `AE`, which `Source/relive/Exe.cpp` dispatches on).

Two things must never be shared between the pages, both scoped by the game id: the game files cache and the saves live in one IndexedDB database per game (`relive-gamefiles-ao` / `relive-gamefiles-ae`). One shared database would count a filename from the other game as cached, and restoring the saves of one game into the other would feed the engine foreign data.

---

*Loader changes live in `out/` and `tools/`, and are covered by 57 tool tests and 9 browser tests.*
