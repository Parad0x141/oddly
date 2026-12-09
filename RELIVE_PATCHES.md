# RELIVE_PATCHES

Every change Oddly makes to the upstream [R.E.L.I.V.E.](https://github.com/AliveTeam/alive_reversing) engine.

**Scope: 8 files, 134 lines added, 23 removed.** Everything else in `Source/` is untouched upstream code. Each patch is guarded (`#ifdef __EMSCRIPTEN__` in C++, `if(EMSCRIPTEN)` in CMake) and sits at a single point of contact, so merging upstream stays straightforward.

## The patches

| # | File | Size | Change |
|---|---|---|---|
| 1 | `Source/AliveLibAE/Sys.cpp` | +13 / -0 | GLES2 context before window creation |
| 2 | `Source/AliveLibCommon/Sys_common.hpp` | +13 / -0 | Error message box without SDL |
| 3 | `Source/AliveLibCommon/W32CrashHandler.hpp` | +11 / -2 | Crash handler without backtrace |
| 4 | `Source/AliveLibAE/WinMain.cpp` | +5 / -0 | Disable the gmock self tests |
| 5 | `Source/relive/CMakeLists.txt` | +44 / -5 | Emscripten build target and link options |
| 6 | `CMakeLists.txt` | +22 / -14 | Keep the API tooling out of the web build |
| 7 | `3rdParty/EasyLogging++/EasyLogging/src/easylogging++.h` | +3 / -2 | Operating system detection in the logger |
| 8 | `Source/AliveLibAE/Io.cpp` | +23 / -0 | Case insensitive file open |

## 1: GLES2 context before window creation

`Sys_WindowClass_Register_SDL`: the window is created with `SDL_WINDOW_OPENGL` and ES 2.0 attributes, so `SDL_CreateRenderer` finds a matching window and never has to destroy and recreate it. Without this, the canvas collapses to a single pixel on HiDPI displays. The full story is in [EMSCRIPTEN.md](EMSCRIPTEN.md).

**Upstream:** worth proposing first. The defect is in SDL/Emscripten, and the workaround belongs in any engine built for the web.

## 2: Error message box without SDL

`Alive_Show_ErrorMsg`: `SDL_ShowSimpleMessageBox` has no implementation for the Emscripten video driver, so errors vanished silently. The web build reports them with `console.error` plus a blocking `alert` instead.

**Upstream:** yes. Small, self contained, clearly correct.

## 3: Crash handler without backtrace

`crash_handler`: `execinfo.h` and `unistd.h` do not exist in the Emscripten sysroot, so the file would not compile. The guards skip them and drop the backtrace: the browser already reports traps with a full JS/WASM stack, which is more useful.

**Upstream:** yes. A compile fix that costs nothing on other platforms.

## 4: Disable the gmock self tests

`RunTests`: `throw_on_failure` makes assertions `throw`, and Emscripten disables exceptions by default, so a failing test would abort the module instead of reporting. The tests also run at every startup, which is page load time in a browser. The whole function is disabled on the web build.

**Upstream:** no, not in this form. This is a port choice, not an engine concern. A narrower version keeping the tests and dropping only the throwing flag would be the reasonable contribution.

## 5: Emscripten build target and link options

`Source/relive/CMakeLists.txt`: an `if(EMSCRIPTEN)` branch that builds the executable without `resource.rc` and the `WIN32` subsystem (neither exists on the web), adds the Emscripten link options, and copies `relive.js` / `relive.wasm` into `web/` after each build so the deployable folder always matches the last compile. The flags are explained in [EMSCRIPTEN.md](EMSCRIPTEN.md).

**Upstream:** partly. The `EMSCRIPTEN` branch is a reasonable contribution; the specific link flags encode this port choices.

## 6: Keep the API tooling out of the web build

`CMakeLists.txt` (root): three `if(NOT EMSCRIPTEN)` blocks skip `relive_api` and its tests (subdirectories, unity build properties, precompiled headers). That tooling is for the level editor and pulls in dependencies a browser build does not need. The desktop build is untouched.

**Upstream:** yes. Harmless, and any Emscripten build of the engine hits it.

## 7: Operating system detection in the logger

`easylogging++.h`: Emscripten defines neither `__linux__` nor `_WIN32`, so the logger detected no OS at all and failed to compile. `__EMSCRIPTEN__` joins the Linux branch, which matches the POSIX surface it exposes.

**Upstream:** yes, to EasyLogging++ itself first. It is a one line fix in a vendored third party header, and the original project is the right home for it.

## 8: Case insensitive file open

`IO_Open` in `Source/AliveLibAE/Io.cpp` is the single place where the engine hands a file name to the OS, and the FMV player goes through it with the names from its own tables: `BEGIN.DDV`, `LOGOINT.DDV`, `XAOSOPEN.DDV`. The loader stages the same files lowercase, MEMFS is case sensitive, and `Movie::VUpdate_489EA0` drops a cutscene it cannot open without printing anything. The intro jumped straight into the game, which is what the bug looked like from the outside.

Windows, DOS and the original disc never cared about case, so this is a web port only problem. The patch folds the name to lowercase right before the open, the same idea as `PSX_CD_Normalize_FileName_4FAD90`, which the level loader already runs for `.LVL` files. ASCII only: game file names are ASCII by construction, and folding anything else through a locale would only mangle it.

`SDL_IOFromFile` is reached from that one place, so the fix covers the movies and every other raw open at once.

**Upstream:** worth reporting, since it only shows up on case sensitive filesystems and the engine already assumes the opposite everywhere else.

---

*Engine changes last verified against `upstream/master` after commit `0d8c0246d`.*
