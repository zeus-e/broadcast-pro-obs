// dock/voice.js — Reconnaissance vocale hors ligne (Whisper + pont Python)
'use strict';

/* ---------------------------------------------------------------------
   Reconnaissance vocale 100 % hors ligne (Whisper tiny + repli pont Python)
   --------------------------------------------------------------------- */
const V = { stream: null, ctx: null, proc: null, listening: false, seg: [], prev: null, speaking: false, silent: 0, noise: 0.004,
  busy: false, queue: null, level: 0, transcriber: null, transcribers: {}, loading: false, mode: 'local', ws: null, bridgeDevices: [], retry: null, rate: 16000 };
const LIB_URLS = ['./vendor/transformers.min.js', 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3'];
const HALLU = /sous-titr|merci d'avoir regard|amara\.org|abonnez-vous|thanks for watching/i;
const vlog = txt => { const d = document.createElement('div'); d.textContent = new Date().toLocaleTimeString('fr-FR') + '  ' + txt; const b = $('voiceLog'); b.prepend(d); while (b.childNodes.length > 40) b.lastChild.remove(); };
const setModelBadge = (txt, cls) => { const b = $('modelBadge'); b.textContent = txt; b.className = 'fix badge ' + (cls || ''); };

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});   // cache hors ligne de la bibliothèque

async function loadWhisperLib() {
  let lib = null, fromVendor = false, lastErr;
  for (const u of LIB_URLS) { try { lib = await import(u); fromVendor = u.startsWith('./vendor/'); break; } catch (e) { lastErr = e; } }
  if (!lib) throw new Error('bibliothèque introuvable : ' + (lastErr && lastErr.message));
  if (fromVendor && lib.env && lib.env.backends && lib.env.backends.onnx && lib.env.backends.onnx.wasm) {
    lib.env.backends.onnx.wasm.wasmPaths = '/vendor/';
    if (!window.crossOriginIsolated) lib.env.backends.onnx.wasm.numThreads = 1;
  }
  return lib;
}

async function ensureWhisperModel(modelId, onProg) {
  const id = modelId || 'Xenova/whisper-tiny';
  if (V.transcribers[id]) return V.transcribers[id];
  const lib = await loadWhisperLib();
  let hasLocalModel = false;
  if (id === 'Xenova/whisper-tiny') {
    try { const chk = await fetch('/vendor/models/Xenova/whisper-tiny/config.json', { method: 'HEAD', cache: 'no-store' }); hasLocalModel = chk.ok; } catch (e) {}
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
    dtype: 'q8', device: 'wasm',
    progress_callback: p => {
      if (p.file && p.total) {
        files[p.file] = [p.loaded || 0, p.total];
        const L = Object.values(files);
        const sum = L.reduce((a, x) => a + x[0], 0), tot = L.reduce((a, x) => a + x[1], 0);
        const pct = Math.round(100 * sum / tot);
        if (onProg) onProg(pct);
      }
    }
  });
  V.transcribers[id] = pipe;
  if (id === 'Xenova/whisper-tiny') V.transcriber = pipe;
  return pipe;
}

async function loadModel() {
  if (V.transcriber || V.loading) return V.transcriber;
  V.loading = true; setModelBadge('chargement…'); $('modelProg').style.display = ''; $('modelProg').value = 0;
  try {
    V.transcriber = await ensureWhisperModel('Xenova/whisper-tiny', pct => { $('modelProg').value = pct; });
    MCCS.ls.set('mccs.modelCached', true);
    setModelBadge('prêt (hors ligne)', 'ok'); vlog('Modèle vocal prêt — fonctionne désormais sans Internet.');
  } catch (e) { setModelBadge('erreur', 'err'); vlog('Modèle vocal : ' + e.message); V.transcriber = null; }
  V.loading = false; $('modelProg').style.display = 'none';
  return V.transcriber;
}

let activeAudioWorker = null;
function cancelAudioTranscription() {
  if (activeAudioWorker) {
    try { activeAudioWorker.terminate(); } catch (e) {}
    activeAudioWorker = null;
  }
}

async function transcribeAudioArrayBuffer(arrayBuf, opts) {
  const o = opts || {};
  const onStatus = o.onStatus || (() => {});
  const onProg = o.onProgress || (() => {});
  const onPartial = o.onPartial || (() => {});
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) throw new Error('Décodage WebAudio indisponible dans ce navigateur.');
  onStatus('Décodage de la piste audio…');
  onProg(8);
  const tmpCtx = new AC();
  let decoded;
  try {
    decoded = await tmpCtx.decodeAudioData(arrayBuf.slice(0));
  } finally {
    try { await tmpCtx.close(); } catch (e) {}
  }
  const targetLen = Math.max(1, Math.ceil(decoded.duration * 16000));
  const off = new OfflineAudioContext(1, targetLen, 16000);
  const src = off.createBufferSource();
  src.buffer = decoded;
  src.connect(off.destination);
  src.start(0);
  const rendered = await off.startRendering();
  const pcmCopy = new Float32Array(rendered.getChannelData(0));

  cancelAudioTranscription();
  return new Promise((resolve, reject) => {
    const w = new Worker('dock/whisper-worker.js', { type: 'module' });
    activeAudioWorker = w;
    let settled = false;
    w.onmessage = ev => {
      const m = ev.data || {};
      if (m.type === 'status') {
        if (m.text) onStatus(m.text);
        if (m.pct != null) onProg(m.pct);
      } else if (m.type === 'partial') {
        if (m.pct != null) onProg(m.pct);
        if (m.lyrics) onPartial(m.lyrics);
      } else if (m.type === 'done') {
        settled = true;
        if (activeAudioWorker === w) activeAudioWorker = null;
        try { w.terminate(); } catch (e) {}
        onProg(100);
        resolve(m.lyrics || '');
      } else if (m.type === 'error') {
        settled = true;
        if (activeAudioWorker === w) activeAudioWorker = null;
        try { w.terminate(); } catch (e) {}
        reject(new Error(m.error || 'Erreur de transcription Whisper.'));
      }
    };
    w.onerror = err => {
      if (settled) return;
      settled = true;
      if (activeAudioWorker === w) activeAudioWorker = null;
      try { w.terminate(); } catch (e) {}
      reject(new Error((err && err.message) || 'Erreur Worker Whisper.'));
    };
    w.postMessage({ type: 'transcribe', pcm: pcmCopy, lang: o.lang || '', model: o.model || 'Xenova/whisper-tiny' }, [pcmCopy.buffer]);
  });
}
$('btnModel').onclick = loadModel;
if (MCCS.ls.get('mccs.modelCached', false)) setModelBadge('en cache — chargé à l\'écoute');

async function refreshMics() {
  const sel = $('micSel'); let devs = [];
  try {
    if (!navigator.mediaDevices) throw new Error('indisponible');
    devs = await navigator.mediaDevices.enumerateDevices();
    if (devs.some(d => d.kind === 'audioinput' && !d.label)) {          // pas encore d'autorisation : on la demande une fois
      try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach(t => t.stop()); devs = await navigator.mediaDevices.enumerateDevices(); } catch (e) { vlog('Autorisation micro refusée : ' + e.name); }
    }
  } catch (e) { vlog('Liste des micros indisponible dans ce navigateur.'); }
  const cur = S.mic || sel.value;
  sel.innerHTML = '<option value="">Micro par défaut</option>' + devs.filter(d => d.kind === 'audioinput').map(d => '<option value="' + E(d.deviceId) + '">' + E(d.label || 'Micro') + '</option>').join('') +
    V.bridgeDevices.map(d => '<option value="bridge:' + d.index + '">🐍 ' + E(d.name) + ' (pont Python)</option>').join('');
  if ([...sel.options].some(o => o.value === cur)) sel.value = cur;
}
$('btnMics').onclick = () => { if (!V.ws || V.ws.readyState > 1) connectBridge(null, true); refreshMics(); };
$('micSel').onchange = () => { S.mic = $('micSel').value; saveS(); if (V.listening) { stopListening(); startListening(); } };
$('voiceLang').onchange = () => { if (V.listening && V.mode === 'bridge' && V.ws && V.ws.readyState === 1) V.ws.send(JSON.stringify({ cmd: 'listen', on: true, device: S.mic && S.mic.startsWith('bridge:') ? +S.mic.slice(7) : null, language: { french: 'fr', lingala: 'ln', portuguese: 'pt', english: 'en' }[$('voiceLang').value] })); };
if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) navigator.mediaDevices.addEventListener('devicechange', refreshMics);

/* --- capture + segmentation par détection d'énergie --- */
function resample(a, from, to) {
  if (from === to) return a; const r = from / to, n = Math.floor(a.length / r), o = new Float32Array(n);
  for (let i = 0; i < n; i++) { const p = i * r, i0 = Math.floor(p), f = p - i0; o[i] = a[i0] * (1 - f) + (a[Math.min(i0 + 1, a.length - 1)] * f); }
  return o;
}
async function startListening() {
  V.listening = true; $('listenState').textContent = 'ON'; $('chkListen').checked = true;
  const dev = $('micSel').value;
  if (dev.startsWith('bridge:') || V.forceBridge) { startBridge(dev.startsWith('bridge:') ? +dev.slice(7) : null); return; }
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw Object.assign(new Error('API micro absente'), { name: 'NotSupported' });
    V.stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: dev ? { exact: dev } : undefined, channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
  } catch (e) {
    vlog('Micro du navigateur bloqué (' + e.name + ') → bascule vers le pont Python (voice_bridge.py).');
    $('micSource').textContent = 'pont Python'; startBridge(null); return;
  }
  V.mode = 'local'; $('micSource').textContent = 'navigateur (Whisper tiny local)';
  if (!V.transcriber) loadModel();
  V.ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 }); V.rate = V.ctx.sampleRate;
  const src = V.ctx.createMediaStreamSource(V.stream); V.proc = V.ctx.createScriptProcessor(4096, 1, 1);
  V.proc.onaudioprocess = ev => onFrame(new Float32Array(ev.inputBuffer.getChannelData(0)));
  src.connect(V.proc); V.proc.connect(V.ctx.destination);
  vlog('Écoute démarrée.');
}
function stopListening() {
  V.listening = false; $('listenState').textContent = 'OFF'; $('chkListen').checked = false; V.level = 0;
  if (V.proc) { V.proc.disconnect(); V.proc.onaudioprocess = null; V.proc = null; }
  if (V.ctx) { V.ctx.close(); V.ctx = null; }
  if (V.stream) { V.stream.getTracks().forEach(t => t.stop()); V.stream = null; }
  if (V.ws && V.ws.readyState === 1) V.ws.send(JSON.stringify({ cmd: 'listen', on: false }));
  clearTimeout(V.retry); V.seg = []; V.speaking = false;
}
$('chkListen').onchange = () => $('chkListen').checked ? startListening() : stopListening();

function onFrame(f) {
  let s = 0; for (let i = 0; i < f.length; i++) s += f[i] * f[i];
  const rms = Math.sqrt(s / f.length); V.level = Math.max(rms, V.level * 0.85);
  const th = Math.max(0.012, V.noise * 3);
  if (rms > th) {
    if (!V.speaking) { V.speaking = true; V.seg = V.prev ? [V.prev] : []; }
    V.seg.push(f); V.silent = 0;
  } else {
    V.noise = V.noise * 0.97 + rms * 0.03; V.prev = f;
    if (V.speaking) { V.seg.push(f); V.silent++; }
  }
  if (V.speaking && (V.silent >= 3 || V.seg.length * 4096 >= V.rate * 14)) {
    const len = V.seg.reduce((a, x) => a + x.length, 0), all = new Float32Array(len); let o = 0;
    V.seg.forEach(x => { all.set(x, o); o += x.length; });
    V.seg = []; V.speaking = false; V.silent = 0;
    if (len >= V.rate * 0.7) transcribe(resample(all, V.rate, 16000));
  }
}
async function transcribe(audio) {
  if (!V.transcriber) { vlog('(parole détectée — modèle pas encore prêt)'); return; }
  if (V.busy) { V.queue = audio; return; }
  V.busy = true;
  try {
    const out = await V.transcriber(audio, { language: $('voiceLang').value, task: 'transcribe', chunk_length_s: 30 });
    const text = (out.text || '').trim();
    if (text.length > 2 && !HALLU.test(text)) onTranscript(text);
  } catch (e) { vlog('Erreur de transcription : ' + e.message); }
  V.busy = false;
  if (V.queue) { const q = V.queue; V.queue = null; transcribe(q); }
}

/* --- pont Python (voice_bridge.py) --- */
function startBridge(deviceIndex) {
  V.mode = 'bridge'; $('micSource').textContent = 'pont Python (faster-whisper)';
  connectBridge(deviceIndex);
}
function connectBridge(deviceIndex, silent) {
  if (V.ws && V.ws.readyState <= 1) { if (V.ws.readyState === 1) { V.ws.send(JSON.stringify({ cmd: 'list_devices' })); if (V.listening) V.ws.send(JSON.stringify({ cmd: 'listen', on: true, device: deviceIndex })); } return; }
  let ws; try { ws = new WebSocket('ws://localhost:8765'); } catch (e) { return; }
  V.ws = ws;
  ws.onopen = () => {
    $('bridgeBadge').textContent = 'connecté'; $('bridgeBadge').className = 'badge ok'; if (!silent || V.listening) vlog('Pont Python connecté (ws://localhost:8765).');
    ws.send(JSON.stringify({ cmd: 'list_devices' }));
    if (V.listening) ws.send(JSON.stringify({ cmd: 'listen', on: true, device: deviceIndex, language: { french: 'fr', lingala: 'ln', portuguese: 'pt', english: 'en' }[$('voiceLang').value] }));
  };
  ws.onmessage = ev => {
    let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m.type === 'transcript') onTranscript(m.text);
    else if (m.type === 'level') V.level = m.value;
    else if (m.type === 'devices') { V.bridgeDevices = m.devices || []; refreshMics(); }
    else if (m.type === 'status') vlog('Pont : ' + m.message);
  };
  ws.onclose = () => {
    $('bridgeBadge').textContent = 'inactif'; $('bridgeBadge').className = 'badge';
    if (V.listening && V.mode === 'bridge') { V.retry = setTimeout(() => connectBridge(deviceIndex), 4000); }
  };
  ws.onerror = () => { if (!silent && V.listening) vlog('Pont Python injoignable — lancez : python voice_bridge.py'); };
}

/* --- interprétation du texte reconnu : TOUJOURS vers l'aperçu uniquement --- */
function onTranscript(text) {
  const mode = $('voiceMode').value === 'auto' ? (activeTab === 1 ? 'louange' : 'parole') : $('voiceMode').value;
  if (mode === 'parole') {
    const r = BibleRef.parseSpoken(text);
    if (r) {
      const label = BibleRef.bookName(r.id, 'fr') + ' ' + r.chapter + (r.v1 ? ':' + r.v1 + (r.v2 !== r.v1 ? '-' + r.v2 : '') : '');
      vlog('« ' + text + ' » → ' + label + ' (aperçu — Entrée pour afficher)');
      $('refInput').value = label; lastQuery = label; showTab(0); openPassage(r.id, r.chapter, r.v1, r.v2, { noLive: true });
    } else vlog('« ' + text + ' » — aucune référence biblique reconnue.');
  } else {
    const s = matchSong(text);
    if (s) { vlog('« ' + text + ' » → chant « ' + s.title + ' » (aperçu — Entrée pour afficher)'); showTab(1); selectSong(s.id, 0, { noLive: true }); }
    else vlog('« ' + text + ' » — aucun chant correspondant.');
  }
}
function lev(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i]); for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}
function matchSong(text) {
  const said = norm(text).replace(/[^a-z0-9 ]/g, ' ').split(' ').filter(Boolean);
  let best = null, bs = 0;
  Sg.songs.forEach(s => {
    const tt = norm(s.title).replace(/[^a-z0-9 ]/g, ' ').split(' ').filter(w => w.length > 2); if (!tt.length) return;
    const hit = tt.filter(w => said.some(x => x === w || (w.length >= 5 && lev(x, w) <= 1))).length, sc = hit / tt.length;
    if (sc > bs) { bs = sc; best = s; }
  });
  return bs >= 0.6 ? best : null;
}
(function vuLoop() { $('vu').style.width = Math.min(100, V.level * 600) + '%'; V.level *= 0.92; requestAnimationFrame(vuLoop); })();

