<h1 align="center"><img src="out/oddly-logo.webp" alt="Oddly" width="640"></h1>

**Oddworld: Abe's Oddysee (1997) and Abe's Exoddus (1998), in your browser.**
*No installer, no client, no upload. Just Abe in a tab.*

[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square)](LICENSE)
[![Release: BETAv0.2.2](https://img.shields.io/badge/Release-BETAv0.2.2-e8a33d?style=flat-square)](https://github.com/Parad0x141/oddly/releases)
[![Status: beta](https://img.shields.io/badge/Status-beta-orange?style=flat-square)](https://github.com/Parad0x141/oddly)
[![Tests: python + loader](https://img.shields.io/badge/Tests-python%20%2B%20loader-2ea44f?style=flat-square)](https://github.com/Parad0x141/oddly/tree/master/tools)

[![C++17](https://img.shields.io/badge/C%2B%2B-17-00599C?style=flat-square&logo=c%2B%2B&logoColor=white)](https://isocpp.org)
[![Emscripten](https://img.shields.io/badge/Emscripten-latest-3C3C3C?style=flat-square)](https://emscripten.org)
[![WebAssembly](https://img.shields.io/badge/WebAssembly-654FF0?style=flat-square&logo=webassembly&logoColor=white)](https://webassembly.org)
[![SDL](https://img.shields.io/badge/SDL-3.4-1A6CE7?style=flat-square)](https://libsdl.org)
[![WebGL](https://img.shields.io/badge/WebGL-1%20%2F%202-990000?style=flat-square&logo=opengl&logoColor=white)](https://www.khronos.org/webgl/)
[![Python](https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org)

[![Windows](https://img.shields.io/badge/Windows-0078D6?style=flat-square&logo=windows11&logoColor=white)](https://www.microsoft.com/windows)
[![Linux](https://img.shields.io/badge/Linux-FCC624?style=flat-square&logo=linux&logoColor=black)](https://www.linux.org)
[![macOS](https://img.shields.io/badge/macOS-000000?style=flat-square&logo=apple&logoColor=white)](https://www.apple.com/macos)
[![Browser](https://img.shields.io/badge/Any%20modern%20browser-4A90D9?style=flat-square&logo=googlechrome&logoColor=white)](https://www.google.com/chrome)

[![Listed on PlayPorted](https://playported.com/badge.svg)](https://playported.com/ports/3112-oddworld-abes-oddysee/)

**Oddly** is a web port of the [R.E.L.I.V.E.](https://aliveteam.github.io/) engine: the original Oddworld engines (*Abe's Oddysee* and *Abe's Exoddus*), rebuilt from scratch in C++ and compiled to WebAssembly. The full game runs client side: rendering, audio, the video cutscenes, the saves. Everything happens in one tab.

*Status: **beta** (`BETAv0.2.2`)*: *Abe's Oddysee* and *Abe's Exoddus* are both fully playable from boot to ending, each on its own page. The save system is functional and currently being tested (like the PC version, the quicksave slot lives in memory and does not survive a reload, use the pause menu save for that). Current limits: a few rough edges are getting polished. **RC1 will be the fully featured and fully tested release.**

*Tested on Windows 10 with Chrome, Edge, Firefox, Opera and Opera GX: fully operational on all of them.*

## Screenshots

<p align="center">
  <img src="out/shot-loader.webp" alt="Oddly: the loader, the banner and the game frame" width="760">
</p>

<p align="center">
  <img src="out/shot-oddysee.webp" alt="Abe's Oddysee: RuptureFarms" width="760">
</p>

<p align="center">
  <img src="out/shot-exoddus.webp" alt="Abe's Exoddus: the caves of Necrum" width="760">
</p>

<p align="center">
  <img src="out/shot-fmv.webp" alt="A cutscene playing in the browser" width="760">
</p>

## Download the latest release

If you only want to play, skip the build entirely: the latest release ships the whole runtime, already compiled. Unzip it, and since it carries no game data at all, provide your own files by hand: drop them into `gamefiles/` for Abe's Oddysee and `gamefiles-ae/` for Abe's Exoddus. The readme inside each folder lists every expected file. Then serve the folder (see *Put it on a server* below) or run `run_local_server.bat` to play locally.

## Build it yourself

Oddly is three pieces: the [R.E.L.I.V.E.](https://aliveteam.github.io/) engine in `Source/`, the C++17 rebuild of the original Oddworld engines; the Emscripten compiler and its SDL3 port, which turn that C++ into WebAssembly with window, input and audio; and the web layer in `out/`, plain HTML, CSS and JavaScript that stages your game files and drives the page.

The bootstrap script is the recommended way. If you would rather compile manually, the instructions are below.

### The bootstrap script

No need to clone anything: download the script and run it.

```bash
# Windows PowerShell
.\bootstrap.ps1

# Linux / macOS
./bootstrap.sh
```

It creates an `oddly` folder where it was launched and does everything there: it clones the sources, installs what is missing (the Emscripten SDK), builds the SDL3 port and compiles the engine. The result lands in `oddly/out/` (`relive.js` and `relive.wasm`).

On Windows, open PowerShell as administrator: the tool installs then run without UAC prompts. If the script policy blocks scripts, launch it with `powershell -ExecutionPolicy Bypass -File bootstrap.ps1`. Once this is done, `oddly/rebuild.ps1` compiles again, nothing else.

### Step by step

You need **Git**, **CMake** (3.21 or newer), **Ninja** and **Python 3**. Every command below runs from the top of the repository.

```bash
# Oddly, with its submodules (once)
git clone --recursive https://github.com/Parad0x141/oddly.git
cd oddly

# the toolchain (once)
git clone https://github.com/emscripten-core/emsdk.git
emsdk/emsdk install latest          # Windows PowerShell: .\emsdk\emsdk.bat install latest
emsdk/emsdk activate latest         # Windows PowerShell: .\emsdk\emsdk.bat activate latest
source emsdk/emsdk_env.sh           # Windows PowerShell: .\emsdk\emsdk_env.ps1

# the SDL3 port (once)
embuilder build sdl3

# configure (once)
emcmake cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -B build

# compile the engine: relive.js and relive.wasm are copied into out/
cmake --build build --target relive
```

Every new terminal needs the Emscripten environment again (the `source` line above). Ninja must already be installed and on your PATH.

## Put it on a server

**What it is.** A folder of plain files. Oddly ships a deployment tool, `tools/package_web.py`, which collects the runtime and your own game files and writes a `www` folder ready to host: the two pages, the engine, one game folder per game with its manifest, and a local runner. With the release archive you skip even that: the archive is already the skeleton, and its two game folders come with a readme listing every expected file.

**How.** It could hardly be simpler: a plain static HTTP server is all it takes. No backend, no database, no configuration, no runtime to install on the machine. From the repository root (or from anywhere, the tool finds its runtime alone):

```bash
python tools/package_web.py                  # auto detects your GOG installs
python tools/package_web.py "D:"             # a mounted CD drive
python tools/package_web.py "abe.iso"        # one image, or several: they are merged
python tools/package_web.py --check          # look before you leap, writes nothing
```

Then upload the CONTENTS of `www` wherever you already have web space: nginx, Apache, GitHub Pages, Netlify, a NAS, a spare box in a closet. Only two details matter. The server must serve `.wasm` as `application/wasm`, which every server does by default since 2018 except some old NAS firmware. And some hosts refuse `.lvl` and `.ddv` files: `--upload-safe` renames them on the server side (the manifest keeps both names) so the picky ones accept them.

**Why.** Because it stays trivial, and that is the point: the whole game plays client side, the server only hands out static files, and there is nothing to maintain, nothing to patch, nothing that can leak. After the first visit the game is instant: the loader keeps the game files in the browser, so the 600 MB cross the wire once, not on every visit. The Clear cache button in the drawer wipes them again on purpose, and it exists for good reasons: to give back the browser storage when you stop playing (600 MB per game is real disk space), to fix a cache gone wrong, or to force a fresh download after an update. And it keeps getting better: the loading flow, the storage footprint and the page itself are still being optimized, and every improvement lands in a plain folder of files you can drop on any server again.

**Your files, your server.** This project ships no game data at all. You bring your own copy of the games, and what your server delivers is for your own use: redistributing the game through it would be your responsibility alone. The feature is here for convenience, so that people who already own the games can play them from wherever they want, as long as they know their server's address. It is not a distribution vector, and it must not become one. The author of the loader declines all responsibility in case of misuse.

## FAQ

**Are you distributing any game or game asset?**
No. Never.

**Are you affiliated with R.E.L.I.V.E. or Oddworld Inhabitants?**
No, with neither of them. Oddly is a fully independent fan project, built for portability and to keep Abe alive on whatever people already have.

**What does this project need to run?**
Any potato that can run a modern browser. That is the whole point.

**Are you going to port the recent remaster, New 'n' Tasty?**
No, there are no plans for that. Oddly is about the original games.

## Credits

* **[R.E.L.I.V.E.](https://aliveteam.github.io/) engine**: © **Alive Team**. They did the hard part: rewriting the original engines, function by function. Oddly is the web layer on top, plus the handful of fixes the browser's single thread forces into the engine itself. None of it is possible without their work.
* **[Emscripten](https://emscripten.org)**, **[SDL](https://libsdl.org)** and **WebAssembly**: the stack that lets a 1997 C++ game live in a browser tab.
* *Oddworld: Abe's Oddysee* and *Oddworld: Abe's Exoddus* © Oddworld Inhabitants. This project redistributes **no game assets**. You must own a copy.
* And a warm wink to all the code borrowed, translated, patched and glued from forums, gists and blog posts at 2 a.m. to make this work. You know who you are. ❤️

License: MIT, covering Oddly's own work (the web layer, the tools, the docs). The `LICENSE` file states the exact scope: the R.E.L.I.V.E. engine under `Source/` belongs to the Alive Team, and the vendored third party components keep their own licenses.

> **Warning**: This project does not include any copyrighted game files. You must provide your own. Oddly targets the US PC releases of *Abe's Oddysee* (v2.0, © 1997 Oddworld Inhabitants) and *Abe's Exoddus* (© 1998 Oddworld Inhabitants), and the digital store copies of both work: GOG and Steam ship the same game files (125 for Oddysee, 151 for Exoddus including `sounds.dat`). Any other release of the games has never been tested.
