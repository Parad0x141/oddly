# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
#
# Oddly bootstrap. Installs the toolchain and builds the engine.
#
# Usage:
#   .\bootstrap.ps1
#   (if scripts are blocked: powershell -ExecutionPolicy Bypass -File bootstrap.ps1)
#
# It installs what is missing: winget itself when needed, then git, CMake
# and Python through it. It builds the SDL3 port once, then compiles the
# engine. The result lands in out\: relive.js and relive.wasm.

$ErrorActionPreference = 'Stop'
# the progress bar makes Invoke-WebRequest crawl on large files (PowerShell 5.1)
$ProgressPreference = 'SilentlyContinue'
Set-Location $PSScriptRoot

function Refresh-Path {
    # pick up tools installed during this session
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Has($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

function Has-WorkingPython {
    # Windows 10 can answer the "python" call with a stub that only opens the
    # Microsoft Store: the command exists but no Python runs behind it. Ask
    # for a version, only a real interpreter prints one. The stub answers on
    # stderr, and capturing a native stderr must not blow up under
    # ErrorActionPreference Stop, hence the relaxed preference and the guard.
    foreach ($cmd in @('python', 'python3')) {
        if (-not (Has $cmd)) { continue }
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $out = & $cmd --version 2>&1 | Out-String
        } catch {
            $out = ''
        }
        $ErrorActionPreference = $prev
        if ($LASTEXITCODE -eq 0 -and $out -match 'Python\s+\d') { return $true }
    }
    return $false
}

function Tool-Present($cmd) {
    if ($cmd -eq 'python') { return Has-WorkingPython }
    return (Has $cmd)
}

function Download-File($url, $out) {
    # curl follows redirects and retries, and does not choke on large files
    # the way Invoke-WebRequest does
    if (Has curl) {
        curl.exe -L --retry 3 --retry-delay 2 -o $out $url
        if ($LASTEXITCODE -ne 0) { throw "curl failed with exit code $LASTEXITCODE" }
    } else {
        Invoke-WebRequest -Uri $url -OutFile $out
    }
}

function Install-Winget {
    # winget is the App Installer package. The version is pinned on purpose:
    # the current bundles also need the Microsoft.WindowsAppRuntime framework,
    # whose public redistributable links have been retired, while 1.7 only
    # needs VCLibs and WinUI (Microsoft.UI.Xaml). App Installer updates itself
    # through the Store afterwards. Anything already present is skipped, so
    # this is safe to run twice.
    #
    # The App Installer entry is wanted for the winget COMMAND it provides: a
    # stub package can be registered without it, so the command is the only
    # reliable presence test.
    # The App Installer bundle validates its framework dependencies at
    # install time and demands VCLibs 14.0.30704.0 or newer, while Windows
    # can already carry an older one (14.0.27629.0 ships with some
    # components). The skip test therefore checks the version, and not only
    # the presence: the appx below upgrade a stale framework in place.
    $pkgs = @(
        @('appx', 'Microsoft.VCLibs.140.00.UWPDesktop', 'https://aka.ms/Microsoft.VCLibs.x64.14.00.Desktop.appx', 'vclibs.appx', '14.0.30704.0'),
        @('appx', 'Microsoft.UI.Xaml.2.8', 'https://github.com/microsoft/microsoft-ui-xaml/releases/download/v2.8.6/Microsoft.UI.Xaml.2.8.x64.appx', 'xaml.appx', '8.2306.22001.0'),
        @('winget', 'Microsoft.DesktopAppInstaller', 'https://github.com/microsoft/winget-cli/releases/download/v1.7.10661/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle', 'winget.msixbundle', '')
    )
    foreach ($pkg in $pkgs) {
        $kind = $pkg[0]; $id = $pkg[1]; $url = $pkg[2]; $file = $pkg[3]; $min = $pkg[4]
        if ($kind -eq 'winget') {
            if (Has winget) { Write-Host '* winget is already on the crew, skipping'; continue }
        } else {
            $found = Get-AppxPackage -Name $id -ErrorAction SilentlyContinue |
                     Sort-Object { [version]$_.Version } -Descending | Select-Object -First 1
            if ($found -and ([version]$found.Version -ge [version]$min)) {
                Write-Host "* $($found.Name) $($found.Version) already present, skipping"
                continue
            }
            if ($found) {
                Write-Host "* $($found.Name) $($found.Version) is older than $min, upgrading..."
            }
        }
        Write-Host "* downloading $file..."
        $path = Join-Path $env:TEMP $file
        try {
            Download-File $url $path
            Add-AppxPackage -Path $path
        } finally {
            Remove-Item $path -Force -ErrorAction SilentlyContinue
        }
    }
    Refresh-Path
}

Write-Host '== Oddly bootstrap: help wanted at RuptureFarms =='

# ---------------------------------------------------------------- basics
# winget first: it is the installer for everything else below, including git
if (-not (Has winget)) {
    try {
        Install-Winget
    } catch {
        Write-Host "could not install winget automatically: $_"
    }
}

# each entry: the command to look for, the name to show, the winget package,
# and a bit of Oddworld flavor for the log
$tools = @(
    @('git', 'git', 'Git.Git', 'Recruiting Mudokons to carry the sources...'),
    @('cmake', 'cmake', 'Kitware.CMake', 'Laying the foundations of RuptureFarms...'),
    @('python', 'python 3', 'Python.Python.3.12', 'Teaching Mudokons to speak Python...')
)

Write-Host '* Checking if Slig magazines are fully loaded...'
$missing = @()
foreach ($tool in $tools) {
    if (-not (Tool-Present $tool[0])) { $missing += , $tool }  # the comma keeps the entry whole: += flattens arrays
}

if ($missing.Count -gt 0) {
    if (-not (Has winget)) {
        Write-Host 'winget could not be set up, and these tools are missing:'
        foreach ($tool in $missing) { Write-Host ('  - ' + $tool[1]) }
        Write-Host 'Install them manually and run this again.'
        exit 1
    }
    foreach ($tool in $missing) {
        Write-Host ('* ' + $tool[3] + ' (' + $tool[1] + ')')
        # the community source only: the msstore source can fail on old
        # winget builds (certificate checks), and nothing we need lives there
        winget install --source winget --id $tool[2] --exact --silent --accept-package-agreements --accept-source-agreements
    }
    Refresh-Path
}

# what is still missing after the installs (a PATH refresh can lag behind)
$still = @()
foreach ($tool in $tools) {
    if (-not (Tool-Present $tool[0])) { $still += $tool[1] }
}
if ($still.Count -gt 0) {
    Write-Host ('still missing after install: ' + ($still -join ', '))
    Write-Host 'Open a NEW terminal (the PATH changed) and run this again, or install them manually.'
    exit 1
}

if (-not (Has ninja)) {
    Write-Host '* Feeding the Paramites... (ninja)'
    python -m pip install ninja
    Refresh-Path
}

# ------------------------------------------------------------- the project
# the script can run on its own (downloaded alone): get the project it
# belongs to before doing anything with it
if (-not (Test-Path (Join-Path $PSScriptRoot 'CMakeLists.txt'))) {
    $repo = Join-Path $PSScriptRoot 'oddly'
    if (-not (Test-Path (Join-Path $repo 'CMakeLists.txt'))) {
        Write-Host '* Asking the Mudokons where they left the sources... (clone Oddly)'
        git clone --recursive https://github.com/Parad0x141/oddly.git $repo
        if ($LASTEXITCODE -ne 0) { Write-Host 'the clone failed'; exit 1 }
    }
    Set-Location $repo
}

# ------------------------------------------------------- Emscripten SDK
# A fresh Windows can fail the toolchain downloads with "unable to get
# local issuer certificate": Python trusts OpenSSL's CA file and not the
# Windows certificate store. certifi ships a CA bundle and pip, which
# vendors its own certificates, can always fetch it. SSL_CERT_FILE is
# inherited by every downloader the install launches, including emsdk's
# own bundled Python.
$prev = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try { & python -m pip install --quiet certifi 2>&1 | Out-Null } catch { }
$certFile = ''
try { $certFile = (& python -c "import certifi; print(certifi.where())" 2>&1 | Out-String).Trim() } catch { }
$ErrorActionPreference = $prev
if ($certFile -and (Test-Path $certFile)) {
    $env:SSL_CERT_FILE = $certFile
    Write-Host "* CA bundle for the downloads: $certFile"
} else {
    Write-Host '* no CA bundle found, downloads may fail certificate checks'
}
if (-not (Test-Path 'emsdk')) {
    Write-Host '* Summoning the toolchain from the Mudokon Lines... (clone emsdk)'
    git clone https://github.com/emscripten-core/emsdk.git
    if ($LASTEXITCODE -ne 0) { Write-Host 'the clone failed'; exit 1 }
}
if (-not (Test-Path 'emsdk\upstream')) {
    Write-Host '* Brewing SoulStorm for the toolchain, this takes a while... (Emscripten install)'
    & '.\emsdk\emsdk.bat' install latest
    if ($LASTEXITCODE -ne 0) { Write-Host 'the Emscripten install failed'; exit 1 }
    & '.\emsdk\emsdk.bat' activate latest
    if ($LASTEXITCODE -ne 0) { Write-Host 'the Emscripten activation failed'; exit 1 }
}
Write-Host '* Chanting at the bird portal... (Emscripten environment)'
. '.\emsdk\emsdk_env.ps1' | Out-Null

if (-not (Has emcmake)) {
    Write-Host 'the Emscripten environment did not load (emcmake not found).'
    Write-Host 'Check the messages above, then run this again.'
    exit 1
}

# ------------------------------------------------------------ the engine
Write-Host '* Baking Scrab cakes... (SDL3 port, once)'
embuilder build sdl3
if ($LASTEXITCODE -ne 0) { Write-Host 'the SDL3 port build failed'; exit 1 }

Write-Host '* Asking the Mudokon oracle... (configure)'
emcmake cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -B build
if ($LASTEXITCODE -ne 0) { Write-Host 'the configure step failed'; exit 1 }

Write-Host '* Abe is chanting. Compiling the engine, a few minutes...'
cmake --build build --target relive
if ($LASTEXITCODE -ne 0) { Write-Host 'the build failed'; exit 1 }

Write-Host ''
Write-Host 'DONE: all Mudokons accounted for. out\relive.js and out\relive.wasm are up to date.'
Write-Host 'Next: see README, section "Put it on a server" (a new deployment tool is on the way)'
