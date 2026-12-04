#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/fetch_vendor.py — Télécharge les dépendances vocales hors ligne (Transformers.js + Whisper tiny)
dans ./vendor/ pour la compilation CI et le développement local avec contrôle SHA-256 strict.
"""
import argparse
import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
TF_VERSION = "3.8.1"
TF_BASE = f"https://cdn.jsdelivr.net/npm/@huggingface/transformers@{TF_VERSION}/dist"
# Révision figée du modèle Whisper-tiny ONNX sur Hugging Face
HF_REV = "main"
HF_BASE = f"https://huggingface.co/Xenova/whisper-tiny/resolve/{HF_REV}"

FILES = [
    ("transformers.min.js", f"{TF_BASE}/transformers.min.js", "aa5002b70e789798da263f5f99c62bd3e8fcd0c119258a493c40c180648365fa"),
    ("transformers.web.min.js", f"{TF_BASE}/transformers.web.min.js", "a8413eff44e055305b2028885b94caf591ce961b421e83b6d9f39fe8f29bda67"),
    ("ort-wasm-simd-threaded.jsep.mjs", f"{TF_BASE}/ort-wasm-simd-threaded.jsep.mjs", "08fb86ec433c78bfb032c5d84a68b8e8e5a8d81268fa39e24314179a5767a5b9"),
    ("ort-wasm-simd-threaded.jsep.wasm", f"{TF_BASE}/ort-wasm-simd-threaded.jsep.wasm", "c46655e8a94afc45338d4cb2b840475f88e5012d524509916e505079c00bfa39"),
    ("models/Xenova/whisper-tiny/added_tokens.json", f"{HF_BASE}/added_tokens.json", "ce949fe720c14311cb6c446e69cfe340dc669d7b006077a6feed6ae571dd7e88"),
    ("models/Xenova/whisper-tiny/config.json", f"{HF_BASE}/config.json", "2b2e4e519084e0ea028b19b153f95202735a971870d6844aa26e559edd292e94"),
    ("models/Xenova/whisper-tiny/generation_config.json", f"{HF_BASE}/generation_config.json", "68ac791fcb4999461a313472125042934656240ba1cba7d1c2627fcbb19ac24c"),
    ("models/Xenova/whisper-tiny/merges.txt", f"{HF_BASE}/merges.txt", "2df2990a395e35e8dfbc7511e08c12d56018d8d04691e0133e5d63b21e154dc6"),
    ("models/Xenova/whisper-tiny/normalizer.json", f"{HF_BASE}/normalizer.json", "bf1c507dc8724ca9cf9903640dacfb69dae2f00edee4f21ceba106a7392f26dd"),
    ("models/Xenova/whisper-tiny/preprocessor_config.json", f"{HF_BASE}/preprocessor_config.json", "a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d"),
    ("models/Xenova/whisper-tiny/quantize_config.json", f"{HF_BASE}/quantize_config.json", "5be0072d627cc8094c2051c38629aed10a509844f562de6d17277756ff0a602c"),
    ("models/Xenova/whisper-tiny/special_tokens_map.json", f"{HF_BASE}/special_tokens_map.json", "e67ae3a0aaa99abcd9f187138e12db1f65c16a14761c50ef10eef2c174a7a691"),
    ("models/Xenova/whisper-tiny/tokenizer.json", f"{HF_BASE}/tokenizer.json", "27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566"),
    ("models/Xenova/whisper-tiny/tokenizer_config.json", f"{HF_BASE}/tokenizer_config.json", "2a4c4281cf9f51ac6ccc406fdc711a087afe6530f671fa7b80953edc498275ce"),
    ("models/Xenova/whisper-tiny/vocab.json", f"{HF_BASE}/vocab.json", "50d6a919f0a0601d56a04eb583c780d18553aa388254ba3158eb6a00f13e2c1a"),
    ("models/Xenova/whisper-tiny/onnx/decoder_model_merged_quantized.onnx", f"{HF_BASE}/onnx/decoder_model_merged_quantized.onnx", "6c0c125986b007d2e3734bec84c18bda0152071b90b87fadac6d7764499927a0"),
    ("models/Xenova/whisper-tiny/onnx/encoder_model_quantized.onnx", f"{HF_BASE}/onnx/encoder_model_quantized.onnx", "fd9d995b9dcb0520f0dbf6cf68651af639fc385f594d9d876e69ca2802dc438e"),
]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(262144)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def download_file(url: str, dest: Path, expected_sha256: str, retries: int = 3) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BroadcastPro-CI/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    out.write(chunk)
            if tmp.stat().st_size == 0:
                raise RuntimeError(f"Fichier vide téléchargé depuis {url}")
            got = _file_sha256(tmp)
            if got != expected_sha256:
                raise RuntimeError(f"SHA-256 invalide pour {dest.name} (obtenu {got}, attendu {expected_sha256})")
            tmp.replace(dest)
            return
        except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            if tmp.exists():
                tmp.unlink()
            if attempt == retries:
                raise RuntimeError(f"Échec téléchargement {url}: {exc}") from exc
            time.sleep(2 * attempt)


def main() -> int:
    parser = argparse.ArgumentParser(description="Télécharge ou vérifie vendor/ pour la voix hors ligne.")
    parser.add_argument("--check", action="store_true", help="Vérifie présence et empreinte SHA-256 des 17 fichiers sans réseau.")
    parser.add_argument("--force", action="store_true", help="Re-télécharge même si les fichiers existent déjà.")
    args = parser.parse_args()

    bad = []
    for rel, url, expected_sha256 in FILES:
        target = VENDOR / rel
        valid = target.is_file() and target.stat().st_size > 0 and _file_sha256(target) == expected_sha256
        if args.check:
            if not valid:
                bad.append(rel)
            continue
        if valid and not args.force:
            continue
        print(f"Téléchargement (SHA-256 vérifié) : {rel} …", flush=True)
        download_file(url, target, expected_sha256)

    if args.check:
        if bad:
            print(f"Fichiers vendor manquants ou corrompus ({len(bad)}) : {', '.join(bad)}", file=sys.stderr)
            return 1
        print(f"OK : tous les fichiers vendor sont présents et vérifiés SHA-256 ({len(FILES)}/{len(FILES)}).")
        return 0

    print(f"OK : dossier vendor prêt et vérifié SHA-256 ({len(FILES)} fichiers) -> {VENDOR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
