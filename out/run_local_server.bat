@echo off
rem Copyright (c) 2026 Cyril Bouvier (parad0x141)
rem SPDX-License-Identifier: MIT
rem Serves the web build on http://localhost:8080
rem Uses run_local_server.py (not python -m http.server) so browsers revalidate the files:
rem plain http.server sends no Cache-Control and stale index.html/relive.wasm
rem can be served from cache after a rebuild.
cd /d "%~dp0"
python run_local_server.py 8080
