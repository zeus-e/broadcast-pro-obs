#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
voice_bridge.py — Pont de reconnaissance vocale HORS LIGNE (secours) pour dock.html.

À utiliser si le navigateur interne d'OBS (CEF) bloque l'accès au microphone : ce script capture le micro
lui-même (sounddevice), transcrit avec faster-whisper, et envoie le texte à dock.html par WebSocket
ws://localhost:8765. dock.html s'y connecte AUTOMATIQUEMENT quand le micro du navigateur est refusé.

Installation (une seule fois, dans un environnement virtuel) :
    python -m venv .venv
    .venv\\Scripts\\activate            (macOS/Linux : source .venv/bin/activate)
    pip install faster-whisper sounddevice websockets numpy
Lancement :
    python voice_bridge.py                      # modèle « base » (bon compromis CPU)
    python voice_bridge.py --modele small       # plus précis, plus lent
    python voice_bridge.py --modele C:\\modeles\\faster-whisper-base   # dossier local = 100 % hors ligne
Le modèle est téléchargé une seule fois (cache Hugging Face) puis fonctionne sans Internet.

Protocole (JSON) :
  dock → pont : {"cmd":"list_devices"} · {"cmd":"listen","on":true,"device":3,"language":"fr"} · {"cmd":"listen","on":false}
  pont → dock : {"type":"transcript","text":"…"} · {"type":"level","value":0.12}
                {"type":"devices","devices":[{"index":1,"name":"…"}]} · {"type":"status","message":"…"}
La reconnaissance ne fait QUE renvoyer du texte : c'est dock.html qui le charge en Aperçu — jamais à l'antenne.
"""
import argparse
import asyncio
import json
import queue
import re
import sys
import threading
import time

try:
    import numpy as np
    import sounddevice as sd
    import websockets
    from faster_whisper import WhisperModel
except ImportError as exc:
    sys.exit(f"Module manquant ({exc.name}). Installez : pip install faster-whisper sounddevice websockets numpy")

RATE = 16000
BLOCK = 1600                      # 0,1 s
HALLUCINATIONS = re.compile(r"sous-titr|merci d'avoir regard|amara\.org|abonnez-vous|thanks for watching", re.I)
# Oriente Whisper vers le vocabulaire attendu (références bibliques dictées)
DEFAULT_PROMPT = ("Genèse, Exode, Lévitique, Nombres, Deutéronome, Josué, Juges, Ruth, Samuel, Rois, Chroniques, Esdras, Néhémie, "
                  "Esther, Job, Psaumes, Proverbes, Ecclésiaste, Cantique, Ésaïe, Jérémie, Lamentations, Ézéchiel, Daniel, Osée, "
                  "Joël, Amos, Abdias, Jonas, Michée, Nahum, Habacuc, Sophonie, Aggée, Zacharie, Malachie, Matthieu, Marc, Luc, "
                  "Jean, Actes, Romains, Corinthiens, Galates, Éphésiens, Philippiens, Colossiens, Thessaloniciens, Timothée, "
                  "Tite, Philémon, Hébreux, Jacques, Pierre, Jude, Apocalypse. Jean chapitre 3 verset 16.")


class Bridge:
    def __init__(self, args):
        self.args = args
        self.loop = None
        self.clients = set()
        self.audio_q = queue.Queue(maxsize=200)
        self.stream = None
        self.listening = False
        self.language = args.langue
        self.device = args.device_index
        self.stop = threading.Event()
        print(f"Chargement du modèle faster-whisper « {args.modele} » (téléchargé une seule fois)…", flush=True)
        self.model = WhisperModel(args.modele, device="cpu", compute_type="int8")
        threading.Thread(target=self.worker, daemon=True).start()

    # ------------------------------------------------------------ envoi
    def push(self, obj):
        if self.loop and self.clients:
            self.loop.call_soon_threadsafe(asyncio.ensure_future, self.broadcast(obj))

    async def broadcast(self, obj):
        data = json.dumps(obj, ensure_ascii=False)
        for ws in list(self.clients):
            try:
                await ws.send(data)
            except Exception:
                self.clients.discard(ws)

    # ------------------------------------------------------------ micro
    @staticmethod
    def devices():
        out, seen = [], set()
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_input_channels", 0) > 0 and d["name"] not in seen:
                seen.add(d["name"])
                out.append({"index": i, "name": d["name"]})
        return out

    def callback(self, indata, frames, t, status):
        try:
            self.audio_q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def start_stream(self, device, language):
        self.stop_stream()
        if language:
            self.language = language
        self.device = device if device is not None else self.device
        try:
            self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                                         device=self.device, callback=self.callback)
            self.stream.start()
            self.listening = True
            self.push({"type": "status", "message": f"écoute démarrée (langue : {self.language})"})
        except Exception as exc:
            self.listening = False
            self.push({"type": "status", "message": f"micro impossible : {exc}"})

    def stop_stream(self):
        self.listening = False
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    # ------------------------------------------------------------ segmentation + transcription
    def worker(self):
        seg, prev, speaking, silent, noise, last_level = [], None, False, 0, 0.004, 0.0
        while not self.stop.is_set():
            try:
                f = self.audio_q.get(timeout=0.3)
            except queue.Empty:
                continue
            if not self.listening:
                seg, speaking, silent = [], False, 0
                continue
            rms = float(np.sqrt(np.mean(f * f)))
            if time.time() - last_level > 0.1:
                last_level = time.time()
                self.push({"type": "level", "value": round(rms, 4)})
            if rms > max(0.012, noise * 3):
                if not speaking:
                    speaking, seg = True, ([prev] if prev is not None else [])
                seg.append(f)
                silent = 0
            else:
                noise = noise * 0.97 + rms * 0.03
                prev = f
                if speaking:
                    seg.append(f)
                    silent += 1
            if speaking and (silent >= 8 or len(seg) * BLOCK >= RATE * 14):
                audio = np.concatenate(seg)
                seg, speaking, silent = [], False, 0
                if len(audio) >= RATE * 0.7:
                    self.transcribe(audio)

    def transcribe(self, audio):
        try:
            segments, _ = self.model.transcribe(audio, language=self.language, beam_size=1, vad_filter=False,
                                                initial_prompt=self.args.prompt, condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segments).strip()
            if len(text) > 2 and not HALLUCINATIONS.search(text):
                print("→", text, flush=True)
                self.push({"type": "transcript", "text": text})
        except Exception as exc:
            self.push({"type": "status", "message": f"erreur de transcription : {exc}"})

    # ------------------------------------------------------------ WebSocket
    async def handler(self, ws, *_):
        self.clients.add(ws)
        await ws.send(json.dumps({"type": "status", "message": "pont connecté"}))
        try:
            async for raw in ws:
                try:
                    m = json.loads(raw)
                except ValueError:
                    continue
                cmd = m.get("cmd")
                if cmd == "list_devices":
                    await ws.send(json.dumps({"type": "devices", "devices": self.devices()}))
                elif cmd == "listen":
                    if m.get("on"):
                        self.start_stream(m.get("device"), m.get("language"))
                    else:
                        self.stop_stream()
        finally:
            self.clients.discard(ws)
            if not self.clients:
                self.stop_stream()

    async def run(self):
        self.loop = asyncio.get_running_loop()
        origins = [o.strip() for o in self.args.origines.split(",") if o.strip()]
        async with websockets.serve(self.handler, "localhost", self.args.port, origins=origins or None):
            print(f"Pont vocal prêt : ws://localhost:{self.args.port}  (origines autorisées : {', '.join(origins)})", flush=True)
            print("Micros disponibles :", ", ".join(f"[{d['index']}] {d['name']}" for d in self.devices()), flush=True)
            await asyncio.Future()


def main():
    ap = argparse.ArgumentParser(description="Pont de reconnaissance vocale hors ligne pour dock.html")
    ap.add_argument("--modele", default="base", help="tiny | base | small | medium ou chemin d'un dossier local")
    ap.add_argument("--langue", default="fr", help="fr, ln (lingala), pt, en")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--device-index", type=int, default=None, help="index du micro (voir la liste affichée)")
    ap.add_argument("--origines", default="http://localhost:8800,http://127.0.0.1:8800",
                    help="origines web autorisées à se connecter (adaptez si vous changez le port du serveur)")
    ap.add_argument("--prompt", default=DEFAULT_PROMPT, help="amorce de vocabulaire pour Whisper")
    args = ap.parse_args()
    try:
        asyncio.run(Bridge(args).run())
    except KeyboardInterrupt:
        print("\nPont arrêté.")


if __name__ == "__main__":
    main()
