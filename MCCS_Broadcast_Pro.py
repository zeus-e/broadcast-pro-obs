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
            win.destroy()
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
