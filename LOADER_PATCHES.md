# LOADER_PATCHES

Everything Oddly adds on the browser side: `out/` and `tools/`, 10 files, about 2 000 lines. The engine only sees files in MEMFS and an ordinary `main()` call. For the engine changes see [RELIVE_PATCHES.md](RELIVE_PATCHES.md), for the canvas bug story see [EMSCRIPTEN.md](EMSCRIPTEN.md).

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
| 9 | `out/index.html` + `out/index2.html` | One page per game: Abe's Oddysee, Abe's Exoddus |
| 10 | `out/index.html` + `out/index2.html` | Wasm preload while the page still parses |
| 11 | `out/app.js` | The download button is only offered when the server has the files |
| 12 | `out/index.html` + `out/index2.html` + `out/app.js` | A folded Cheats panel in the drawer |

## 1 and 2: defending the canvas size

The engine bug (see [EMSCRIPTEN.md](EMSCRIPTEN.md)) makes SDL write inline CSS `1px` on the canvas. Two loader layers keep the box at 640x480 whatever SDL does:

* the stylesheet rule `width: 640px !important` beats any non important inline style;
* the canvas guard watches every style mutation and runs on a 500 ms tick, reasserting `640px` and `480px` as inline `!important` only when something actually moved the box, so a settled page performs no write at all; every real attempt is logged as `[canvas-guard]` so a regression shows up in the console instead of silently shrinking the picture.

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

The game files arrive as a folder or as an original CD `.ISO` image. `out/iso.js` is a small ISO9660 + Joliet reader (standard library of the browser only) that extracts the game files (`.LVL`, `.DDV`, and `sounds.dat` for Abe's Exoddus) by 2048 byte sectors, never loading the image into memory. Whatever the source, the files are staged into MEMFS under lowercase names, and the engine folds every path it opens to lowercase on the way in (patch 8 in [RELIVE_PATCHES.md](RELIVE_PATCHES.md)), because MEMFS is case sensitive while the engine's own tables use uppercase. The download reads each file into a single buffer: when the server announces a size, every chunk lands straight in it instead of being concatenated at the end, and that same buffer is stored in IndexedDB as it is, so the bytes are never copied a second time and a second visit starts instantly.

`sounds.dat` travels with the rest because the audio engine opens it (`SsVabTransBody_4FC840`): without it the game boots but every note is muted, `sSoundDatIsNull` turns the sound calls into no ops.

## 7: display filters

A second canvas on top of the game canvas renders the frame through a small fragment shader: Native (no WebGL at all), Smooth (bilinear), Scanlines and CRT (curvature, scanlines, vignette). The shaders are original code. The choice is kept in `localStorage` and applied on the way in, so a reload comes back with the filter running instead of a button announcing one that is off. The uniform locations are looked up once when the program links instead of on every push, and the redraw is capped at one push every 13.8 ms: nothing tells the loader when the engine has presented a frame, so without the cap a 144 Hz display would push the same picture twice while a 60 Hz display loses nothing.

## 8: serving without stale pages

`python -m http.server` sends no `Cache-Control`, so browsers apply heuristic caching and can serve a stale `index.html` or `.wasm` for hours after a rebuild. `run_local_server.py` sends `no-cache, must-revalidate` instead: the browser always revalidates, gets cheap `304` answers, and never runs an old build.

## 9: one page per game

`callMain` runs once per WebAssembly instance, so two games mean two pages: `out/index.html` (Abe's Oddysee) and `out/index2.html` (Abe's Exoddus). The pages are the same design, and each carries a link card to the other one. Before loading `app.js`, the page sets `window.ODDLY_GAME`, and one shared `app.js` is configured from it: the manifest to fetch (`manifest.json` / `manifest-ae.json`), the game folder to fall back to (`gamefiles/` / `gamefiles-ae/`), the expected file counts, and the engine start argument (`AO` / `AE`, which `Source/relive/Exe.cpp` dispatches on).

Two things must never be shared between the pages, both scoped by the game id: the game files cache and the saves live in one IndexedDB database per game (`relive-gamefiles-ao` / `relive-gamefiles-ae`). One shared database would count a filename from the other game as cached, and restoring the saves of one game into the other would feed the engine foreign data.

## 10: the module starts with the page

`relive.wasm` weighs about 5 MB, and it used to be asked for only when `relive.js` ran at the end of the body, after `iso.js` and `app.js` had loaded and parsed, so the transfer started late. Both pages now carry `<link rel="preload" as="fetch" crossorigin href="./relive.wasm">` in the head: the request starts while the HTML is still parsing, and the engine's own fetch of the same URL joins the preload instead of opening a second one, so there is still exactly one request for the module. The `crossorigin` matches the mode of the fetch the engine makes, which is what lets the two meet.

## 11: the download button checks before it promises

The manifest is a list of what the game needs, not a proof that the server has it: it travels in the release whether the game files do or not. The button used to be offered as soon as the manifest was read, so a page deployed over empty game folders offered a download it could not serve, and the click failed halfway through on the first missing file.

Now the loader asks the server first. Three files, spread across the list, are asked for with `HEAD`, which moves no payload at all: a host that refuses `HEAD` is asked for the first byte of the file instead. All three must answer, so a folder that is only partly filled does not pass either, since the download would stop on the missing one anyway. The button stays grey until the answer is in, and the answer is kept for the life of the page, as the content of the server does not change under it. Without the files, or without the manifest at all, the button stays grey and the message points at picking a folder or a CD image instead.

## 12: the cheats, folded away in the drawer

The original games hide their cheats behind key sequences, and Oddly keeps that way in untouched. For the players who would rather not learn them, the drawer grows one more block, `Cheats`, folded shut the way the controls reference under the game is. Unfolding it lists the cheats of the game that page runs, and each one is a button that toggles the flag in the engine.

The list itself comes from the engine, through the bridge documented in `RELIVE_PATCHES.md`, so the page can never show a cheat the build does not have. The words are ours, keyed by the ids the engine reports, and they live with every other word the player reads.

Nothing is offered that would do nothing. Before the game is running every button is grey, and after that the two cheats that only flip on the main menu camera stay grey anywhere else. The state is read again on a slow tick while the panel is open, because the camera moves under it.

---

*Loader changes live in `out/` and `tools/`, and are covered by 9 browser tests.*
