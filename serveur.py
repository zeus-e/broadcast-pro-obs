#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
serveur.py — Serveur LOCAL & relais temps réel de MCCS Broadcast Pro (127.0.0.1 uniquement).

Fonctionnalités :
  - Relais SSE (/api/events) + commandes (/api/cmd) : synchronise en direct la fenêtre logiciel
    (WebView2), le dock OBS, overlay.html et programme.html.
  - Persistance partagée sur disque (DATA_DIR/data/state_regie.json, logos/, visuels_custom/).
  - Médiathèque locale configurable avec streaming HTTP Range (206) pour .mp4.
  - Conversion .bib (BibleShow 5) en 1 clic via POST /api/import-bib.
  - Assistant OBS Studio : GET /api/obs-scan et POST /api/obs-install.
  - Vérification & activation de licence hors ligne : GET/POST /api/licence.
"""
import argparse
import base64
import hashlib
import http.cookies
import http.server
import json
import mimetypes
import os
import queue
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
from collections import deque
from pathlib import Path

import licence
import generer_scenes_obs as obs_gen
import intercom
import youtube_live
import youtube_lyrics

try:
    import convert_bibleshow as cb
except Exception:
    cb = None

mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("video/webm", ".webm")
mimetypes.add_type("audio/mp4", ".m4a")
mimetypes.add_type("audio/webm", ".webm")

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
EXE_DIR, DATA_DIR = licence.resolve_dirs()
APP_DATA = DATA_DIR / "data"
LOGOS_DIR = APP_DATA / "logos"
CUSTOM_VIS_DIR = APP_DATA / "visuels_custom"
YT_CACHE_DIR = APP_DATA / "yt_cache"
FONTS_DIR = APP_DATA / "fonts"
FONTS_IDX = FONTS_DIR / "index.json"
CUSTOM_VIS_IDX = CUSTOM_VIS_DIR / "index.json"
STATE_FILE = APP_DATA / "state_regie.json"
CONFIG_FILE = DATA_DIR / "config_regie.json"

MEDIA_EXTS = {
    ".mp4": "video", ".webm": "video", ".mov": "video", ".m4v": "video",
    ".gif": "gif",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
}

MAX_REMOTE_SSE = 24
MAX_REMOTE_SSE_PER_IP = 4
MAX_PROPOSE_PER_MIN = 12
ALLOWED_ROOT_FILES = {
    "dock.html", "overlay.html", "programme.html", "retour.html",
    "multiview.html", "intercom.html", "common.js", "qr.js", "books_i18n.js", "icone_mccs.ico",
}
ALLOWED_STATIC_PREFIXES = ("dock/", "bibles/", "visuels/", "vendor/")
ALLOWED_STATIC_EXTS = {
    ".html", ".css", ".js", ".mjs", ".wasm", ".json", ".onnx", ".txt",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".woff2",
}

STATE_LOCK = threading.Lock()
_STATE_CACHE: dict | None = None
_STATE_CACHE_KEY: tuple | None = None
SSE_LOCK = threading.Lock()
SSE_CLIENTS: list[queue.Queue] = []
SSE_REMOTE: dict[queue.Queue, str] = {}


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        for attempt in range(3):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.005)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _state_file_key() -> tuple:
    if not STATE_FILE.exists():
        return (str(STATE_FILE), None, 0)
    try:
        st = STATE_FILE.stat()
        return (str(STATE_FILE), st.st_mtime_ns, st.st_size)
    except OSError:
        return (str(STATE_FILE), None, 0)


def _detect_image_mime(data: bytes) -> str:
    if not data:
        return ""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return ""


def _detect_font_format(data: bytes) -> tuple[str, str]:
    if not data or len(data) < 4:
        return "", ""
    if data.startswith((b"\x00\x01\x00\x00", b"true")):
        return ".ttf", "font/ttf"
    if data.startswith(b"OTTO"):
        return ".otf", "font/otf"
    if data.startswith(b"wOFF"):
        return ".woff", "font/woff"
    if data.startswith(b"wOF2"):
        return ".woff2", "font/woff2"
    return "", ""


def load_custom_fonts() -> list:
    if FONTS_IDX.exists():
        try:
            items = json.loads(FONTS_IDX.read_text(encoding="utf-8"))
            if isinstance(items, list):
                return items
        except Exception:
            pass
    return []


def save_custom_fonts(items: list):
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    FONTS_IDX.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _sanitize_proposal_payload(payload: dict) -> dict | None:
    if not isinstance(payload, dict):
        return None
    kind = str(payload.get("kind") or "")
    if kind == "verse":
        versions_in = payload.get("versions")
        if not isinstance(versions_in, list) or not versions_in:
            return None
        versions = []
        for v in versions_in[:4]:
            if not isinstance(v, dict):
                continue
            parts_in = v.get("parts")
            if not isinstance(parts_in, list) or not parts_in:
                continue
            parts = []
            for pt in parts_in[:40]:
                if not isinstance(pt, dict):
                    continue
                parts.append({"n": str(pt.get("n") if pt.get("n") is not None else "")[:16], "t": str(pt.get("t") or "")[:1200]})
            if parts:
                versions.append({"abbr": str(v.get("abbr") or "")[:24], "parts": parts})
        if not versions:
            return None
        return {"kind": "verse", "ref": str(payload.get("ref") or "")[:160], "versions": versions}
    if kind == "song":
        lines_in = payload.get("lines")
        if not isinstance(lines_in, list) or not lines_in:
            return None
        lines = [str(x)[:300] for x in lines_in[:24] if x is not None]
        if not lines:
            return None
        return {"kind": "song", "title": str(payload.get("title") or "")[:160], "lines": lines}
    if kind == "lower":
        return {
            "kind": "lower",
            "pill": str(payload.get("pill") or "")[:80],
            "title": str(payload.get("title") or "")[:160],
            "sub": str(payload.get("sub") or "")[:240],
        }
    return None


def load_config():
    cfg = {}
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    if not cfg.get("mediaDir"):
        if (DATA_DIR / "medias").is_dir():
            cfg["mediaDir"] = str(DATA_DIR / "medias")
        elif (EXE_DIR / "medias").is_dir():
            cfg["mediaDir"] = str(EXE_DIR / "medias")
    return cfg


def save_config(cfg):
    _atomic_write_text(CONFIG_FILE, json.dumps(cfg, ensure_ascii=False, indent=2))


def _load_state_dict_locked() -> dict:
    global _STATE_CACHE, _STATE_CACHE_KEY
    key = _state_file_key()
    if _STATE_CACHE is not None and _STATE_CACHE_KEY == key:
        return dict(_STATE_CACHE)
    st = {}
    if STATE_FILE.exists():
        try:
            loaded = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                st = loaded
        except Exception:
            st = {}
    _STATE_CACHE = dict(st)
    _STATE_CACHE_KEY = key
    return st


def load_state():
    with STATE_LOCK:
        st = _load_state_dict_locked()
        logos = [p.name for p in LOGOS_DIR.iterdir() if p.is_file()] if LOGOS_DIR.is_dir() else []
        st["hasLogos"] = logos
        return st


def update_state(patch: dict):
    global _STATE_CACHE, _STATE_CACHE_KEY
    if not isinstance(patch, dict) or not patch:
        return
    with STATE_LOCK:
        APP_DATA.mkdir(parents=True, exist_ok=True)
        st = _load_state_dict_locked()
        for k, v in patch.items():
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
        _atomic_write_text(STATE_FILE, json.dumps(st, ensure_ascii=False))
        _STATE_CACHE = dict(st)
        _STATE_CACHE_KEY = _state_file_key()


def load_custom_visuels() -> list:
    if CUSTOM_VIS_IDX.exists():
        try:
            return json.loads(CUSTOM_VIS_IDX.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_custom_visuels(items: list):
    CUSTOM_VIS_DIR.mkdir(parents=True, exist_ok=True)
    CUSTOM_VIS_IDX.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def broadcast_sse(msg: dict):
    if "_id" not in msg:
        msg = {**msg, "_id": f"srv_{int(time.time() * 1000)}_{os.urandom(3).hex()}"}
    data = f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8")
    rem_dropped = False
    with SSE_LOCK:
        dead = []
        for q in SSE_CLIENTS:
            try:
                q.put_nowait(data)
            except queue.Full:
                dead.append(q)
        for q in dead:
            if q in SSE_CLIENTS:
                SSE_CLIENTS.remove(q)
            if SSE_REMOTE.pop(q, None) is not None:
                rem_dropped = True
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(None)
            except queue.Full:
                pass
    if rem_dropped:
        WIFI_MANAGER._broadcast_status()


def scan_media(media_dir: str):
    root = Path(media_dir) if media_dir else None
    if not root or not root.is_dir():
        return []
    items = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        kind = MEDIA_EXTS.get(p.suffix.lower())
        if not kind:
            continue
        rel = p.relative_to(root).as_posix()
        folder = p.parent.relative_to(root).as_posix()
        items.append({
            "rel": rel, "name": p.stem, "file": p.name,
            "folder": "" if folder == "." else folder,
            "kind": kind, "size": p.stat().st_size,
        })
    items.sort(key=lambda x: (x["folder"].lower(), x["kind"], x["name"].lower()))
    return items


def merged_bible_index():
    by_code = {}
    for base in (ROOT / "bibles", EXE_DIR / "bibles", DATA_DIR / "bibles"):
        idx = base / "index.json"
        if idx.exists():
            try:
                for entry in json.loads(idx.read_text(encoding="utf-8")):
                    fname = entry.get("file") or ""
                    if fname and (base / fname).is_file():
                        by_code[entry["code"]] = entry
            except Exception:
                pass
    order = {k: i for i, k in enumerate(getattr(cb, "KNOWN", {}))} if cb else {}
    res = list(by_code.values())
    res.sort(key=lambda e: order.get(e.get("code", "").upper(), 99))
    return res


def is_obs_running() -> bool:
    if sys.platform.startswith("win"):
        try:
            out = subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq obs64.exe"],
                                          creationflags=0x08000000, text=True, errors="ignore")
            return "obs64.exe" in out.lower()
        except Exception:
            return False
    return False


def obs_scan():
    res = obs_gen.analyze_obs_workspace()
    res["obsRunning"] = is_obs_running()
    return res


def obs_install(mode: str, port: int):
    base_url = f"http://localhost:{port}"
    sdir = obs_gen.scenes_dir()
    sdir.mkdir(parents=True, exist_ok=True)
    work = DATA_DIR / "obs"
    work.mkdir(exist_ok=True)
    user_paths = []
    if sdir.exists():
        for p in sorted(sdir.glob("*.json")):
            if p.is_file() and not obs_gen._is_mccs_file(p):
                user_paths.append(p)
    active_name = obs_gen.active_obs_collection(sdir) if sdir.exists() else ""
    generated = []
    if mode in ("copy", "both") and user_paths:
        for p in user_paths:
            try:
                i = obs_gen.inventory(p)
                if len(i["scenes"]) >= 2:
                    generated.append(obs_gen.make_copy(p, base_url, work))
            except Exception:
                pass
    if mode in ("template", "both") or not generated:
        church = ""
        try:
            org = (load_state().get("programme") or {}).get("orgLines") or []
            if org and str(org[0]).strip().upper() != "VOTRE ÉGLISE":
                church = str(org[0]).strip()
        except Exception:
            pass
        tpl = work / "collection_scenes_obs.json"
        tpl.write_text(
            json.dumps(
                obs_gen.build_template(base_url, church, source_collections=user_paths, active_name=active_name),
                ensure_ascii=False,
                indent=4,
            ),
            encoding="utf-8",
        )
        generated.append(tpl)

    installed_paths = obs_gen.safe_install(generated, sdir, replace_mccs=True)
    return {
        "ok": True,
        "dir": str(sdir),
        "installed": [p.name for p in installed_paths],
        "obsRunning": is_obs_running(),
        "usedSmartSources": bool(user_paths),
    }


MAX_IMAGE_BYTES = 25 * 1024 * 1024
MAX_FONT_BYTES = 10 * 1024 * 1024
MAX_BIB_BYTES = 50 * 1024 * 1024
MAX_JSON_BYTES = 10 * 1024 * 1024
FOLDER_PICKER = None
OUTPUT_CONTROLLER = None
TABLET_MODE = False
TABLET_TOKEN = ""
VIEW_TOKEN = ""
LAN_IP = "127.0.0.1"
PROPOSE_LOCK = threading.Lock()
PROPOSE_RATE: dict[str, deque] = {}


def list_lan_ips() -> list[str]:
    """Retourne les adresses IPv4 locales non-loopback disponibles sur le PC."""
    ordered: list[str] = []

    def _add(cand: str):
        ip = str(cand or "").strip()
        if not ip or ip.startswith("127.") or ip == "0.0.0.0":
            return
        if ip not in ordered:
            ordered.append(ip)

    for probe in (("8.8.8.8", 80), ("192.168.1.1", 80), ("10.0.0.1", 80)):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.35)
            s.connect(probe)
            _add(s.getsockname()[0])
            s.close()
        except Exception:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            _add(info[4][0])
    except Exception:
        pass
    regular = [ip for ip in ordered if not ip.startswith("169.254.")]
    link_local = [ip for ip in ordered if ip.startswith("169.254.")]
    return regular + link_local


def detect_lan_ip() -> str:
    ips = list_lan_ips()
    return ips[0] if ips else "127.0.0.1"


class WifiShareManager:
    """Pilote à chaud le partage Wi-Fi LAN sans couper le serveur OBS local."""

    def __init__(self):
        self._lock = threading.RLock()
        self._port = 8800
        self._lan_srv = None
        self._thread = None
        self._primary_all = False
        self._selected_ip = ""
        self._error = ""

    def _save_prefs(self, enabled=None, ip=None):
        try:
            cfg = load_config()
            if enabled is not None:
                cfg["wifiShare"] = bool(enabled)
            if ip is not None:
                cfg["wifiIp"] = str(ip)
            cfg.pop("tabletToken", None)
            save_config(cfg)
        except Exception:
            pass

    def _stop_listener_locked(self):
        srv = self._lan_srv
        self._lan_srv = None
        self._thread = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass

    def _broadcast_status(self):
        try:
            broadcast_sse({"t": "wifiStatus", "payload": self.status(include_token=False)})
        except Exception:
            pass

    def configure(self, port: int, force_enable: bool = False, primary_all: bool = False):
        cfg = load_config()
        with self._lock:
            self._port = int(port or 8800)
            self._primary_all = bool(primary_all)
            saved_ip = str(cfg.get("wifiIp") or "").strip()
            if saved_ip:
                self._selected_ip = saved_ip
            global TABLET_TOKEN, VIEW_TOKEN
            if not TABLET_TOKEN:
                TABLET_TOKEN = secrets.token_urlsafe(12)
            if not VIEW_TOKEN:
                VIEW_TOKEN = secrets.token_urlsafe(12)
            should_enable = bool(force_enable or cfg.get("wifiShare"))
        if should_enable:
            self.enable(ip=self._selected_ip or None, persist=False)

    def enable(self, ip: str | None = None, persist: bool = True) -> dict:
        global TABLET_MODE, TABLET_TOKEN, VIEW_TOKEN, LAN_IP
        with self._lock:
            ips = list_lan_ips()
            req_ip = str(ip or "").strip()
            if req_ip and req_ip in ips:
                target_ip = req_ip
            elif self._selected_ip and self._selected_ip in ips:
                target_ip = self._selected_ip
            elif ips:
                target_ip = ips[0]
            else:
                target_ip = ""

            if not TABLET_TOKEN:
                TABLET_TOKEN = secrets.token_urlsafe(12)
            if not VIEW_TOKEN:
                VIEW_TOKEN = secrets.token_urlsafe(12)

            if self._primary_all:
                TABLET_MODE = True
                LAN_IP = target_ip or "127.0.0.1"
                if target_ip:
                    self._selected_ip = target_ip
                self._error = "" if target_ip else "Aucune carte Wi-Fi ou Ethernet active détectée."
                if persist:
                    self._save_prefs(enabled=True, ip=self._selected_ip)
                st = self.status(include_token=True)
                self._broadcast_status()
                return st

            if not target_ip:
                self._stop_listener_locked()
                TABLET_MODE = False
                LAN_IP = "127.0.0.1"
                self._error = "Aucune carte Wi-Fi ou Ethernet active détectée sur ce PC."
                if persist:
                    self._save_prefs(enabled=False)
                st = self.status(include_token=True)
                self._broadcast_status()
                return st

            if self._lan_srv is not None and self._selected_ip == target_ip and TABLET_MODE:
                LAN_IP = target_ip
                self._error = ""
                if persist:
                    self._save_prefs(enabled=True, ip=target_ip)
                st = self.status(include_token=True)
                self._broadcast_status()
                return st

            self._stop_listener_locked()
            try:
                srv = Server((target_ip, self._port), Handler)
            except Exception as exc:
                TABLET_MODE = False
                LAN_IP = "127.0.0.1"
                self._error = f"Impossible d'écouter sur {target_ip}:{self._port} ({exc})"
                st = self.status(include_token=True)
                self._broadcast_status()
                return st

            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            self._lan_srv = srv
            self._thread = th
            self._selected_ip = target_ip
            TABLET_MODE = True
            LAN_IP = target_ip
            self._error = ""
            if persist:
                self._save_prefs(enabled=True, ip=target_ip)
            st = self.status(include_token=True)
        self._broadcast_status()
        return st

    def disable(self, persist: bool = True) -> dict:
        global TABLET_MODE, LAN_IP
        with self._lock:
            self._stop_listener_locked()
            TABLET_MODE = False
            LAN_IP = "127.0.0.1"
            self._error = ""
            if persist:
                self._save_prefs(enabled=False)
            st = self.status(include_token=True)
        self._broadcast_status()
        return st

    def rotate_token(self, persist: bool = True) -> dict:
        global TABLET_TOKEN, VIEW_TOKEN
        with self._lock:
            TABLET_TOKEN = secrets.token_urlsafe(12)
            VIEW_TOKEN = secrets.token_urlsafe(12)
            self._error = ""
            if persist:
                self._save_prefs()
            return self.status(include_token=True)

    def set_ip(self, ip: str, persist: bool = True) -> dict:
        cand = str(ip or "").strip()
        with self._lock:
            ips = list_lan_ips()
            if not cand or cand not in ips:
                self._error = f"Adresse IP locale introuvable : {cand or 'vide'}"
                return self.status(include_token=True)
            self._selected_ip = cand
            if TABLET_MODE:
                return self.enable(ip=cand, persist=persist)
            self._error = ""
            if persist:
                self._save_prefs(ip=cand)
            return self.status(include_token=True)

    def status(self, include_token: bool = True) -> dict:
        with self._lock:
            ips = list_lan_ips()
            active_ip = ""
            if TABLET_MODE and LAN_IP and LAN_IP != "127.0.0.1":
                active_ip = LAN_IP
            elif self._selected_ip and self._selected_ip in ips:
                active_ip = self._selected_ip
            elif ips:
                active_ip = ips[0]
            port = self._port
            enabled = bool(TABLET_MODE and (self._lan_srv is not None or self._primary_all))
            urls = {}
            if enabled and active_ip and include_token:
                base = f"http://{active_ip}:{port}"
                vt = f"#v={VIEW_TOKEN}" if VIEW_TOKEN else ""
                urls = {
                    "overlayTheme": f"{base}/overlay.html?target=live&out=1&outBg=theme{vt}",
                    "overlayBlack": f"{base}/overlay.html?target=live&out=1&outBg=black{vt}",
                    "retour": f"{base}/retour.html{vt}",
                    "programme": f"{base}/programme.html{vt}",
                    "intercom": f"{base}/intercom.html{vt}",
                    "chaire": f"{base}/intercom.html?mode=chaire{vt}",
                }
                if TABLET_TOKEN:
                    urls["tablet"] = f"{base}/dock.html#{TABLET_TOKEN}"
            with SSE_LOCK:
                rem_vals = [v for v in SSE_REMOTE.values() if v]
                remote_count = len(SSE_REMOTE)
            remote_ips = sorted(set(rem_vals))
            return {
                "enabled": enabled,
                "ip": active_ip or "127.0.0.1",
                "ips": ips,
                "port": port,
                "remoteCount": remote_count,
                "remoteIps": remote_ips,
                "urls": urls,
                "error": self._error,
            }


WIFI_MANAGER = WifiShareManager()


def obs_ws_config_path() -> Path:
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", "")) / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    return Path.home() / ".config" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"


def read_obs_ws_config() -> dict:
    p = obs_ws_config_path()
    out = {"configured": False, "enabled": True, "port": 4455, "auth": True, "password": ""}
    if not p.is_file():
        return out
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
        out["configured"] = True
        if "server_enabled" in cfg:
            out["enabled"] = bool(cfg.get("server_enabled"))
        if cfg.get("server_port"):
            out["port"] = int(cfg["server_port"])
        if "auth_required" in cfg:
            out["auth"] = bool(cfg.get("auth_required"))
        out["password"] = str(cfg.get("server_password") or "")
    except Exception:
        pass
    return out


VIDEO_INPUT_KINDS = {
    "dshow_input", "av_capture_input", "av_capture_input_v2", "v4l2_input",
    "monitor_capture", "window_capture", "game_capture", "display_capture",
    "xshm_input", "pipewire-screen-capture-source", "ffmpeg_source", "vlc_source",
}


class ObsWsBridge:
    """Client OBS WebSocket v5 pur Python (lecture auto config.json sans exposer le mot de passe)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._sock = None
        self._started = False
        self._req_seq = 0
        self._override = None
        self._shot_cache = {}
        self._shot_inflight = {}
        self._shot_pending_ck = {}
        self._shot_fail_until = {}
        self._input_settings_req = {}
        self._last_stream_bytes = None
        self._last_stream_at = None
        self._state = {
            "configured": False, "enabled": True, "port": 4455,
            "connected": False, "authError": False,
            "scene": "", "scenes": [], "videoInputs": [], "audioRoutedInputs": [],
            "streaming": False, "streamTimecode": "00:00:00",
            "streamKbps": 0, "streamSkippedFrames": 0, "streamTotalFrames": 0,
            "streamCongestion": 0.0, "streamReconnecting": False,
            "recording": False, "recordTimecode": "00:00:00",
        }
        self._last_pub = None

    def public_status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _emit_if_changed(self):
        pub = self.public_status()
        if pub != self._last_pub:
            self._last_pub = pub
            broadcast_sse({"t": "obs_status", "data": pub})

    def start(self):
        with self._lock:
            if self._started:
                return
            self._started = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _recv_exact(self, sock, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("EOF")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_frame(self, sock):
        hdr = self._recv_exact(sock, 2)
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = (b2 & 0x80) != 0
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(sock, 2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(sock, 8))[0]
        mask = self._recv_exact(sock, 4) if masked else b""
        payload = self._recv_exact(sock, length)
        if masked:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return opcode, payload

    def _send_frame(self, sock, opcode: int, data: bytes):
        mask = os.urandom(4)
        n = len(data)
        hdr = bytearray([0x80 | (opcode & 0x0F)])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr.extend(struct.pack("!H", n))
        else:
            hdr.append(0x80 | 127)
            hdr.extend(struct.pack("!Q", n))
        hdr.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        sock.sendall(bytes(hdr) + masked)

    def _send_json(self, obj: dict):
        with self._lock:
            sock = self._sock
        if not sock:
            return False
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            with self._send_lock:
                self._send_frame(sock, 0x1, raw)
            return True
        except Exception:
            return False

    def request_id(self, req_type: str, req_data: dict = None) -> str:
        with self._lock:
            self._req_seq += 1
            rid = f"srv_{self._req_seq}"
        d = {"requestType": req_type, "requestId": rid}
        if req_data:
            d["requestData"] = req_data
        return rid if self._send_json({"op": 6, "d": d}) else ""

    def request(self, req_type: str, req_data: dict = None) -> bool:
        return bool(self.request_id(req_type, req_data))

    def set_scene(self, scene_name: str) -> bool:
        return self.request("SetCurrentProgramScene", {"sceneName": scene_name})

    def open_projector(
        self,
        mix_type: str = "OBS_WEBSOCKET_VIDEO_MIX_TYPE_MULTIVIEW",
        monitor_index: int = -1,
    ) -> bool:
        return self.request(
            "OpenVideoMixProjector",
            {"videoMixType": mix_type, "monitorIndex": int(monitor_index)},
        )

    def get_multiview(
        self,
        targets: list[str] | None = None,
        width: int = 280,
        kind: str = "scenes",
        quality: int = 48,
        max_age: float = 0.14,
    ) -> dict:
        w = max(160, min(640, int(width or 280)))
        q = max(25, min(85, int(quality or 48)))
        ttl = max(0.05, min(2.0, float(max_age if max_age is not None else 0.14)))
        now = time.monotonic()

        with self._lock:
            st = dict(self._state)
            if not st.get("connected") or not self._sock:
                return {
                    "connected": False, "scene": "", "scenes": [],
                    "videoInputs": [], "shots": {},
                    "streaming": False, "recording": False,
                }
            # Purge d'éventuelles requêtes expirées (>5s) et limitation du cache screenshots pour éviter toute fuite mémoire
            stale_rids = [r for r, item in self._shot_inflight.items() if (now - item[3]) > 5.0]
            for r in stale_rids:
                it = self._shot_inflight.pop(r, None)
                if it and self._shot_pending_ck.get(it[1]) == r:
                    self._shot_pending_ck.pop(it[1], None)
            stale_fail = [ck for ck, until in self._shot_fail_until.items() if until <= now]
            for ck in stale_fail:
                self._shot_fail_until.pop(ck, None)
            stale_cache = [ck for ck, entry in self._shot_cache.items() if (now - entry[0]) > 60.0]
            for ck in stale_cache:
                self._shot_cache.pop(ck, None)
            if len(self._shot_cache) > 64:
                ordered = sorted(self._shot_cache.items(), key=lambda kv: kv[1][0], reverse=True)
                self._shot_cache = dict(ordered[:64])

            all_names = [v["name"] for v in (st.get("videoInputs") or [])] if kind == "inputs" else list(st.get("scenes") or [])
            if targets:
                allowed = set(all_names)
                chosen = [t for t in targets if t in allowed][:24]
            else:
                chosen = all_names[:24]

            shots = {}
            to_fetch = []
            waiters = []
            for name in chosen:
                ck = f"{kind}:{name}"
                cached = self._shot_cache.get(ck)
                if cached and (now - cached[0]) < ttl:
                    shots[name] = cached[1]
                    continue
                if now < self._shot_fail_until.get(ck, 0.0):
                    if cached:
                        shots[name] = cached[1]
                    continue
                pending_rid = self._shot_pending_ck.get(ck)
                if pending_rid and pending_rid in self._shot_inflight:
                    waiters.append((name, ck, pending_rid, self._shot_inflight[pending_rid][2]))
                    continue
                to_fetch.append((name, ck))

        for name, ck in to_fetch:
            ev = threading.Event()
            rid = self.request_id(
                "GetSourceScreenshot",
                {"sourceName": name, "imageFormat": "jpeg", "imageWidth": w, "imageCompressionQuality": q},
            )
            if rid:
                with self._lock:
                    self._shot_inflight[rid] = (name, ck, ev, time.monotonic())
                    self._shot_pending_ck[ck] = rid
                waiters.append((name, ck, rid, ev))

        deadline = time.monotonic() + 0.35
        for name, ck, _rid, ev in waiters:
            rem = max(0.0, deadline - time.monotonic())
            if rem > 0 and not ev.is_set():
                ev.wait(rem)
            with self._lock:
                cached = self._shot_cache.get(ck)
                if cached:
                    shots[name] = cached[1]

        return {
            "connected": True,
            "scene": st.get("scene") or "",
            "scenes": list(st.get("scenes") or []),
            "videoInputs": list(st.get("videoInputs") or []),
            "streaming": bool(st.get("streaming")),
            "recording": bool(st.get("recording")),
            "shots": shots,
        }

    def _connect_once(self, host: str, port: int, password: str):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        sock = socket.create_connection((host, port), timeout=2.0)
        try:
            req = (
                f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\n"
                f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            sock.sendall(req)
            resp = b""
            while b"\r\n\r\n" not in resp and len(resp) < 8192:
                chunk = sock.recv(1024)
                if not chunk:
                    raise ConnectionError("Handshake closed")
                resp += chunk
            if b" 101 " not in resp.split(b"\r\n", 1)[0]:
                raise ConnectionError("Upgrade rejected")
            sock.settimeout(1.0)
            with self._lock:
                self._sock = sock

            last_poll = 0.0
            while True:
                now = time.monotonic()
                if self._state.get("connected"):
                    interval = 1.0 if (self._state.get("streaming") or self._state.get("recording")) else 4.0
                    if now - last_poll >= interval:
                        last_poll = now
                        self.request("GetStreamStatus")
                        self.request("GetRecordStatus")
                try:
                    opcode, payload = self._recv_frame(sock)
                except socket.timeout:
                    continue
                if opcode == 0x8:
                    if len(payload) >= 2 and struct.unpack("!H", payload[:2])[0] == 4009:
                        with self._lock:
                            self._state["authError"] = True
                    break
                if opcode == 0x9:
                    with self._send_lock:
                        self._send_frame(sock, 0xA, payload)
                    continue
                if opcode != 0x1:
                    continue
                msg = json.loads(payload.decode("utf-8"))
                op, d = msg.get("op"), msg.get("d") or {}
                if op == 0:
                    id_d = {"rpcVersion": 1, "eventSubscriptions": 76}
                    auth = d.get("authentication")
                    if auth:
                        sec = base64.b64encode(hashlib.sha256((password + auth["salt"]).encode("utf-8")).digest()).decode("ascii")
                        id_d["authentication"] = base64.b64encode(hashlib.sha256((sec + auth["challenge"]).encode("utf-8")).digest()).decode("ascii")
                    self._send_json({"op": 1, "d": id_d})
                elif op == 2:
                    with self._lock:
                        self._state["connected"] = True
                        self._state["authError"] = False
                    self.request("GetSceneList")
                    self.request("GetInputList")
                    self.request("GetStreamStatus")
                    self.request("GetRecordStatus")
                    last_poll = time.monotonic()
                elif op == 7:
                    rt = d.get("requestType")
                    rid = d.get("requestId")
                    rd = d.get("responseData") or {}
                    ok = bool((d.get("requestStatus") or {}).get("result"))
                    if rt == "GetSourceScreenshot":
                        with self._lock:
                            slot = self._shot_inflight.pop(rid, None)
                            if slot:
                                name, ck, ev = slot[0], slot[1], slot[2]
                                if self._shot_pending_ck.get(ck) == rid:
                                    self._shot_pending_ck.pop(ck, None)
                                if ok and rd.get("imageData"):
                                    self._shot_cache[ck] = (time.monotonic(), rd["imageData"])
                                    self._shot_fail_until.pop(ck, None)
                                else:
                                    self._shot_fail_until[ck] = time.monotonic() + 3.0
                                ev.set()
                        continue
                    if not ok:
                        if rt == "GetInputSettings":
                            with self._lock:
                                self._input_settings_req.pop(rid, None)
                        continue
                    to_check_browsers = []
                    to_route = None
                    with self._lock:
                        if rt == "GetSceneList":
                            self._state["scenes"] = [x.get("sceneName", "") for x in reversed(rd.get("scenes") or []) if x.get("sceneName")]
                            self._state["scene"] = rd.get("currentProgramSceneName") or ""
                        elif rt == "GetInputList":
                            vids = []
                            for inp in rd.get("inputs") or []:
                                kind = str(inp.get("unversionedInputKind") or inp.get("inputKind") or "")
                                iname = inp.get("inputName", "")
                                if kind in VIDEO_INPUT_KINDS or "ndi" in kind.lower():
                                    vids.append({"name": iname, "kind": kind})
                                if kind == "browser_source" and iname:
                                    to_check_browsers.append(iname)
                            self._state["videoInputs"] = [v for v in vids if v["name"]]
                        elif rt == "GetInputSettings":
                            bname = self._input_settings_req.pop(rid, "")
                            iset = rd.get("inputSettings") or {}
                            url = str(iset.get("url") or "").lower()
                            if bname and ("overlay.html" in url or ":8800/" in url):
                                routed = list(self._state.get("audioRoutedInputs") or [])
                                if bname not in routed:
                                    routed.append(bname)
                                self._state["audioRoutedInputs"] = routed
                                if not iset.get("reroute_audio"):
                                    to_route = bname
                        elif rt == "GetStreamStatus":
                            active = bool(rd.get("outputActive"))
                            self._state["streaming"] = active
                            self._state["streamTimecode"] = str(rd.get("outputTimecode") or "00:00:00").split(".")[0]
                            b_val = int(rd.get("outputBytes") or 0)
                            now_m = time.monotonic()
                            if (
                                active
                                and self._last_stream_bytes is not None
                                and self._last_stream_at is not None
                                and now_m > self._last_stream_at
                                and b_val >= self._last_stream_bytes
                            ):
                                dt = now_m - self._last_stream_at
                                self._state["streamKbps"] = round(((b_val - self._last_stream_bytes) * 8) / (dt * 1000))
                            elif not active:
                                self._state["streamKbps"] = 0
                            self._last_stream_bytes = b_val if active else None
                            self._last_stream_at = now_m if active else None
                            self._state["streamSkippedFrames"] = int(rd.get("outputSkippedFrames") or 0)
                            self._state["streamTotalFrames"] = int(rd.get("outputTotalFrames") or 0)
                            self._state["streamCongestion"] = round(float(rd.get("outputCongestion") or 0.0), 2)
                            self._state["streamReconnecting"] = bool(rd.get("outputReconnecting"))
                        elif rt == "GetRecordStatus":
                            self._state["recording"] = bool(rd.get("outputActive"))
                            self._state["recordTimecode"] = str(rd.get("outputTimecode") or "00:00:00").split(".")[0]
                    for bname in to_check_browsers:
                        qrid = self.request_id("GetInputSettings", {"inputName": bname})
                        if qrid:
                            with self._lock:
                                self._input_settings_req[qrid] = bname
                    if to_route:
                        self.request("SetInputSettings", {"inputName": to_route, "inputSettings": {"reroute_audio": True}, "overlay": True})
                    self._emit_if_changed()
                elif op == 5:
                    et = d.get("eventType") or ""
                    ed = d.get("eventData") or {}
                    if et == "CurrentProgramSceneChanged":
                        with self._lock:
                            self._state["scene"] = ed.get("sceneName") or ""
                        self._emit_if_changed()
                    elif et in ("SceneListChanged", "SceneCreated", "SceneRemoved", "SceneNameChanged"):
                        self.request("GetSceneList")
                    elif et in ("InputCreated", "InputRemoved", "InputNameChanged"):
                        self.request("GetInputList")
                    elif et == "StreamStateChanged":
                        with self._lock:
                            self._state["streaming"] = bool(ed.get("outputActive"))
                            if not self._state["streaming"]:
                                self._state["streamTimecode"] = "00:00:00"
                                self._state["streamKbps"] = 0
                                self._state["streamSkippedFrames"] = 0
                                self._state["streamTotalFrames"] = 0
                                self._state["streamCongestion"] = 0.0
                                self._state["streamReconnecting"] = False
                                self._last_stream_bytes = None
                                self._last_stream_at = None
                        self._emit_if_changed()
                    elif et == "RecordStateChanged":
                        with self._lock:
                            self._state["recording"] = bool(ed.get("outputActive"))
                            if not self._state["recording"]:
                                self._state["recordTimecode"] = "00:00:00"
                        self._emit_if_changed()
        finally:
            with self._lock:
                self._sock = None
                for slot in self._shot_inflight.values():
                    slot[2].set()
                self._shot_inflight.clear()
                self._shot_pending_ck.clear()
                self._shot_fail_until.clear()
                self._input_settings_req.clear()
                self._last_stream_bytes = None
                self._last_stream_at = None
                was = self._state["connected"]
                self._state["connected"] = False
                if was:
                    self._state["streaming"] = False
                    self._state["recording"] = False
                    self._state["streamTimecode"] = "00:00:00"
                    self._state["recordTimecode"] = "00:00:00"
                    self._state["streamKbps"] = 0
                    self._state["streamSkippedFrames"] = 0
                    self._state["streamTotalFrames"] = 0
                    self._state["streamCongestion"] = 0.0
                    self._state["streamReconnecting"] = False
            if was:
                self._emit_if_changed()
            try:
                sock.close()
            except Exception:
                pass

    def _loop(self):
        while True:
            cfg = read_obs_ws_config()
            with self._lock:
                self._state["configured"] = cfg["configured"]
                self._state["enabled"] = cfg["enabled"]
                self._state["port"] = cfg["port"]
            if cfg["enabled"]:
                try:
                    self._connect_once("127.0.0.1", cfg["port"], cfg["password"])
                except Exception:
                    pass
            time.sleep(5.0)


OBS_BRIDGE = ObsWsBridge()


def _on_yt_live_change(st: dict):
    broadcast_sse({"t": "ytLive", "payload": st})


YT_LIVE = youtube_live.YouTubeLiveMonitor(on_change=_on_yt_live_change)
INTERCOM = intercom.IntercomManager(APP_DATA / "intercom_directory.json")


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = 15

    def _is_local_client(self) -> bool:
        ip = self.client_address[0] if self.client_address else ""
        return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _has_tablet_token(self) -> bool:
        tok = self.headers.get("X-Tablet-Token", "")
        return bool(TABLET_MODE and TABLET_TOKEN and tok and secrets.compare_digest(tok, TABLET_TOKEN))

    def _cookie(self, name: str) -> str:
        raw = self.headers.get("Cookie") or ""
        if not raw:
            return ""
        ck = http.cookies.SimpleCookie()
        try:
            ck.load(raw)
        except Exception:
            return ""
        morsel = ck.get(name)
        return morsel.value if morsel else ""

    def _has_view_access(self) -> bool:
        if self._is_local_client():
            return True
        if self._has_tablet_token():
            return True
        if not (TABLET_MODE and VIEW_TOKEN):
            return False
        cand = (self.headers.get("X-View-Token") or self._cookie("mccs_vt") or "").strip()
        return bool(cand and secrets.compare_digest(cand, VIEW_TOKEN))

    def _intercom_token(self, query_token: str = "") -> str:
        hdr = (self.headers.get("X-Intercom-Token") or "").strip()
        if hdr:
            return hdr
        return (self._cookie("mccs_ic") or "").strip()

    def _intercom_member(self, query_token: str = ""):
        return INTERCOM.resolve_session(self._intercom_token(), is_local=self._is_local_client())

    def handle_intercom_sse(self, member: dict):
        is_remote = not self._is_local_client()
        cip = self.client_address[0] if self.client_address else ""
        try:
            q = INTERCOM.subscribe(member["id"], client_ip=cip, is_remote=is_remote)
        except PermissionError as exc:
            return self.send_json({"ok": False, "error": str(exc)}, 429)
        try:
            if getattr(self, "connection", None) is not None:
                self.connection.settimeout(25)
            self.wfile.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/event-stream\r\n"
                b"Cache-Control: no-store\r\n"
                b"X-Content-Type-Options: nosniff\r\n"
                b"Connection: keep-alive\r\n\r\n"
            )
            self.wfile.flush()
            hello = {
                "t": "hello",
                "state": INTERCOM.get_state_for(member["id"]),
                "stageTimer": load_state().get("stageTimer"),
            }
            self.wfile.write(f"data: {json.dumps(hello, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    chunk = q.get(timeout=20)
                except queue.Empty:
                    chunk = b": ping\n\n"
                if chunk is None:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout, OSError):
            pass
        finally:
            INTERCOM.unsubscribe(q)

    def _allowed_hosts(self) -> set[str]:
        hosts = {"localhost", "127.0.0.1", "::1", "::ffff:127.0.0.1"}
        if TABLET_MODE:
            for ip in list_lan_ips():
                if ip:
                    hosts.add(ip.lower())
            if LAN_IP:
                hosts.add(LAN_IP.lower())
        return hosts

    def _server_port(self) -> int:
        return int(getattr(self.server, "server_port", 8800) or 8800)

    def _host_ok(self) -> bool:
        raw_host = (self.headers.get("Host") or "").strip()
        if not raw_host:
            return True
        try:
            parsed = urllib.parse.urlsplit("http://" + raw_host)
            parsed_host = (parsed.hostname or "").lower()
            parsed_port = parsed.port
        except Exception:
            return False
        if not parsed_host or parsed_host not in self._allowed_hosts():
            return False
        if parsed_port is not None and parsed_port != self._server_port():
            return False
        return True

    def _origin_ok(self) -> bool:
        if not self._host_ok():
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        try:
            parsed = urllib.parse.urlsplit(origin)
            scheme = (parsed.scheme or "").lower()
            host = (parsed.hostname or "").lower()
            port = parsed.port if parsed.port is not None else (80 if scheme == "http" else None)
        except Exception:
            return False
        return bool(scheme == "http" and host and host in self._allowed_hosts() and port == self._server_port())

    def _is_allowed_static_path(self, raw_path: str) -> bool:
        try:
            decoded = urllib.parse.unquote(urllib.parse.urlsplit(raw_path).path).lstrip("/")
        except Exception:
            return False
        if not decoded or "\\" in decoded:
            return False
        parts = [p for p in decoded.split("/") if p]
        if not parts or any(p == ".." or p.startswith(".") for p in parts):
            return False
        if decoded in ALLOWED_ROOT_FILES:
            return True
        if decoded.startswith(ALLOWED_STATIC_PREFIXES):
            return Path(decoded).suffix.lower() in ALLOWED_STATIC_EXTS
        return False

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(403, "Listing interdit")
        return None

    def log_message(self, fmt, *args):
        if "--verbeux" in sys.argv:
            super().log_message(fmt, *args)

    def send_json(self, obj, code=200, cookies=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for c in (cookies or ()):
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(body)

    def translate_path(self, path):
        clean = urllib.parse.urlsplit(path).path.lstrip("/")
        if clean and clean.startswith(("bibles/", "visuels/", "vendor/")):
            for root_dir in (DATA_DIR, EXE_DIR):
                cand = (root_dir / clean).resolve()
                if cand.is_relative_to(root_dir.resolve()) and cand.is_file():
                    return str(cand)
        return super().translate_path(path)

    def handle_sse(self):
        is_remote = not self._is_local_client()
        cip = self.client_address[0] if self.client_address else ""
        q: queue.Queue = queue.Queue(maxsize=200)
        with SSE_LOCK:
            if is_remote:
                if len(SSE_REMOTE) >= MAX_REMOTE_SSE:
                    return self.send_json({"ok": False, "error": "Trop d'écrans distants connectés"}, 429)
                ip_cnt = sum(1 for v in SSE_REMOTE.values() if v == cip)
                if ip_cnt >= MAX_REMOTE_SSE_PER_IP:
                    return self.send_json({"ok": False, "error": "Trop de connexions pour cet appareil"}, 429)
            SSE_CLIENTS.append(q)
            if is_remote:
                SSE_REMOTE[q] = cip
        try:
            if getattr(self, "connection", None) is not None:
                self.connection.settimeout(25)
            self.wfile.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/event-stream\r\n"
                b"Cache-Control: no-store\r\n"
                b"X-Content-Type-Options: nosniff\r\n"
                b"Connection: keep-alive\r\n\r\n"
            )
            self.wfile.flush()
            if is_remote:
                WIFI_MANAGER._broadcast_status()
            self.wfile.write(b": ok\n\n")
            self.wfile.flush()
            while True:
                try:
                    chunk = q.get(timeout=20)
                except queue.Empty:
                    chunk = b": ping\n\n"
                if chunk is None:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout, OSError):
            pass
        finally:
            was_rem = False
            with SSE_LOCK:
                if q in SSE_CLIENTS:
                    SSE_CLIENTS.remove(q)
                was_rem = SSE_REMOTE.pop(q, None) is not None
            if was_rem:
                WIFI_MANAGER._broadcast_status()

    def do_GET(self):
        if not self._host_ok():
            return self.send_json({"ok": False, "error": "Hôte non autorisé"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path in ("", "/"):
            self.send_response(302)
            self.send_header("Location", "/dock.html")
            self.end_headers()
            return
        if parsed.path == "/api/events":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.handle_sse()
        if parsed.path == "/api/state":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json(load_state())
        if parsed.path == "/api/visuels":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json(load_custom_visuels())
        if parsed.path == "/api/fonts":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json(load_custom_fonts())
        if parsed.path.startswith("/fonts_custom/"):
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            fname = Path(urllib.parse.unquote(parsed.path[14:])).name
            root_f = FONTS_DIR.resolve()
            p = (FONTS_DIR / fname).resolve()
            if not fname or not p.is_relative_to(root_f) or not p.is_file():
                return self.send_error(404)
            data = p.read_bytes()
            _, ctype = _detect_font_format(data)
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path.startswith("/visuels_custom/"):
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            fname = Path(urllib.parse.unquote(parsed.path[16:])).name
            p = CUSTOM_VIS_DIR / fname
            if not p.is_file():
                return self.send_error(404)
            data = p.read_bytes()
            ctype = mimetypes.guess_type(str(p))[0] or "image/png"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path.startswith("/api/logo/"):
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            key = re.sub(r"[^a-z0-9_-]", "", parsed.path[10:].lower())
            p = LOGOS_DIR / key
            if not key or not p.is_file():
                return self.send_error(404)
            data = p.read_bytes()
            ctype = _detect_image_mime(data)
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            if not ctype:
                self.send_header("Content-Disposition", "attachment")
                self.send_header("Content-Security-Policy", "sandbox")
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path == "/bibles/index.json":
            return self.send_json(merged_bible_index())
        if parsed.path == "/api/media":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            cfg = load_config()
            mdir = cfg.get("mediaDir", "")
            return self.send_json({"dir": mdir, "exists": bool(mdir and Path(mdir).is_dir()), "items": scan_media(mdir)})
        if parsed.path == "/api/licence":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            return self.send_json({"app": "MCCS_BROADCAST_PRO", **licence.status()})
        if parsed.path == "/api/obs-scan":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            return self.send_json(obs_scan())
        if parsed.path == "/api/obs-status":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json(OBS_BRIDGE.public_status())
        if parsed.path == "/api/obs-multiview":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            qs = urllib.parse.parse_qs(parsed.query or "")
            kind = str((qs.get("kind") or ["scenes"])[0] or "scenes")
            if kind not in ("scenes", "inputs"):
                kind = "scenes"
            try:
                width = int((qs.get("width") or ["280"])[0])
            except ValueError:
                width = 280
            try:
                quality = int((qs.get("quality") or ["48"])[0])
            except ValueError:
                quality = 48
            try:
                ttl_ms = int((qs.get("ttl") or ["140"])[0])
            except ValueError:
                ttl_ms = 140
            raw_t = (qs.get("targets") or [""])[0]
            targets = [t.strip() for t in raw_t.split("|") if t.strip()] if raw_t else None
            return self.send_json(
                OBS_BRIDGE.get_multiview(
                    targets=targets,
                    width=width,
                    kind=kind,
                    quality=quality,
                    max_age=ttl_ms / 1000.0,
                )
            )
        if parsed.path == "/api/session":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            is_loc = self._is_local_client()
            role = "operator" if is_loc else ("tablet" if self._has_tablet_token() else "readonly")
            wifi = WIFI_MANAGER.status(include_token=is_loc)
            port = int(getattr(self.server, "server_port", 8800))
            out = {
                "role": role,
                "tabletMode": bool(wifi.get("enabled")),
                "obs": OBS_BRIDGE.public_status(),
                "networkOverlayUrl": f"http://{wifi.get('ip') or LAN_IP}:{port}/overlay.html?target=live",
                "wifi": wifi,
            }
            if is_loc and wifi.get("urls", {}).get("tablet"):
                out["tabletUrl"] = wifi["urls"]["tablet"]
            return self.send_json(out)
        if parsed.path == "/api/wifi-share":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json(WIFI_MANAGER.status(include_token=self._is_local_client()))
        if parsed.path == "/api/output-status":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            cfg = load_config()
            bg = str(cfg.get("outputBg") or "black")
            if bg not in ("black", "green", "blue", "theme"):
                bg = "black"
            base = {
                "supported": callable(OUTPUT_CONTROLLER),
                "open": False,
                "screens": [],
                "screenIdx": int(cfg.get("outputScreen") if cfg.get("outputScreen") is not None else 1),
                "fullscreen": bool(cfg.get("outputFullscreen", True)),
                "bg": bg,
            }
            if callable(OUTPUT_CONTROLLER):
                try:
                    res = OUTPUT_CONTROLLER("status", base)
                    if isinstance(res, dict):
                        base.update(res)
                except Exception:
                    pass
            return self.send_json(base)
        if parsed.path == "/api/yt-status":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            return self.send_json(youtube_lyrics.capabilities())
        if parsed.path == "/api/yt-live":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            return self.send_json({"ok": True, **YT_LIVE.status()})
        if parsed.path == "/api/intercom/directory":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            return self.send_json({"ok": True, **INTERCOM.public_directory()})
        if parsed.path == "/api/intercom/state":
            me = self._intercom_member()
            if not me:
                return self.send_json({"ok": False, "error": "Connexion requise"}, 401)
            return self.send_json({"ok": True, **INTERCOM.get_state_for(me["id"]), "stageTimer": load_state().get("stageTimer")})
        if parsed.path == "/api/intercom/events":
            me = self._intercom_member()
            if not me:
                return self.send_json({"ok": False, "error": "Connexion requise"}, 401)
            return self.handle_intercom_sse(me)
        if parsed.path.startswith("/api/yt-audio/"):
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            fname = Path(urllib.parse.unquote(parsed.path[14:])).name
            root_yt = YT_CACHE_DIR.resolve()
            p = (YT_CACHE_DIR / fname).resolve()
            if not fname or not p.is_relative_to(root_yt) or not p.is_file():
                return self.send_error(404)
            data = p.read_bytes()
            ctype = mimetypes.guess_type(str(p))[0] or "audio/mp4"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path.startswith("/media/"):
            return self.serve_media(urllib.parse.unquote(parsed.path[7:]))
        if not self._is_allowed_static_path(self.path):
            return self.send_error(403, "Accès refusé")
        return super().do_GET()

    def do_DELETE(self):
        if not self._origin_ok() or not self._is_local_client():
            return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.startswith("/api/logo/"):
            key = re.sub(r"[^a-z0-9_-]", "", parsed.path[10:].lower())
            p = LOGOS_DIR / key
            if p.is_file():
                p.unlink()
            broadcast_sse({"t": "logos"})
            return self.send_json({"ok": True})
        if parsed.path.startswith("/api/visuel/"):
            vid = re.sub(r"[^a-zA-Z0-9_-]", "", parsed.path[12:])
            items = load_custom_visuels()
            kept = []
            for it in items:
                if it.get("id") == vid:
                    fp = CUSTOM_VIS_DIR / Path(it.get("customFile", "")).name
                    if fp.is_file():
                        fp.unlink()
                else:
                    kept.append(it)
            save_custom_visuels(kept)
            broadcast_sse({"t": "visuels"})
            return self.send_json({"ok": True})
        if parsed.path.startswith("/api/font/"):
            fid = re.sub(r"[^a-zA-Z0-9_-]", "", parsed.path[10:])
            items = load_custom_fonts()
            kept = []
            for it in items:
                if it.get("id") == fid:
                    fp = FONTS_DIR / Path(it.get("file", "")).name
                    if fp.is_file():
                        fp.unlink()
                else:
                    kept.append(it)
            save_custom_fonts(kept)
            broadcast_sse({"t": "fonts"})
            return self.send_json({"ok": True})
        return self.send_json({"error": "Endpoint inconnu"}, 404)

    def do_POST(self):
        if not self._host_ok() or not self._origin_ok():
            return self.send_json({"ok": False, "error": "Origine non autorisée"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            return self.send_json({"ok": False, "error": "Content-Length invalide"}, 400)
        if n < 0:
            return self.send_json({"ok": False, "error": "Content-Length négatif"}, 400)
        if parsed.path == "/api/view-session":
            if not self._has_view_access():
                return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
            cookies = []
            if VIEW_TOKEN:
                cookies.append(f"mccs_vt={VIEW_TOKEN}; Path=/; HttpOnly; SameSite=Strict")
            return self.send_json({"ok": True}, cookies=cookies)
        if parsed.path == "/api/propose":
            if not (self._is_local_client() or self._has_tablet_token()):
                return self.send_json({"ok": False, "error": "Jeton tablette requis"}, 403)
            if n > MAX_JSON_BYTES:
                return self.send_json({"ok": False, "error": "Requête trop volumineuse"}, 413)
            cip = self.client_address[0] if self.client_address else "local"
            now_m = time.monotonic()
            with PROPOSE_LOCK:
                q_p = PROPOSE_RATE.setdefault(cip, deque())
                while q_p and (now_m - q_p[0]) > 60.0:
                    q_p.popleft()
                if len(q_p) >= MAX_PROPOSE_PER_MIN:
                    return self.send_json({"ok": False, "error": "Trop de propositions envoyées. Patientez 1 minute."}, 429)
                q_p.append(now_m)
            raw_p = self.rfile.read(n) if n > 0 else b"{}"
            try:
                body_p = json.loads(raw_p.decode("utf-8"))
            except Exception:
                return self.send_json({"ok": False, "error": "JSON invalide"}, 400)
            if not isinstance(body_p, dict):
                return self.send_json({"ok": False, "error": "Objet JSON attendu"}, 400)
            payload = _sanitize_proposal_payload(body_p.get("payload"))
            if payload is None:
                return self.send_json({"ok": False, "error": "Proposition invalide"}, 400)
            prop = {
                "id": "pr_" + os.urandom(4).hex(),
                "kind": payload["kind"],
                "label": str(body_p.get("label") or payload.get("ref") or payload.get("title") or "Proposition")[:120],
                "payload": payload,
                "from": str(body_p.get("from") or self.client_address[0])[:40],
                "at": int(time.time() * 1000),
            }
            broadcast_sse({"t": "proposal", "proposal": prop})
            return self.send_json({"ok": True, "proposal": prop})

        if parsed.path in ("/api/intercom/login", "/api/intercom/send", "/api/intercom/logout"):
            if n > MAX_JSON_BYTES:
                return self.send_json({"ok": False, "error": "Requête trop volumineuse"}, 413)
            raw_ic = self.rfile.read(n) if n > 0 else b"{}"
            try:
                body_ic = json.loads(raw_ic.decode("utf-8"))
            except Exception:
                return self.send_json({"ok": False, "error": "JSON invalide"}, 400)
            if not isinstance(body_ic, dict):
                return self.send_json({"ok": False, "error": "Objet JSON attendu"}, 400)
            if parsed.path == "/api/intercom/login":
                if not self._has_view_access():
                    return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
                ip = self.client_address[0] if self.client_address else ""
                try:
                    res = INTERCOM.login(str(body_ic.get("memberId") or ""), str(body_ic.get("pin") or ""), client_ip=ip)
                    ck = f"mccs_ic={res['token']}; Path=/api/intercom; HttpOnly; SameSite=Strict"
                    return self.send_json({"ok": True, **res}, cookies=[ck])
                except PermissionError as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 429)
                except ValueError as exc:
                    return self.send_json({"ok": False, "error": str(exc)}, 401)
            if parsed.path == "/api/intercom/logout":
                INTERCOM.logout(self._intercom_token())
                return self.send_json({"ok": True}, cookies=["mccs_ic=; Path=/api/intercom; Max-Age=0; HttpOnly; SameSite=Strict"])
            me = self._intercom_member()
            if not me:
                return self.send_json({"ok": False, "error": "Connexion requise"}, 401)
            try:
                msg_ic = INTERCOM.send_message(
                    me["id"],
                    str(body_ic.get("roomType") or "group"),
                    str(body_ic.get("targetId") or ""),
                    str(body_ic.get("text") or ""),
                    urgent=bool(body_ic.get("urgent")),
                )
                return self.send_json({"ok": True, "message": msg_ic})
            except PermissionError as exc:
                return self.send_json({"ok": False, "error": str(exc)}, 403)
            except ValueError as exc:
                return self.send_json({"ok": False, "error": str(exc)}, 400)

        if not self._is_local_client():
            return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
        if parsed.path.startswith("/api/logo/") or parsed.path == "/api/visuel":
            if n > MAX_IMAGE_BYTES:
                return self.send_json({"ok": False, "error": "Image trop volumineuse (max 25 Mo)"}, 413)
        elif parsed.path == "/api/font":
            if n > MAX_FONT_BYTES:
                return self.send_json({"ok": False, "error": "Police trop volumineuse (max 10 Mo)"}, 413)
        elif parsed.path == "/api/import-bib":
            if n > MAX_BIB_BYTES:
                return self.send_json({"ok": False, "error": "Fichier .bib trop volumineux (max 50 Mo)"}, 413)
        elif n > MAX_JSON_BYTES:
            return self.send_json({"ok": False, "error": "Requête trop volumineuse"}, 413)
        if parsed.path.startswith("/api/logo/"):
            key = re.sub(r"[^a-z0-9_-]", "", parsed.path[10:].lower())
            if not key or n <= 0:
                return self.send_json({"ok": False}, 400)
            img_data = self.rfile.read(n)
            if not _detect_image_mime(img_data):
                return self.send_json({"ok": False, "error": "Format image non supporté (PNG, JPEG, WebP ou GIF requis)"}, 400)
            LOGOS_DIR.mkdir(parents=True, exist_ok=True)
            (LOGOS_DIR / key).write_bytes(img_data)
            broadcast_sse({"t": "logos"})
            return self.send_json({"ok": True})

        if parsed.path == "/api/visuel":
            if n <= 0:
                return self.send_json({"ok": False}, 400)
            orig = Path(urllib.parse.unquote(self.headers.get("X-Filename", "visuel.png"))).name
            safe_ext = Path(orig).suffix.lower()
            if safe_ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                safe_ext = ".png"
            vid = "vc_" + re.sub(r"[^a-zA-Z0-9_-]", "", Path(orig).stem)[:24] + "_" + os.urandom(3).hex()
            CUSTOM_VIS_DIR.mkdir(parents=True, exist_ok=True)
            cname = f"{vid}{safe_ext}"
            (CUSTOM_VIS_DIR / cname).write_bytes(self.rfile.read(n))
            items = load_custom_visuels()
            entry = {"id": vid, "customFile": cname, "label": Path(orig).stem, "role": "badge", "custom": True}
            items.append(entry)
            save_custom_visuels(items)
            broadcast_sse({"t": "visuels"})
            return self.send_json({"ok": True, "item": entry})

        if parsed.path == "/api/font":
            if n <= 0:
                return self.send_json({"ok": False, "error": "Fichier vide"}, 400)
            orig = Path(urllib.parse.unquote(self.headers.get("X-Filename", "police.ttf"))).name
            fdata = self.rfile.read(n)
            ext, _ = _detect_font_format(fdata)
            if not ext:
                return self.send_json({"ok": False, "error": "Format de police non supporté (.ttf, .otf, .woff ou .woff2 requis)"}, 400)
            stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(orig).stem)[:28].strip("_") or "police"
            fid = "cf_" + stem + "_" + os.urandom(3).hex()
            FONTS_DIR.mkdir(parents=True, exist_ok=True)
            cname = f"{fid}{ext}"
            (FONTS_DIR / cname).write_bytes(fdata)
            items = load_custom_fonts()
            entry = {
                "id": fid,
                "name": Path(orig).stem[:40] or "Police personnalisée",
                "family": "MCCSFont_" + fid,
                "file": cname,
                "url": "/fonts_custom/" + urllib.parse.quote(cname),
            }
            items.append(entry)
            save_custom_fonts(items)
            broadcast_sse({"t": "fonts"})
            return self.send_json({"ok": True, "font": entry})

        if parsed.path == "/api/import-bib":
            if cb is None:
                return self.send_json({"ok": False, "error": "Module access-parser indisponible"}, 500)
            fname = Path(urllib.parse.unquote(self.headers.get("X-Filename", "Bible.bib"))).name
            if not fname.lower().endswith(".bib"):
                fname += ".bib"
            raw_bytes = self.rfile.read(n) if n > 0 else b""
            src_dir = DATA_DIR / "bibles_source"
            src_dir.mkdir(parents=True, exist_ok=True)
            bib_path = src_dir / fname
            bib_path.write_bytes(raw_bytes)
            out_dir = DATA_DIR / "bibles"
            try:
                meta = cb.convert(bib_path, out_dir)
                idx_file = out_dir / "index.json"
                idx_list = merged_bible_index()
                if not any(x["code"] == meta["code"] for x in idx_list):
                    idx_list.append(meta)
                idx_file.write_text(json.dumps(idx_list, ensure_ascii=False, indent=2), encoding="utf-8")
                return self.send_json({"ok": True, "meta": meta})
            except Exception as exc:
                return self.send_json({"ok": False, "error": str(exc)}, 400)

        raw = self.rfile.read(n) if n > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return self.send_json({"ok": False, "error": "JSON invalide"}, 400)
        if not isinstance(body, dict):
            return self.send_json({"ok": False, "error": "Objet JSON attendu"}, 400)

        if parsed.path == "/api/cmd":
            if "statePatch" in body:
                update_state(body["statePatch"])
            msg = body.get("msg")
            if isinstance(msg, dict):
                broadcast_sse(msg)
                if msg.get("t") == "stageTimer" and isinstance(msg.get("payload"), dict):
                    INTERCOM.broadcast_stage_timer(msg["payload"])
            return self.send_json({"ok": True})
        if parsed.path == "/api/licence":
            res = licence.activate(body.get("key", ""))
            if res.get("ok"):
                broadcast_sse({"t": "licence"})
            return self.send_json(res)
        if parsed.path == "/api/obs-install":
            port = int(getattr(self.server, "server_port", 8800))
            return self.send_json(obs_install(body.get("mode", "both"), port))
        if parsed.path == "/api/obs-scene":
            sc = str(body.get("sceneName") or "").strip()
            if not sc:
                return self.send_json({"ok": False, "error": "Scène requise"}, 400)
            ok = OBS_BRIDGE.set_scene(sc)
            return self.send_json({"ok": ok})
        if parsed.path == "/api/obs-projector":
            mix = str(body.get("mixType") or "OBS_WEBSOCKET_VIDEO_MIX_TYPE_MULTIVIEW").strip()
            if mix not in (
                "OBS_WEBSOCKET_VIDEO_MIX_TYPE_MULTIVIEW",
                "OBS_WEBSOCKET_VIDEO_MIX_TYPE_PROGRAM",
                "OBS_WEBSOCKET_VIDEO_MIX_TYPE_PREVIEW",
            ):
                mix = "OBS_WEBSOCKET_VIDEO_MIX_TYPE_MULTIVIEW"
            try:
                mon = int(body.get("monitorIndex", -1))
            except (TypeError, ValueError):
                mon = -1
            ok = OBS_BRIDGE.open_projector(mix_type=mix, monitor_index=mon)
            return self.send_json({"ok": ok})
        if parsed.path == "/api/wifi-share":
            action = str(body.get("action") or "status").strip().lower()
            if action == "enable":
                st = WIFI_MANAGER.enable(ip=body.get("ip"))
            elif action == "disable":
                st = WIFI_MANAGER.disable()
            elif action == "toggle":
                st = WIFI_MANAGER.disable() if TABLET_MODE else WIFI_MANAGER.enable(ip=body.get("ip"))
            elif action == "rotate":
                st = WIFI_MANAGER.rotate_token()
            elif action == "set_ip":
                st = WIFI_MANAGER.set_ip(str(body.get("ip") or ""))
            elif action == "status":
                st = WIFI_MANAGER.status(include_token=True)
            else:
                return self.send_json({"ok": False, "error": "Action Wi-Fi invalide"}, 400)
            return self.send_json({"ok": not bool(st.get("error")), **st})
        if parsed.path == "/api/shutdown":
            self.send_json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if parsed.path == "/api/media-dir":
            d = str(body.get("dir", "")).strip()
            if not d or not Path(d).is_dir():
                return self.send_json({"ok": False, "error": "Dossier introuvable"}, 400)
            cfg = load_config()
            cfg["mediaDir"] = str(Path(d).resolve())
            save_config(cfg)
            return self.send_json({"ok": True, "dir": cfg["mediaDir"], "items": scan_media(cfg["mediaDir"])})
        if parsed.path == "/api/pick-folder":
            chosen = pick_folder_dialog(load_config().get("mediaDir", ""))
            if not chosen:
                return self.send_json({"ok": False, "cancelled": True})
            cfg = load_config()
            cfg["mediaDir"] = chosen
            save_config(cfg)
            return self.send_json({"ok": True, "dir": chosen, "items": scan_media(chosen)})
        if parsed.path == "/api/output-control":
            cfg = load_config()
            if "bg" in body and body["bg"] in ("black", "green", "blue", "theme"):
                cfg["outputBg"] = body["bg"]
            if "screenIdx" in body and isinstance(body["screenIdx"], int):
                cfg["outputScreen"] = max(0, body["screenIdx"])
            if "fullscreen" in body:
                cfg["outputFullscreen"] = bool(body["fullscreen"])
            save_config(cfg)
            bg = cfg.get("outputBg") if cfg.get("outputBg") in ("black", "green", "blue", "theme") else "black"
            broadcast_sse({"t": "output", "payload": {"bg": bg}})
            action = str(body.get("action") or "config")
            params = {
                "bg": bg,
                "screenIdx": int(cfg.get("outputScreen") if cfg.get("outputScreen") is not None else 1),
                "fullscreen": bool(cfg.get("outputFullscreen", True)),
            }
            res = {"ok": True, "supported": callable(OUTPUT_CONTROLLER), "open": False, **params}
            if callable(OUTPUT_CONTROLLER):
                try:
                    out = OUTPUT_CONTROLLER(action, params)
                    if isinstance(out, dict):
                        res.update(out)
                except Exception as e:
                    res["ok"] = False
                    res["error"] = str(e)
            broadcast_sse({"t": "outputStatus", "payload": res})
            return self.send_json(res)
        if parsed.path == "/api/yt-lyrics":
            url = str(body.get("url") or "").strip()
            mode = str(body.get("mode") or "auto")
            lang = str(body.get("lang") or "fr")
            if mode not in ("auto", "subs", "audio"):
                mode = "auto"
            res = youtube_lyrics.fetch_youtube_lyrics(url, YT_CACHE_DIR, mode=mode, pref_lang=lang)
            return self.send_json(res, 200 if res.get("ok") else 400)
        if parsed.path == "/api/yt-live":
            action = str(body.get("action") or "connect").strip().lower()
            try:
                if action == "connect":
                    src = str(body.get("source") or body.get("url") or "").strip()
                    st = YT_LIVE.connect(src)
                elif action == "refresh":
                    st = YT_LIVE.refresh()
                elif action == "clear":
                    st = YT_LIVE.clear_chat()
                elif action == "disconnect":
                    st = YT_LIVE.disconnect()
                else:
                    return self.send_json({"ok": False, "error": "Action YouTube Live invalide"}, 400)
                return self.send_json({"ok": True, **st})
            except Exception as exc:
                return self.send_json({"ok": False, "error": str(exc)}, 400)
        if parsed.path == "/api/intercom/admin":
            action = str(body.get("action") or "").strip().lower()
            try:
                out: dict = {}
                if action == "add_member":
                    out = INTERCOM.add_member(str(body.get("name") or ""), str(body.get("role") or ""), str(body.get("pin") or ""))
                elif action == "update_member":
                    out = {"member": INTERCOM.update_member(str(body.get("memberId") or ""), str(body.get("name") or ""), str(body.get("role") or ""))}
                elif action == "delete_member":
                    INTERCOM.delete_member(str(body.get("memberId") or ""))
                elif action == "reset_pin":
                    out = INTERCOM.reset_pin(str(body.get("memberId") or ""), str(body.get("pin") or ""))
                elif action == "add_group":
                    mids = body.get("memberIds") if isinstance(body.get("memberIds"), list) else None
                    out = {"group": INTERCOM.add_group(str(body.get("name") or ""), str(body.get("icon") or "💬"), mids)}
                elif action == "update_group":
                    mids = body.get("memberIds") if isinstance(body.get("memberIds"), list) else None
                    out = {"group": INTERCOM.update_group(str(body.get("groupId") or ""), str(body.get("name") or ""), str(body.get("icon") or ""), mids)}
                elif action == "delete_group":
                    INTERCOM.delete_group(str(body.get("groupId") or ""))
                elif action == "clear_messages":
                    INTERCOM.clear_messages()
                else:
                    return self.send_json({"ok": False, "error": "Action Intercom invalide"}, 400)
                return self.send_json({"ok": True, **out, "state": INTERCOM.get_state_for("regie")})
            except Exception as exc:
                return self.send_json({"ok": False, "error": str(exc)}, 400)
        return self.send_json({"error": "Endpoint inconnu"}, 404)

    def _is_active_broadcast_media(self, rel: str) -> bool:
        st = load_state()
        for key in ("media", "live"):
            block = st.get(key)
            if isinstance(block, dict) and block.get("rel") == rel:
                return True
        for layer in st.get("layers") or []:
            if isinstance(layer, dict) and layer.get("visible") and layer.get("srcType") == "media" and layer.get("rel") == rel:
                return True
        return False

    def serve_media(self, rel: str):
        if not self._has_view_access():
            return self.send_json({"ok": False, "error": "Jeton de lecture requis"}, 401)
        if not self._is_local_client() and not self._is_active_broadcast_media(rel):
            return self.send_error(403, "Média non diffusé actuellement")
        cfg = load_config()
        mdir = cfg.get("mediaDir", "")
        if not mdir:
            return self.send_error(404)
        root = Path(mdir).resolve()
        target = (root / rel).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return self.send_error(404)
        if target.suffix.lower() not in MEDIA_EXTS:
            return self.send_error(403, "Type de média non autorisé")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        size = target.stat().st_size
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        code = 200
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                start = int(m.group(1)) if m.group(1) else 0
                end = int(m.group(2)) if m.group(2) else size - 1
                end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                code = 206
        length = max(0, end - start + 1)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(target, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    break
                left -= len(chunk)


def pick_folder_dialog(initial: str) -> str:
    if callable(FOLDER_PICKER):
        try:
            res = FOLDER_PICKER(initial)
            return str(Path(res).resolve()) if res else ""
        except Exception:
            pass
    if sys.platform.startswith("win") and threading.current_thread() is not threading.main_thread():
        try:
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$d.Description = 'Choisir le dossier des médias / affiches'; "
                "$init = $env:MCCS_INIT_DIR; "
                "if ($init -and (Test-Path -LiteralPath $init)) { $d.SelectedPath = $init }; "
                "if ($d.ShowDialog() -eq 'OK') { [Console]::Out.Write($d.SelectedPath) }"
            )
            env = dict(os.environ)
            env["MCCS_INIT_DIR"] = str(initial or "")
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-STA", "-Command", ps],
                creationflags=0x08000000, text=True, timeout=120, env=env,
            ).strip()
            return str(Path(out).resolve()) if out else ""
        except Exception:
            return ""
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        d = filedialog.askdirectory(initialdir=initial or None, title="Choisir le dossier des médias / affiches")
        r.destroy()
        return str(Path(d).resolve()) if d else ""
    except Exception:
        return ""


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


def start_server(port=8800, tablet=False):
    global TABLET_MODE, TABLET_TOKEN, VIEW_TOKEN, LAN_IP
    TABLET_MODE = False
    TABLET_TOKEN = ""
    VIEW_TOKEN = ""
    LAN_IP = "127.0.0.1"
    ips = list_lan_ips()
    primary_all = bool(tablet and not ips)
    if primary_all:
        TABLET_MODE = True
        TABLET_TOKEN = secrets.token_urlsafe(12)
        VIEW_TOKEN = secrets.token_urlsafe(12)
    OBS_BRIDGE.start()
    bind_host = "0.0.0.0" if primary_all else "127.0.0.1"
    srv = Server((bind_host, port), Handler)
    WIFI_MANAGER.configure(srv.server_port, force_enable=bool(tablet), primary_all=primary_all)
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--tablette", action="store_true", help="Active l'accès Wi-Fi local sécurisé par jeton pour tablette de salle")
    ap.add_argument("--verbeux", action="store_true")
    args = ap.parse_args()
    try:
        srv = start_server(args.port, tablet=args.tablette)
    except OSError as exc:
        sys.exit(f"Impossible d'ouvrir le port {args.port} ({exc}). Essayez --port 8801 (et adaptez les URL d'OBS).")
    base = f"http://localhost:{args.port}"
    print("=" * 66)
    print(" MCCS Broadcast Pro — Serveur unifié démarré (hors ligne)")
    print("=" * 66)
    print(f" Dock / Logiciel : {base}/dock.html")
    print(f" Source overlay  : {base}/overlay.html")
    print(f" Source programme: {base}/programme.html")
    if TABLET_MODE:
        print(f" Mode Tablette   : http://{LAN_IP}:{args.port}/dock.html#{TABLET_TOKEN}")
    print(f" Médiathèque     : {load_config().get('mediaDir', '(non configurée)')}")
    print(f" Licence         : {licence.status()['mode']}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")
    finally:
        try:
            srv.server_close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
