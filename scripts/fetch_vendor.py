#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/fetch_vendor.py — Télécharge les dépendances vocales hors ligne (Transformers.js + Whisper tiny)
dans ./vendor/ pour la compilation CI et le développement local sans alourdir le dépôt Git.
"""
import argparse
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
TF_VERSION = "3.8.1"
TF_BASE = f"https://cdn.jsdelivr.net/npm/@huggingface/transformers@{TF_VERSION}/dist"
HF_BASE = "https://huggingface.co/Xenova/whisper-tiny/resolve/main"

FILES = [
    ("transformers.min.js", f"{TF_BASE}/transformers.min.js"),
    ("transformers.web.min.js", f"{TF_BASE}/transformers.web.min.js"),
    ("ort-wasm-simd-threaded.jsep.mjs", f"{TF_BASE}/ort-wasm-simd-threaded.jsep.mjs"),
    ("ort-wasm-simd-threaded.jsep.wasm", f"{TF_BASE}/ort-wasm-simd-threaded.jsep.wasm"),
    ("models/Xenova/whisper-tiny/added_tokens.json", f"{HF_BASE}/added_tokens.json"),
    ("models/Xenova/whisper-tiny/config.json", f"{HF_BASE}/config.json"),
    ("models/Xenova/whisper-tiny/generation_config.json", f"{HF_BASE}/generation_config.json"),
    ("models/Xenova/whisper-tiny/merges.txt", f"{HF_BASE}/merges.txt"),
    ("models/Xenova/whisper-tiny/normalizer.json", f"{HF_BASE}/normalizer.json"),
    ("models/Xenova/whisper-tiny/preprocessor_config.json", f"{HF_BASE}/preprocessor_config.json"),
    ("models/Xenova/whisper-tiny/quantize_config.json", f"{HF_BASE}/quantize_config.json"),
    ("models/Xenova/whisper-tiny/special_tokens_map.json", f"{HF_BASE}/special_tokens_map.json"),
    ("models/Xenova/whisper-tiny/tokenizer.json", f"{HF_BASE}/tokenizer.json"),
    ("models/Xenova/whisper-tiny/tokenizer_config.json", f"{HF_BASE}/tokenizer_config.json"),
    ("models/Xenova/whisper-tiny/vocab.json", f"{HF_BASE}/vocab.json"),
    ("models/Xenova/whisper-tiny/onnx/decoder_model_merged_quantized.onnx", f"{HF_BASE}/onnx/decoder_model_merged_quantized.onnx"),
    ("models/Xenova/whisper-tiny/onnx/encoder_model_quantized.onnx", f"{HF_BASE}/onnx/encoder_model_quantized.onnx"),
]


def download_file(url: str, dest: Path, retries: int = 3) -> None:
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
    parser.add_argument("--check", action="store_true", help="Vérifie uniquement la présence des 17 fichiers sans réseau.")
    parser.add_argument("--force", action="store_true", help="Re-télécharge même si les fichiers existent déjà.")
    args = parser.parse_args()

    missing = []
    for rel, url in FILES:
        target = VENDOR / rel
        exists = target.is_file() and target.stat().st_size > 0
        if args.check:
            if not exists:
                missing.append(rel)
            continue
        if exists and not args.force:
            continue
        print(f"Téléchargement : {rel} …", flush=True)
        download_file(url, target)

    if args.check:
        if missing:
            print(f"Fichiers vendor manquants ({len(missing)}) : {', '.join(missing)}", file=sys.stderr)
            return 1
        print(f"OK : tous les fichiers vendor sont présents ({len(FILES)}/{len(FILES)}).")
        return 0

    print(f"OK : dossier vendor prêt ({len(FILES)} fichiers) -> {VENDOR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
