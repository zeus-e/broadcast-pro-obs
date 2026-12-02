#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
licence.py — Vérification de licence hors ligne (MCCS Broadcast Pro).
Ne contient QUE la clé publique RSA : impossible de forger une clé sans la clé privée vendeur.
"""
import base64
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

# Clé publique RSA-1024 uniquement (e, n)
PUBLIC_E = 65537
PUBLIC_N = int(
    "0x5adc71abe6ebe3ef645dc83fddb1d810b0b3cedbc0c3cb22e5eefd9c5e83f8ae"
    "0224a26c912e35a9316b70d40441b6af5d570e4d071bf5ca0478d70e7cf5c7b5c3"
    "af7b178608bcfb031a0f900d6613c910150141ccbb3370baaece837792d9d63bbc"
    "ad1f1b22dea4406905465b685c3c424ef103046c2a3a544f77e97cdb6e03",
    16,
)

def resolve_dirs():
    """Retourne (EXE_DIR, DATA_DIR) : mode portable par défaut, ou %LOCALAPPDATA%\\BroadcastPro sous Program Files."""
    if not getattr(sys, "frozen", False):
        here = Path(__file__).resolve().parent
        return here, here
    exe_dir = Path(sys.executable).resolve().parent
    if (exe_dir / "data").exists() or (exe_dir / "licence.key").exists():
        return exe_dir, exe_dir
    pf = [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")]
    in_pf = any(p and str(exe_dir).lower().startswith(p.lower()) for p in pf)
    if not in_pf:
        try:
            probe = exe_dir / ".write_test"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            return exe_dir, exe_dir
        except OSError:
            pass
    app_data = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "BroadcastPro"
    app_data.mkdir(parents=True, exist_ok=True)
    return exe_dir, app_data


EXE_DIR, DATA_DIR = resolve_dirs()
LICENCE_FILE = DATA_DIR / "licence.key"


def _digest_int(payload_b64: str) -> int:
    raw = payload_b64.encode("ascii")
    h1 = hashlib.sha512(b"MCCS-PRO-V1-A|" + raw).digest()
    h2 = hashlib.sha512(b"MCCS-PRO-V1-B|" + raw).digest()
    return int.from_bytes((h1 + h2)[:120], "big") % PUBLIC_N


def _b64u_decode(s: str) -> bytes:
    s = s.strip()
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def machine_id() -> str:
    """Empreinte machine stable et anonymisée (pour licences mono-poste éventuelles)."""
    parts = [platform.node(), platform.machine(), os.environ.get("COMPUTERNAME", "")]
    if sys.platform.startswith("win"):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
                parts.append(str(winreg.QueryValueEx(k, "MachineGuid")[0]))
        except Exception:
            pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12].upper()


def verify_key(key_str: str) -> dict:
    """Retourne {valid, info, error} sans accès réseau."""
    k = (key_str or "").strip()
    if not k.startswith("MCCS1-") or "." not in k:
        return {"valid": False, "error": "Format de clé invalide (doit commencer par MCCS1-)."}
    try:
        body = k[6:]
        payload_b64, sig_b64 = body.split(".", 1)
        sig_int = int.from_bytes(_b64u_decode(sig_b64), "big")
        if pow(sig_int, PUBLIC_E, PUBLIC_N) != _digest_int(payload_b64):
            return {"valid": False, "error": "Signature de licence invalide ou clé modifiée."}
        info = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
    except Exception:
        return {"valid": False, "error": "Clé de licence corrompue."}

    hw = (info.get("hw") or "").strip().upper()
    if hw and hw != machine_id():
        return {"valid": False, "error": f"Cette clé est liée à un autre poste (attendu {hw}, ce PC {machine_id()})."}

    exp = (info.get("exp") or "PERMANENT").strip().upper()
    if exp != "PERMANENT":
        today = datetime.date.today().isoformat()
        if today > exp:
            return {"valid": False, "error": f"Licence expirée depuis le {exp}."}

    return {"valid": True, "info": info, "error": ""}


def status() -> dict:
    mid = machine_id()
    if LICENCE_FILE.exists():
        raw = LICENCE_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        res = verify_key(raw)
        if res["valid"]:
            return {"active": True, "mode": "OPEN_SOURCE", "machineId": mid, "info": res["info"], "error": ""}
    return {
        "active": True,
        "mode": "OPEN_SOURCE",
        "machineId": mid,
        "info": {"eglise": "Édition Gratuite & Open Source (MIT)", "ville": "", "exp": "PERMANENT"},
        "error": "",
    }


def activate(key_str: str) -> dict:
    res = verify_key(key_str)
    if not res["valid"]:
        return {"ok": False, "error": res["error"], **status()}
    LICENCE_FILE.write_text(key_str.strip() + "\n", encoding="utf-8")
    return {"ok": True, **status()}
