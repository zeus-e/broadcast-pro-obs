# -*- coding: utf-8 -*-
"""
youtube_live.py — Moniteur YouTube Live & Live Chat sans clé API.

Récupère l'état du direct (en ligne, spectateurs actuels, titre, likes) et
le fil de commentaires Live Chat directement depuis les pages YouTube publiques
avec validation anti-SSRF stricte (hôtes YouTube officiels uniquement).
"""

from __future__ import annotations

import ipaddress
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Callable, Optional

YT_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
})

YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9_.-]{2,40}$")
API_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{20,80}$")
CLIENT_VER_RE = re.compile(r"^[0-9]+(?:\.[0-9]+){1,4}$")

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_CLIENT_VERSION = "2.20250101.00.00"
MAX_FETCH_BYTES = 4 * 1024 * 1024
MAX_CHAT_MESSAGES = 120


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _validate_yt_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ValueError("Schéma URL refusé (HTTPS YouTube requis)")
    if parsed.username or parsed.password:
        raise ValueError("Identifiants interdits dans l'URL")
    host = (parsed.hostname or "").lower()
    if not host or _is_ip_literal(host) or host not in YT_HOSTS:
        raise ValueError("Hôte refusé (domaine YouTube officiel requis)")
    return url


def parse_live_source(raw: str) -> dict:
    """Normalise un lien, ID vidéo, ID chaîne (UC...) ou @handle YouTube."""
    src = (raw or "").strip()
    if not src:
        raise ValueError("Lien, @handle ou ID YouTube requis")

    if YT_ID_RE.match(src):
        return {
            "kind": "video",
            "video_id": src,
            "watch_url": f"https://www.youtube.com/watch?v={src}",
        }
    if CHANNEL_ID_RE.match(src):
        return {
            "kind": "channel",
            "channel_id": src,
            "watch_url": f"https://www.youtube.com/channel/{src}/live",
        }
    if HANDLE_RE.match(src):
        return {
            "kind": "handle",
            "handle": src,
            "watch_url": f"https://www.youtube.com/{src}/live",
        }

    if "://" not in src and (
        src.lower().startswith("youtube.com/")
        or src.lower().startswith("www.youtube.com/")
        or src.lower().startswith("m.youtube.com/")
        or src.lower().startswith("youtu.be/")
    ):
        src = "https://" + src

    parsed = urllib.parse.urlsplit(src)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Schéma non supporté (utilisez un lien YouTube https://)")
    if parsed.username or parsed.password:
        raise ValueError("Identifiants interdits dans l'URL")
    host = (parsed.hostname or "").lower()
    if not host or _is_ip_literal(host) or host not in YT_HOSTS:
        raise ValueError("Seuls les liens youtube.com et youtu.be sont autorisés")

    path = parsed.path or "/"
    segments = [s for s in path.split("/") if s]

    if host in ("youtu.be", "www.youtu.be"):
        vid = segments[0] if segments else ""
        if not YT_ID_RE.match(vid):
            raise ValueError("ID vidéo youtu.be invalide")
        return {
            "kind": "video",
            "video_id": vid,
            "watch_url": f"https://www.youtube.com/watch?v={vid}",
        }

    if path == "/watch" or (segments and segments[0] == "watch"):
        qs = urllib.parse.parse_qs(parsed.query)
        vid = (qs.get("v") or [""])[0]
        if not YT_ID_RE.match(vid):
            raise ValueError("Paramètre ?v= YouTube invalide")
        return {
            "kind": "video",
            "video_id": vid,
            "watch_url": f"https://www.youtube.com/watch?v={vid}",
        }

    if len(segments) >= 2 and segments[0] in ("live", "shorts", "embed"):
        vid = segments[1]
        if not YT_ID_RE.match(vid):
            raise ValueError(f"ID vidéo /{segments[0]}/ invalide")
        return {
            "kind": "video",
            "video_id": vid,
            "watch_url": f"https://www.youtube.com/watch?v={vid}",
        }

    if segments and segments[0].startswith("@"):
        handle = urllib.parse.unquote(segments[0])
        if not HANDLE_RE.match(handle):
            raise ValueError("Identifiant @chaîne YouTube invalide")
        return {
            "kind": "handle",
            "handle": handle,
            "watch_url": f"https://www.youtube.com/{handle}/live",
        }

    if len(segments) >= 2 and segments[0] == "channel":
        cid = segments[1]
        if not CHANNEL_ID_RE.match(cid):
            raise ValueError("Identifiant channel/UC... invalide")
        return {
            "kind": "channel",
            "channel_id": cid,
            "watch_url": f"https://www.youtube.com/channel/{cid}/live",
        }

    raise ValueError("Format YouTube non reconnu (utilisez /watch?v=..., /live/..., @chaîne ou /channel/UC...)")


def _extract_json_after(text: str, markers: tuple[str, ...]) -> Optional[dict]:
    decoder = json.JSONDecoder()
    for marker in markers:
        idx = text.find(marker)
        while idx != -1:
            pos = idx + len(marker)
            while pos < len(text) and text[pos] in " \t\r\n=":
                pos += 1
            if pos < len(text) and text[pos] == "{":
                try:
                    obj, _ = decoder.raw_decode(text, pos)
                    if isinstance(obj, dict):
                        return obj
                except json.JSONDecodeError:
                    pass
            idx = text.find(marker, idx + len(marker))
    return None


def _runs_to_text(obj: object) -> str:
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj and isinstance(obj["simpleText"], str):
        return obj["simpleText"]
    runs = obj.get("runs")
    if not isinstance(runs, list):
        return ""
    parts: list[str] = []
    for item in runs:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("text"), str):
            parts.append(item["text"])
        elif isinstance(item.get("emoji"), dict):
            emoji = item["emoji"]
            shortcuts = emoji.get("shortcuts")
            if isinstance(shortcuts, list) and shortcuts and isinstance(shortcuts[0], str):
                parts.append(shortcuts[0])
            elif isinstance(emoji.get("emojiId"), str):
                parts.append(emoji["emojiId"])
    return "".join(parts).strip()


def _parse_int_digits(text: str) -> Optional[int]:
    digits = re.sub(r"\D", "", text or "")
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def _extract_chat_continuation(initial_data: Optional[dict]) -> tuple[Optional[str], bool]:
    if not isinstance(initial_data, dict):
        return None, False
    conv = (
        initial_data.get("contents", {})
        .get("twoColumnWatchNextResults", {})
        .get("conversationBar", {})
        .get("liveChatRenderer", {})
    )
    if not isinstance(conv, dict) or not conv:
        return None, False
    is_replay = bool(conv.get("isReplay"))
    for cont in conv.get("continuations", []) or []:
        if not isinstance(cont, dict):
            continue
        for key in (
            "reloadContinuationData",
            "invalidationContinuationData",
            "timedContinuationData",
            "liveChatReplayContinuationData",
        ):
            data = cont.get(key)
            if isinstance(data, dict) and isinstance(data.get("continuation"), str):
                if key == "liveChatReplayContinuationData":
                    is_replay = True
                return data["continuation"], is_replay
    return None, is_replay


def parse_watch_page(html_text: str) -> dict:
    """Extrait l'état Live, apiKey, clientVersion et le token Live Chat d'une page watch."""
    if not html_text:
        return {}

    api_key_m = re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([A-Za-z0-9_-]{20,80})"', html_text)
    ver_m = re.search(r'"INNERTUBE_CLIENT_VERSION"\s*:\s*"([0-9]+(?:\.[0-9]+){1,4})"', html_text)
    api_key = api_key_m.group(1) if api_key_m and API_KEY_RE.match(api_key_m.group(1)) else ""
    client_version = (
        ver_m.group(1)
        if ver_m and CLIENT_VER_RE.match(ver_m.group(1))
        else DEFAULT_CLIENT_VERSION
    )

    player = _extract_json_after(
        html_text,
        ("var ytInitialPlayerResponse =", "window['ytInitialPlayerResponse'] =", "ytInitialPlayerResponse ="),
    )
    initial_data = _extract_json_after(
        html_text,
        ("var ytInitialData =", "window['ytInitialData'] =", "ytInitialData ="),
    )

    video_details = (player or {}).get("videoDetails", {}) if isinstance(player, dict) else {}
    micro = (
        (player or {})
        .get("microformat", {})
        .get("playerMicroformatRenderer", {})
        if isinstance(player, dict)
        else {}
    )
    live_details = micro.get("liveBroadcastDetails", {}) if isinstance(micro, dict) else {}

    video_id = video_details.get("videoId") or ""
    if not YT_ID_RE.match(video_id):
        vid_m = re.search(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', html_text)
        video_id = vid_m.group(1) if vid_m else ""

    title = str(video_details.get("title") or _runs_to_text(micro.get("title")) or "").strip()
    channel_name = str(video_details.get("author") or micro.get("ownerChannelName") or "").strip()

    is_live = bool(video_details.get("isLive")) or bool(live_details.get("isLiveNow"))
    is_live_content = bool(video_details.get("isLiveContent")) or is_live

    viewers: Optional[int] = None
    if isinstance(initial_data, dict):
        primary_contents = (
            initial_data.get("contents", {})
            .get("twoColumnWatchNextResults", {})
            .get("results", {})
            .get("results", {})
            .get("contents", [])
        )
        for block in primary_contents or []:
            if not isinstance(block, dict):
                continue
            vpir = block.get("videoPrimaryInfoRenderer")
            if isinstance(vpir, dict):
                vcr = (vpir.get("viewCount") or {}).get("videoViewCountRenderer", {})
                if isinstance(vcr, dict):
                    if vcr.get("isLive") is True:
                        is_live = True
                    vc_text = _runs_to_text(vcr.get("viewCount")) or str(vcr.get("originalViewCount") or "")
                    parsed_v = _parse_int_digits(vc_text)
                    if parsed_v is not None:
                        viewers = parsed_v
                if not title:
                    title = _runs_to_text(vpir.get("title"))

    if viewers is None and video_details.get("viewCount") is not None:
        viewers = _parse_int_digits(str(video_details.get("viewCount")))

    chat_continuation, is_replay = _extract_chat_continuation(initial_data)

    return {
        "videoId": video_id,
        "title": title,
        "channelName": channel_name,
        "isLive": is_live,
        "isLiveContent": is_live_content,
        "isReplay": is_replay,
        "viewers": viewers,
        "apiKey": api_key,
        "clientVersion": client_version,
        "chatContinuation": chat_continuation or "",
    }


def _parse_chat_item(action: dict) -> Optional[dict]:
    add_action = action.get("addChatItemAction")
    if not isinstance(add_action, dict):
        return None
    item = add_action.get("item")
    if not isinstance(item, dict):
        return None

    kind = "text"
    renderer = item.get("liveChatTextMessageRenderer")
    if not isinstance(renderer, dict):
        renderer = item.get("liveChatPaidMessageRenderer")
        if isinstance(renderer, dict):
            kind = "superchat"
    if not isinstance(renderer, dict):
        renderer = item.get("liveChatMembershipItemRenderer")
        if isinstance(renderer, dict):
            kind = "member"
    if not isinstance(renderer, dict):
        return None

    msg_id = str(renderer.get("id") or "").strip()
    author = _runs_to_text(renderer.get("authorName")) or "Anonyme"
    text = _runs_to_text(renderer.get("message")) or _runs_to_text(renderer.get("headerSubtext"))
    amount = _runs_to_text(renderer.get("purchaseAmountText"))
    if kind == "superchat" and amount and not text:
        text = f"Super Chat {amount}"
    if not text:
        return None

    ts_text = _runs_to_text(renderer.get("timestampText"))
    badges = renderer.get("authorBadges") or []
    role = ""
    for badge in badges:
        if not isinstance(badge, dict):
            continue
        icon_type = (
            badge.get("liveChatAuthorBadgeRenderer", {})
            .get("icon", {})
            .get("iconType", "")
        )
        if icon_type == "OWNER":
            role = "owner"
            break
        if icon_type == "MODERATOR":
            role = "mod"
        elif icon_type == "VERIFIED" and not role:
            role = "verified"

    return {
        "id": msg_id or f"{author}:{ts_text}:{text[:24]}",
        "author": author[:80],
        "text": text[:300],
        "ts": ts_text[:24],
        "kind": kind,
        "amount": amount[:32],
        "role": role,
    }


def parse_chat_response(data: dict) -> tuple[list[dict], Optional[str], int]:
    """Parse la réponse `live_chat/get_live_chat` -> (messages, next_continuation, timeout_ms)."""
    if not isinstance(data, dict):
        return [], None, 4000
    lcc = data.get("continuationContents", {}).get("liveChatContinuation", {})
    if not isinstance(lcc, dict):
        return [], None, 4000

    messages: list[dict] = []
    for action in lcc.get("actions", []) or []:
        if not isinstance(action, dict):
            continue
        parsed = _parse_chat_item(action)
        if parsed:
            messages.append(parsed)

    next_cont: Optional[str] = None
    timeout_ms = 4000
    for cont in lcc.get("continuations", []) or []:
        if not isinstance(cont, dict):
            continue
        for key in (
            "invalidationContinuationData",
            "timedContinuationData",
            "reloadContinuationData",
        ):
            block = cont.get(key)
            if isinstance(block, dict) and isinstance(block.get("continuation"), str):
                next_cont = block["continuation"]
                raw_ms = block.get("timeoutMs")
                if isinstance(raw_ms, (int, float)):
                    timeout_ms = max(2500, min(15000, int(raw_ms)))
                break
        if next_cont:
            break

    return messages, next_cont, timeout_ms


def parse_metadata_response(data: dict) -> dict:
    """Parse la réponse `updated_metadata` -> viewers, likes, title, isLive, continuation."""
    out: dict = {}
    if not isinstance(data, dict):
        return out

    for action in data.get("actions", []) or []:
        if not isinstance(action, dict):
            continue
        if "updateViewershipAction" in action:
            vcr = (
                (action.get("updateViewershipAction") or {})
                .get("viewCount", {})
                .get("videoViewCountRenderer", {})
            )
            if isinstance(vcr, dict):
                if "isLive" in vcr:
                    out["isLive"] = bool(vcr["isLive"])
                vc_text = _runs_to_text(vcr.get("viewCount")) or str(vcr.get("originalViewCount") or "")
                parsed_v = _parse_int_digits(vc_text)
                if parsed_v is not None:
                    out["viewers"] = parsed_v
        elif "updateToggleButtonTextAction" in action:
            act = action.get("updateToggleButtonTextAction") or {}
            if act.get("buttonId") == "TOGGLE_BUTTON_ID_TYPE_LIKE":
                likes_txt = _runs_to_text(act.get("defaultText")) or _runs_to_text(act.get("toggledText"))
                if likes_txt:
                    out["likes"] = likes_txt[:32]
        elif "updateTitleAction" in action:
            title_txt = _runs_to_text((action.get("updateTitleAction") or {}).get("title"))
            if title_txt:
                out["title"] = title_txt[:200]

    cont_block = (data.get("continuation") or {}).get("timedContinuationData", {})
    if isinstance(cont_block, dict):
        if isinstance(cont_block.get("continuation"), str):
            out["continuation"] = cont_block["continuation"]
        if isinstance(cont_block.get("timeoutMs"), (int, float)):
            out["timeoutMs"] = max(4000, min(20000, int(cont_block["timeoutMs"])))

    return out


class YouTubeLiveMonitor:
    """Moniteur thread-safe YouTube Live (statut, spectateurs, commentaires)."""

    def __init__(
        self,
        on_change: Optional[Callable[[dict], None]] = None,
        fetcher: Optional[Callable[[str, Optional[dict]], str]] = None,
    ):
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._on_change = on_change
        self._fetcher = fetcher or self._http_fetch

        self._seen_ids: set[str] = set()
        self._seen_order: deque[str] = deque(maxlen=400)
        self._state: dict = {
            "source": "",
            "videoId": "",
            "watchUrl": "",
            "channelName": "",
            "title": "",
            "connected": False,
            "polling": False,
            "live": False,
            "isReplay": False,
            "chatAvailable": False,
            "viewers": None,
            "likes": "",
            "error": "",
            "messages": [],
            "lastUpdated": 0.0,
        }
        self._api_key = ""
        self._client_version = DEFAULT_CLIENT_VERSION
        self._chat_cont = ""
        self._meta_cont = ""
        self._next_meta_at = 0.0

    @staticmethod
    def _http_fetch(url: str, payload: Optional[dict] = None) -> str:
        safe_url = _validate_yt_url(url)
        headers = {
            "User-Agent": DEFAULT_UA,
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        }
        body: Optional[bytes] = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Origin"] = "https://www.youtube.com"
        req = urllib.request.Request(safe_url, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            final_url = resp.geturl() or safe_url
            _validate_yt_url(final_url)
            raw = resp.read(MAX_FETCH_BYTES)
        return raw.decode("utf-8", errors="replace")

    def status(self) -> dict:
        with self._lock:
            snap = dict(self._state)
            snap["messages"] = list(self._state["messages"])
            return snap

    def _emit_change(self) -> None:
        if self._on_change:
            try:
                self._on_change(self.status())
            except Exception:
                pass

    def _append_messages(self, items: list[dict]) -> bool:
        added = False
        with self._lock:
            msgs = list(self._state["messages"])
            for msg in items:
                mid = msg.get("id") or ""
                if not mid or mid in self._seen_ids:
                    continue
                if len(self._seen_order) == self._seen_order.maxlen:
                    oldest = self._seen_order.popleft()
                    self._seen_ids.discard(oldest)
                self._seen_ids.add(mid)
                self._seen_order.append(mid)
                msgs.append(msg)
                added = True
            if len(msgs) > MAX_CHAT_MESSAGES:
                msgs = msgs[-MAX_CHAT_MESSAGES:]
            if added:
                self._state["messages"] = msgs
                self._state["lastUpdated"] = time.time()
        return added

    def _load_watch_page(self, watch_url: str) -> dict:
        html_text = self._fetcher(watch_url, None)
        info = parse_watch_page(html_text)
        if not info.get("videoId"):
            raise ValueError("Aucun direct ou vidéo YouTube détecté sur cette page")
        return info

    def connect(self, raw_source: str) -> dict:
        parsed = parse_live_source(raw_source)
        self.disconnect()

        info = self._load_watch_page(parsed["watch_url"])
        vid = info["videoId"]
        watch_url = f"https://www.youtube.com/watch?v={vid}"

        with self._lock:
            self._seen_ids.clear()
            self._seen_order.clear()
            self._api_key = info.get("apiKey") or ""
            self._client_version = info.get("clientVersion") or DEFAULT_CLIENT_VERSION
            self._chat_cont = info.get("chatContinuation") or ""
            self._meta_cont = ""
            self._next_meta_at = 0.0
            self._state = {
                "source": raw_source.strip(),
                "videoId": vid,
                "watchUrl": watch_url,
                "channelName": info.get("channelName") or "",
                "title": info.get("title") or "",
                "connected": True,
                "polling": bool(self._api_key),
                "live": bool(info.get("isLive")),
                "isReplay": bool(info.get("isReplay")),
                "chatAvailable": bool(self._chat_cont and self._api_key),
                "viewers": info.get("viewers"),
                "likes": "",
                "error": "",
                "messages": [],
                "lastUpdated": time.time(),
            }
            self._stop.clear()
            if self._api_key:
                self._thread = threading.Thread(
                    target=self._poll_loop,
                    name="YouTubeLivePoll",
                    daemon=True,
                )
                self._thread.start()

        self._emit_change()
        return self.status()

    def refresh(self) -> dict:
        with self._lock:
            src = self._state.get("source") or self._state.get("watchUrl")
        if not src:
            raise ValueError("Aucune source YouTube connectée")
        return self.connect(src)

    def clear_chat(self) -> dict:
        with self._lock:
            self._state["messages"] = []
            self._state["lastUpdated"] = time.time()
        self._emit_change()
        return self.status()

    def disconnect(self) -> dict:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        self._thread = None
        with self._lock:
            self._api_key = ""
            self._chat_cont = ""
            self._meta_cont = ""
            self._state["connected"] = False
            self._state["polling"] = False
            self._state["live"] = False
            self._state["chatAvailable"] = False
            self._state["viewers"] = None
            self._state["error"] = ""
            self._state["lastUpdated"] = time.time()
        self._emit_change()
        return self.status()

    def _innertube_ctx(self) -> dict:
        return {
            "client": {
                "clientName": "WEB",
                "clientVersion": self._client_version,
                "hl": "fr",
                "gl": "FR",
            }
        }

    def _poll_once(self) -> tuple[bool, int]:
        changed = False
        wait_ms = 5000
        now = time.time()

        with self._lock:
            api_key = self._api_key
            vid = self._state.get("videoId") or ""
            chat_cont = self._chat_cont
            meta_cont = self._meta_cont
            due_meta = now >= self._next_meta_at

        if not api_key or not vid:
            return False, 5000

        if chat_cont:
            url = (
                "https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key="
                + urllib.parse.quote(api_key, safe="")
            )
            payload = {"context": self._innertube_ctx(), "continuation": chat_cont}
            raw = self._fetcher(url, payload)
            data = json.loads(raw)
            msgs, next_cont, timeout_ms = parse_chat_response(data)
            wait_ms = timeout_ms
            if self._append_messages(msgs):
                changed = True
            with self._lock:
                self._chat_cont = next_cont or ""
                self._state["chatAvailable"] = bool(next_cont)

        if due_meta:
            m_url = (
                "https://www.youtube.com/youtubei/v1/updated_metadata?key="
                + urllib.parse.quote(api_key, safe="")
            )
            m_payload: dict = {"context": self._innertube_ctx()}
            if meta_cont:
                m_payload["continuation"] = meta_cont
            else:
                m_payload["videoId"] = vid
            raw_m = self._fetcher(m_url, m_payload)
            meta = parse_metadata_response(json.loads(raw_m))
            with self._lock:
                if "viewers" in meta and meta["viewers"] != self._state.get("viewers"):
                    self._state["viewers"] = meta["viewers"]
                    changed = True
                if "isLive" in meta and meta["isLive"] != self._state.get("live"):
                    self._state["live"] = meta["isLive"]
                    changed = True
                if "likes" in meta and meta["likes"] != self._state.get("likes"):
                    self._state["likes"] = meta["likes"]
                    changed = True
                if "title" in meta and meta["title"] != self._state.get("title"):
                    self._state["title"] = meta["title"]
                    changed = True
                self._meta_cont = meta.get("continuation") or self._meta_cont
                self._next_meta_at = time.time() + (meta.get("timeoutMs", 8000) / 1000.0)
                self._state["lastUpdated"] = time.time()

        return changed, wait_ms

    def _poll_loop(self) -> None:
        errors = 0
        while not self._stop.is_set():
            wait_ms = 5000
            try:
                changed, wait_ms = self._poll_once()
                if errors > 0:
                    errors = 0
                    with self._lock:
                        self._state["error"] = ""
                    changed = True
                if changed:
                    self._emit_change()
            except (urllib.error.URLError, ValueError, json.JSONDecodeError, OSError) as exc:
                errors += 1
                with self._lock:
                    self._state["error"] = f"Connexion YouTube interrompue ({type(exc).__name__})"
                self._emit_change()
                wait_ms = min(20000, 3000 * errors)
            self._stop.wait(wait_ms / 1000.0)
