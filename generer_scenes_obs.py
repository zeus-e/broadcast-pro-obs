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


def browser_source(name, url, w=1920, h=1080):
    return base_source(name, "browser_source", {
        "url": url, "width": w, "height": h, "fps": 30, "fps_custom": False, "is_local_file": False,
        "css": "body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }",
        "shutdown": False, "restart_when_active": False, "reroute_audio": False})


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
def audio_ids():
    return {"win": ("wasapi_output_capture", "wasapi_input_capture", "dshow_input"),
            "mac": ("coreaudio_output_capture", "coreaudio_input_capture", "av_capture_input_v2"),
            "linux": ("pulse_output_capture", "pulse_input_capture", "v4l2_input")}[PLAT]


def inventory(path: Path):
    j = json.loads(path.read_text(encoding="utf-8"))
    srcs = j.get("sources", [])
    by = lambda *ids: [s for s in srcs if s["id"] in ids]
    return {
        "file": path.name, "name": j.get("name", path.stem), "scenes": [s["name"] for s in by("scene")],
        "cameras": [(s["name"], str(s["settings"].get("video_device_id") or s["settings"].get("device") or "")[:70])
                    for s in by("dshow_input", "av_capture_input", "av_capture_input_v2", "v4l2_input")],
        "audio": [(s["name"], s["id"]) for s in by("wasapi_input_capture", "wasapi_output_capture", "coreaudio_input_capture",
                                                    "coreaudio_output_capture", "pulse_input_capture", "pulse_output_capture")],
        "images": [(s["name"], str(s["settings"].get("file", ""))) for s in by("image_source")],
        "others": sorted({s["id"] for s in srcs} - {"scene", "image_source", "wasapi_input_capture", "wasapi_output_capture",
                                                     "dshow_input"}),
        "global_audio": [j[k]["name"] for k in ("DesktopAudioDevice1", "DesktopAudioDevice2", "AuxAudioDevice1", "AuxAudioDevice2") if k in j],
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


# --------------------------------------------------------------------------- copie sécurisée
def make_copy(src_path: Path, base_url: str, out_dir: Path) -> Path:
    j = json.loads(src_path.read_text(encoding="utf-8"))
    names = {s["name"] for s in j["sources"]}
    ov_name, pg_name = "MCCS Overlay", "MCCS Programme"
    for n in (ov_name, pg_name):
        if n in names:
            raise SystemExit(f"La collection « {j.get('name')} » contient déjà une source « {n} ».")
    overlay = browser_source(ov_name, f"{base_url}/overlay.html")
    programme = browser_source(pg_name, f"{base_url}/programme.html")
    scenes = [s for s in j["sources"] if s["id"] == "scene"]
    j["sources"] += [overlay, programme]
    for sc in scenes:
        add_item(sc, programme, visible=False)   # masqué : cochez l'œil pour afficher le programme
        add_item(sc, overlay, visible=True)      # tout en haut : versets, chants, bandeaux
    new_name = f"{j.get('name', src_path.stem)} MCCS copie"
    j["name"] = new_name
    target = out_dir / (new_name.replace(" ", "_") + ".json")
    target.write_text(json.dumps(j, ensure_ascii=False, indent=4), encoding="utf-8")
    return target


# --------------------------------------------------------------------------- collection modèle
def build_template(base_url: str, church_name: str = "") -> dict:
    out_a, in_a, cam_a = audio_ids()
    sources = []

    def reg(s):
        sources.append(s)
        return s

    # audio global (piste audio globale)
    desk = base_source("Audio du bureau", out_a, {"device_id": "default"}, mixers=255, versioned_id=out_a)
    mic = base_source("Micro/Aux", in_a, {"device_id": "default"}, mixers=255, versioned_id=in_a)
    # caméra + scène imbriquée
    cam_settings = {} if PLAT != "win" else {"res_type": 0, "buffering": 0}
    cam = reg(base_source("Caméra principale", cam_a, cam_settings))
    scene_cam = reg(scene_source("Caméra", [(cam, True)]))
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
def safe_install(files, dest: Path):
    dest.mkdir(parents=True, exist_ok=True)
    for f in files:
        target = dest / f.name
        n = 1
        while target.exists():                       # n'écrase JAMAIS
            target = dest / f"{f.stem}_{n}{f.suffix}"
            n += 1
        shutil.copy2(f, target)
        print(f"   installé : {target}")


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
    tpl.write_text(json.dumps(build_template(args.base, args.eglise), ensure_ascii=False, indent=4), encoding="utf-8")
    generated.append(tpl)
    print(f"Collection modèle : {tpl}")

    if args.installer:
        print("Installation dans OBS (sans écraser) :")
        safe_install(generated, sdir)
    else:
        print("Aucun fichier n'a été écrit dans OBS. Pour les installer : python generer_scenes_obs.py --installer (OBS fermé).")


if __name__ == "__main__":
    main()
