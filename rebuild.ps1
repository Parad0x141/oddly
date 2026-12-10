# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
#
# Oddly rebuild. Compiles the engine again from this checkout.
#
# Usage:
#   .\rebuild.ps1
#   (if scripts are blocked: powershell -ExecutionPolicy Bypass -File rebuild.ps1)
#
# Nothing is downloaded and nothing is installed: it reuses what
# bootstrap.ps1 set up (emsdk\, the SDL3 port, the build\ folder) and only
# runs the compile. The result lands in out\: relive.js and relive.wasm,
# ready for the deployment tool (being rewritten, see README).

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Refresh-Path {
    # pick up tools installed by a previous session
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Has($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

Refresh-Path

if (-not (Test-Path 'emsdk\upstream')) {
    Write-Host 'no toolchain here: run .\bootstrap.ps1 once first, it sets everything up.'
    exit 1
}
if (-not (Test-Path 'build\CMakeCache.txt')) {
    Write-Host 'no build folder here: run .\bootstrap.ps1 once first, it configures the build.'
    exit 1
}
if (-not (Has cmake)) {
    Write-Host 'cmake not found: run .\bootstrap.ps1 once first, it installs the tools.'
    exit 1
}

Write-Host '* Chanting at the bird portal... (Emscripten environment)'
. '.\emsdk\emsdk_env.ps1' | Out-Null

# instant when the port is already in the Emscripten cache, it only
# builds when the cache was cleaned
Write-Host '* Baking Scrab cakes... (SDL3 port)'
embuilder build sdl3
if ($LASTEXITCODE -ne 0) { Write-Host 'the SDL3 port build failed'; exit 1 }

# no configure step: build\ already holds it, and CMake re-runs the
# configure on its own when a CMakeLists.txt changed
Write-Host '* Abe is chanting. Compiling the engine, a few minutes...'
cmake --build build --target relive
if ($LASTEXITCODE -ne 0) { Write-Host 'the build failed'; exit 1 }

Write-Host ''
Write-Host 'DONE: all Mudokons accounted for. out\relive.js and out\relive.wasm are up to date.'
Write-Host 'Next: see README, section "Put it on a server" (a new deployment tool is on the way)'