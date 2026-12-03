#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/build_msix.py — Empaquette dist/MCCS_Broadcast_Pro en paquet Windows MSIX
prêt pour le Microsoft Store (ou pour un test local auto-signé via --test-sign).
"""
import argparse
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
MSIX_DIR = HERE / "msix"
DIST_APP = HERE / "dist" / "MCCS_Broadcast_Pro"
BUILD_MSIX = HERE / "build" / "msix_staging"

ASSET_SPECS = [
    ("StoreLogo.png", (50, 50), 0.84),
    ("Square44x44Logo.png", (44, 44), 0.84),
    ("Square71x71Logo.png", (71, 71), 0.78),
    ("Square150x150Logo.png", (150, 150), 0.68),
    ("Square310x310Logo.png", (310, 310), 0.56),
    ("Wide310x150Logo.png", (310, 150), 0.68),
]


def find_sdk_tool(exe_name: str) -> str:
    """Locate a Windows SDK binary such as makeappx.exe or signtool.exe."""
    found = shutil.which(exe_name)
    if found:
        return found
    kits = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    if kits.is_dir():
        cands = sorted(kits.glob(f"*/x64/{exe_name}"), reverse=True)
        if cands:
            return str(cands[0])
    raise FileNotFoundError(
        f"{exe_name} introuvable. Installez le Windows 10/11 SDK (UWP/MSIX tools)."
    )


def load_icon_rgba(ico_path: Path) -> Image.Image:
    """Load the highest-resolution layer from the app icon as RGBA."""
    with Image.open(ico_path) as im:
        sizes = getattr(im, "ico", None)
        if sizes:
            best = max(im.info.get("sizes", [(256, 256)]), key=lambda s: s[0] * s[1])
            im.size = best
        return im.convert("RGBA")


def generate_assets(ico_path: Path, assets_dir: Path) -> None:
    """Generate all PNG assets referenced in AppxManifest.xml with transparent padding."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    base = load_icon_rgba(ico_path)
    for filename, (w, h), scale in ASSET_SPECS:
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        target_side = max(1, int(round(min(w, h) * scale)))
        resized = base.resize((target_side, target_side), Image.Resampling.LANCZOS)
        x = (w - target_side) // 2
        y = (h - target_side) // 2
        canvas.paste(resized, (x, y), resized)
        canvas.save(assets_dir / filename, format="PNG")


def render_manifest(cfg: dict, out_path: Path) -> None:
    """Fill AppxManifest.template.xml with escaped metadata from config."""
    template = (MSIX_DIR / "AppxManifest.template.xml").read_text(encoding="utf-8")
    replacements = {
        "__IDENTITY_NAME__": cfg["identity_name"],
        "__PUBLISHER__": cfg["publisher"],
        "__VERSION__": cfg["version"],
        "__DISPLAY_NAME__": cfg["display_name"],
        "__PUBLISHER_DISPLAY_NAME__": cfg["publisher_display_name"],
        "__SHORT_NAME__": cfg["short_name"],
        "__DESCRIPTION__": cfg["description"],
        "__MIN_VERSION__": cfg["min_version"],
        "__MAX_VERSION_TESTED__": cfg["max_version_tested"],
        "__BACKGROUND_COLOR__": cfg["background_color"],
    }
    rendered = template
    for key, val in replacements.items():
        rendered = rendered.replace(key, html.escape(str(val), quote=True))
    out_path.write_text(rendered, encoding="utf-8")


def write_mapping_file(manifest_path: Path, assets_dir: Path, mapping_path: Path) -> None:
    """Create a makeappx mapping file referencing dist/MCCS_Broadcast_Pro directly."""
    lines = ["[Files]"]
    lines.append(f'"{manifest_path}" "AppxManifest.xml"')
    for asset in sorted(assets_dir.glob("*.png")):
        lines.append(f'"{asset}" "Assets\\{asset.name}"')
    for file_path in sorted(DIST_APP.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(DIST_APP)
        dest = Path("MCCS_Broadcast_Pro") / rel
        lines.append(f'"{file_path}" "{dest}"')
    mapping_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def sign_with_test_cert(msix_path: Path, publisher: str) -> Path:
    """Create or reuse a local self-signed dev cert under build/ and sign the MSIX."""
    signtool = find_sdk_tool("signtool.exe")
    cert_dir = HERE / "build" / "msix_test_cert"
    cert_dir.mkdir(parents=True, exist_ok=True)
    pfx_path = cert_dir / "BroadcastPro_Test.pfx"
    cer_path = cert_dir / "BroadcastPro_Test.cer"
    pwd = "BroadcastProTestOnly"

    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        f"$pub = '{publisher.replace(chr(39), chr(39)*2)}'; "
        "$cert = Get-ChildItem Cert:\\CurrentUser\\My | Where-Object { "
        "$_.Subject -eq $pub -and $_.EnhancedKeyUsageList.ObjectId -contains '1.3.6.1.5.5.7.3.3' "
        "} | Select-Object -First 1; "
        "if (-not $cert) { "
        "$cert = New-SelfSignedCertificate -Type Custom -Subject $pub "
        "-KeyUsage DigitalSignature -FriendlyName 'Broadcast Pro Local MSIX Test' "
        "-CertStoreLocation 'Cert:\\CurrentUser\\My' "
        "-TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}') "
        "}; "
        f"$sec = ConvertTo-SecureString -String '{pwd}' -Force -AsPlainText; "
        f"Export-PfxCertificate -Cert $cert -FilePath '{pfx_path}' -Password $sec | Out-Null; "
        f"Export-Certificate -Cert $cert -FilePath '{cer_path}' | Out-Null;"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)
    subprocess.run(
        [signtool, "sign", "/fd", "SHA256", "/f", str(pfx_path), "/p", pwd, str(msix_path)],
        check=True,
    )
    return cer_path


def validate_dist_bundle() -> None:
    """Ensure the PyInstaller dist folder exists and excludes private/mutable state."""
    exe = DIST_APP / "MCCS_Broadcast_Pro.exe"
    if not exe.is_file():
        raise FileNotFoundError(
            f"{exe} introuvable. Lancez d'abord : python build_release.py --no-setup"
        )
    for forbidden in ("data", "licence.key", "vendeur_licences"):
        if (DIST_APP / forbidden).exists():
            raise RuntimeError(
                f"{DIST_APP / forbidden} ne doit pas être inclus dans le paquet MSIX."
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Empaquette Broadcast Pro en MSIX.")
    parser.add_argument("--config", default=str(MSIX_DIR / "msix_config.json"))
    parser.add_argument("--identity-name", help="Identifiant Partner Center (ex. 12345User.BroadcastPro)")
    parser.add_argument("--publisher", help="Publisher Partner Center (ex. CN=XXXXXXXX-XXXX-...)")
    parser.add_argument("--publisher-display-name", help="Nom public de l'éditeur")
    parser.add_argument("--version", help="Version MSIX à 4 chiffres (ex. 1.0.0.0)")
    parser.add_argument("--out", help="Chemin du fichier .msix de sortie")
    parser.add_argument(
        "--test-sign",
        action="store_true",
        help="Signe le .msix avec un certificat auto-signé local pour tester Add-AppxPackage sur ce PC.",
    )
    args = parser.parse_args()

    validate_dist_bundle()
    makeappx = find_sdk_tool("makeappx.exe")

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if args.identity_name:
        cfg["identity_name"] = args.identity_name
    if args.publisher:
        cfg["publisher"] = args.publisher
    if args.publisher_display_name:
        cfg["publisher_display_name"] = args.publisher_display_name
    if args.version:
        cfg["version"] = args.version

    BUILD_MSIX.mkdir(parents=True, exist_ok=True)
    assets_dir = BUILD_MSIX / "Assets"
    manifest_path = BUILD_MSIX / "AppxManifest.xml"
    mapping_path = BUILD_MSIX / "makeappx_map.txt"

    generate_assets(HERE / "icone_mccs.ico", assets_dir)
    render_manifest(cfg, manifest_path)
    write_mapping_file(manifest_path, assets_dir, mapping_path)

    version_tag = cfg["version"]
    default_out = HERE / "dist" / f"Broadcast_Pro_{version_tag}_x64.msix"
    msix_path = Path(args.out) if args.out else default_out
    msix_path.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [makeappx, "pack", "/o", "/f", str(mapping_path), "/p", str(msix_path)],
        check=True,
    )

    if args.test_sign:
        cer_path = sign_with_test_cert(msix_path, cfg["publisher"])
        print(f"\nOK : MSIX signé pour test local -> {msix_path}")
        print(f"Certificat test -> {cer_path}")
    else:
        print(f"\nOK : MSIX Store (non signé) -> {msix_path}")
        if "REPLACE_WITH_PARTNER_CENTER_CN" in cfg["publisher"]:
            print(
                "\nATTENTION : msix/msix_config.json contient encore le Publisher d'exemple.\n"
                "Avant d'envoyer sur Microsoft Partner Center, remplacez `identity_name`, "
                "`publisher` (CN=...) et `publisher_display_name` par ceux fournis dans "
                "Partner Center > Identité du produit."
            )


if __name__ == "__main__":
    main()
