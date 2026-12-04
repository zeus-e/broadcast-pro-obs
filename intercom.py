# -*- coding: utf-8 -*-
"""
intercom.py — Messagerie Intercom Église (WhatsApp Régie + Tablette Chaire).

Stockage strictement séparé :
  - Permanent sur disque (intercom_directory.json) : comptes membres (PIN haché
    SHA-256 salé, jamais en clair) et groupes d'équipe.
  - 100 % éphémère en RAM : sessions actives, présence en ligne et tous les
    messages (privés 1-à-1 et groupes). Tout est automatiquement effacé à chaque
    redémarrage du logiciel pour ne jamais remplir le cache ni le disque.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

VALID_ROLES = {
    "regie": "Régie",
    "chaire": "Chaire / Modérateur",
    "musicien": "Musicien",
    "chantre": "Chantre",
    "sono": "Sono / Technique",
    "camera": "Caméra",
    "accueil": "Accueil",
}

DEFAULT_GROUPS = [
    {"id": "grp_general", "name": "Général Équipe", "icon": "📢", "memberIds": ["*"], "builtin": True},
    {"id": "grp_chaire", "name": "Chaire & Modérateur", "icon": "🎤", "memberIds": ["*"], "builtin": True},
    {"id": "grp_louange", "name": "Louange & Musiciens", "icon": "🎵", "memberIds": ["*"], "builtin": True},
    {"id": "grp_sono", "name": "Sono & Technique", "icon": "🎚", "memberIds": ["*"], "builtin": True},
]

MAX_MSGS_PER_ROOM = 120
MAX_FAILS_WINDOW_S = 60.0
MAX_FAILS_COUNT = 10
PIN_RE = re.compile(r"^\d{4,8}$")


def _atomic_write(path: Path, text: str) -> None:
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


def _hash_pin(pin: str, salt: Optional[str] = None) -> tuple[str, str]:
    s = salt or secrets.token_hex(8)
    digest = hashlib.sha256(f"{s}:{pin}".encode("utf-8")).hexdigest()
    return s, digest


def _verify_pin(pin: str, salt: str, digest: str) -> bool:
    if not pin or not salt or not digest:
        return False
    _, cand = _hash_pin(pin, salt)
    return hmac.compare_digest(cand, digest)


def dm_room_id(id_a: str, id_b: str) -> str:
    a, b = sorted([str(id_a), str(id_b)])
    return f"dm:{a}:{b}"


class IntercomManager:
    """Gestionnaire thread-safe comptes permanents + messages 100% RAM."""

    def __init__(self, directory_file: Path):
        self._file = Path(directory_file)
        self._lock = threading.RLock()
        self._members: list[dict] = []
        self._groups: list[dict] = []

        # État 100 % RAM — jamais écrit sur disque
        self._messages: dict[str, deque] = {}
        self._sessions: dict[str, dict] = {}
        self._sse_subs: dict[queue.Queue, str] = {}
        self._last_seen: dict[str, float] = {}
        self._login_fails: dict[str, deque] = {}

        self._load_directory()

    def _ensure_defaults(self) -> bool:
        changed = False
        if not any(m.get("id") == "regie" for m in self._members):
            self._members.insert(0, {
                "id": "regie",
                "name": "Régie OBS",
                "role": "regie",
                "builtin": True,
                "pinSalt": "",
                "pinHash": "",
            })
            changed = True
        if not self._groups:
            self._groups = [dict(g) for g in DEFAULT_GROUPS]
            changed = True
        return changed

    def _load_directory(self) -> None:
        with self._lock:
            self._members = []
            self._groups = []
            if self._file.exists():
                try:
                    raw = json.loads(self._file.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        for m in raw.get("members") or []:
                            if isinstance(m, dict) and m.get("id") and m.get("name"):
                                self._members.append({
                                    "id": str(m["id"])[:40],
                                    "name": str(m["name"])[:60],
                                    "role": m["role"] if m.get("role") in VALID_ROLES else "accueil",
                                    "builtin": bool(m.get("builtin")),
                                    "pinSalt": str(m.get("pinSalt") or ""),
                                    "pinHash": str(m.get("pinHash") or ""),
                                })
                        for g in raw.get("groups") or []:
                            if isinstance(g, dict) and g.get("id") and g.get("name"):
                                mids = [str(x) for x in (g.get("memberIds") or ["*"]) if x]
                                self._groups.append({
                                    "id": str(g["id"])[:40],
                                    "name": str(g["name"])[:60],
                                    "icon": str(g.get("icon") or "💬")[:8],
                                    "memberIds": mids or ["*"],
                                    "builtin": bool(g.get("builtin")),
                                })
                except Exception:
                    self._members = []
                    self._groups = []
            if self._ensure_defaults():
                self._save_directory_locked()

    def _save_directory_locked(self) -> None:
        payload = {"members": self._members, "groups": self._groups}
        _atomic_write(self._file, json.dumps(payload, ensure_ascii=False, indent=2))

    def _is_online_locked(self, member_id: str, now_ts: float) -> bool:
        if member_id == "regie":
            return True
        if member_id in self._sse_subs.values():
            return True
        return (now_ts - self._last_seen.get(member_id, 0.0)) <= 60.0

    @staticmethod
    def _public_member(m: dict, online: bool = False) -> dict:
        return {
            "id": m["id"],
            "name": m["name"],
            "role": m["role"],
            "roleLabel": VALID_ROLES.get(m["role"], m["role"]),
            "builtin": bool(m.get("builtin")),
            "online": online,
        }

    def public_directory(self) -> dict:
        with self._lock:
            now_ts = time.time()
            return {
                "members": [
                    self._public_member(m, self._is_online_locked(m["id"], now_ts))
                    for m in self._members
                ],
                "roles": dict(VALID_ROLES),
            }

    def _broadcast_locked(self, msg: dict, room_id: Optional[str] = None) -> None:
        raw = json.dumps(msg, ensure_ascii=False)
        data = f"data: {raw}\n\n".encode("utf-8")
        dead: list[queue.Queue] = []
        for q, sub_mid in list(self._sse_subs.items()):
            if room_id and not self._can_access_room_locked(sub_mid, room_id):
                continue
            try:
                q.put_nowait(data)
            except queue.Full:
                dead.append(q)
        for q in dead:
            self._sse_subs.pop(q, None)
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(None)
            except queue.Full:
                pass

    def _broadcast_directory_locked(self) -> None:
        now_ts = time.time()
        members_pub = [
            self._public_member(m, self._is_online_locked(m["id"], now_ts))
            for m in self._members
        ]
        self._broadcast_locked({
            "t": "directory",
            "members": members_pub,
            "groups": [dict(g) for g in self._groups],
        })

    def add_member(self, name: str, role: str, pin: str = "") -> dict:
        clean_name = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
        if len(clean_name) < 2:
            raise ValueError("Nom du membre requis (min 2 caractères)")
        clean_role = str(role or "").strip().lower()
        if clean_role not in VALID_ROLES or clean_role == "regie":
            raise ValueError("Rôle invalide")
        clean_pin = str(pin or "").strip()
        if not clean_pin:
            clean_pin = f"{secrets.randbelow(10000):04d}"
        elif not PIN_RE.match(clean_pin):
            raise ValueError("Le code PIN doit contenir 4 à 8 chiffres")

        salt, digest = _hash_pin(clean_pin)
        mid = "mb_" + secrets.token_hex(4)
        rec = {
            "id": mid,
            "name": clean_name,
            "role": clean_role,
            "builtin": False,
            "pinSalt": salt,
            "pinHash": digest,
        }
        with self._lock:
            self._members.append(rec)
            self._save_directory_locked()
            self._broadcast_directory_locked()
            pub = self._public_member(rec, False)
        return {"member": pub, "pin": clean_pin}

    def update_member(self, member_id: str, name: str = "", role: str = "") -> dict:
        with self._lock:
            m = next((x for x in self._members if x["id"] == member_id), None)
            if not m:
                raise ValueError("Membre introuvable")
            if m.get("builtin"):
                raise ValueError("Ce compte système ne peut pas être modifié ici")
            if name.strip():
                m["name"] = re.sub(r"\s+", " ", name).strip()[:60]
            if role.strip().lower() in VALID_ROLES and role.strip().lower() != "regie":
                m["role"] = role.strip().lower()
            self._save_directory_locked()
            self._broadcast_directory_locked()
            return self._public_member(m, self._is_online_locked(m["id"], time.time()))

    def delete_member(self, member_id: str) -> None:
        with self._lock:
            m = next((x for x in self._members if x["id"] == member_id), None)
            if not m:
                raise ValueError("Membre introuvable")
            if m.get("builtin"):
                raise ValueError("Impossible de supprimer le compte Régie")
            self._members = [x for x in self._members if x["id"] != member_id]
            for g in self._groups:
                if member_id in g.get("memberIds", []):
                    g["memberIds"] = [x for x in g["memberIds"] if x != member_id]
            for tok in [t for t, s in self._sessions.items() if s["memberId"] == member_id]:
                self._sessions.pop(tok, None)
            self._save_directory_locked()
            self._broadcast_directory_locked()

    def reset_pin(self, member_id: str, pin: str = "") -> dict:
        clean_pin = str(pin or "").strip()
        if not clean_pin:
            clean_pin = f"{secrets.randbelow(10000):04d}"
        elif not PIN_RE.match(clean_pin):
            raise ValueError("Le code PIN doit contenir 4 à 8 chiffres")
        salt, digest = _hash_pin(clean_pin)
        with self._lock:
            m = next((x for x in self._members if x["id"] == member_id), None)
            if not m or m.get("builtin"):
                raise ValueError("Membre introuvable")
            m["pinSalt"] = salt
            m["pinHash"] = digest
            for tok in [t for t, s in self._sessions.items() if s["memberId"] == member_id]:
                self._sessions.pop(tok, None)
            self._save_directory_locked()
            pub = self._public_member(m, self._is_online_locked(m["id"], time.time()))
        return {"member": pub, "pin": clean_pin}

    def add_group(self, name: str, icon: str = "💬", member_ids: Optional[list[str]] = None) -> dict:
        clean_name = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
        if len(clean_name) < 2:
            raise ValueError("Nom du groupe requis")
        clean_icon = (str(icon or "💬").strip() or "💬")[:8]
        with self._lock:
            valid_ids = {m["id"] for m in self._members}
            if not member_ids or "*" in member_ids:
                mids = ["*"]
            else:
                mids = sorted({str(x) for x in member_ids if x in valid_ids} | {"regie"})
            grp = {
                "id": "grp_" + secrets.token_hex(4),
                "name": clean_name,
                "icon": clean_icon,
                "memberIds": mids,
                "builtin": False,
            }
            self._groups.append(grp)
            self._save_directory_locked()
            self._broadcast_directory_locked()
            return dict(grp)

    def update_group(self, group_id: str, name: str = "", icon: str = "", member_ids: Optional[list[str]] = None) -> dict:
        with self._lock:
            g = next((x for x in self._groups if x["id"] == group_id), None)
            if not g:
                raise ValueError("Groupe introuvable")
            if name.strip():
                g["name"] = re.sub(r"\s+", " ", name).strip()[:60]
            if icon.strip():
                g["icon"] = icon.strip()[:8]
            if member_ids is not None:
                valid_ids = {m["id"] for m in self._members}
                g["memberIds"] = ["*"] if "*" in member_ids else sorted({str(x) for x in member_ids if x in valid_ids} | {"regie"})
            self._save_directory_locked()
            self._broadcast_directory_locked()
            return dict(g)

    def delete_group(self, group_id: str) -> None:
        with self._lock:
            g = next((x for x in self._groups if x["id"] == group_id), None)
            if not g:
                raise ValueError("Groupe introuvable")
            if g.get("builtin"):
                raise ValueError("Impossible de supprimer un groupe par défaut")
            self._groups = [x for x in self._groups if x["id"] != group_id]
            self._messages.pop(group_id, None)
            self._save_directory_locked()
            self._broadcast_directory_locked()

    def login(self, member_id: str, pin: str, client_ip: str = "") -> dict:
        ip = str(client_ip or "unknown")
        now_m = time.monotonic()
        with self._lock:
            fails = self._login_fails.setdefault(ip, deque())
            while fails and (now_m - fails[0]) > MAX_FAILS_WINDOW_S:
                fails.popleft()
            if len(fails) >= MAX_FAILS_COUNT:
                raise PermissionError("Trop de tentatives. Patientez 1 minute.")

            m = next((x for x in self._members if x["id"] == member_id), None)
            if not m or m["id"] == "regie":
                fails.append(now_m)
                raise ValueError("Membre introuvable ou réservé au poste régie")
            if not _verify_pin(str(pin or "").strip(), m.get("pinSalt", ""), m.get("pinHash", "")):
                fails.append(now_m)
                raise ValueError("Code PIN incorrect")

            fails.clear()
            token = secrets.token_urlsafe(24)
            now_t = time.time()
            self._sessions[token] = {"memberId": m["id"], "createdAt": now_t, "lastSeen": now_t}
            self._last_seen[m["id"]] = now_t
            self._broadcast_directory_locked()
            return {
                "token": token,
                "member": self._public_member(m, True),
            }

    def logout(self, token: str) -> None:
        with self._lock:
            sess = self._sessions.pop(token, None)
            if sess:
                mid = sess["memberId"]
                self._last_seen.pop(mid, None)
                self._broadcast_directory_locked()

    def resolve_session(self, token: str = "", is_local: bool = False) -> Optional[dict]:
        with self._lock:
            if token:
                sess = self._sessions.get(token)
                if sess:
                    mid = sess["memberId"]
                    m = next((x for x in self._members if x["id"] == mid), None)
                    if m:
                        now_t = time.time()
                        sess["lastSeen"] = now_t
                        self._last_seen[mid] = now_t
                        return m
            if is_local:
                return next((x for x in self._members if x["id"] == "regie"), None)
            return None

    def _can_access_room_locked(self, member_id: str, room_id: str) -> bool:
        if not member_id or not room_id:
            return False
        if room_id.startswith("dm:"):
            parts = room_id.split(":")
            return len(parts) == 3 and parts[1] != parts[2] and member_id in (parts[1], parts[2])
        grp = next((g for g in self._groups if g["id"] == room_id), None)
        if not grp:
            return False
        mids = grp.get("memberIds") or []
        return "*" in mids or member_id in mids

    def can_access_room(self, member_id: str, room_id: str) -> bool:
        with self._lock:
            return self._can_access_room_locked(member_id, room_id)

    def get_state_for(self, member_id: str) -> dict:
        with self._lock:
            now_ts = time.time()
            me_rec = next((x for x in self._members if x["id"] == member_id), None)
            if not me_rec:
                raise ValueError("Compte introuvable")
            visible_groups = [
                dict(g) for g in self._groups
                if self._can_access_room_locked(member_id, g["id"])
            ]
            visible_rooms: dict[str, list[dict]] = {}
            for rid, dq in self._messages.items():
                if self._can_access_room_locked(member_id, rid):
                    visible_rooms[rid] = list(dq)
            return {
                "me": self._public_member(me_rec, True),
                "members": [
                    self._public_member(m, self._is_online_locked(m["id"], now_ts))
                    for m in self._members
                ],
                "groups": visible_groups,
                "rooms": visible_rooms,
            }

    def send_message(
        self,
        member_id: str,
        room_type: str,
        target_id: str,
        text: str,
        urgent: bool = False,
    ) -> dict:
        clean_txt = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(text or "")).strip()[:500]
        if not clean_txt:
            raise ValueError("Message vide")
        rtype = str(room_type or "").strip().lower()
        tgt = str(target_id or "").strip()

        with self._lock:
            sender = next((x for x in self._members if x["id"] == member_id), None)
            if not sender:
                raise ValueError("Expéditeur introuvable")

            if rtype == "dm":
                other = next((x for x in self._members if x["id"] == tgt), None)
                if not other or tgt == member_id:
                    raise ValueError("Destinataire introuvable")
                room_id = dm_room_id(member_id, tgt)
            elif rtype == "group":
                room_id = tgt
                if not self._can_access_room_locked(member_id, room_id):
                    raise PermissionError("Accès refusé à ce groupe")
            else:
                raise ValueError("Type de salon invalide")

            now_t = time.time()
            msg = {
                "id": "ic_" + secrets.token_hex(5),
                "roomId": room_id,
                "roomType": rtype,
                "fromId": sender["id"],
                "fromName": sender["name"],
                "fromRole": sender["role"],
                "fromRoleLabel": VALID_ROLES.get(sender["role"], sender["role"]),
                "text": clean_txt,
                "urgent": bool(urgent),
                "at": int(now_t * 1000),
                "timeStr": time.strftime("%H:%M", time.localtime(now_t)),
            }
            dq = self._messages.setdefault(room_id, deque(maxlen=MAX_MSGS_PER_ROOM))
            dq.append(msg)
            self._last_seen[member_id] = now_t
            self._broadcast_locked({"t": "msg", "roomId": room_id, "message": msg}, room_id=room_id)
            return msg

    def clear_messages(self) -> None:
        with self._lock:
            self._messages.clear()
            self._broadcast_locked({"t": "cleared"})

    def subscribe(self, member_id: str) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=150)
        with self._lock:
            self._sse_subs[q] = member_id
            self._last_seen[member_id] = time.time()
            self._broadcast_directory_locked()
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            mid = self._sse_subs.pop(q, None)
            if mid:
                self._broadcast_directory_locked()

    def broadcast_stage_timer(self, payload: dict) -> None:
        if not isinstance(payload, dict):
            return
        with self._lock:
            self._broadcast_locked({"t": "stageTimer", "payload": payload})

    def close_all(self) -> None:
        with self._lock:
            for q in list(self._sse_subs.keys()):
                try:
                    q.put_nowait(None)
                except queue.Full:
                    pass
            self._sse_subs.clear()
            self._sessions.clear()
            self._messages.clear()
