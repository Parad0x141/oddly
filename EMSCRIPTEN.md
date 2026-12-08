# EMSCRIPTEN

The canvas bug in detail: what breaks, why only on some machines, and how Oddly holds the line. For the list of engine changes see [RELIVE_PATCHES.md](RELIVE_PATCHES.md), for the loader side see [LOADER_PATCHES.md](LOADER_PATCHES.md).

## 1. The canvas bug: one pixel instead of the game

This is the bug that made the first builds look broken: the game started, the audio played, and the picture was a single pixel. It survives casual testing because it only triggers under specific conditions.

### The chain, five levels deep

1. The engine creates its window with `SDL_WINDOW_HIGH_PIXEL_DENSITY` but without `SDL_WINDOW_OPENGL`, so SDL does not know yet which renderer the window will host.
2. `SDL_CreateRenderer` then sees a window whose attributes do not match the requested GLES2 renderer and calls `SDL_ReconfigureWindow`.
3. Under Emscripten there is no `ReconfigureWindow` backend, so SDL falls back to `SDL_RecreateWindow`: the window is destroyed and a new one is created.
4. `Emscripten_DestroyWindow` (SDL 3.4.2) writes inline CSS `width: 1px; height: 1px` on the canvas. The twist: it only does so when `devicePixelRatio` is not 1, that is on HiDPI displays and with browser zoom applied.
5. Result: the game runs behind a canvas that is one pixel wide. On a 100% scale display the bug does not exist, which is why it can disappear and reappear between machines.

### Why the canvas stays a dot after that

The SDL Emscripten driver probes the canvas at window creation: it sets the backing store to 1x1 and measures the CSS box to decide whether the page styles the canvas. After the collapse, that probe measures 1x1 and concludes nothing styles the canvas, so SDL keeps the tiny size. The bug is self sustaining after the first hit.

### How it was found

The stylesheet rule `width: 640px` still applied on paper, and yet the canvas was a dot. Instrumenting the page (hooking the canvas style setters to log every write with a stack trace) showed SDL writing `1px` inline after a window destroy and recreate, four milliseconds after window creation. The inline style wins over a normal stylesheet rule, and the CSS probe above then made it permanent.

### The three layers of defense

1. **The engine patch** (root cause): the window is created with `SDL_WINDOW_OPENGL` and ES 2.0 attributes, so no recreate ever happens. See patch 1 in [RELIVE_PATCHES.md](RELIVE_PATCHES.md).
2. **The stylesheet** (`web/index.html`): `width: 640px !important` beats any non important inline style SDL may write, now or in a future SDL version.
3. **The canvas guard** (`web/app.js`): reasserts 640x480 as inline `!important` on every style mutation and logs every attempt as `[canvas-guard]`, so a regression is visible in the console instead of silent.

## 2. Build flags explained

| Flag | Why it is there |
|---|---|
| `-sASYNCIFY` | SDL3 calls `emscripten_sleep` from `SDL_GL_SwapWindow` and `SDL_SYS_DelayNS`. Without asyncify, a sleep blocks the whole page and the tab freezes. |
| `-sASYNCIFY_STACK_SIZE=262144` | 256 KB of asyncify stack. The engine call depth through the frame loop needs more than the 4 KB default; too small and the module traps at the first sleep. |
| `-sFORCE_FILESYSTEM=1` | The engine does relative `fopen("name.sav", "wb")`. The filesystem must exist even though nothing is preloaded at link time. |
| `-sEXPORTED_RUNTIME_METHODS=FS,callMain,ccall,cwrap` | `FS` so `app.js` can build `/game` in MEMFS and write the files it staged; `callMain` to start the engine after staging. |
| `-sEXPORTED_FUNCTIONS=_main` | `main` must be callable from JS. |
| `-sINVOKE_RUN=0` | The engine must not start on load. `app.js` stages game files first, then calls `callMain`. |
| `-sALLOW_MEMORY_GROWTH=1` | 619 MB of game data in MEMFS exceeds any fixed initial heap. |
| `-sINITIAL_MEMORY=268435456` | 256 MB up front, to avoid repeated growth during the first staging. |
| `-sEXIT_RUNTIME=0` | Keep the runtime alive after `main` returns, so the page can interact with the engine after it exits. |
| `-sENVIRONMENT=web` | Drop the Node and worker shells from the generated loader. |
| `-sMIN_WEBGL_VERSION=1` / `-sMAX_WEBGL_VERSION=2` | Accept both WebGL 1 and 2: the engine renderer targets ES 2.0, and WebGL 2 is not universal. |
| `-sASSERTIONS=0` | Release build: assertions cost size and speed. Conditioning the flag on `CMAKE_BUILD_TYPE` would give debug builds that safety at no release cost. |

---

*Documented from the SDL 3.4.2 Emscripten port and the Emscripten 7.0.1 sysroot.*
