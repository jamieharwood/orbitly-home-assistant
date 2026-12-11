import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.ingress_rewrite import SUBSTITUTIONS, nginx_quote, render_nginx_config, rewrite_text
from tests.samples import APP_JS, INDEX_HTML, MANIFEST, SERVICE_WORKER


class IngressRewriteTests(unittest.TestCase):
    def test_pages_and_scripts_become_relative(self) -> None:
        html = rewrite_text(INDEX_HTML)
        script = rewrite_text(APP_JS)
        worker = rewrite_text(SERVICE_WORKER)
        manifest = rewrite_text(MANIFEST)
        self.assertIn('href="favicon.ico"', html)
        self.assertIn('href="manifest.json"', html)
        self.assertIn('src="https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.min.js"', html)
        self.assertIn('content="https://getorbitly.app/icon-512.png"', html)
        self.assertIn("fetch('api/data')", script)
        self.assertIn("EventSource('api/events')", script)
        self.assertIn("fetch('api/sky-events?count=40&from='", script)
        self.assertIn("adminFetch('api/refresh'", script)
        self.assertIn("register('service-worker.js')", script)
        self.assertIn("icon: 'icon-192.png'", script)
        self.assertNotIn("'/api/", script)
        self.assertNotIn('"/api/', script)
        self.assertIn("'./',", worker)
        self.assertIn("'index.html'", worker)
        self.assertIn("'icon-192.png'", worker)
        self.assertIn("url.includes('api/')", worker)
        self.assertIn('"start_url": "./"', manifest)
        self.assertIn('"src": "icon-512.png"', manifest)

    def test_nginx_config_uses_the_same_rules_and_streams_sse(self) -> None:
        config = render_nginx_config()
        for old, new in SUBSTITUTIONS:
            self.assertIn(f"sub_filter {nginx_quote(old)} {nginx_quote(new)};", config)
        events, api, root = _locations(config)
        self.assertIn("proxy_buffering off;", events)
        self.assertIn("proxy_read_timeout 86400s;", events)
        self.assertNotIn("sub_filter", events)
        self.assertNotIn("sub_filter", api)
        self.assertIn("sub_filter_once off;", root)
        self.assertIn('proxy_set_header Accept-Encoding "";', root)
        self.assertIn("listen 8099;", config)
        self.assertIn("proxy_pass http://127.0.0.1:8080;", config)


def _locations(config: str) -> tuple[str, str, str]:
    events = _between(config, "location = /api/events {", "location /api/ {")
    api = _between(config, "location /api/ {", "location / {")
    root = config.split("location / {", 1)[1]
    return events, api, root


def _between(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


if __name__ == "__main__":
    unittest.main()
