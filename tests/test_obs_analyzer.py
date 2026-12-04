#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests unitaires pour l'analyseur OBS et le modèle intelligent multi-caméras."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generer_scenes_obs as obs_gen


def _sample_collection():
    cam = obs_gen.base_source(
        "Périphérique de capture vidéo 3",
        "dshow_input",
        {"video_device_id": "USB_CAM_123", "res_type": 0},
    )
    ndi = obs_gen.base_source(
        "Source NDI",
        "ndi_source",
        {"ndi_source_name": "ATEM-PC (STUDIO)"},
    )
    mic = obs_gen.base_source(
        "Capture audio (entrée) 3",
        "wasapi_input_capture",
        {"device_id": "MIC_MAIN_456"},
    )
    nav = obs_gen.browser_source("Navigateur web", "http://localhost:8800/overlay.html")
    sc_atem = obs_gen.scene_source("Atem", [(cam, True), (ndi, True), (mic, True), (nav, True)])
    sc_ado = obs_gen.scene_source("ADO", [(mic, True)])
    return {
        "name": "Sans nom",
        "sources": [cam, ndi, mic, nav, sc_atem, sc_ado],
        "scene_order": [{"name": "Atem"}, {"name": "ADO"}],
    }


class TestObsAnalyzer(unittest.TestCase):
    def test_inventory_detects_ndi_cam_audio_and_missing_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Sans_nom.json"
            p.write_text(json.dumps(_sample_collection()), encoding="utf-8")
            inv = obs_gen.inventory(p)
            self.assertEqual([n for n, _ in inv["cameras"]], ["Périphérique de capture vidéo 3"])
            self.assertEqual([n for n, _ in inv["ndi"]], ["Source NDI"])
            self.assertEqual([n for n, _ in inv["audio"]], ["Capture audio (entrée) 3"])
            self.assertEqual(inv["missing_overlay_scenes"], ["ADO"])

    def test_analyze_workspace_reads_global_ini_and_proposes_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "obs-studio"
            sdir = root / "basic" / "scenes"
            sdir.mkdir(parents=True)
            (root / "global.ini").write_text("[Basic]\nSceneCollection=Sans nom\n", encoding="utf-8")
            (sdir / "Sans_nom.json").write_text(json.dumps(_sample_collection()), encoding="utf-8")

            report = obs_gen.analyze_obs_workspace(sdir)
            self.assertTrue(report["exists"])
            self.assertEqual(report["activeCollection"], "Sans nom")
            self.assertEqual(len(report["detectedVideos"]), 2)
            self.assertEqual(report["detectedAudio"][0]["name"], "Capture audio (entrée) 3")
            self.assertEqual(report["primaryCollection"]["missingOverlay"], ["ADO"])
            self.assertEqual(report["videoToScene"]["Périphérique de capture vidéo 3"], "Atem")
            self.assertEqual(report["videoToScene"]["Source NDI"], "Atem")
            prop_ids = [p["id"] for p in report["proposals"]]
            self.assertIn("copy", prop_ids)
            self.assertIn("smart", prop_ids)

    def test_smart_template_clones_real_cameras_and_ndi(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Sans_nom.json"
            p.write_text(json.dumps(_sample_collection()), encoding="utf-8")
            tpl = obs_gen.build_template("http://localhost:8800", "MCCS", source_collections=[p])
            names = [s["name"] for s in tpl["sources"]]
            self.assertIn("Périphérique de capture vidéo 3", names)
            self.assertIn("Source NDI", names)
            self.assertIn("Capture audio (entrée) 3", names)
            cam_src = next(s for s in tpl["sources"] if s["name"] == "Périphérique de capture vidéo 3")
            self.assertEqual(cam_src["settings"]["video_device_id"], "USB_CAM_123")
            self.assertTrue(any(o["name"].startswith("Caméra 2 (Source NDI)") for o in tpl["scene_order"]))

    def test_safe_install_replaces_only_mccs_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp) / "src"
            dest_dir = Path(tmp) / "dest"
            src_dir.mkdir()
            dest_dir.mkdir()
            mccs_file = src_dir / "Sans_nom_MCCS_copie.json"
            mccs_file.write_text('{"v": 2}', encoding="utf-8")
            (dest_dir / "Sans_nom_MCCS_copie.json").write_text('{"v": 1}', encoding="utf-8")
            user_file = src_dir / "Original.json"
            user_file.write_text('{"orig": 2}', encoding="utf-8")
            (dest_dir / "Original.json").write_text('{"orig": 1}', encoding="utf-8")

            installed = obs_gen.safe_install([mccs_file, user_file], dest_dir, replace_mccs=True)
            self.assertEqual(json.loads((dest_dir / "Sans_nom_MCCS_copie.json").read_text())["v"], 2)
            self.assertEqual(json.loads((dest_dir / "Original.json").read_text())["orig"], 1)
            self.assertTrue((dest_dir / "Original_1.json").exists())
            self.assertEqual(len(installed), 2)

    def test_obs_ws_bridge_multiview_cache_and_disconnected(self):
        import time
        import serveur
        br = serveur.ObsWsBridge()
        off = br.get_multiview()
        self.assertFalse(off["connected"])
        self.assertEqual(off["shots"], {})

        br._state["connected"] = True
        br._state["scene"] = "Atem"
        br._state["scenes"] = ["Atem", "ADO"]
        br._state["videoInputs"] = [{"name": "Source NDI", "kind": "ndi_source"}]
        br._sock = object()
        br._shot_cache["scenes:Atem"] = (time.monotonic(), "data:image/jpeg;base64,AAA")
        br._shot_cache["scenes:ADO"] = (time.monotonic(), "data:image/jpeg;base64,BBB")
        live = br.get_multiview(targets=["Atem", "ADO"], kind="scenes")
        self.assertTrue(live["connected"])
        self.assertEqual(live["scene"], "Atem")
        self.assertEqual(live["shots"]["Atem"], "data:image/jpeg;base64,AAA")
        self.assertEqual(live["shots"]["ADO"], "data:image/jpeg;base64,BBB")

    def test_obs_ws_bridge_multiview_ttl_backoff_and_projector(self):
        import time
        from unittest import mock
        import serveur

        br = serveur.ObsWsBridge()
        br._state["connected"] = True
        br._state["scene"] = "Atem"
        br._state["scenes"] = ["Atem"]
        br._state["videoInputs"] = [{"name": "Cam1", "kind": "dshow_input"}, {"name": "CamOff", "kind": "dshow_input"}]
        br._sock = object()
        now = time.monotonic()
        br._shot_cache["inputs:Cam1"] = (now, "data:image/jpeg;base64,FRESH")
        br._shot_cache["inputs:CamOff"] = (now - 10.0, "data:image/jpeg;base64,STALE")
        br._shot_fail_until["inputs:CamOff"] = now + 3.0

        with mock.patch.object(br, "request_id", return_value="") as req_id_mock:
            res = br.get_multiview(targets=["Cam1", "CamOff"], width=280, kind="inputs", quality=48, max_age=0.14)
        self.assertEqual(res["shots"]["Cam1"], "data:image/jpeg;base64,FRESH")
        self.assertEqual(res["shots"]["CamOff"], "data:image/jpeg;base64,STALE")
        req_id_mock.assert_not_called()

        with mock.patch.object(br, "request", return_value=True) as req_mock:
            ok = br.open_projector()
        self.assertTrue(ok)
        req_mock.assert_called_once_with(
            "OpenVideoMixProjector",
            {"videoMixType": "OBS_WEBSOCKET_VIDEO_MIX_TYPE_MULTIVIEW", "monitorIndex": -1},
        )

        dock_html = (ROOT / "dock.html").read_text(encoding="utf-8")
        mv_html = (ROOT / "multiview.html").read_text(encoding="utf-8")
        self.assertIn('id="btnMvObsNative"', dock_html)
        self.assertIn('value="180"', dock_html)
        self.assertIn('id="spGender"', dock_html)
        self.assertIn("MISSIONNAIRE INTERNATIONALE", dock_html)
        self.assertIn('id="btnObsNative"', mv_html)
        self.assertIn('value="180"', mv_html)

        overlay_html = (ROOT / "overlay.html").read_text(encoding="utf-8")
        speakers_js = (ROOT / "dock" / "speakers.js").read_text(encoding="utf-8")
        common_js = (ROOT / "common.js").read_text(encoding="utf-8")
        self.assertIn("masked-by-lower", overlay_html)
        self.assertIn("syncLowerLayerMask", overlay_html)
        self.assertIn("Missionnaire International", speakers_js)
        self.assertIn("Missionnaire Internationale", speakers_js)
        self.assertIn("accordRole", speakers_js)
        self.assertIn("lower-glass", overlay_html)
        self.assertIn("lower-minimal", overlay_html)
        self.assertIn('id="btnImportFont"', dock_html)
        self.assertIn('id="thFreeMain"', dock_html)
        self.assertIn('id="btnSpellSong"', dock_html)
        self.assertIn("calligraphy", common_js)
        self.assertIn("spellcheckFr", common_js)

    def test_obs_browser_sources_enable_reroute_audio_and_dock_mutes_preview(self):
        tpl = obs_gen.build_template("http://localhost:8800", "MCCS")
        ov = next(s for s in tpl["sources"] if s["name"] == "Overlay - Bandeaux + Chants")
        self.assertTrue(ov["settings"]["reroute_audio"])
        dock_html = (ROOT / "dock.html").read_text(encoding="utf-8")
        self.assertIn("overlay.html?target=live&bg=1&mute=1", dock_html)
        ov_html = (ROOT / "overlay.html").read_text(encoding="utf-8")
        self.assertIn("FORCE_MUTE", ov_html)
        self.assertIn("Ministère Chrétien du Combat Spirituel", dock_html)
        self.assertIn("Betsaleel_lna", dock_html)
        self.assertIn("Adonnayndalago@gmail.com", dock_html)
        self.assertIn('id="obStep1"', dock_html)
        self.assertIn('id="obStep2"', dock_html)
        self.assertIn('id="obNext"', dock_html)
        self.assertIn('id="obColBg"', dock_html)
        self.assertIn('id="obHexBg"', dock_html)
        self.assertIn('id="obLogoPickers"', dock_html)
        self.assertIn('id="tplQuickSel"', dock_html)
        self.assertIn('id="tplStarterSel"', dock_html)
        self.assertIn('id="btnSiteRename"', dock_html)
        self.assertIn('id="obBibV1"', dock_html)
        self.assertIn('id="obDonUrl"', dock_html)
        self.assertIn('id="obCornerOn"', dock_html)
        self.assertIn('id="obSaveAsTpl"', dock_html)
        self.assertNotIn('<div class="card pro-only">\n      <div class="row"><select id="siteSel"', dock_html)
        self.assertNotIn("SIÈGE DE GRENOBLE", dock_html)

        common_js = (ROOT / "common.js").read_text(encoding="utf-8")
        self.assertIn("TEMPLATE_STARTERS", common_js)
        self.assertIn("'activeSite'", common_js)

        import build_release
        self.assertNotIn("05_Culte_Action_de_Grace_2026", build_release.GENERIC_VISUELS)


if __name__ == "__main__":
    unittest.main()
