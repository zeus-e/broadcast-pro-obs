#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests unitaires de sécurité (liste blanche statique, anti-DNS-rebinding, uploads, XSS, RBAC)."""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import serveur


def _raw_http(host: str, port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None, follow_redirect: bool = False):
    conn = http.client.HTTPConnection(host, port, timeout=3)
    try:
        conn.request(method, path, body=body, headers=dict(headers or {}))
        resp = conn.getresponse()
        data = resp.read()
        hdrs = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, hdrs, data
    finally:
        conn.close()


class TestSecurityHardening(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        self._orig_cfg = serveur.CONFIG_FILE
        self._orig_state = serveur.STATE_FILE
        self._orig_logos = serveur.LOGOS_DIR
        self._orig_fonts_dir = serveur.FONTS_DIR
        self._orig_fonts_idx = serveur.FONTS_IDX
        serveur.CONFIG_FILE = tmp_path / "config_regie.json"
        serveur.STATE_FILE = tmp_path / "state_regie.json"
        serveur.LOGOS_DIR = tmp_path / "logos"
        serveur.FONTS_DIR = tmp_path / "fonts"
        serveur.FONTS_IDX = serveur.FONTS_DIR / "index.json"
        serveur.WIFI_MANAGER.disable(persist=False)
        serveur.TABLET_TOKEN = ""
        serveur.WIFI_MANAGER._selected_ip = ""
        serveur.WIFI_MANAGER._error = ""

        self._media_dir = tmp_path / "medias"
        self._media_dir.mkdir(parents=True, exist_ok=True)
        (self._media_dir / "note.txt").write_text("secret", encoding="utf-8")
        (self._media_dir / "bg.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

    def tearDown(self):
        try:
            serveur.WIFI_MANAGER.disable(persist=False)
        finally:
            serveur.CONFIG_FILE = self._orig_cfg
            serveur.STATE_FILE = self._orig_state
            serveur.LOGOS_DIR = self._orig_logos
            serveur.FONTS_DIR = self._orig_fonts_dir
            serveur.FONTS_IDX = self._orig_fonts_idx
            serveur.TABLET_TOKEN = ""
            self._tmp.cleanup()

    def _start_srv(self):
        srv = serveur.start_server(port=0, tablet=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def test_static_whitelist_and_security_headers(self):
        srv = self._start_srv()
        port = srv.server_port

        status, hdrs, _ = _raw_http("127.0.0.1", port, "GET", "/dock.html")
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "SAMEORIGIN")
        self.assertEqual(hdrs.get("referrer-policy"), "no-referrer")

        status, hdrs, _ = _raw_http("127.0.0.1", port, "GET", "/")
        self.assertEqual(status, 302)
        self.assertEqual(hdrs.get("location"), "/dock.html")

        for allowed in ("/dock/core.js", "/bibles/index.json"):
            st, _, _ = _raw_http("127.0.0.1", port, "GET", allowed)
            self.assertEqual(st, 200, f"{allowed} should be allowed")

        for blocked in (
            "/serveur.py",
            "/config_regie.json",
            "/data/state_regie.json",
            "/.git/config",
            "/dock/",
            "/..%2fserveur.py",
        ):
            st, _, _ = _raw_http("127.0.0.1", port, "GET", blocked)
            self.assertEqual(st, 403, f"{blocked} must be blocked with 403")

    def test_dns_rebinding_host_and_origin_validation(self):
        real_ips = serveur.list_lan_ips()
        bind_ip = real_ips[0] if real_ips else "127.0.0.2"
        patcher = mock.patch("serveur.list_lan_ips", return_value=[bind_ip]) if not real_ips else None
        if patcher:
            patcher.start()
            self.addCleanup(patcher.stop)

        srv = self._start_srv()
        port = srv.server_port
        _raw_http(
            "127.0.0.1", port, "POST", "/api/wifi-share",
            body=b'{"action":"enable"}',
            headers={"Content-Type": "application/json"},
        )

        st, _, _ = _raw_http("127.0.0.1", port, "GET", "/dock.html", headers={"Host": f"evil.example:{port}"})
        self.assertEqual(st, 403)

        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/cmd",
            body=b'{}',
            headers={
                "Host": f"127.0.0.1:{port}",
                "Origin": f"http://evil.example:{port}",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(st, 403)

    def test_logo_upload_rejects_svg_and_allows_png(self):
        srv = self._start_srv()
        port = srv.server_port

        svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>'
        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/logo/fow",
            body=svg,
            headers={"Content-Type": "image/svg+xml"},
        )
        self.assertEqual(st, 400)

        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/logo/fow",
            body=png,
            headers={"Content-Type": "image/png"},
        )
        self.assertEqual(st, 200)

        st, hdrs, body = _raw_http("127.0.0.1", port, "GET", "/api/logo/fow")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("content-type"), "image/png")
        self.assertEqual(body, png)

        serveur.LOGOS_DIR.mkdir(parents=True, exist_ok=True)
        (serveur.LOGOS_DIR / "legacy_svg").write_bytes(svg)
        st, hdrs, _ = _raw_http("127.0.0.1", port, "GET", "/api/logo/legacy_svg")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("content-type"), "application/octet-stream")
        self.assertEqual(hdrs.get("content-security-policy"), "sandbox")
        self.assertEqual(hdrs.get("content-disposition"), "attachment")

    def test_negative_content_length_and_propose_schema(self):
        srv = self._start_srv()
        port = srv.server_port

        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/cmd",
            body=b"",
            headers={"Content-Length": "-5", "Content-Type": "application/json"},
        )
        self.assertEqual(st, 400)

        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/propose",
            body=json.dumps({"payload": {"kind": "html", "html": "<script>1</script>"}}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st, 400)

        good = {
            "label": "Jean 3:16",
            "payload": {
                "kind": "verse",
                "ref": "Jean 3:16",
                "versions": [{"abbr": "LSG", "parts": [{"n": "<b>16</b>", "t": "Car Dieu"}]}],
            },
        }
        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/propose",
            body=json.dumps(good).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st, 200)

        overlay_html = (ROOT / "overlay.html").read_text(encoding="utf-8")
        retour_html = (ROOT / "retour.html").read_text(encoding="utf-8")
        self.assertIn("MCCS.esc(pt.n)", overlay_html)
        self.assertIn("MCCS.esc(pt.n)", retour_html)

    def test_serve_media_and_remote_restrictions(self):
        serveur.save_config({"mediaDir": str(self._media_dir)})
        real_ips = serveur.list_lan_ips()
        bind_ip = real_ips[0] if real_ips else "127.0.0.2"
        patcher = mock.patch("serveur.list_lan_ips", return_value=[bind_ip]) if not real_ips else None
        if patcher:
            patcher.start()
            self.addCleanup(patcher.stop)

        srv = self._start_srv()
        port = srv.server_port

        st_txt, _, _ = _raw_http("127.0.0.1", port, "GET", "/media/note.txt")
        self.assertEqual(st_txt, 403)
        st_png, _, _ = _raw_http("127.0.0.1", port, "GET", "/media/bg.png")
        self.assertEqual(st_png, 200)

        _raw_http(
            "127.0.0.1", port, "POST", "/api/wifi-share",
            body=b'{"action":"enable"}',
            headers={"Content-Type": "application/json"},
        )
        for ep in ("/api/media", "/api/licence", "/api/output-status", "/api/yt-status"):
            st, _, _ = _raw_http(bind_ip, port, "GET", ep)
            self.assertEqual(st, 403, f"Remote client must be blocked on {ep}")

    def test_font_upload_rejects_bad_file_and_allows_ttf(self):
        srv = self._start_srv()
        port = srv.server_port

        st, _, _ = _raw_http(
            "127.0.0.1", port, "POST", "/api/font",
            body=b"<script>alert(1)</script>",
            headers={"X-Filename": "evil.ttf"},
        )
        self.assertEqual(st, 400)

        ttf = b"\x00\x01\x00\x00\x00\x0f\x00\x80\x00\x03\x00\x70"
        st, _, data = _raw_http(
            "127.0.0.1", port, "POST", "/api/font",
            body=ttf,
            headers={"X-Filename": "CalliDemo.ttf"},
        )
        self.assertEqual(st, 200)
        res = json.loads(data.decode("utf-8"))
        self.assertTrue(res["ok"])
        f_url = res["font"]["url"]

        st2, hdrs, raw2 = _raw_http("127.0.0.1", port, "GET", f_url)
        self.assertEqual(st2, 200)
        self.assertEqual(hdrs.get("content-type"), "font/ttf")
        self.assertEqual(raw2, ttf)


if __name__ == "__main__":
    unittest.main()
