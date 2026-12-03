// dock/conducteur-obs.js — Conducteur du culte et client OBS WebSocket v5
'use strict';

/* =====================================================================
   7. CONDUCTEUR DU CULTE & OBS WEBSOCKET V5
   ===================================================================== */
const CD = { items: [], idx: -1 };
const CD_ICONS = { verse: '📖', song: '🎵', lower: '🎤', sticker: '🏷', media: '🎬', obs_scene: '🎥' };

function saveCd() {
  MCCS.ls.set('mccs.conducteur', CD.items);
  MCCS.send({ t: 'conducteur' }, { conducteur: CD.items });
  updateHint();
}
function loadConducteur() {
  const arr = MCCS.ls.get('mccs.conducteur', []);
  CD.items = Array.isArray(arr) ? arr : [];
  if (CD.idx >= CD.items.length) CD.idx = CD.items.length - 1;
  renderCd();
  updateHint();
}
function runCdItem(it, opts) {
  if (!it) return;
  if (it.type === 'obs_scene') { ObsWS.setScene(it.scene); return; }
  if (it.payload) setPreview(Object.assign({}, it.payload), opts);
}
function stepCd(dir, opts) {
  if (!CD.items.length) return;
  const n = CD.idx < 0 ? 0 : Math.min(Math.max(CD.idx + dir, 0), CD.items.length - 1);
  CD.idx = n; renderCd(); runCdItem(CD.items[n], opts); updateHint();
}
function renderCd() {
  const box = $('cdList'); box.innerHTML = '';
  if (!CD.items.length) {
    box.innerHTML = '<div class="it mut">Conducteur vide. Préparez un élément (verset, chant, bandeau, visuel, média) puis cliquez « ＋ Ajouter l\'aperçu ».</div>';
    return;
  }
  CD.items.forEach((it, i) => {
    const d = document.createElement('div'); d.className = 'it' + (i === CD.idx ? ' sel' : ''); d.tabIndex = 0; d.setAttribute('role', 'button');
    const ico = CD_ICONS[it.type] || '•';
    d.innerHTML = '<span class="n">' + (i + 1) + '</span><span class="t"></span>' +
      '<span style="display:flex;gap:3px;flex:none">' +
      '<button class="sm" data-a="ed" title="Modifier l\'intitulé" aria-label="Modifier l\'intitulé">✎</button>' +
      '<button class="sm" data-a="up" title="Monter" aria-label="Monter l\'élément">↑</button>' +
      '<button class="sm" data-a="dn" title="Descendre" aria-label="Descendre l\'élément">↓</button>' +
      '<button class="sm stop" data-a="rm" title="Retirer" aria-label="Retirer du conducteur">✕</button></span>';
    d.querySelector('.t').textContent = ico + ' ' + (it.label || 'Élément');
    d.onclick = async ev => {
      const b = ev.target.closest('button');
      if (b) {
        ev.stopPropagation();
        const a = b.dataset.a;
        if (a === 'ed') {
          const nv = await askInput('Modifier l\'élément du conducteur', it.label || '');
          if (nv !== null && nv.trim()) { it.label = nv.trim(); saveCd(); renderCd(); }
          return;
        }
        if (a === 'up' && i > 0) { [CD.items[i - 1], CD.items[i]] = [CD.items[i], CD.items[i - 1]]; if (CD.idx === i) CD.idx--; else if (CD.idx === i - 1) CD.idx++; }
        else if (a === 'dn' && i < CD.items.length - 1) { [CD.items[i + 1], CD.items[i]] = [CD.items[i], CD.items[i + 1]]; if (CD.idx === i) CD.idx++; else if (CD.idx === i + 1) CD.idx--; }
        else if (a === 'rm') { CD.items.splice(i, 1); if (CD.idx === i) CD.idx = -1; else if (CD.idx > i) CD.idx--; }
        saveCd(); renderCd();
        return;
      }
      CD.idx = i; renderCd(); runCdItem(it); updateHint();
    };
    box.appendChild(d);
  });
  const cur = box.querySelector('.sel'); if (cur) cur.scrollIntoView({ block: 'nearest' });
}
$('btnCdAdd').onclick = () => {
  if (!preview) { toast('Chargez d\'abord un élément en Aperçu avant de l\'ajouter.', true); return; }
  CD.items.push({ id: MCCS.uid(), type: preview.kind || 'lower', label: summary(preview) || 'Élément', payload: Object.assign({}, preview) });
  saveCd(); renderCd(); toast('Ajouté au conducteur.');
};
$('btnCdNext').onclick = () => stepCd(1);
$('btnCdGoNext').onclick = () => {
  if (!CD.items.length) return;
  stepCd(1, { noLive: true });
  const it = CD.items[CD.idx];
  if (it && it.type !== 'obs_scene' && it.payload) goLive();
};
$('btnCdClear').onclick = async () => {
  if (!CD.items.length) return;
  if (await askConfirm('Vider le conducteur', 'Supprimer tous les éléments du conducteur (' + CD.items.length + ') ?')) {
    CD.items = []; CD.idx = -1; saveCd(); renderCd();
  }
};
$('btnCdScene').onclick = () => {
  const r = $('cdSceneRow');
  r.style.display = r.style.display === 'none' ? 'flex' : 'none';
};
$('btnCdAddScene').onclick = () => {
  const sc = $('cdSceneSel').value; if (!sc) return;
  CD.items.push({ id: MCCS.uid(), type: 'obs_scene', label: 'Scène OBS : ' + sc, scene: sc });
  saveCd(); renderCd(); $('cdSceneRow').style.display = 'none'; toast('Scène OBS ajoutée au conducteur.');
};

/* ---------- Client OBS WebSocket v5 (pur JS + WebCrypto SHA-256) ---------- */
const ObsWS = { ws: null, connected: false, scenes: [], current: '', reqId: 0, manualClose: false };
let obsCfg = MCCS.ls.get('mccs.obsWs', { url: 'ws://127.0.0.1:4455', pass: '', auto: false });

function saveObsCfg() {
  obsCfg = { url: ($('obsWsUrl').value || 'ws://127.0.0.1:4455').trim(), pass: $('obsWsPass').value || '', auto: !!$('chkObsAuto').checked };
  MCCS.ls.set('mccs.obsWs', obsCfg);
}
function setObsBadge(txt, cls) {
  const b = $('obsWsBadge'); b.textContent = txt; b.className = 'fix badge' + (cls ? ' ' + cls : '');
  $('btnObsWs').textContent = ObsWS.connected ? 'Déconnecter' : 'Connecter à OBS';
}
function renderObsScenes() {
  const box = $('obsScenes'); box.innerHTML = '';
  const useMan = ObsWS.connected && ObsWS.scenes.length > 0;
  const scenes = useMan ? ObsWS.scenes : (OBS_SRV.connected ? (OBS_SRV.scenes || []) : []);
  const cur = useMan ? ObsWS.current : (OBS_SRV.scene || '');
  const ok = scenes.length > 0;
  box.classList.toggle('on', ok);
  $('btnCdScene').style.display = ok && SESSION.role === 'operator' ? '' : 'none';
  if (!ok) { $('cdSceneRow').style.display = 'none'; return; }
  $('cdSceneSel').innerHTML = scenes.map(s => '<option value="' + E(s) + '">' + E(s) + '</option>').join('');
  scenes.forEach(s => {
    const b = document.createElement('button');
    b.textContent = s; if (s === cur) b.className = 'live';
    b.onclick = () => {
      if (SESSION.role !== 'operator') return;
      if (useMan) ObsWS.setScene(s);
      else fetch('/api/obs-scene', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sceneName: s }) }).catch(() => {});
    };
    box.appendChild(b);
  });
}
function applyObsBridge(d) {
  if (!d) return;
  OBS_SRV = d;
  $('obsScBadge').textContent = d.connected ? ('OBS : ' + (d.scene || 'connecté')) : 'OBS : —';
  $('obsScBadge').className = 'badge' + (d.connected ? ' ok' : (d.authError ? ' err' : ''));
  $('obsStrBadge').textContent = d.streaming ? ('LIVE ON ' + (d.streamTimecode || '')) : 'LIVE OFF';
  $('obsStrBadge').className = 'badge' + (d.streaming ? ' err' : '');
  $('obsRecBadge').textContent = d.recording ? ('REC ' + (d.recordTimecode || '')) : 'REC OFF';
  $('obsRecBadge').className = 'badge' + (d.recording ? ' err' : '');
  renderObsScenes();
}
function sha256BytesFallback(bytes) {
  const K = [0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
  const H = [0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  const l = bytes.length, pad = ((l + 8) >> 6) + 1, m = new Uint32Array(pad * 16);
  for (let i = 0; i < l; i++) m[i >> 2] |= bytes[i] << (24 - (i & 3) * 8);
  m[l >> 2] |= 0x80 << (24 - (l & 3) * 8); m[m.length - 1] = l * 8;
  const w = new Uint32Array(64), rr = (v, n) => (v >>> n) | (v << (32 - n));
  for (let i = 0; i < m.length; i += 16) {
    for (let t = 0; t < 16; t++) w[t] = m[i + t];
    for (let t = 16; t < 64; t++) {
      const s0 = rr(w[t-15],7)^rr(w[t-15],18)^(w[t-15]>>>3), s1 = rr(w[t-2],17)^rr(w[t-2],19)^(w[t-2]>>>10);
      w[t] = (w[t-16] + s0 + w[t-7] + s1) | 0;
    }
    let [a,b,c,d,e,f,g,h] = H;
    for (let t = 0; t < 64; t++) {
      const t1 = (h + (rr(e,6)^rr(e,11)^rr(e,25)) + ((e&f)^(~e&g)) + K[t] + w[t]) | 0;
      const t2 = ((rr(a,2)^rr(a,13)^rr(a,22)) + ((a&b)^(a&c)^(b&c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    H[0]=(H[0]+a)|0; H[1]=(H[1]+b)|0; H[2]=(H[2]+c)|0; H[3]=(H[3]+d)|0;
    H[4]=(H[4]+e)|0; H[5]=(H[5]+f)|0; H[6]=(H[6]+g)|0; H[7]=(H[7]+h)|0;
  }
  const out = new Uint8Array(32);
  for (let i = 0; i < 8; i++) { out[i*4]=(H[i]>>>24)&255; out[i*4+1]=(H[i]>>>16)&255; out[i*4+2]=(H[i]>>>8)&255; out[i*4+3]=H[i]&255; }
  return out;
}
async function sha256B64(txt) {
  const raw = new TextEncoder().encode(txt);
  const bytes = (window.crypto && window.crypto.subtle)
    ? new Uint8Array(await crypto.subtle.digest('SHA-256', raw))
    : sha256BytesFallback(raw);
  return btoa(String.fromCharCode(...bytes));
}
ObsWS.req = function (requestType, requestData) {
  if (!ObsWS.ws || ObsWS.ws.readyState !== 1) return;
  const d = { requestType, requestId: 'r_' + (++ObsWS.reqId) };
  if (requestData) d.requestData = requestData;
  ObsWS.ws.send(JSON.stringify({ op: 6, d }));
};
ObsWS.setScene = function (sceneName) {
  if (ObsWS.connected && ObsWS.ws && ObsWS.ws.readyState === 1) {
    ObsWS.req('SetCurrentProgramScene', { sceneName }); return;
  }
  if (OBS_SRV.connected) {
    fetch('/api/obs-scene', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sceneName }) }).catch(() => {});
    return;
  }
  toast('OBS WebSocket non connecté (vérifiez OBS › Outils › WebSocket).', true);
};
ObsWS.disconnect = function () {
  ObsWS.manualClose = true;
  if (ObsWS.ws) try { ObsWS.ws.close(); } catch (e) {}
  ObsWS.ws = null; ObsWS.connected = false; ObsWS.scenes = []; ObsWS.current = '';
  setObsBadge('déconnecté', ''); renderObsScenes();
};
ObsWS.connect = function () {
  saveObsCfg();
  if (ObsWS.ws) { try { ObsWS.manualClose = true; ObsWS.ws.close(); } catch (e) {} ObsWS.ws = null; }
  ObsWS.manualClose = false; ObsWS.connected = false;
  setObsBadge('connexion…', '');
  let ws;
  try { ws = new WebSocket(obsCfg.url); } catch (e) { setObsBadge('URL invalide', 'err'); return; }
  ObsWS.ws = ws;
  ws.onmessage = async ev => {
    let msg; try { msg = JSON.parse(ev.data); } catch (e) { return; }
    const op = msg.op, d = msg.d || {};
    if (op === 0) {
      const idPayload = { rpcVersion: 1, eventSubscriptions: 4 };
      if (d.authentication) {
        const sec = await sha256B64((obsCfg.pass || '') + d.authentication.salt);
        idPayload.authentication = await sha256B64(sec + d.authentication.challenge);
      }
      ws.send(JSON.stringify({ op: 1, d: idPayload }));
    } else if (op === 2) {
      ObsWS.connected = true;
      setObsBadge('connecté', 'ok');
      ObsWS.req('GetSceneList');
    } else if (op === 7 && d.requestType === 'GetSceneList') {
      if (d.requestStatus && d.requestStatus.result && d.responseData) {
        ObsWS.scenes = (d.responseData.scenes || []).map(x => x.sceneName).reverse();
        ObsWS.current = d.responseData.currentProgramSceneName || '';
        renderObsScenes();
      }
    } else if (op === 5) {
      if (d.eventType === 'CurrentProgramSceneChanged' && d.eventData) {
        ObsWS.current = d.eventData.sceneName || ''; renderObsScenes();
      } else if (/^Scene(ListChanged|Created|Removed|NameChanged)$/.test(d.eventType || '')) {
        ObsWS.req('GetSceneList');
      }
    }
  };
  ws.onerror = () => { if (!ObsWS.connected) setObsBadge('erreur connexion', 'err'); };
  ws.onclose = ev => {
    const was = ObsWS.connected;
    ObsWS.connected = false; ObsWS.ws = null; ObsWS.scenes = []; ObsWS.current = '';
    if (ev.code === 4009) setObsBadge('mot de passe incorrect', 'err');
    else if (!ObsWS.manualClose && !was) setObsBadge('indisponible', 'err');
    else setObsBadge('déconnecté', '');
    renderObsScenes();
  };
};
$('obsWsUrl').value = obsCfg.url || 'ws://127.0.0.1:4455';
$('obsWsPass').value = obsCfg.pass || '';
$('chkObsAuto').checked = !!obsCfg.auto;
$('chkObsAuto').onchange = saveObsCfg;
$('obsWsUrl').onchange = $('obsWsPass').onchange = saveObsCfg;
$('btnObsWs').onclick = () => { if (ObsWS.connected || (ObsWS.ws && ObsWS.ws.readyState === 0)) ObsWS.disconnect(); else ObsWS.connect(); };

