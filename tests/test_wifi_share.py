#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests unitaires pour le Hub Partage Wi-Fi (tablette et écrans réseau sans redémarrage OBS)."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import serveur


def _req(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw)
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        code = err.code
        err.close()
        try:
            return code, json.loads(raw)
        except Exception:
            return code, raw


class TestWifiShareManager(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        self._orig_cfg = serveur.CONFIG_FILE
        self._orig_state = serveur.STATE_FILE
        serveur.CONFIG_FILE = tmp_path / "config_regie.json"
        serveur.STATE_FILE = tmp_path / "state_regie.json"
        serveur.WIFI_MANAGER.disable(persist=False)
        serveur.TABLET_TOKEN = ""
        serveur.WIFI_MANAGER._selected_ip = ""
        serveur.WIFI_MANAGER._error = ""

    def tearDown(self):
        try:
            serveur.WIFI_MANAGER.disable(persist=False)
        finally:
            serveur.CONFIG_FILE = self._orig_cfg
            serveur.STATE_FILE = self._orig_state
            serveur.TABLET_TOKEN = ""
            self._tmp.cleanup()

    def test_list_lan_ips_excludes_loopback(self):
        ips = serveur.list_lan_ips()
        for ip in ips:
            self.assertFalse(ip.startswith("127."))
            self.assertNotEqual(ip, "0.0.0.0")

    def test_hot_toggle_and_security_roles(self):
        real_ips = serveur.list_lan_ips()
        bind_ip = real_ips[0] if real_ips else "127.0.0.2"
        patcher = mock.patch("serveur.list_lan_ips", return_value=[bind_ip]) if not real_ips else None
        if patcher:
            patcher.start()
            self.addCleanup(patcher.stop)

        srv = serveur.start_server(port=0, tablet=False)
        port = srv.server_port
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        base_loc = f"http://127.0.0.1:{port}"
        code, sess0 = _req(f"{base_loc}/api/session")
        self.assertEqual(code, 200)
        self.assertEqual(sess0["role"], "operator")
        self.assertFalse(sess0["tabletMode"])
        self.assertFalse(sess0["wifi"]["enabled"])

        # Activer à chaud via POST /api/wifi-share
        code, st_on = _req(f"{base_loc}/api/wifi-share", method="POST", body={"action": "enable"})
        self.assertEqual(code, 200)
        self.assertTrue(st_on["ok"])
        self.assertTrue(st_on["enabled"])
        self.assertEqual(st_on["ip"], bind_ip)
        self.assertIn("overlayTheme", st_on["urls"])
        self.assertIn("overlayBlack", st_on["urls"])
        self.assertIn("retour", st_on["urls"])
        self.assertIn("programme", st_on["urls"])
        self.assertIn("tablet", st_on["urls"])
        tok = st_on["urls"]["tablet"].split("#", 1)[1]
        self.assertTrue(len(tok) >= 8)

        # Le serveur local OBS (127.0.0.1) reste actif sans interruption
        code, _ = _req(f"{base_loc}/api/state")
        self.assertEqual(code, 200)

        # Tester l'accès réseau LAN côté distant (si IP routable ou 127.0.0.2)
        if bind_ip != "127.0.0.1":
            base_lan = f"http://{bind_ip}:{port}"
            for ep in ("/api/session", "/api/wifi-share", "/api/state", "/api/events"):
                c401, _ = _req(f"{base_lan}{ep}")
                self.assertEqual(c401, 401, f"Remote unauthenticated GET {ep} must return 401")

            view_tok = st_on["urls"]["overlayTheme"].split("#v=", 1)[1]
            self.assertTrue(len(view_tok) >= 8)
            code, rem_view = _req(f"{base_lan}/api/session", headers={"X-View-Token": view_tok})
            self.assertEqual(code, 200)
            self.assertEqual(rem_view["role"], "readonly")
            self.assertNotIn("tabletUrl", rem_view)
            self.assertNotIn("tablet", rem_view["wifi"].get("urls", {}))
            cfg_no_tok = json.loads(serveur.CONFIG_FILE.read_text(encoding="utf-8"))
            self.assertNotIn("tabletToken", cfg_no_tok)

            # Client distant avec jeton valide -> role tablet, toujours sans fuite urls.tablet sur GET wifi-share
            code, rem_tok = _req(f"{base_lan}/api/session", headers={"X-Tablet-Token": tok})
            self.assertEqual(code, 200)
            self.assertEqual(rem_tok["role"], "tablet")

            # POST /api/wifi-share interdit depuis le réseau Wi-Fi
            code, _ = _req(f"{base_lan}/api/wifi-share", method="POST", body={"action": "disable"})
            self.assertEqual(code, 403)

            # Proposition vers l'aperçu : refusée sans jeton, acceptée avec jeton
            prop_body = {
                "label": "Jean 3:16",
                "payload": {
                    "kind": "verse",
                    "ref": "Jean 3:16",
                    "versions": [{"abbr": "LSG", "parts": [{"n": "16", "t": "Car Dieu a tant aimé le monde."}]}],
                },
            }
            code, _ = _req(f"{base_lan}/api/propose", method="POST", body=prop_body)
            self.assertEqual(code, 403)
            code, res_prop = _req(
                f"{base_lan}/api/propose",
                method="POST",
                body=prop_body,
                headers={"X-Tablet-Token": tok},
            )
            self.assertEqual(code, 200)
            self.assertTrue(res_prop["ok"])

            # Rotation du jeton : ancien jeton rejeté, nouveau accepté
            code, st_rot = _req(f"{base_loc}/api/wifi-share", method="POST", body={"action": "rotate"})
            self.assertEqual(code, 200)
            new_tok = st_rot["urls"]["tablet"].split("#", 1)[1]
            self.assertNotEqual(new_tok, tok)
            code, _ = _req(
                f"{base_lan}/api/propose",
                method="POST",
                body=prop_body,
                headers={"X-Tablet-Token": tok},
            )
            self.assertEqual(code, 403)
            code, res_new = _req(
                f"{base_lan}/api/propose",
                method="POST",
                body=prop_body,
                headers={"X-Tablet-Token": new_tok},
            )
            self.assertEqual(code, 200)
            self.assertTrue(res_new["ok"])

        # Désactivation à chaud : l'accès Wi-Fi est coupé, 127.0.0.1 reste actif
        code, st_off = _req(f"{base_loc}/api/wifi-share", method="POST", body={"action": "disable"})
        self.assertEqual(code, 200)
        self.assertFalse(st_off["enabled"])
        code, _ = _req(f"{base_loc}/api/state")
        self.assertEqual(code, 200)

        cfg = json.loads(serveur.CONFIG_FILE.read_text(encoding="utf-8"))
        self.assertFalse(cfg.get("wifiShare"))

    def test_persistence_restores_on_restart(self):
        real_ips = serveur.list_lan_ips()
        bind_ip = real_ips[0] if real_ips else "127.0.0.2"
        patcher = mock.patch("serveur.list_lan_ips", return_value=[bind_ip]) if not real_ips else None
        if patcher:
            patcher.start()
            self.addCleanup(patcher.stop)

        srv1 = serveur.start_server(port=0, tablet=False)
        p1 = srv1.server_port
        th1 = threading.Thread(target=srv1.serve_forever, daemon=True)
        th1.start()
        _req(f"http://127.0.0.1:{p1}/api/wifi-share", method="POST", body={"action": "enable"})
        serveur.WIFI_MANAGER.disable(persist=False)
        srv1.shutdown()
        srv1.server_close()

        # Rechargement sans --tablette : wifiShare=True restauré automatiquement
        srv2 = serveur.start_server(port=0, tablet=False)
        p2 = srv2.server_port
        th2 = threading.Thread(target=srv2.serve_forever, daemon=True)
        th2.start()
        self.addCleanup(srv2.server_close)
        self.addCleanup(srv2.shutdown)

        code, st2 = _req(f"http://127.0.0.1:{p2}/api/wifi-share")
        self.assertEqual(code, 200)
        self.assertTrue(st2["enabled"])
        self.assertEqual(st2["port"], p2)

    def test_no_lan_interface_returns_clean_error(self):
        with mock.patch("serveur.list_lan_ips", return_value=[]):
            st = serveur.WIFI_MANAGER.enable(persist=False)
            self.assertFalse(st["enabled"])
            self.assertTrue(bool(st["error"]))


if __name__ == "__main__":
    unittest.main()
