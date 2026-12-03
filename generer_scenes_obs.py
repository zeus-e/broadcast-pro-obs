#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generer_scenes_obs.py — Analyse votre OBS Studio (lecture seule) et génère :

  1. obs/analyse_obs.md                      inventaire : collections, scènes, caméras, sources audio, images
  2. obs/<Collection>_MCCS_copie.json        COPIE SÉCURISÉE de chaque collection existante, avec nos sources
                                             « MCCS Overlay » (visible) et « MCCS Programme » (masqué, œil à cocher)
                                             ajoutées PAR-DESSUS toutes vos scènes. L'original n'est JAMAIS modifié.
  3. collection_scenes_obs.json              collection modèle : 7 scènes + scène imbriquée « Caméra » + audio global

Utilisation :
    python generer_scenes_obs.py                       # scan + génération dans ce dossier (aucune écriture dans OBS)
    python generer_scenes_obs.py --installer           # copie aussi les fichiers générés dans le dossier des scènes d'OBS
                                                       # (sous un NOUVEAU nom, sans jamais écraser un fichier existant)
    python generer_scenes_obs.py --base http://localhost:8800

Fermez OBS avant --installer (OBS réécrit ses fichiers à la fermeture), puis rouvrez OBS :
menu « Collection de scènes » → choisissez la copie.
"""
import argparse
import configparser
import copy
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANVAS_UUID = "6c69626f-6273-4c00-9d88-c5136d61696e"
PALETTE_NUIT_ABGR = 0xFF000000 | (0x5E << 16) | (0x1A << 8) | 0x14   # #141A5E → ABGR
WHITE_ABGR = 0xFFFFFFFF
PLAT = "win" if sys.platform.startswith("win") else "mac" if sys.platform == "darwin" else "linux"


def scenes_dir() -> Path:
    if PLAT == "win":
        return Path(os.environ.get("APPDATA", "")) / "obs-studio" / "basic" / "scenes"
    if PLAT == "mac":
        return Path.home() / "Library" / "Application Support" / "obs-studio" / "basic" / "scenes"
    return Path.home() / ".config" / "obs-studio" / "basic" / "scenes"


# --------------------------------------------------------------------------- briques OBS
def new_uuid():
    return str(uuid.uuid4())


def base_source(name, kind, settings=None, **extra):
    s = {
        "prev_ver": 553648131, "name": name, "uuid": new_uuid(), "id": kind, "versioned_id": extra.pop("versioned_id", kind),
        "settings": settings or {}, "mixers": 0, "sync": 0, "flags": 0, "volume": 1.0, "balance": 0.5, "enabled": True,
        "muted": False, "push-to-mute": False, "push-to-mute-delay": 0, "push-to-talk": False, "push-to-talk-delay": 0,
        "hotkeys": {}, "deinterlace_mode": 0, "deinterlace_field_order": 0, "monitoring_type": 0, "monitoring_enabled": False,
        "private_settings": {},
    }
    s.update(extra)
    return s


def browser_source(name, url, w=1920, h=1080, reroute_audio=True):
    return base_source(name, "browser_source", {
        "url": url, "width": w, "height": h, "fps": 30, "fps_custom": False, "is_local_file": False,
        "css": "body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }",
        "shutdown": False, "restart_when_active": False, "reroute_audio": bool(reroute_audio)})


def scene_item(src, item_id, visible=True, locked=False):
    return {
        "name": src["name"], "source_uuid": src["uuid"], "visible": visible, "locked": locked, "rot": 0.0,
        "scale_ref": {"x": 1920.0, "y": 1080.0}, "align": 5, "bounds_type": 0, "bounds_align": 0, "bounds_crop": False,
        "crop_left": 0, "crop_top": 0, "crop_right": 0, "crop_bottom": 0, "id": item_id, "group_item_backup": False,
        "pos": {"x": 0.0, "y": 0.0}, "pos_rel": {"x": -1.7777777910232544, "y": -1.0},
        "scale": {"x": 1.0, "y": 1.0}, "scale_rel": {"x": 1.0, "y": 1.0},
        "bounds": {"x": 0.0, "y": 0.0}, "bounds_rel": {"x": 0.0, "y": 0.0},
        "scale_filter": "disable", "blend_method": "default", "blend_type": "normal",
        "show_transition": {"duration": 0}, "hide_transition": {"duration": 0}, "private_settings": {},
    }


def hotkeys_for(ids):
    h = {"OBSBasic.SelectScene": []}
    for i in ids:
        h[f"libobs.show_scene_item.{i}"] = []
        h[f"libobs.hide_scene_item.{i}"] = []
    return h


def scene_source(name, items=()):
    sc = base_source(name, "scene", {"custom_size": False, "id_counter": 0, "items": []},
                     canvas_uuid=CANVAS_UUID, volume=1.0)
    for src, vis in items:
        add_item(sc, src, vis)
    return sc


def add_item(scene, src, visible=True):
    st = scene["settings"]
    nid = int(st.get("id_counter", len(st["items"]))) + 1
    st["items"].append(scene_item(src, nid, visible))
    st["id_counter"] = nid
    scene["hotkeys"] = hotkeys_for([it["id"] for it in st["items"]])


# --------------------------------------------------------------------------- analyse
CAM_IDS = ("dshow_input", "av_capture_input", "av_capture_input_v2", "v4l2_input")
AUDIO_SRC_IDS = ("wasapi_input_capture", "wasapi_output_capture", "coreaudio_input_capture",
                 "coreaudio_output_capture", "pulse_input_capture", "pulse_output_capture")
CAPTURE_IDS = ("monitor_capture", "window_capture", "game_capture", "display_capture",
               "xshm_input", "pipewire-screen-capture-source")
MEDIA_IDS = ("ffmpeg_source", "media_source", "vlc_source")


def audio_ids():
    return {"win": ("wasapi_output_capture", "wasapi_input_capture", "dshow_input"),
            "mac": ("coreaudio_output_capture", "coreaudio_input_capture", "av_capture_input_v2"),
            "linux": ("pulse_output_capture", "pulse_input_capture", "v4l2_input")}[PLAT]


def _is_ndi(src: dict) -> bool:
    return "ndi" in str(src.get("id", "")).lower()


def _is_mccs_file(path: Path) -> bool:
    return "MCCS" in path.stem or path.stem in ("Culte_MCCS_Grenoble", "collection_scenes_obs")


def active_obs_collection(sdir: Path) -> str:
    """Read OBS global/user ini (read-only) to find the currently active collection name."""
    obs_root = sdir.parent.parent
    for fname in ("user.ini", "global.ini"):
        ini = obs_root / fname
        if not ini.is_file():
            continue
        try:
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(ini, encoding="utf-8-sig")
            if cp.has_section("Basic"):
                val = cp.get("Basic", "SceneCollection", fallback="").strip()
                if val:
                    return val
                fval = cp.get("Basic", "SceneCollectionFile", fallback="").strip()
                if fval:
                    return fval
        except Exception:
            pass
    return ""


def inventory(path: Path):
    j = json.loads(path.read_text(encoding="utf-8"))
    srcs = j.get("sources", [])
    by = lambda *ids: [s for s in srcs if s.get("id") in ids]
    src_map = {s.get("name"): s for s in srcs if s.get("name")}
    ndi_srcs = [s for s in srcs if _is_ndi(s)]
    cap_srcs = by(*CAPTURE_IDS)
    stream_srcs = by(*MEDIA_IDS)
    browser_srcs = by("browser_source")
    cam_srcs = by(*CAM_IDS)
    aud_srcs = by(*AUDIO_SRC_IDS)

    scene_details = []
    missing_overlay = []
    for sc in by("scene"):
        items = (sc.get("settings") or {}).get("items") or []
        vids, auds = [], []
        has_ov = False
        has_pg = False
        for it in items:
            if not it.get("visible", True):
                continue
            s = src_map.get(it.get("name"))
            if not s:
                continue
            sid = s.get("id", "")
            if sid in CAM_IDS or _is_ndi(s) or sid in CAPTURE_IDS:
                vids.append(s["name"])
            elif sid in AUDIO_SRC_IDS:
                auds.append(s["name"])
            elif sid == "browser_source":
                url = str((s.get("settings") or {}).get("url", "")).lower()
                if "overlay.html" in url or "mccs" in s.get("name", "").lower():
                    has_ov = True
                if "programme.html" in url:
                    has_pg = True
        scene_details.append({
            "name": sc.get("name", ""),
            "videos": vids,
            "audios": auds,
            "has_overlay": has_ov,
            "has_programme": has_pg,
            "items": len(items),
        })
        if not has_ov:
            missing_overlay.append(sc.get("name", ""))

    return {
        "file": path.name,
        "name": j.get("name", path.stem),
        "scenes": [s["name"] for s in by("scene")],
        "cameras": [(s["name"], str(s.get("settings", {}).get("video_device_id") or s.get("settings", {}).get("device") or "")[:70])
                    for s in cam_srcs],
        "ndi": [(s["name"], str(s.get("settings", {}).get("ndi_source_name") or "")) for s in ndi_srcs],
        "captures": [(s["name"], s.get("id", "")) for s in cap_srcs],
        "streams": [(s["name"], str(s.get("settings", {}).get("local_file") or s.get("settings", {}).get("input") or "")[:70])
                    for s in stream_srcs],
        "browser_sources": [(s["name"], str(s.get("settings", {}).get("url", ""))) for s in browser_srcs],
        "audio": [(s["name"], s["id"]) for s in aud_srcs],
        "images": [(s["name"], str(s.get("settings", {}).get("file", ""))) for s in by("image_source")],
        "others": sorted({s.get("id", "") for s in srcs} - {"scene", "image_source", *AUDIO_SRC_IDS, *CAM_IDS}),
        "global_audio": [j[k]["name"] for k in ("DesktopAudioDevice1", "DesktopAudioDevice2", "AuxAudioDevice1", "AuxAudioDevice2") if k in j],
        "scene_details": scene_details,
        "missing_overlay_scenes": missing_overlay,
        "is_mccs_copy": _is_mccs_file(path),
    }


def write_report(invs, out: Path):
    L = ["# Analyse de votre OBS Studio (lecture seule)", ""]
    for i in invs:
        L += [f"## Collection « {i['name']} » (`{i['file']}`)", "",
              f"- **{len(i['scenes'])} scènes** : " + ", ".join(i["scenes"]),
              f"- **Caméras / périphériques vidéo ({len(i['cameras'])})** : " + (", ".join(n for n, _ in i["cameras"]) or "aucun"),
              f"- **Sources audio ({len(i['audio'])})** : " + (", ".join(n for n, _ in i["audio"]) or "aucune"),
              f"- **Audio global** : " + (", ".join(i["global_audio"]) or "aucun"),
              f"- **Images ({len(i['images'])})** : " + (", ".join(f"{n} → {f}" for n, f in i["images"]) or "aucune"),
              f"- Autres types de sources : " + (", ".join(i["others"]) or "—"), ""]
    out.write_text("\n".join(L), encoding="utf-8")


# --------------------------------------------------------------------------- analyse & recommandations
def _pick_detected_sources(collection_paths: list[Path], preferred_name: str = "") -> dict:
    """Extract and deep-clone real camera, NDI, capture and audio sources from existing OBS collections."""
    ordered = sorted(
        collection_paths,
        key=lambda p: (0 if preferred_name and p.stem.lower() == preferred_name.lower() else 1, p.name.lower()),
    )
    videos, seen_v = [], set()
    audios, seen_a = [], set()
    global_desk = None
    global_mic = None

    def collect_from(srcs, pred):
        for s in srcs:
            if not pred(s):
                continue
            key = (s.get("id", ""), s.get("name", ""))
            if key in seen_v or not key[1]:
                continue
            seen_v.add(key)
            cloned = copy.deepcopy(s)
            cloned["uuid"] = new_uuid()
            videos.append(cloned)

    for p in ordered:
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        srcs = j.get("sources") or []
        collect_from(srcs, lambda s: s.get("id") in CAM_IDS)
        collect_from(srcs, _is_ndi)
        collect_from(srcs, lambda s: s.get("id") in CAPTURE_IDS)
        for s in srcs:
            if s.get("id") in AUDIO_SRC_IDS and s.get("name"):
                akey = (s.get("id", ""), s.get("name", ""))
                if akey not in seen_a:
                    seen_a.add(akey)
                    ca = copy.deepcopy(s)
                    ca["uuid"] = new_uuid()
                    audios.append(ca)
        if not global_desk and isinstance(j.get("DesktopAudioDevice1"), dict):
            global_desk = copy.deepcopy(j["DesktopAudioDevice1"])
        if not global_mic and isinstance(j.get("AuxAudioDevice1"), dict):
            global_mic = copy.deepcopy(j["AuxAudioDevice1"])

    return {
        "videos": videos[:3],
        "audios": audios[:2],
        "global_desk": global_desk,
        "global_mic": global_mic,
    }


def analyze_obs_workspace(sdir: Path | None = None) -> dict:
    """Analyze OBS Studio collections (read-only) and build tailored layout recommendations."""
    sdir = Path(sdir) if sdir else scenes_dir()
    active_name = active_obs_collection(sdir) if sdir.exists() else ""
    cols = []
    user_paths = []
    if sdir.exists():
        for p in sorted(sdir.glob("*.json")):
            if not p.is_file():
                continue
            try:
                inv = inventory(p)
                cols.append(inv)
                if not inv["is_mccs_copy"]:
                    user_paths.append((p, inv))
            except Exception:
                pass

    primary_inv = None
    if user_paths:
        for _, inv in user_paths:
            if active_name and inv["name"].lower() == active_name.lower():
                primary_inv = inv
                break
        if primary_inv is None:
            primary_inv = max((inv for _, inv in user_paths), key=lambda x: len(x["scenes"]))

    detected = _pick_detected_sources([p for p, _ in user_paths], active_name)
    cams = [{"name": s["name"], "kind": s.get("id", "")} for s in detected["videos"]]
    auds = [{"name": s["name"], "kind": s.get("id", "")} for s in detected["audios"]]
    missing = primary_inv["missing_overlay_scenes"] if primary_inv else []
    total_sc = len(primary_inv["scenes"]) if primary_inv else 0
    mccs_ready = any(c["is_mccs_copy"] for c in cols)

    proposals = []
    if primary_inv and missing:
        proposals.append({
            "id": "copy",
            "title": f"Ajouter Broadcast Pro à « {primary_inv['name']} » ({len(missing)}/{total_sc} scènes sans overlay)",
            "desc": "Crée une copie sécurisée avec vos caméras et micros déjà en place, en ajoutant MCCS Overlay par-dessus toutes vos scènes.",
            "actionLabel": "✨ Compléter mes scènes OBS",
            "mode": "copy",
        })
    if cams or auds:
        src_summary = ", ".join(c["name"] for c in cams[:2]) or "aucune caméra"
        if auds:
            src_summary += " + " + ", ".join(a["name"] for a in auds[:1])
        proposals.append({
            "id": "smart",
            "title": f"Créer une disposition Culte pré-câblée ({src_summary})",
            "desc": "Génère 7 scènes prêtes (Avant-culte, Louange, Prédication, Versets, Pause) en réutilisant directement vos vraies caméras, NDI et sources audio.",
            "actionLabel": "🎬 Créer avec mes caméras",
            "mode": "template",
        })
    elif sdir.exists():
        proposals.append({
            "id": "template",
            "title": "Créer la collection modèle Culte (7 scènes prêtes)",
            "desc": "Aucune caméra configurée trouvée dans OBS : installe 7 scènes prêtes où vous n'aurez plus qu'à choisir votre caméra.",
            "actionLabel": "✨ Installer la collection modèle",
            "mode": "template",
        })

    video_to_scene = {}
    ordered_invs = ([primary_inv] if primary_inv else []) + [inv for _, inv in user_paths if inv is not primary_inv]
    for inv in ordered_invs:
        for sc in inv.get("scene_details") or []:
            for vname in sc.get("videos") or []:
                video_to_scene.setdefault(vname, sc["name"])

    return {
        "dir": str(sdir),
        "exists": sdir.exists(),
        "activeCollection": active_name,
        "mccsReady": mccs_ready,
        "detectedVideos": cams,
        "detectedAudio": auds,
        "videoToScene": video_to_scene,
        "primaryCollection": {
            "name": primary_inv["name"],
            "file": primary_inv["file"],
            "scenes": total_sc,
            "missingOverlay": missing,
        } if primary_inv else None,
        "proposals": proposals,
        "collections": [
            {
                "file": c["file"],
                "name": c["name"],
                "scenes": len(c["scenes"]),
                "cameras": len(c["cameras"]),
                "ndi": len(c["ndi"]),
                "captures": len(c["captures"]),
                "audio": len(c["audio"]),
                "missingOverlay": len(c["missing_overlay_scenes"]),
                "isMccsCopy": c["is_mccs_copy"],
            }
            for c in cols
        ],
    }


# --------------------------------------------------------------------------- copie sécurisée
def make_copy(src_path: Path, base_url: str, out_dir: Path) -> Path:
    j = json.loads(src_path.read_text(encoding="utf-8"))
    by_name = {s.get("name"): s for s in j.get("sources", []) if s.get("name")}
    ov_name, pg_name = "MCCS Overlay", "MCCS Programme"
    overlay = by_name.get(ov_name)
    if overlay is None:
        overlay = browser_source(ov_name, f"{base_url}/overlay.html", reroute_audio=True)
        j["sources"].append(overlay)
    else:
        overlay.setdefault("settings", {})["reroute_audio"] = True
    programme = by_name.get(pg_name)
    if programme is None:
        programme = browser_source(pg_name, f"{base_url}/programme.html", reroute_audio=False)
        j["sources"].append(programme)

    scenes = [s for s in j["sources"] if s["id"] == "scene"]
    for sc in scenes:
        items = (sc.get("settings") or {}).get("items") or []
        names_in_sc = {it.get("name") for it in items}
        has_overlay = any(
            "overlay.html" in str((by_name.get(it.get("name"), {}).get("settings") or {}).get("url", "")).lower()
            for it in items
        )
        if pg_name not in names_in_sc:
            add_item(sc, programme, visible=False)   # masqué : cochez l'œil pour afficher le programme
        if ov_name not in names_in_sc and not has_overlay:
            add_item(sc, overlay, visible=True)      # tout en haut : versets, chants, bandeaux
    new_name = f"{j.get('name', src_path.stem)} MCCS copie"
    j["name"] = new_name
    target = out_dir / (new_name.replace(" ", "_") + ".json")
    target.write_text(json.dumps(j, ensure_ascii=False, indent=4), encoding="utf-8")
    return target


# --------------------------------------------------------------------------- collection modèle
def build_template(base_url: str, church_name: str = "", source_collections: list[Path] | None = None, active_name: str = "") -> dict:
    out_a, in_a, cam_a = audio_ids()
    sources = []

    def reg(s):
        sources.append(s)
        return s

    detected = _pick_detected_sources(source_collections or [], active_name) if source_collections else {
        "videos": [], "audios": [], "global_desk": None, "global_mic": None
    }

    # audio global (réutilise celui détecté sinon défaut système)
    desk = detected["global_desk"] or base_source("Audio du bureau", out_a, {"device_id": "default"}, mixers=255, versioned_id=out_a)
    mic = detected["global_mic"] or base_source("Micro/Aux", in_a, {"device_id": "default"}, mixers=255, versioned_id=in_a)

    # caméras / sources NDI réelles détectées + scène imbriquée « Caméra »
    if detected["videos"]:
        primary_vid = reg(detected["videos"][0])
        cam_items = [(primary_vid, True)]
        for extra_aud in detected["audios"]:
            reg(extra_aud)
            cam_items.append((extra_aud, True))
        scene_cam = reg(scene_source("Caméra", cam_items))
        extra_cams = [reg(v) for v in detected["videos"][1:]]
    else:
        cam_settings = {} if PLAT != "win" else {"res_type": 0, "buffering": 0}
        cam = reg(base_source("Caméra principale", cam_a, cam_settings))
        scene_cam = reg(scene_source("Caméra", [(cam, True)]))
        extra_cams = []

    # sources partagées
    ov_bandeaux = reg(browser_source("Overlay - Bandeaux", f"{base_url}/overlay.html?show=lower,sticker,corner,media"))
    ov_chants = reg(browser_source("Overlay - Bandeaux + Chants", f"{base_url}/overlay.html?show=lower,song,sticker,corner,media"))
    ov_versets = reg(browser_source("Overlay - Bandeaux + Versets", f"{base_url}/overlay.html?show=lower,verse,sticker,corner,media"))
    prog = reg(browser_source("Programme de la semaine", f"{base_url}/programme.html"))
    fond = reg(base_source("Fond bleu nuit", "color_source_v3", {"color": PALETTE_NUIT_ABGR, "width": 1920, "height": 1080},
                           versioned_id="color_source_v3"))
    txt_id = "text_gdiplus" if PLAT == "win" else "text_ft2_source"
    pause_txt = reg(base_source("Texte Pause", txt_id, {
        "text": "PAUSE\nNous reviendrons dans quelques instants",
        "font": {"face": "Arial", "size": 90, "style": "Bold", "flags": 1}, "color": WHITE_ABGR,
        "align": "center", "valign": "center", "extents": True, "extents_cx": 1700, "extents_cy": 500, "extents_wrap": True},
        versioned_id=(txt_id + "_v3") if PLAT == "win" else txt_id))

    layout = [
        ("Avant-culte",           [(prog, True), (ov_bandeaux, True)]),
        ("Louange",               [(scene_cam, True), (ov_chants, True)]),
        ("Prédication",           [(scene_cam, True), (ov_bandeaux, True)]),
        ("Prédication + Versets", [(scene_cam, True), (ov_versets, True)]),
        ("Clôture",               [(scene_cam, True), (ov_bandeaux, True)]),
        ("Fin de culte",          [(prog, True), (ov_bandeaux, True)]),
        ("Pause / Standby",       [(fond, True), (pause_txt, True)]),
    ]
    for idx, extra_cam in enumerate(extra_cams, 2):
        cam_items_2 = [(extra_cam, True)] + [(a, True) for a in detected["audios"]]
        layout.insert(4 + idx - 2, (f"Caméra {idx} ({extra_cam['name'][:24]})", cam_items_2 + [(ov_versets, True)]))

    order = []
    for name, items in layout:
        sources.append(scene_source(name, items))
        order.append({"name": name})
    # le « Caméra » imbriqué reste visible dans la liste pour pouvoir régler le périphérique
    order.append({"name": "Caméra"})

    # desk / mic sont des périphériques audio GLOBAUX : OBS les stocke hors de la liste « sources »
    cname = (church_name or "").strip()
    col_name = f"Culte — {cname}" if cname and cname.upper() != "VOTRE ÉGLISE" else "Culte — Régie OBS"
    return {
        "name": col_name, "DesktopAudioDevice1": desk, "AuxAudioDevice1": mic,
        "sources": sources, "groups": [], "scene_order": order,
        "current_scene": "Avant-culte", "current_program_scene": "Avant-culte", "canvases": [],
        "current_transition": "Fondu", "transition_duration": 300, "transitions": [],
        "quick_transitions": [
            {"name": "Coupure", "duration": 300, "hotkeys": [], "id": 1, "fade_to_black": False},
            {"name": "Fondu", "duration": 300, "hotkeys": [], "id": 2, "fade_to_black": False}],
        "saved_projectors": [], "preview_locked": False, "scaling_enabled": False, "scaling_level": -8,
        "scaling_off_x": 0.0, "scaling_off_y": 0.0, "virtual-camera": {"type2": 3}, "modules": {},
        "resolution": {"x": 1920, "y": 1080}, "version": 2,
    }


# --------------------------------------------------------------------------- principal
def safe_install(files, dest: Path, replace_mccs: bool = False):
    dest.mkdir(parents=True, exist_ok=True)
    installed = []
    for f in files:
        target = dest / f.name
        if not (replace_mccs and _is_mccs_file(f)):
            n = 1
            while target.exists():                       # n'écrase JAMAIS les collections originales
                target = dest / f"{f.stem}_{n}{f.suffix}"
                n += 1
        shutil.copy2(f, target)
        installed.append(target)
        print(f"   installé : {target}")
    return installed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8800", help="URL du serveur local (serveur.py)")
    ap.add_argument("--scenes-dir", default=None, help="dossier des collections OBS (détecté automatiquement)")
    ap.add_argument("--installer", action="store_true", help="copie aussi les fichiers générés dans le dossier d'OBS (sans écraser)")
    ap.add_argument("--eglise", default="", help="nom de l'église pour la collection modèle")
    args = ap.parse_args()
    out = HERE / "obs"
    out.mkdir(exist_ok=True)
    sdir = Path(args.scenes_dir) if args.scenes_dir else scenes_dir()
    generated = []

    print(f"Dossier OBS analysé (lecture seule) : {sdir}")
    originals = [p for p in sorted(sdir.glob("*.json")) if p.is_file()] if sdir.exists() else []
    if not originals:
        print("   Aucune collection existante trouvée : seul le modèle sera généré.")
    invs, pairs = [], []
    for p in originals:
        if "MCCS" in p.stem or p.stem in ("Culte_MCCS_Grenoble", "collection_scenes_obs"):      # nos propres fichiers déjà installés
            continue
        try:
            i = inventory(p)
        except (ValueError, KeyError) as exc:
            print(f"   ✗ {p.name} illisible : {exc}")
            continue
        invs.append(i)
        pairs.append((p, i))
        print(f" • {i['name']} : {len(i['scenes'])} scènes, {len(i['cameras'])} caméras, {len(i['audio'])} sources audio, {len(i['images'])} images")
    if invs:
        write_report(invs, out / "analyse_obs.md")
        print(f"   Rapport : {out / 'analyse_obs.md'}")
        for p, i in pairs:
            if len(i["scenes"]) >= 2:                                  # on ignore les collections quasi vides
                t = make_copy(p, args.base, out)
                generated.append(t)
                print(f"   Copie sécurisée : {t}")

    tpl = HERE / "collection_scenes_obs.json"
    act = active_obs_collection(sdir) if sdir.exists() else ""
    tpl.write_text(
        json.dumps(
            build_template(args.base, args.eglise, source_collections=[p for p, _ in pairs], active_name=act),
            ensure_ascii=False,
            indent=4,
        ),
        encoding="utf-8",
    )
    generated.append(tpl)
    print(f"Collection modèle : {tpl}")

    if args.installer:
        print("Installation dans OBS (sans écraser vos collections originales) :")
        safe_install(generated, sdir, replace_mccs=True)
    else:
        print("Aucun fichier n'a été écrit dans OBS. Pour les installer : python generer_scenes_obs.py --installer (OBS fermé).")


if __name__ == "__main__":
    main()
