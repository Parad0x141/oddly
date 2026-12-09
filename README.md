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

*Status: **beta** (`BETAv0.2.2`)*: *Abe's Oddysee* and *Abe's Exoddus* are both fully playable from boot to ending, each on its own page. The save system is functional and currently being tested (like on PC, the quicksave slot lives in memory and does not survive a reload, use the pause menu save for that). Current limits: a few rough edges are getting polished. **RC1 will be the fully featured and fully tested release.**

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

## Credits

* **[R.E.L.I.V.E.](https://aliveteam.github.io/) engine**: © **Alive Team**. They did the hard part: rewriting the original engines, function by function. This project is a thin coat of web paint on their work.
* **[Emscripten](https://emscripten.org)**, **[SDL](https://libsdl.org)** and **WebAssembly**: the stack that lets a 1997 C++ game live in a browser tab.
* *Oddworld: Abe's Oddysee* and *Oddworld: Abe's Exoddus* © Oddworld Inhabitants. This project redistributes **no game assets**. You must own a copy.
* And a warm wink to all the code borrowed, translated, patched and glued from forums, gists and blog posts at 2 a.m. to make this work. You know who you are. ❤️

> **Warning**: This project does not include any copyrighted game files. You must provide your own. Oddly targets the US PC releases of *Abe's Oddysee* (v2.0, © 1997 Oddworld Inhabitants) and *Abe's Exoddus* (© 1998 Oddworld Inhabitants), and the digital store copies of both work: GOG and Steam ship the same game files (125 for Oddysee, 151 for Exoddus including `sounds.dat`). Any other release of the games has never been tested.
