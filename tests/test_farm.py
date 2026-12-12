"""Regression tests for the Neural Farm Python tools.

Run from the repo root:  python3 -m unittest discover -s tests -v

No phones needed: each test starts throwaway HTTP servers on 127.0.0.1 that
stand in for an InferrLM device or a farm service.
"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cluster_monitor  # noqa: E402
import health_dashboard  # noqa: E402
import inferrlm_adapter  # noqa: E402


def serve(handler_cls):
    """Start an HTTPServer on a free port in a daemon thread; return (server, base_url)."""
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class FakeDevice(BaseHTTPRequestHandler):
    """Ollama-style /api/chat: streams NDJSON when asked to, else one JSON object."""

    reply_key = "response"  # "response" (InferrLM) or "message" (Ollama-style)
    last_payload = None

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/api/tags":
            self._json({"models": [{"name": "gemma-test.gguf"}]})
        else:
            self.send_error(404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).last_payload = body
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            for word in ("hel", "lo"):
                self.wfile.write((json.dumps({"response": word, "done": False}) + "\n").encode())
            self.wfile.write((json.dumps({"response": "", "done": True}) + "\n").encode())
            return
        if self.reply_key == "message":
            self._json({"message": {"role": "assistant", "content": "hello"}, "done": True})
        else:
            self._json({"response": "hello", "done": True})

    def _json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class AdapterTest(unittest.TestCase):
    def setUp(self):
        FakeDevice.reply_key = "response"
        FakeDevice.last_payload = None
        self.device, device_url = serve(FakeDevice)
        self._orig_url = inferrlm_adapter.PIXEL_URL
        inferrlm_adapter.PIXEL_URL = device_url
        self.adapter, self.adapter_url = serve(inferrlm_adapter.AdapterHandler)

    def tearDown(self):
        inferrlm_adapter.PIXEL_URL = self._orig_url
        for s in (self.adapter, self.device):
            s.shutdown()
            s.server_close()

    def post(self, raw: bytes):
        req = urllib.request.Request(
            f"{self.adapter_url}/v1/chat/completions",
            data=raw,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read().decode()

    def test_non_stream_completion(self):
        status, _, body = self.post(json.dumps({"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]}).encode())
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["choices"][0]["message"]["content"], "hello")
        self.assertEqual(data["model"], "gemma-test.gguf")

    def test_stream_request_does_not_break_on_ndjson_device(self):
        # Before the fix, stream=true was forwarded to the device, which replied with
        # NDJSON; json.loads raised "Extra data" and the client got a 502.
        status, ctype, body = self.post(json.dumps({"messages": [{"role": "user", "content": "hi"}], "stream": True}).encode())
        self.assertEqual(status, 200, body)
        self.assertIn("text/event-stream", ctype)
        self.assertFalse(FakeDevice.last_payload["stream"])
        events = [e[len("data: "):] for e in body.split("\n\n") if e.startswith("data: ")]
        self.assertEqual(events[-1], "[DONE]")
        chunks = [json.loads(e) for e in events[:-1]]
        self.assertEqual("".join(c["choices"][0]["delta"].get("content", "") for c in chunks), "hello")
        # LiteLLM rejects a stream that ends without a finish_reason.
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "stop")

    def test_ollama_style_message_content(self):
        FakeDevice.reply_key = "message"
        status, _, body = self.post(json.dumps({"messages": []}).encode())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["choices"][0]["message"]["content"], "hello")

    def test_invalid_json_is_400_not_502(self):
        status, _, body = self.post(b"{not json")
        self.assertEqual(status, 400)
        self.assertIn("invalid JSON", json.loads(body)["error"]["message"])

    def test_non_object_body_is_400(self):
        status, _, _ = self.post(b"[1, 2, 3]")
        self.assertEqual(status, 400)

    def test_device_down_is_502(self):
        self.device.shutdown()
        self.device.server_close()
        status, _, body = self.post(json.dumps({"messages": []}).encode())
        self.assertEqual(status, 502)
        self.assertIn("error", json.loads(body))
        # setUp's tearDown will shut it down again; give it a fresh one so that is harmless.
        self.device, _ = serve(FakeDevice)

    def test_extract_content(self):
        self.assertEqual(inferrlm_adapter.extract_content({"response": "a"}), "a")
        self.assertEqual(inferrlm_adapter.extract_content({"message": {"content": "b"}}), "b")
        self.assertEqual(inferrlm_adapter.extract_content({}), "")
        self.assertEqual(inferrlm_adapter.extract_content(None), "")


class OkHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")


class HealthDashboardTest(unittest.TestCase):
    def test_check_reports_up_for_healthy_service(self):
        # Before the fix, check() read r.status_code (a requests attribute) on a urllib
        # response, raised AttributeError, and every service always showed as down.
        server, url = serve(OkHandler)
        try:
            self.assertEqual(health_dashboard.check(f"{url}/health"), (True, None))
        finally:
            server.shutdown()
            server.server_close()

    def test_check_reports_down_for_closed_port(self):
        server, url = serve(OkHandler)
        server.shutdown()
        server.server_close()
        ok, err = health_dashboard.check(f"{url}/health", timeout=1)
        self.assertFalse(ok)
        self.assertTrue(err)

    def test_render_item_escapes_html(self):
        item = health_dashboard.render_item({"label": "Pixel", "up": False, "error": "<script>x</script>"})
        self.assertNotIn("<script>", item)
        self.assertIn("&lt;script&gt;", item)


class ClusterMonitorTest(unittest.TestCase):
    def write_config(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(Path(f.name).unlink)
        return f.name

    def test_health_base_strips_only_trailing_v1(self):
        hb = cluster_monitor.health_base_for
        self.assertEqual(hb("http://localhost:8888/v1"), "http://localhost:8888")
        self.assertEqual(hb("http://localhost:8888/v1/"), "http://localhost:8888")
        # Before the fix, str.replace("/v1", "") also mangled hosts starting with "v1".
        self.assertEqual(hb("http://v1node.local:8888/v1"), "http://v1node.local:8888")
        self.assertEqual(hb("http://localhost:8888"), "http://localhost:8888")

    def test_repo_configs_parse(self):
        for name in ("config.yaml", "config-dev-pixel-only.yaml", "config-termux.yaml"):
            eps = cluster_monitor.load_endpoints(str(ROOT / name))
            self.assertTrue(eps, name)
            for ep in eps:
                self.assertFalse(ep["health_base"].endswith("/v1"))

    def test_empty_config_does_not_crash(self):
        self.assertEqual(cluster_monitor.load_endpoints(self.write_config("")), [])

    def test_invalid_yaml_does_not_crash(self):
        self.assertEqual(cluster_monitor.load_endpoints(self.write_config("model_list: [\n")), [])

    def test_entry_without_params_is_skipped(self):
        cfg = self.write_config("model_list:\n  - model_name: x\n  - model_name: y\n    litellm_params: {api_base: 'http://h:1/v1'}\n")
        eps = cluster_monitor.load_endpoints(cfg)
        self.assertEqual([e["health_base"] for e in eps], ["http://h:1"])

    def test_check_node_up(self):
        server, url = serve(OkHandler)
        try:
            node = cluster_monitor.check_node(url, "m")
            self.assertEqual(node["status"], "up")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
