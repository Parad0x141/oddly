# Oddly: web build

Self contained folder: open it through an HTTP server, never with `file://`
(the browser blocks `fetch()` of `relive.js` / `relive.wasm` from local files).

```
cd out
run_local_server.bat              # Windows, or: python run_local_server.py 8080
# then open http://localhost:8080/
```

run_local_server.py sends `Cache-Control: no-cache` so browsers always pick up rebuilt
files (plain `python -m http.server` can serve stale cached copies).

Any static file server works (nginx, GitHub Pages, Netlify...).
