# -*- coding: utf-8 -*-
"""
tests/test_intercom.py — Tests Intercom Wi-Fi (comptes permanents, messages RAM éphémères,
confidentialité 1-à-1, sécurité PIN) & personnalisation Programme.
"""

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import intercom
import serveur


class IntercomManagerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir_file = Path(self._tmp.name) / "intercom_directory.json"
        self.mgr = intercom.IntercomManager(self.dir_file)

    def tearDown(self):
        self.mgr.close_all()
        self._tmp.cleanup()

    def test_accounts_persist_while_messages_wipe_on_restart(self):
        a = self.mgr.add_member("Modérateur Paul", "chaire", "123456")
        b = self.mgr.add_member("Chantre Sarah", "chantre", "654321")
        g = self.mgr.add_group("Groupe Louange", "🎵", [a["member"]["id"], b["member"]["id"]])

        # Le PIN en clair ne doit jamais figurer sur disque ni dans public_directory
        raw_disk = self.dir_file.read_text(encoding="utf-8")
        self.assertNotIn("123456", raw_disk)
        self.assertNotIn("654321", raw_disk)
        disk_data = json.loads(raw_disk)
        paul_disk = next(m for m in disk_data["members"] if m["name"] == "Modérateur Paul")
        self.assertEqual(paul_disk["pinAlg"], "scrypt")
        pub = self.mgr.public_directory()
        self.assertNotIn("pinHash", json.dumps(pub))

        # Rejet PIN trop court (< 6 chiffres)
        with self.assertRaises(ValueError):
            self.mgr.add_member("Test Court", "sono", "1234")

        # Envoi de messages en RAM
        self.mgr.send_message(a["member"]["id"], "group", g["id"], "Prêt sur l'estrade !")
        self.mgr.send_message(a["member"]["id"], "dm", b["member"]["id"], "Salut Sarah, micro OK ?")
        st_before = self.mgr.get_state_for(a["member"]["id"])
        self.assertEqual(len(st_before["rooms"][g["id"]]), 1)

        # Redémarrage simulé (nouvelle instance sur le même fichier disque)
        self.mgr.close_all()
        mgr2 = intercom.IntercomManager(self.dir_file)
        try:
            st_after = mgr2.get_state_for(a["member"]["id"])
            self.assertEqual(len(st_after["rooms"]), 0)  # Messages 100 % vidés !
            names = {m["name"] for m in st_after["members"]}
            self.assertIn("Modérateur Paul", names)
            self.assertIn("Chantre Sarah", names)
            self.assertIn("Groupe Louange", {gr["name"] for gr in st_after["groups"]})
        finally:
            mgr2.close_all()

    def test_private_dm_and_group_isolation(self):
        a = self.mgr.add_member("Modérateur A", "chaire", "111111")["member"]
        b = self.mgr.add_member("Sono B", "sono", "222222")["member"]
        c = self.mgr.add_member("Caméra C", "camera", "333333")["member"]
        priv_g = self.mgr.add_group("Chaire & Sono", "🎚", [a["id"], b["id"]])

        self.mgr.send_message(a["id"], "dm", b["id"], "Message strictement privé A->B")
        self.mgr.send_message(a["id"], "group", priv_g["id"], "Ajuste le gain micro")

        st_c = self.mgr.get_state_for(c["id"])
        self.assertEqual(st_c["rooms"], {})
        self.assertNotIn(priv_g["id"], {g["id"] for g in st_c["groups"]})
        with self.assertRaises(PermissionError):
            self.mgr.send_message(c["id"], "group", priv_g["id"], "Intrus")

    def test_login_rate_limit_and_session_expiry(self):
        m = self.mgr.add_member("Pianiste Marc", "musicien", "654123")["member"]
        other = self.mgr.add_member("Chantre Luc", "chantre", "112233")["member"]
        with self.assertRaises(ValueError):
            self.mgr.login("regie", "654123", "192.168.1.49")

        # Constat #1 : réussir un login sur un autre compte ne réinitialise PAS le compteur (ip, member_id)
        for _ in range(5):
            with self.assertRaises(ValueError):
                self.mgr.login(m["id"], "000000", "192.168.1.50")
            ok_other = self.mgr.login(other["id"], "112233", "192.168.1.50")
            self.assertTrue(ok_other["token"])
        with self.assertRaises(PermissionError):
            self.mgr.login(m["id"], "654123", "192.168.1.50")

        res = self.mgr.login(m["id"], "654123", "192.168.1.51")
        self.assertTrue(res["token"])
        self.assertEqual(res["member"]["id"], m["id"])

        # Constat #8 : expiration de session au-delà de SESSION_TTL_S
        self.assertIsNotNone(self.mgr.resolve_session(res["token"]))
        with self.mgr._lock:
            self.mgr._sessions[res["token"]]["createdAt"] -= intercom.SESSION_TTL_S + 60
        self.assertIsNone(self.mgr.resolve_session(res["token"]))


class IntercomHttpAndProgrammeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_ic = serveur.INTERCOM
        self._orig_vt = serveur.VIEW_TOKEN
        self._orig_tt = serveur.TABLET_TOKEN
        self._orig_tm = serveur.TABLET_MODE
        serveur.INTERCOM = intercom.IntercomManager(Path(self._tmp.name) / "ic.json")
        serveur.VIEW_TOKEN = "test_view_tok_1234"
        serveur.TABLET_TOKEN = "test_tablet_tok_5678"
        serveur.TABLET_MODE = True
        serveur.PROPOSE_RATE.clear()
        self.srv = serveur.Server(("127.0.0.1", 0), serveur.Handler)
        self.port = self.srv.server_port
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        try:
            serveur.INTERCOM.close_all()
            self.srv.shutdown()
            self.srv.server_close()
        finally:
            serveur.INTERCOM = self._orig_ic
            serveur.VIEW_TOKEN = self._orig_vt
            serveur.TABLET_TOKEN = self._orig_tt
            serveur.TABLET_MODE = self._orig_tm
            serveur.PROPOSE_RATE.clear()
            self._tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            hdrs = dict(headers or {})
            raw = None
            if body is not None:
                raw = json.dumps(body).encode("utf-8")
                hdrs["Content-Type"] = "application/json"
            conn.request(method, path, body=raw, headers=hdrs)
            r = conn.getresponse()
            hdr_map = {k.lower(): v for k, v in r.getheaders()}
            raw_resp = r.read().decode("utf-8", errors="replace")
            data = json.loads(raw_resp) if raw_resp.strip().startswith("{") else {"raw": raw_resp}
            return r.status, data, hdr_map
        finally:
            conn.close()

    def test_http_auth_flow_and_remote_admin_blocked(self):
        # Poste régie local crée un membre (PIN 6 chiffres)
        st, adm, _ = self._req("POST", "/api/intercom/admin", {"action": "add_member", "name": "Chaire Jean", "role": "chaire", "pin": "246810"})
        self.assertEqual(st, 200)
        mid = adm["member"]["id"]

        # Un client Wi-Fi distant ne peut pas accéder à /api/intercom/admin, ni aux routes lecture/login sans X-View-Token
        with mock.patch.object(serveur.Handler, "_is_local_client", return_value=False):
            st403, _, _ = self._req("POST", "/api/intercom/admin", {"action": "clear_messages"})
            self.assertEqual(st403, 403)
            st401_dir, _, _ = self._req("GET", "/api/intercom/directory")
            self.assertEqual(st401_dir, 401)
            st401, _, _ = self._req("GET", "/api/intercom/state")
            self.assertEqual(st401, 401)
            st401_login, _, _ = self._req("POST", "/api/intercom/login", {"memberId": mid, "pin": "246810"})
            self.assertEqual(st401_login, 401)

            vh = {"X-View-Token": "test_view_tok_1234"}
            st200_dir, _, _ = self._req("GET", "/api/intercom/directory", headers=vh)
            self.assertEqual(st200_dir, 200)
            st401b, _, _ = self._req("POST", "/api/intercom/login", {"memberId": mid, "pin": "999999"}, headers=vh)
            self.assertEqual(st401b, 401)

            st200, login, hdrs = self._req("POST", "/api/intercom/login", {"memberId": mid, "pin": "246810"}, headers=vh)
            self.assertEqual(st200, 200)
            tok = login["token"]
            cookie_hdr = hdrs.get("set-cookie", "")
            self.assertIn("mccs_ic=", cookie_hdr)
            self.assertIn("HttpOnly", cookie_hdr)
            self.assertIn("SameSite=Strict", cookie_hdr)

            # Constat #3 : ?token= dans l'URL de SSE est rejeté ; cookie HttpOnly fonctionne
            st_qs, _, _ = self._req("GET", f"/api/intercom/events?token={tok}", headers=vh)
            self.assertEqual(st_qs, 401)
            conn_sse = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
            try:
                conn_sse.request("GET", "/api/intercom/events", headers={"Cookie": f"mccs_ic={tok}"})
                r_sse = conn_sse.getresponse()
                self.assertEqual(r_sse.status, 200)
                self.assertIn("text/event-stream", r_sse.getheader("Content-Type", ""))
            finally:
                conn_sse.close()

            st_send, sent, _ = self._req(
                "POST",
                "/api/intercom/send",
                {"roomType": "dm", "targetId": "regie", "text": "Je suis prêt !", "urgent": True},
                headers={"X-Intercom-Token": tok},
            )
            self.assertEqual(st_send, 200)
            self.assertTrue(sent["message"]["urgent"])

        # La régie locale voit bien le message reçu de la chaire
        st_loc, st_data, _ = self._req("GET", "/api/intercom/state")
        self.assertEqual(st_loc, 200)
        dm_key = intercom.dm_room_id("regie", mid)
        self.assertEqual(st_data["rooms"][dm_key][0]["text"], "Je suis prêt !")

    def test_programme_design_and_dock_markup(self):
        prog = (ROOT / "programme.html").read_text(encoding="utf-8")
        dock = (ROOT / "dock.html").read_text(encoding="utf-8")
        ic_html = (ROOT / "intercom.html").read_text(encoding="utf-8")
        self.assertIn("bodyFlow", prog)
        self.assertIn("layout-modern", prog)
        self.assertIn("layout-minimal", prog)
        self.assertIn('id="pgLayout"', dock)
        self.assertIn('id="pane8"', dock)
        self.assertIn('data-wt="chaire"', dock)
        self.assertIn("Mode Chaire", ic_html)


if __name__ == "__main__":
    unittest.main()
