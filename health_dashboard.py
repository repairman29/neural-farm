#!/usr/bin/env python3
"""
Minimal health dashboard: serves a single HTML page that shows farm status.
Run: python health_dashboard.py   then open http://127.0.0.1:9999
"""

import html
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler

PORT = 9999
ENDPOINTS = [
    ("Pixel (8888)", "http://127.0.0.1:8888/health"),
    ("iPhone (8887)", "http://127.0.0.1:8887/health"),
    ("Proxy (4000)", "http://127.0.0.1:4000/health"),
]


def check(url, timeout=2):
    """Return (ok, error). urllib responses expose ``.status`` (not ``.status_code``)."""
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status == 200:
                return True, None
            return False, f"HTTP {r.status}"
    except Exception as e:
        return False, str(e)


def render_item(s):
    """Render one status <li>; label and error text are HTML-escaped."""
    cls = "up" if s["up"] else "down"
    mark = "\u2713" if s["up"] else "\u2717"
    text = html.escape(s["label"])
    if s.get("error"):
        text += ", " + html.escape(s["error"])
    return f'<li class="{cls}"><span class="status">{mark}</span> {text}</li>'



class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path != "/" and self.path != "/health":
            self.send_error(404)
            return
        statuses = []
        for label, url in ENDPOINTS:
            ok, err = check(url)
            statuses.append({"label": label, "up": ok, "error": err})
        all_up = all(s["up"] for s in statuses)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Neural Farm</title>
<style>
  body {{ font-family: system-ui; max-width: 360px; margin: 2rem auto; padding: 0 1rem; }}
  h1 {{ font-size: 1.25rem; }}
  ul {{ list-style: none; padding: 0; }}
  li {{ padding: 0.5rem; margin: 0.25rem 0; border-radius: 6px; }}
  .up {{ background: #d4edda; color: #155724; }}
  .down {{ background: #f8d7da; color: #721c24; }}
  .status {{ font-weight: bold; }}
</style></head><body>
  <h1>Neural Farm</h1>
  <ul>
    {"".join(render_item(s) for s in statuses)}
  </ul>
  <p>{"All up." if all_up else "Start: ./dev_farm.sh"}</p>
</body></html>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))


def main():
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Health dashboard: http://127.0.0.1:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
