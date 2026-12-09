#!/usr/bin/env python3
# Copyright (c) 2026 Cyril Bouvier (parad0x141)
# SPDX-License-Identifier: MIT
"""run_local_server.py: static server for the web build with revalidation friendly headers.

python -m http.server sends no Cache-Control, so browsers apply heuristic
caching (10% of the file age): a stale index.html/relive.js/relive.wasm can be
served for hours after a rebuild. This sends 'Cache-Control: no-cache' so the
browser always revalidates with If-Modified-Since (cheap 304s, no stale files).

Usage: python run_local_server.py [port]     (default 8080)
"""
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class RevalidatingHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.path.endswith(('.html', '.js', '.wasm', '.json')):
            self.send_header('Cache-Control', 'no-cache, must-revalidate')
        super().end_headers()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    with ThreadingHTTPServer(('', port), RevalidatingHandler) as httpd:
        print(f'Serving {__import__("os").getcwd()} on http://localhost:{port}')
        print('Press Ctrl+C to stop.')
        httpd.serve_forever()


if __name__ == '__main__':
    main()
