// dock/whisper-worker.js — Worker dédié pour transcrire l'audio sans bloquer l'interface régie
'use strict';

const LIB_URLS = ['/vendor/transformers.min.js', 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3'];
const HALLU = /sous-titr|merci d'avoir regard|amara\.org|abonnez-vous|thanks for watching/i;
const pipes = {};

async function loadLib() {
  let lib = null, fromVendor = false, lastErr;
  for (const u of LIB_URLS) {
    try { lib = await import(u); fromVendor = u.startsWith('/vendor/'); break; } catch (e) { lastErr = e; }
  }
  if (!lib) throw new Error('Bibliothèque Whisper introuvable : ' + (lastErr && lastErr.message));
  if (fromVendor && lib.env && lib.env.backends && lib.env.backends.onnx && lib.env.backends.onnx.wasm) {
    lib.env.backends.onnx.wasm.wasmPaths = '/vendor/';
    if (!self.crossOriginIsolated) lib.env.backends.onnx.wasm.numThreads = 1;
  }
  return lib;
}

async function getPipe(modelId) {
  const id = modelId || 'Xenova/whisper-tiny';
  if (pipes[id]) return pipes[id];
  const lib = await loadLib();
  let hasLocalModel = false;
  if (id === 'Xenova/whisper-tiny') {
    try {
      const chk = await fetch('/vendor/models/Xenova/whisper-tiny/config.json', { method: 'HEAD', cache: 'no-store' });
      hasLocalModel = chk.ok;
    } catch (e) {}
  }
  if (hasLocalModel) {
    lib.env.allowLocalModels = true;
    lib.env.localModelPath = '/vendor/models/';
    lib.env.allowRemoteModels = false;
    lib.env.useBrowserCache = false;
  } else {
    lib.env.allowLocalModels = false;
    lib.env.allowRemoteModels = true;
    lib.env.useBrowserCache = true;
  }
  const files = {};
  const pipe = await lib.pipeline('automatic-speech-recognition', id, {
    dtype: 'q8',
    device: 'wasm',
    progress_callback: p => {
      if (p.file && p.total) {
        files[p.file] = [p.loaded || 0, p.total];
        const L = Object.values(files);
        const sum = L.reduce((a, x) => a + x[0], 0), tot = L.reduce((a, x) => a + x[1], 0);
        self.postMessage({ type: 'status', pct: Math.round((sum / tot) * 25), text: 'Chargement du modèle Whisper (' + Math.round(100 * sum / tot) + ' %)…' });
      }
    }
  });
  pipes[id] = pipe;
  return pipe;
}

function findSilenceCuts(pcm) {
  const SR = 16000, chunkTarget = 10 * SR, win = Math.floor(0.2 * SR);
  const cuts = [0];
  while (cuts[cuts.length - 1] + chunkTarget + 2 * SR < pcm.length) {
    const center = cuts[cuts.length - 1] + chunkTarget;
    const lo = Math.max(cuts[cuts.length - 1] + 5 * SR, center - 2 * SR);
    const hi = Math.min(pcm.length - 2 * SR, center + 2 * SR);
    let bestPos = center, bestEnergy = Infinity;
    for (let pos = lo; pos < hi; pos += Math.floor(win / 2)) {
      let e = 0;
      for (let k = 0; k < win && pos + k < pcm.length; k++) e += pcm[pos + k] * pcm[pos + k];
      if (e < bestEnergy) { bestEnergy = e; bestPos = pos; }
    }
    cuts.push(bestPos);
  }
  cuts.push(pcm.length);
  return cuts;
}

function formatStanzas(lines) {
  const stanzas = [];
  for (let i = 0; i < lines.length; i += 4) stanzas.push(lines.slice(i, i + 4).join('\n'));
  return stanzas.join('\n\n');
}

self.onmessage = async ev => {
  const msg = ev.data || {};
  if (msg.type !== 'transcribe') return;
  try {
    const pcm = msg.pcm;
    const modelId = msg.model || 'Xenova/whisper-tiny';
    self.postMessage({ type: 'status', pct: 5, text: 'Préparation du modèle IA (' + modelId.split('/').pop() + ')…' });
    const pipe = await getPipe(modelId);

    const cuts = findSilenceCuts(pcm);
    const nChunks = cuts.length - 1;
    const langMap = { fr: 'french', en: 'english', pt: 'portuguese', ln: undefined };
    const langName = msg.lang ? (langMap[msg.lang] || msg.lang) : undefined;
    const rawLines = [];

    for (let i = 0; i < nChunks; i++) {
      const pct = 25 + Math.round((i / nChunks) * 75);
      self.postMessage({ type: 'status', pct, text: 'Transcription IA (' + (i + 1) + '/' + nChunks + ')…' });
      const slice = pcm.subarray(cuts[i], cuts[i + 1]);

      // Ignore une tranche totalement silencieuse
      let sq = 0;
      for (let k = 0; k < slice.length; k += 8) sq += slice[k] * slice[k];
      const rms = Math.sqrt(sq / Math.max(1, slice.length / 8));
      if (rms < 0.002) continue;

      const res = await pipe(slice, Object.assign({ task: 'transcribe' }, langName ? { language: langName } : {}));
      const pieces = String((res && res.text) || '').split(/(?<=[.!?\n])\s+|,\s+(?=[A-ZÀ-Ü])/);
      let added = false;
      pieces.forEach(p => {
        const clean = String(p || '').replace(/\s+/g, ' ').trim();
        if (!clean || clean.length < 2 || HALLU.test(clean)) return;
        if (rawLines.length && rawLines[rawLines.length - 1].toLowerCase() === clean.toLowerCase()) return;
        rawLines.push(clean);
        added = true;
      });
      if (added) {
        self.postMessage({ type: 'partial', pct: 25 + Math.round(((i + 1) / nChunks) * 75), lyrics: formatStanzas(rawLines) });
      }
    }
    self.postMessage({ type: 'done', lyrics: formatStanzas(rawLines) });
  } catch (err) {
    self.postMessage({ type: 'error', error: (err && err.message) ? err.message : String(err) });
  }
};
