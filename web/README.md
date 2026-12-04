# Oddly — web build

Self-contained folder: open it through an HTTP server, never with `file://`
(the browser blocks `fetch()` of `relive.js` / `relive.wasm` from local files).

```
cd web
serve.bat              # Windows — or: python serve.py 8080
# then open http://localhost:8080/
```

serve.py sends `Cache-Control: no-cache` so browsers always pick up rebuilt
files (plain `python -m http.server` can serve stale cached copies).

Any static file server works (nginx, GitHub Pages, Netlify...).
