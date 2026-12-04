#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCCS_Broadcast_Pro.py — Application bureau Windows autonome (WebView2 + System Tray + serveur local).
Sert OBS Studio en arrière-plan (127.0.0.1:8800) sans fenêtre de terminal, et offre une fenêtre
de régie native où le microphone, les Bibles .bib, les médias et les licences fonctionnent hors ligne.
"""
import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

from PIL import Image
import pystray
import webview

import licence
import serveur

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
EXE_DIR, DATA_DIR = licence.resolve_dirs()
ICON_PATH = ROOT / "icone_mccs.ico"


def main():
    ap = argparse.ArgumentParser(description="MCCS Broadcast Pro — Logiciel de régie OBS")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--tablette", action="store_true", help="Active le mode Wi-Fi local sécurisé pour tablette de salle")
    args = ap.parse_args()

    url = f"http://localhost:{args.port}/dock.html"
    srv = None
    try:
        srv = serveur.start_server(args.port, tablet=args.tablette)
    except OSError:
        # Vérifie si le port est déjà utilisé par MCCS Broadcast Pro ou par un autre programme
        import json, time, urllib.request
        is_ours = False
        need_switch = False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{args.port}/api/licence", timeout=1.5) as resp:
                info = json.loads(resp.read().decode("utf-8"))
                is_ours = info.get("app") == "MCCS_BROADCAST_PRO"
            if is_ours and args.tablette:
                with urllib.request.urlopen(f"http://127.0.0.1:{args.port}/api/session", timeout=1.5) as resp:
                    sess = json.loads(resp.read().decode("utf-8"))
                    need_switch = not bool(sess.get("tabletMode"))
        except Exception:
            pass
        if is_ours and need_switch:
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{args.port}/api/shutdown", data=b"{}", method="POST")
                urllib.request.urlopen(req, timeout=2.0)
                time.sleep(0.5)
                srv = serveur.start_server(args.port, tablet=True)
            except Exception:
                is_ours = False
        elif is_ours:
            webbrowser.open(url)
            return
        if srv is None:
            # Autre programme sur ce port : on bascule sur un port libre (8801..8810)
            for cand in range(args.port + 1, args.port + 11):
                try:
                    srv = serveur.start_server(cand, tablet=args.tablette)
                    args.port = cand
                    url = f"http://localhost:{cand}/dock.html"
                    break
                except OSError:
                    continue
            if srv is None:
                raise SystemExit(f"Aucun port disponible autour de {args.port}.")

    threading.Thread(target=srv.serve_forever, daemon=True).start()

    cache_dir = DATA_DIR / "webview_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    quitting = {"flag": False}
    win = webview.create_window(
        "MCCS Broadcast Pro — Régie Culte & OBS",
        url,
        width=1080,
        height=760,
        min_size=(380, 620),
        background_color="#14161B",
    )

    def on_closing():
        if quitting["flag"]:
            return True
        win.hide()
        return False  # réduit dans la barre des tâches sans couper OBS

    win.events.closing += on_closing

    def pick_folder_ui(initial=""):
        try:
            res = win.create_file_dialog(webview.FileDialog.FOLDER, directory=initial or "")
            if isinstance(res, (list, tuple)) and res:
                return str(res[0])
            return str(res) if res else ""
        except Exception:
            return ""

    serveur.FOLDER_PICKER = pick_folder_ui

    out_state = {"win": None, "lock": threading.Lock(), "bg": "black", "screenIdx": 1, "fullscreen": True}

    def list_screens():
        try:
            sc = list(webview.screens or [])
        except Exception:
            sc = []
        return [
            {
                "idx": i,
                "label": f"Écran {i + 1} — {s.width}×{s.height}" + (" (Principal)" if i == 0 else " (Secondaire / Projecteur)"),
                "width": int(s.width),
                "height": int(s.height),
            }
            for i, s in enumerate(sc)
        ]

    def open_output_win(params=None):
        p = params or {}
        bg = p.get("bg") if p.get("bg") in ("black", "green", "blue", "theme") else out_state["bg"]
        out_state["bg"] = bg
        try:
            sc_list = list(webview.screens or [])
        except Exception:
            sc_list = []
        req_idx = int(p.get("screenIdx") if p.get("screenIdx") is not None else out_state["screenIdx"])
        idx = min(max(0, req_idx), max(0, len(sc_list) - 1)) if sc_list else 0
        out_state["screenIdx"] = idx
        want_full = bool(p.get("fullscreen", out_state["fullscreen"]))
        out_state["fullscreen"] = want_full
        # Sur PC mono-écran, évite de recouvrir toute la régie au premier clic : fenêtre 960×540 déplaçable
        eff_full = want_full and (len(sc_list) > 1 or idx > 0)
        bg_hex = {"black": "#000000", "green": "#00B140", "blue": "#0047BB", "theme": "#141A5E"}.get(bg, "#000000")
        out_url = f"http://127.0.0.1:{args.port}/overlay.html?target=live&out=1&fit=1&outBg={bg}"

        with out_state["lock"]:
            old = out_state["win"]
            if old is not None:
                try:
                    old.destroy()
                except Exception:
                    pass
                out_state["win"] = None

            target_screen = sc_list[idx] if sc_list else None
            ow_w = target_screen.width if (target_screen and eff_full) else 960
            ow_h = target_screen.height if (target_screen and eff_full) else 540
            ow = webview.create_window(
                "MCCS Broadcast Pro — Sortie Écran / Projecteur",
                out_url,
                width=ow_w,
                height=ow_h,
                screen=target_screen,
                fullscreen=eff_full,
                frameless=eff_full,
                resizable=True,
                on_top=eff_full,
                background_color=bg_hex,
            )

            def on_out_closed():
                with out_state["lock"]:
                    if out_state["win"] is ow:
                        out_state["win"] = None
                try:
                    serveur.broadcast_sse({"t": "outputStatus", "payload": {"open": False}})
                except Exception:
                    pass

            if ow is not None:
                ow.events.closed += on_out_closed
                out_state["win"] = ow

    def close_output_win():
        with out_state["lock"]:
            ow = out_state["win"]
            out_state["win"] = None
        if ow is not None:
            try:
                ow.destroy()
            except Exception:
                pass

    def output_controller(action, params=None):
        p = params or {}
        if action in ("open", "config") and "bg" in p:
            out_state["bg"] = p["bg"]
        if "screenIdx" in p and isinstance(p["screenIdx"], int):
            out_state["screenIdx"] = max(0, p["screenIdx"])
        if "fullscreen" in p:
            out_state["fullscreen"] = bool(p["fullscreen"])
        if action == "open":
            open_output_win(p)
        elif action == "close":
            close_output_win()
        elif action == "toggle":
            if out_state["win"] is not None:
                close_output_win()
            else:
                open_output_win(p)
        elif action == "config" and out_state["win"] is not None and ("screenIdx" in p or "fullscreen" in p):
            # Re-ouvre sur le bon moniteur uniquement si géométrie/écran modifié pendant l'affichage
            pass
        return {
            "supported": True,
            "open": out_state["win"] is not None,
            "screens": list_screens(),
            "screenIdx": out_state["screenIdx"],
            "fullscreen": out_state["fullscreen"],
            "bg": out_state["bg"],
        }

    serveur.OUTPUT_CONTROLLER = output_controller

    def toggle_output_tray(icon=None, item=None):
        cfg = serveur.load_config()
        res = output_controller("toggle", {
            "bg": cfg.get("outputBg") or "black",
            "screenIdx": cfg.get("outputScreen") if cfg.get("outputScreen") is not None else 1,
            "fullscreen": bool(cfg.get("outputFullscreen", True)),
        })
        try:
            serveur.broadcast_sse({"t": "outputStatus", "payload": res})
        except Exception:
            pass

    def show_win(icon=None, item=None):
        win.show()
        try:
            win.restore()
        except Exception:
            pass

    def open_browser(icon=None, item=None):
        webbrowser.open(url)

    def quit_app(icon=None, item=None):
        quitting["flag"] = True
        try:
            icon.stop()
        except Exception:
            pass
        try:
            close_output_win()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass
        try:
            serveur.WIFI_MANAGER.disable(persist=False)
        except Exception:
            pass
        try:
            serveur.YT_LIVE.disconnect()
        except Exception:
            pass
        try:
            serveur.INTERCOM.close_all()
        except Exception:
            pass
        try:
            srv.shutdown()
        except Exception:
            pass
        os._exit(0)

    ico_img = Image.open(ICON_PATH) if ICON_PATH.exists() else Image.new("RGB", (64, 64), "#141A5E")
    tray = pystray.Icon(
        "MCCS_Broadcast_Pro",
        ico_img,
        "MCCS Broadcast Pro (port " + str(args.port) + ")",
        menu=pystray.Menu(
            pystray.MenuItem("Ouvrir la régie", show_win, default=True),
            pystray.MenuItem("Ouvrir dans le navigateur", open_browser),
            pystray.MenuItem("Sortie Écran 2 / Vidéoprojecteur", toggle_output_tray),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter (coupe le serveur OBS)", quit_app),
        ),
    )
    threading.Thread(target=tray.run, daemon=True).start()

    webview.start(
        gui="edgechromium",
        private_mode=False,
        storage_path=str(cache_dir),
        icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    )


if __name__ == "__main__":
    main()
