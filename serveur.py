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
from pathlib import Path

import licence
import generer_scenes_obs as obs_gen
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
CUSTOM_VIS_IDX = CUSTOM_VIS_DIR / "index.json"
STATE_FILE = APP_DATA / "state_regie.json"
CONFIG_FILE = DATA_DIR / "config_regie.json"
DEFAULT_MEDIA_DIR = Path(r"C:\Users\Adonai\Desktop\affiche mccs")

MEDIA_EXTS = {
    ".mp4": "video", ".webm": "video", ".mov": "video", ".m4v": "video",
    ".gif": "gif",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
}

STATE_LOCK = threading.Lock()
SSE_LOCK = threading.Lock()
SSE_CLIENTS: list[queue.Queue] = []


def load_config():
    cfg = {}
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    if not cfg.get("mediaDir"):
        if DEFAULT_MEDIA_DIR.is_dir():
            cfg["mediaDir"] = str(DEFAULT_MEDIA_DIR)
        elif (DATA_DIR / "medias").is_dir():
            cfg["mediaDir"] = str(DATA_DIR / "medias")
        elif (EXE_DIR / "medias").is_dir():
            cfg["mediaDir"] = str(EXE_DIR / "medias")
    return cfg


def save_config(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def load_state():
    with STATE_LOCK:
        st = {}
        if STATE_FILE.exists():
            try:
                st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                st = {}
        logos = [p.name for p in LOGOS_DIR.iterdir() if p.is_file()] if LOGOS_DIR.is_dir() else []
        st["hasLogos"] = logos
        return st


def update_state(patch: dict):
    if not isinstance(patch, dict) or not patch:
        return
    with STATE_LOCK:
        APP_DATA.mkdir(parents=True, exist_ok=True)
        st = {}
        if STATE_FILE.exists():
            try:
                st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                st = {}
        for k, v in patch.items():
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
        STATE_FILE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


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
    with SSE_LOCK:
        dead = []
        for q in SSE_CLIENTS:
            try:
                q.put_nowait(data)
            except queue.Full:
                dead.append(q)
        for q in dead:
            SSE_CLIENTS.remove(q)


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
MAX_BIB_BYTES = 50 * 1024 * 1024
MAX_JSON_BYTES = 10 * 1024 * 1024
FOLDER_PICKER = None
OUTPUT_CONTROLLER = None
TABLET_MODE = False
TABLET_TOKEN = ""
LAN_IP = "127.0.0.1"


def detect_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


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
        self._sock = None
        self._started = False
        self._req_seq = 0
        self._override = None
        self._shot_cache = {}
        self._shot_inflight = {}
        self._input_settings_req = {}
        self._state = {
            "configured": False, "enabled": True, "port": 4455,
            "connected": False, "authError": False,
            "scene": "", "scenes": [], "videoInputs": [], "audioRoutedInputs": [],
            "streaming": False, "streamTimecode": "00:00:00",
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
        try:
            self._send_frame(sock, 0x1, json.dumps(obj, ensure_ascii=False).encode("utf-8"))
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

    def get_multiview(self, targets: list[str] | None = None, width: int = 360, kind: str = "scenes") -> dict:
        with self._lock:
            st = dict(self._state)
            if not st.get("connected") or not self._sock:
                return {
                    "connected": False, "scene": "", "scenes": [],
                    "videoInputs": [], "shots": {},
                    "streaming": False, "recording": False,
                }
            all_names = [v["name"] for v in (st.get("videoInputs") or [])] if kind == "inputs" else list(st.get("scenes") or [])
            if targets:
                allowed = set(all_names)
                chosen = [t for t in targets if t in allowed][:24]
            else:
                chosen = all_names[:24]
            now = time.monotonic()
            shots = {}
            to_fetch = []
            for name in chosen:
                ck = f"{kind}:{name}"
                cached = self._shot_cache.get(ck)
                if cached and (now - cached[0]) < 0.7:
                    shots[name] = cached[1]
                else:
                    to_fetch.append((name, ck))

        w = max(160, min(640, int(width or 360)))
        waiters = []
        for name, ck in to_fetch:
            ev = threading.Event()
            rid = self.request_id(
                "GetSourceScreenshot",
                {"sourceName": name, "imageFormat": "jpeg", "imageWidth": w, "imageCompressionQuality": 62},
            )
            if rid:
                with self._lock:
                    self._shot_inflight[rid] = (name, ck, ev)
                waiters.append((name, ck, rid, ev))

        deadline = time.monotonic() + 0.9
        for name, ck, rid, ev in waiters:
            rem = max(0.0, deadline - time.monotonic())
            if rem > 0:
                ev.wait(rem)
            with self._lock:
                self._shot_inflight.pop(rid, None)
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
                                name, ck, ev = slot
                                if ok and rd.get("imageData"):
                                    self._shot_cache[ck] = (time.monotonic(), rd["imageData"])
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
                            self._state["streaming"] = bool(rd.get("outputActive"))
                            self._state["streamTimecode"] = str(rd.get("outputTimecode") or "00:00:00").split(".")[0]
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
                for _, _, ev in self._shot_inflight.values():
                    ev.set()
                self._shot_inflight.clear()
                self._input_settings_req.clear()
                was = self._state["connected"]
                self._state["connected"] = False
                if was:
                    self._state["streaming"] = False
                    self._state["recording"] = False
                    self._state["streamTimecode"] = "00:00:00"
                    self._state["recordTimecode"] = "00:00:00"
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


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def _is_local_client(self) -> bool:
        ip = self.client_address[0] if self.client_address else ""
        return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _has_tablet_token(self) -> bool:
        tok = self.headers.get("X-Tablet-Token", "")
        return bool(TABLET_MODE and TABLET_TOKEN and tok and secrets.compare_digest(tok, TABLET_TOKEN))

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin", "")
        if not origin:
            return True
        host = (urllib.parse.urlsplit(origin).hostname or "").lower()
        if host in ("localhost", "127.0.0.1", "::1"):
            return True
        if TABLET_MODE:
            req_host = (self.headers.get("Host", "").split(":", 1)[0] or "").lower()
            return host == LAN_IP.lower() or (req_host and host == req_host)
        return False

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "--verbeux" in sys.argv:
            super().log_message(fmt, *args)

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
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
        self.wfile.write(
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: text/event-stream\r\n"
            b"Cache-Control: no-store\r\n"
            b"Connection: keep-alive\r\n\r\n"
        )
        self.wfile.flush()
        q: queue.Queue = queue.Queue(maxsize=200)
        with SSE_LOCK:
            SSE_CLIENTS.append(q)
        try:
            self.wfile.write(b": ok\n\n")
            self.wfile.flush()
            while True:
                try:
                    chunk = q.get(timeout=20)
                except queue.Empty:
                    chunk = b": ping\n\n"
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            with SSE_LOCK:
                if q in SSE_CLIENTS:
                    SSE_CLIENTS.remove(q)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/api/events":
            return self.handle_sse()
        if parsed.path == "/api/state":
            return self.send_json(load_state())
        if parsed.path == "/api/visuels":
            return self.send_json(load_custom_visuels())
        if parsed.path.startswith("/visuels_custom/"):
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
            key = re.sub(r"[^a-z0-9_-]", "", parsed.path[10:].lower())
            p = LOGOS_DIR / key
            if not key or not p.is_file():
                return self.send_error(404)
            data = p.read_bytes()
            ctype = "image/png" if data.startswith(b"\x89PNG") else ("image/jpeg" if data.startswith(b"\xff\xd8") else ("image/svg+xml" if b"<svg" in data[:120] else "application/octet-stream"))
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path == "/bibles/index.json":
            return self.send_json(merged_bible_index())
        if parsed.path == "/api/media":
            cfg = load_config()
            mdir = cfg.get("mediaDir", "")
            return self.send_json({"dir": mdir, "exists": bool(mdir and Path(mdir).is_dir()), "items": scan_media(mdir)})
        if parsed.path == "/api/licence":
            return self.send_json({"app": "MCCS_BROADCAST_PRO", **licence.status()})
        if parsed.path == "/api/obs-scan":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            return self.send_json(obs_scan())
        if parsed.path == "/api/obs-status":
            return self.send_json(OBS_BRIDGE.public_status())
        if parsed.path == "/api/obs-multiview":
            if not self._is_local_client():
                return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
            qs = urllib.parse.parse_qs(parsed.query or "")
            kind = str((qs.get("kind") or ["scenes"])[0] or "scenes")
            if kind not in ("scenes", "inputs"):
                kind = "scenes"
            try:
                width = int((qs.get("width") or ["360"])[0])
            except ValueError:
                width = 360
            raw_t = (qs.get("targets") or [""])[0]
            targets = [t.strip() for t in raw_t.split("|") if t.strip()] if raw_t else None
            return self.send_json(OBS_BRIDGE.get_multiview(targets=targets, width=width, kind=kind))
        if parsed.path == "/api/session":
            is_loc = self._is_local_client()
            role = "operator" if is_loc else ("tablet" if self._has_tablet_token() else "readonly")
            port = int(getattr(self.server, "server_port", 8800))
            out = {
                "role": role,
                "tabletMode": TABLET_MODE,
                "obs": OBS_BRIDGE.public_status(),
                "networkOverlayUrl": f"http://{LAN_IP}:{port}/overlay.html?target=live",
            }
            if is_loc and TABLET_MODE and TABLET_TOKEN:
                out["tabletUrl"] = f"http://{LAN_IP}:{port}/dock.html#{TABLET_TOKEN}"
            return self.send_json(out)
        if parsed.path == "/api/output-status":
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
            return self.send_json(youtube_lyrics.capabilities())
        if parsed.path.startswith("/api/yt-audio/"):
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
        return self.send_json({"error": "Endpoint inconnu"}, 404)

    def do_POST(self):
        if not self._origin_ok():
            return self.send_json({"ok": False, "error": "Origine non autorisée"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        n = int(self.headers.get("Content-Length", "0") or 0)
        if parsed.path == "/api/propose":
            if not (self._is_local_client() or self._has_tablet_token()):
                return self.send_json({"ok": False, "error": "Jeton tablette requis"}, 403)
            if n > MAX_JSON_BYTES:
                return self.send_json({"ok": False, "error": "Requête trop volumineuse"}, 413)
            raw_p = self.rfile.read(n) if n > 0 else b"{}"
            try:
                body_p = json.loads(raw_p.decode("utf-8"))
            except Exception:
                return self.send_json({"ok": False, "error": "JSON invalide"}, 400)
            payload = body_p.get("payload")
            if not isinstance(payload, dict) or not payload.get("kind"):
                return self.send_json({"ok": False, "error": "Proposition invalide"}, 400)
            prop = {
                "id": "pr_" + os.urandom(4).hex(),
                "kind": str(payload.get("kind") or ""),
                "label": str(body_p.get("label") or payload.get("ref") or payload.get("title") or "Proposition")[:120],
                "payload": payload,
                "from": str(body_p.get("from") or self.client_address[0])[:40],
                "at": int(time.time() * 1000),
            }
            broadcast_sse({"t": "proposal", "proposal": prop})
            return self.send_json({"ok": True, "proposal": prop})

        if not self._is_local_client():
            return self.send_json({"ok": False, "error": "Accès réservé au poste régie"}, 403)
        if parsed.path.startswith("/api/logo/") or parsed.path == "/api/visuel":
            if n > MAX_IMAGE_BYTES:
                return self.send_json({"ok": False, "error": "Image trop volumineuse (max 25 Mo)"}, 413)
        elif parsed.path == "/api/import-bib":
            if n > MAX_BIB_BYTES:
                return self.send_json({"ok": False, "error": "Fichier .bib trop volumineux (max 50 Mo)"}, 413)
        elif n > MAX_JSON_BYTES:
            return self.send_json({"ok": False, "error": "Requête trop volumineuse"}, 413)
        if parsed.path.startswith("/api/logo/"):
            key = re.sub(r"[^a-z0-9_-]", "", parsed.path[10:].lower())
            if not key or n <= 0:
                return self.send_json({"ok": False}, 400)
            LOGOS_DIR.mkdir(parents=True, exist_ok=True)
            (LOGOS_DIR / key).write_bytes(self.rfile.read(n))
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
            body = {}

        if parsed.path == "/api/cmd":
            if "statePatch" in body:
                update_state(body["statePatch"])
            msg = body.get("msg")
            if isinstance(msg, dict):
                broadcast_sse(msg)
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
        return self.send_json({"error": "Endpoint inconnu"}, 404)

    def serve_media(self, rel: str):
        cfg = load_config()
        mdir = cfg.get("mediaDir", "")
        if not mdir:
            return self.send_error(404)
        root = Path(mdir).resolve()
        target = (root / rel).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return self.send_error(404)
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
            init_esc = (initial or "").replace("'", "''")
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$d.Description = 'Choisir le dossier des médias / affiches'; "
                f"if ('{init_esc}' -and (Test-Path '{init_esc}')) {{ $d.SelectedPath = '{init_esc}' }}; "
                "if ($d.ShowDialog() -eq 'OK') { [Console]::Out.Write($d.SelectedPath) }"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-STA", "-Command", ps],
                creationflags=0x08000000, text=True, timeout=120,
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


def start_server(port=8800, tablet=False):
    global TABLET_MODE, TABLET_TOKEN, LAN_IP
    TABLET_MODE = bool(tablet)
    if TABLET_MODE:
        LAN_IP = detect_lan_ip()
        if not TABLET_TOKEN:
            TABLET_TOKEN = secrets.token_urlsafe(12)
    else:
        LAN_IP = "127.0.0.1"
    OBS_BRIDGE.start()
    bind_host = "0.0.0.0" if TABLET_MODE else "127.0.0.1"
    return Server((bind_host, port), Handler)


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
