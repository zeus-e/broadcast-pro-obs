#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_release.py — Compile MCCS Broadcast Pro en exécutable Windows autonome (dist/MCCS_Broadcast_Pro)
et prépare l'archive client prête à vendre/distribuer (dist/MCCS_Broadcast_Pro_Client.zip).
N'inclut JAMAIS vendeur_licences/, votre licence.key, vos données data/ ni les visuels locaux Grenoble.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist" / "MCCS_Broadcast_Pro"
GENERIC_VISUELS = {
    "06_Cafe_Chretien_1",
    "07_Cafe_Chretien_2",
    "08_Culte_Adoration_Or_Script",
    "09_Culte_Adoration_Noir_Rouge",
    "11_Culte_Adoration_Jaune_Bleu",
    "13_Intercession_3D_Bleu",
    "14_Intercession_Bleu_Nuit",
    "15_Journee_de_Priere_Pastel",
}

CLIENT_README = """# MCCS Broadcast Pro — Guide d'installation rapide

1. Extrayez tout le dossier sur le PC (ex. C:\\MCCS_Broadcast_Pro\\).
2. Double-cliquez sur **MCCS_Broadcast_Pro.exe** (aucune installation requise).
3. Au premier démarrage (100 % gratuit et Open Source) :
   - Remplissez l'assistant rapide avec le nom, l'adresse et les couleurs de votre église.
4. **OBS Studio** : onglet **Réglages** → **⚙ OBS & Profil** → cliquez sur **Installer les scènes dans OBS** (OBS fermé).
5. **Vos Bibles (.bib)** : onglet **Parole** → **Importer des Bibles (.bib / .json)** (LSG 1910 et KJV 1769 sont déjà incluses).
6. **Vos vidéos & affiches** : onglet **Médias** → choisissez votre dossier d'images/vidéos.
7. **Voix hors ligne** : si `vendor/` est présent, la reconnaissance vocale fonctionne sans Internet dès le premier lancement.
8. **Mode Tablette Wi-Fi** : double-cliquez sur **Mode_Tablette_WiFi.bat** (ou le raccourci Menu Démarrer) puis copiez le lien affiché dans Réglages › OBS & Profil.
"""


def find_signtool():
    found = shutil.which("signtool")
    if found:
        return found
    kits = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    if kits.is_dir():
        cands = sorted(kits.glob("*/x64/signtool.exe"), reverse=True)
        if cands:
            return str(cands[0])
    return None


def sign_if_configured(target: Path):
    import os
    sha1 = os.environ.get("MCCS_SIGN_SHA1", "").strip()
    pfx = os.environ.get("MCCS_SIGN_PFX", "").strip()
    if not sha1 and not pfx:
        return False
    st = find_signtool()
    if not st:
        print("Avertissement : signtool.exe introuvable, signature ignorée.")
        return False
    cmd = [st, "sign", "/fd", "SHA256", "/tr", "http://timestamp.digicert.com", "/td", "SHA256"]
    if pfx:
        cmd += ["/f", pfx]
        pwd = os.environ.get("MCCS_SIGN_PASS", "")
        if pwd:
            cmd += ["/p", pwd]
    else:
        cmd += ["/sha1", sha1]
    cmd.append(str(target))
    subprocess.run(cmd, check=True)
    print(f"Signé : {target.name}")
    return True


def create_client_zip() -> Path:
    zip_path = HERE / "dist" / "MCCS_Broadcast_Pro_Client.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in DIST.rglob("*"):
            if p.is_file():
                z.write(p, Path("MCCS_Broadcast_Pro") / p.relative_to(DIST))
    return zip_path


def main():
    parser = argparse.ArgumentParser(description="Compile et empaquette MCCS Broadcast Pro.")
    parser.add_argument("--no-setup", action="store_true", help="Compile l'exécutable et l'archive ZIP sans lancer Inno Setup.")
    parser.add_argument("--package-only", action="store_true", help="Régénère l'archive ZIP et l'installeur depuis dist/MCCS_Broadcast_Pro existant.")
    args = parser.parse_args()

    py = sys.executable
    if not args.package_only:
        web_files = ["dock.html", "overlay.html", "programme.html", "retour.html", "multiview.html", "intercom.html", "common.js", "books_i18n.js", "qr.js", "sw.js", "icone_mccs.ico"]
        cmd = [
            py, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
            "--name", "MCCS_Broadcast_Pro",
            "--icon", str(HERE / "icone_mccs.ico"),
            "--hidden-import", "access_parser",
            "--hidden-import", "access_parser.access_parser",
            "--hidden-import", "access_parser.utils",
            "--hidden-import", "access_parser.parsing_primitives",
            "--hidden-import", "construct",
            "--hidden-import", "tabulate",
            "--hidden-import", "pystray._win32",
            "--hidden-import", "webview.platforms.edgechromium",
            "--hidden-import", "intercom",
            "--hidden-import", "youtube_live",
            "--hidden-import", "youtube_lyrics",
            "--collect-submodules", "yt_dlp",
        ]
        for f in web_files:
            cmd += ["--add-data", f"{HERE / f};."]
        if (HERE / "dock").is_dir():
            cmd += ["--add-data", f"{HERE / 'dock'};dock"]
        cmd.append(str(HERE / "MCCS_Broadcast_Pro.py"))

        print("Compilation PyInstaller en cours…", flush=True)
        subprocess.run(cmd, check=True, cwd=str(HERE))

        # Visuels génériques sans mention d'une église particulière
        vis_out = DIST / "visuels"
        vis_out.mkdir(parents=True, exist_ok=True)
        src_vis = json.loads((HERE / "visuels" / "index.json").read_text(encoding="utf-8"))
        pub_vis = []
        for v in src_vis:
            if v["id"] in GENERIC_VISUELS:
                shutil.copy2(HERE / "visuels" / v["file"], vis_out / v["file"])
                pub_vis.append(v)
        (vis_out / "index.json").write_text(json.dumps(pub_vis, ensure_ascii=False, indent=2), encoding="utf-8")

        # Bibles domaine public prêtes à l'emploi côté client (LSG1910 + KJV1769)
        bib_out = DIST / "bibles"
        bib_out.mkdir(parents=True, exist_ok=True)
        src_idx = json.loads((HERE / "bibles" / "index.json").read_text(encoding="utf-8"))
        pub_idx = []
        for entry in src_idx:
            if entry["code"] in ("LSG1910", "KJV1769"):
                src_json = HERE / "bibles" / entry["file"]
                if src_json.exists():
                    shutil.copy2(src_json, bib_out / entry["file"])
                    pub_idx.append(entry)
        (bib_out / "index.json").write_text(json.dumps(pub_idx, ensure_ascii=False, indent=2), encoding="utf-8")

        (DIST / "medias").mkdir(exist_ok=True)
        (DIST / "LISEZMOI.txt").write_text(CLIENT_README, encoding="utf-8")
        (DIST / "Mode_Tablette_WiFi.bat").write_text(
            "@echo off\r\ncd /d \"%~dp0\"\r\nstart \"\" \"MCCS_Broadcast_Pro.exe\" --tablette\r\n",
            encoding="utf-8",
        )

        # Voix hors ligne embarquée (vendor/transformers.min.js + WASM + Xenova/whisper-tiny)
        src_vendor = HERE / "vendor"
        if src_vendor.is_dir():
            shutil.copytree(src_vendor, DIST / "vendor", dirs_exist_ok=True)
            print(f"Voix hors ligne embarquée -> {DIST / 'vendor'}")

        sign_if_configured(DIST / "MCCS_Broadcast_Pro.exe")

    assert (DIST / "MCCS_Broadcast_Pro.exe").is_file(), "dist/MCCS_Broadcast_Pro/MCCS_Broadcast_Pro.exe introuvable"
    assert not (DIST / "licence.key").exists()
    assert not (DIST / "vendeur_licences").exists()
    assert not (DIST / "data").exists()

    zip_path = create_client_zip()
    print(f"\nOK : exécutable prêt -> {DIST / 'MCCS_Broadcast_Pro.exe'}")
    print(f"OK : archive client  -> {zip_path} ({zip_path.stat().st_size / 1048576:.1f} Mo)")

    if args.no_setup:
        return

    iscc_cands = [
        shutil.which("iscc"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    iscc = next((c for c in iscc_cands if c and Path(c).is_file()), None)
    iss = HERE / "installer_broadcast_pro.iss"
    if iscc and iss.exists():
        subprocess.run([iscc, str(iss)], check=True, cwd=str(HERE))
        setup_exe = HERE / "dist" / "Setup_Broadcast_Pro.exe"
        if setup_exe.exists():
            sign_if_configured(setup_exe)
            print(f"OK : installeur prêt -> {setup_exe} ({setup_exe.stat().st_size / 1048576:.1f} Mo)")
    else:
        print("Info : installeur Inno Setup prêt -> installer_broadcast_pro.iss (installez Inno Setup 6 pour compiler Setup_Broadcast_Pro.exe).")


if __name__ == "__main__":
    main()
