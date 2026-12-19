# RELIVE_PATCHES

Every change Oddly makes to the upstream [R.E.L.I.V.E.](https://github.com/AliveTeam/alive_reversing) engine.

**Scope: 13 files, 442 lines added, 26 removed.** Twelve of them change upstream code, and the thirteenth is a file of ours sitting beside them, `Source/relive/OddlyCheats.cpp`. Everything else in `Source/` is untouched upstream code. Each patch is guarded (`#ifdef __EMSCRIPTEN__` in C++, `if(EMSCRIPTEN)` in CMake) and sits at a single point of contact, so merging upstream stays straightforward.

## The patches

| # | File | Size | Change |
|---|---|---|---|
| 1 | `Source/AliveLibAE/Sys.cpp` | +13 / -0 | GLES2 context before window creation |
| 2 | `Source/AliveLibCommon/Sys_common.hpp` | +13 / -0 | Error message box without SDL |
| 3 | `Source/AliveLibCommon/W32CrashHandler.hpp` | +11 / -2 | Crash handler without backtrace |
| 4 | `Source/AliveLibAE/WinMain.cpp` | +5 / -0 | Disable the gmock self tests |
| 5 | `Source/relive/CMakeLists.txt` | +45 / -5 | Emscripten build target and link options |
| 6 | `CMakeLists.txt` | +22 / -14 | Keep the API tooling out of the web build |
| 7 | `3rdParty/EasyLogging++/EasyLogging/src/easylogging++.h` | +3 / -2 | Operating system detection in the logger |
| 8 | `Source/AliveLibAE/Io.cpp` | +23 / -0 | Case insensitive file open |
| 9 | `Source/AliveLibAE/Movie.cpp` | +13 / -0 | FMV audio sync waits yield to the browser |
| 10 | `Source/AliveLibAE/Sys.cpp` | +9 / -0 | The message pump yields to the browser |
| 11 | `Source/AliveLibAE/Sound/SDLSoundSystem.cpp` | +29 / -3 | Stereo FMV voices interpolate instead of repeating samples |
| 12 | `Source/AliveLibAO/Movie.cpp` | +8 / -0 | The FMV pacing wait yields to the browser |
| 13 | `Source/AliveLibAO/Movie.cpp` | +33 / -0 | The end of a cutscene drains the queued audio |
| 14 | `Source/relive/OddlyCheats.cpp` | +186 / -0 | The cheat flags, callable from the page |
| 15 | `Source/AliveLibAO/MainMenu.cpp` | +29 / -0 | A movie played from the menu can end |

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

`Source/relive/CMakeLists.txt`: an `if(EMSCRIPTEN)` branch that builds the executable without `resource.rc` and the `WIN32` subsystem (neither exists on the web), adds the Emscripten link options, and copies `relive.js` / `relive.wasm` into `out/` after each build so the deployable folder always matches the last compile. The flags are explained in [EMSCRIPTEN.md](EMSCRIPTEN.md).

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

## 9: FMV audio waits must yield to the browser

The AE movie player syncs video to audio: after pushing each decoded audio frame it waits, in a tight `for(;;)` loop, until the sound buffer play position has advanced far enough (`SND_Get_Sound_Entry_Pos_4EF620` compared with `kTotalAudioToPlay`). On the desktop the play position moves on the audio thread while the main thread waits, so the loop exits almost at once. In the browser there is only one thread: the play position only advances when the browser audio callback runs, and the waiting loop keeps the event loop busy, so the callback never runs. The loop spins on a frozen position until its own 2 second failsafe fires (the `Unknown failure case` that sets `bNoAudioOrAudioError`), which mutes that movie for good. What was left to hear was the first buffered 0.33 seconds playing over and over: a skip on repeat.

The patch adds an `SDL_Delay(1)` in both wait loops (the audio sync loop, and the wall clock frame wait below it) under `#ifdef __EMSCRIPTEN__`. `SDL_Delay` becomes `emscripten_sleep` in this build (ASYNCIFY, the same yield the frame present already relies on), the audio callback runs while the movie player waits, the play position moves, and the sync behaves like the desktop. Game audio was never affected: outside the movies, nothing waits on the play position.

**Upstream:** yes. The busy wait assumes a multithreaded audio backend; any single threaded or callback driven backend breaks it the same way.

## 10: The message pump must yield to the browser

Several engine loops wait on input state: `while (AreMovieSkippingInputsHeld()) SYS_EventsPump_494580()` around movie playback, `while (Input_IsVKPressed_4EDD40(VK_RETURN))` in the text screens and the main menu, and friends. The pattern is always the same: pump messages until the state of a key changes. On the desktop the pump pulls new events from the OS queue directly, so a key being released always ends the wait. In the browser events only arrive when the event loop runs, and a pumping loop never returns to it: the release is never delivered, the state never changes, and the loop spins forever. The page freezes solid, and the audio device repeats the last buffer forever, which is what the bug sounded like.

A crash report made it plain: no JavaScript error, no wasm abort, memory perfectly flat, and the freeze landing right after a key press. A silent infinite loop, in the one family of loops that depends on events arriving.

`Sys_PumpMessages_4EE4F4` is the single place every one of those loops goes through (AO wraps it too), so the patch sits there: one `SDL_Delay(1)` under `#ifdef __EMSCRIPTEN__`, which becomes `emscripten_sleep` in this build. Pumping now actually pumps: the loop yields, the browser delivers the key event, the state changes, the loop exits. Every input wait in both engines is covered at once, including the eight loops nobody had found yet.

**Upstream:** yes. Same class as patch 9: any single threaded backend turns these waits into freezes.

## 11: Stereo FMV voices have to resample

`RenderStereoSample` reads the voice buffer with a plain truncated index, `buf[(s32)fPlaybackPosition]`, then advances by `fFrequency`. Only FMV voices are stereo, and a movie carries its own sample rate, so that advance is not 1.0. Oddysee cutscenes run at 37800 Hz against the 44100 of the sound system, which is 0.857: over seven output samples the index walks 0, 0, 1, 2, 3, 4, 5, 6, 6, 7, so one sample out of seven is played twice. Each repeat is a one sample stall in the waveform, at a fixed 6300 Hz rate, and that is the crackle running under every Oddysee cutscene from the first second to the last.

The mono path already interpolates when `mAudioFilterMode` is `Linear`, which is the default, while the stereo path carried a `TODO: Resampling for stereo` and did nothing. The patch mirrors the mono case: read the two neighbouring frames, blend them by the fractional part, wrap to the first frame for a looping voice and hold the last frame for a one shot. A movie already at 44100 has a fraction of 0, so Exoddus cutscenes come out bit identical.

**Upstream:** yes. The TODO is upstream's own, the missing piece is a resampler, and the defect appears on any sound system rate that differs from the movie rate.

## 12: The AO FMV pacing wait must yield to the browser

The Oddysee movie player paces itself on the wall clock: after rendering each frame it waits until `movieStartTimeStamp + 1000 * frames / 15 - 200`, inside a `while` loop with an empty body. On the desktop that costs nothing, DirectSound mixes on its own thread while the main thread burns cycles. In the browser the audio callback is a `ScriptProcessorNode` handler, which the browser can only run on the main thread, so the wait starves it: the callback misses its buffers, the context has nothing to play in their place, and the cutscene crackles from the first frame to the last. The AE player got the same treatment in patch 9, this loop was simply never looked at, because the desktop build never needed it.

The patch adds one `SDL_Delay(1)` under `#ifdef __EMSCRIPTEN__`, which becomes `emscripten_sleep` in this build. The pacing itself does not move: the loop still exits on the same timestamp, it only hands the thread back to the browser while it waits.

**Upstream:** yes. Same class as patch 9, and the empty body of the loop is the giveaway.

## 13: The end of a cutscene has to drain the queued audio

The Oddysee player writes each decoded audio chunk into a ring buffer that the FMV voice plays on a loop, always keeping about 200 ms of soundtrack ahead of the play position. That lead comes from the pacing in patch 12: the video runs 200 ms ahead of the wall clock while the voice consumes samples in real time, so when the last sector is read the voice is still a fifth of a second short of the end of the file. The cleanup stopped it right there. The queued tail never played, and stopping a wave mid stride clicks: that is the click at the end of every Oddysee cutscene.

The patch waits before the stop. It reads the play position through `GetCurrentPosition`, compares it with the write offset, and yields with `SDL_Delay(1)` until the play position reaches the last chunk written. The wait plays exactly the queued tail, so the soundtrack finishes where the file finishes, and the audio callback that moves the play position runs because of the yield. A skipped cutscene sets a flag and keeps the old behaviour: on Escape the game has to resume at once, not after a fifth of a second. A 500 ms failsafe ends the wait if the play position never moves, with the tab in the background or the audio device gone, so a movie can never hang on the way out.

**Upstream:** yes. The stop cuts real queued audio on any backend, the desktop only hides it better behind DirectSound.

## 14: the cheat flags, callable from the page

The retail games hide their cheats behind key sequences: hold Run and tap a string of buttons while the `CheatController` listens. That is the authentic way in and it is left exactly as it is. This patch adds a second door to the very same flags, so the page drawer can turn them on and off without replaying a code.

`Source/relive/OddlyCheats.cpp` is a file of ours, not a change to upstream code. It reads and writes the six cheat flags the two games keep, and answers whether a toggle would do anything right now. Both games are linked into the one `relive.wasm`, with Abe's Oddysee in namespace `AO` and Abe's Exoddus at global scope, so every entry names the game it belongs to. The ids are the contract with `out/app.js` and they never move.

Two of the six only flip on camera 1, exactly as the upstream callbacks demand, and the bridge reports that honestly: the page greys them out anywhere else instead of offering a click that would do nothing. A bad id answers as a plain zero.

The functions are exported through the link options in `Source/relive/CMakeLists.txt`, the only line upstream gains here, and the page reaches them with `cwrap`, which the build exported already.

**Upstream:** no. This is a door for the page, and it changes no engine behaviour.

## 15: a movie played from the menu can end

The cheat menu plays a movie in a loop of its own, `while (sMovie_ref_count_9F309C)`, updating the movie object until it is done. It hung every single time: the video played fine, and the page froze the moment it ended or was skipped.

The count of running movies is taken in the movie constructor and given back in its destructor, `Vdtor_475FB0`, and nowhere else. Playing a movie only marks it dead at the end. So the loop waited on a count that nothing but the destruction of the movie could lower, while the loop itself never destroys anything. The first pass plays the video, the passes after that find a dead movie they are not allowed to update, and the loop spins without ever handing the thread back. The game loop does not have the problem because it runs the pass that destroys dead objects, and that pass is exactly what is missing here.

The patch adds that pass, taken from `Game.cpp`, plus a `SDL_Delay(1)` under `#ifdef __EMSCRIPTEN__` so a wait in the browser can never spin again. The destroy pass is a plain fix on any platform, so it is left unguarded.

The same bug takes the menu down with it: the menu only reads its keys while the count is zero, and the count was stuck at one.

**Upstream:** yes. Nothing here is browser specific. The loop cannot end on the desktop either, so the movie menu freezes there too.

---

*Engine changes last verified against `upstream/master` after commit `fe6f54c4b`.*
