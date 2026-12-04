// dock/speakers.js — Orateurs, bandeaux, logos fixes et presets
'use strict';

/* =====================================================================
   3. ORATEUR & BANDEAUX
   ===================================================================== */
const PRESETS = [
  ['bienvenue', 'Bienvenue'], ['orateur', 'Orateur du jour'], ['louange', 'Louange'],
  ['priere', 'Prière'], ['dimes', 'Dîmes & Offrandes'], ['annonces', 'Annonces']];
let speakers = [], curSpeaker = MCCS.ls.get('mccs.speaker', null);

async function syncSpeakersServer() { MCCS.ls.set('mccs.intervenants', speakers); MCCS.send({ t: 'intervenants' }, { intervenants: speakers }); }
async function loadSpeakers(fromSrv) {
  let list = (await MCCS.idb.all('intervenants')).map(x => x.value);
  const srv = MCCS.ls.get('mccs.intervenants', null);
  if ((fromSrv || !list.length) && Array.isArray(srv)) {
    if (fromSrv) await MCCS.idb.clear('intervenants');
    for (const x of srv) await MCCS.idb.put('intervenants', x.id, x);
    list = srv;
  }
  speakers = list.sort((a, b) => a.name.localeCompare(b.name, 'fr'));
  renderSpeakers();
}
const fullName = s => (s.title ? s.title + ' ' : '') + s.name;
const SPEAKER_TITLES = [
  { m: 'Pasteur', f: 'Pasteure', v: null },
  { m: 'Missionnaire International', f: 'Missionnaire Internationale', v: null },
  { m: 'Missionnaire', f: 'Missionnaire', v: null },
  { m: 'Frère', f: 'Sœur', v: null },
  { m: 'Diacre', f: 'Diaconesse', v: null },
  { m: 'Évangéliste', f: 'Évangéliste', v: null },
  { m: 'Prophète', f: 'Prophétesse', v: null },
  { m: 'Apôtre', f: 'Apôtre', v: null },
  { m: 'Docteur', f: 'Docteure', v: null },
  { m: 'Ancien', f: 'Ancienne', v: null },
  { m: 'Invité', f: 'Invitée', v: null },
  { m: '(sans titre)', f: '(sans titre)', v: '' }
];
const GENDERED_ROLES = [
  ['ORATEUR DU JOUR', 'ORATRICE DU JOUR'],
  ['MISSIONNAIRE INTERNATIONAL', 'MISSIONNAIRE INTERNATIONALE'],
  ['MODÉRATEUR', 'MODÉRATRICE'],
  ['INVITÉ SPÉCIAL', 'INVITÉE SPÉCIALE']
];
function inferSpeakerGender(s) {
  if (s && (s.gender === 'F' || s.gender === 'M')) return s.gender;
  const t = String((s && s.title) || '').trim();
  const hitF = SPEAKER_TITLES.find(x => x.m !== x.f && x.f === t);
  if (hitF) return 'F';
  return 'M';
}
function accordRole(role, gender) {
  const g = gender === 'F' ? 1 : 0;
  for (const pair of GENDERED_ROLES) {
    if (pair[0] === role || pair[1] === role) return pair[g];
  }
  return role;
}
function renderSpeakerTitleOptions() {
  const sel = $('spTitle'), gSel = $('spGender');
  if (!sel || !gSel) return;
  const isF = gSel.value === 'F';
  const prevIdx = sel.selectedIndex >= 0 ? sel.selectedIndex : 0;
  sel.innerHTML = '';
  SPEAKER_TITLES.forEach(item => {
    const lbl = isF ? item.f : item.m;
    const o = document.createElement('option');
    o.value = item.v !== null ? item.v : lbl;
    o.textContent = lbl;
    sel.appendChild(o);
  });
  if (prevIdx >= 0 && prevIdx < sel.options.length) sel.selectedIndex = prevIdx;
}
if ($('spGender')) $('spGender').onchange = renderSpeakerTitleOptions;
renderSpeakerTitleOptions();

function renderSpeakers() {
  const box = $('speakers'); box.innerHTML = '';
  if (!speakers.length) box.innerHTML = '<div class="mut">Aucun intervenant enregistré.</div>';
  speakers.forEach(s => {
    const c = document.createElement('span'); c.className = 'chip' + (curSpeaker === s.id ? ' sel' : '');
    c.innerHTML = '<span></span><i title="Retirer">✕</i>'; c.firstChild.textContent = fullName(s);
    c.onclick = ev => {
      if (ev.target.tagName === 'I') { MCCS.idb.del('intervenants', s.id).then(async () => { await loadSpeakers(); await syncSpeakersServer(); }); if (curSpeaker === s.id) curSpeaker = null; return; }
      curSpeaker = s.id; MCCS.ls.set('mccs.speaker', curSpeaker); renderSpeakers();
      const g = inferSpeakerGender(s);
      const adapted = accordRole(S.speakerRole || 'ORATEUR DU JOUR', g);
      S.speakerRole = S.presets.orateur.pill = adapted;
      if ($('spRole') && [...$('spRole').options].some(o => o.value === adapted || o.text === adapted)) $('spRole').value = adapted;
      S.presets.orateur.title = fullName(s); saveS(); renderPresets(); previewPreset('orateur');   // 1 clic : bascule d'orateur en aperçu
    };
    box.appendChild(c);
  });
  const rb = $('btnRailSpeaker');
  if (rb) {
    const cs = speakers.find(x => x.id === curSpeaker);
    const lbl = rb.querySelector('.lbl');
    if (lbl) lbl.textContent = cs ? fullName(cs) : 'Bandeau orateur';
  }
}
$('btnAddSpeaker').onclick = async () => {
  const name = $('spName').value.trim(); if (!name) return;
  const s = { id: MCCS.uid(), gender: $('spGender') ? $('spGender').value : 'M', title: $('spTitle').value, name };
  await MCCS.idb.put('intervenants', s.id, s); $('spName').value = ''; await loadSpeakers(); await syncSpeakersServer();
};
$('spName').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('btnAddSpeaker').click(); } });
$('spRole').onchange = () => { S.presets.orateur.pill = S.speakerRole = $('spRole').value; saveS(); renderPresets(); };
$('lgMode').onchange = () => { ST.logoMode = $('lgMode').value; saveStyle(); };
$('lgHide').onchange = () => { ST.autoHide = +$('lgHide').value; saveStyle(); };
$('donation').oninput = () => { S.donation = $('donation').value; S.presets.dimes.sub = S.donation; saveS(); renderPresets(); };
$('donationUrl').oninput = () => { S.donationUrl = $('donationUrl').value.trim(); saveS(); };
$('chkDonationQr').onchange = () => { S.donationQr = $('chkDonationQr').checked; saveS(); };
$('syncTheme').onchange = () => { S.syncTheme = $('syncTheme').checked; saveS(); syncAutoPresets(); renderPresets(); };

/** Prochain créneau du programme (à partir de maintenant). */
function nextSlot() {
  const names = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'], now = new Date();
  let best = null;
  (PG.days || []).forEach(d => {
    const di = names.indexOf(norm(d.day)); if (di < 0) return;
    const m = /(\d{1,2})\s*h\s*(\d{2})?/i.exec(d.time || ''); const hh = m ? +m[1] : 0, mm = m && m[2] ? +m[2] : 0;
    const t = new Date(now); t.setHours(hh, mm, 0, 0);
    t.setDate(t.getDate() + ((di - now.getDay() + 7) % 7)); if (t < now) t.setDate(t.getDate() + 7);
    if (!best || t < best.t) best = { t, d };
  });
  return best ? [best.d.day, best.d.title, best.d.time].filter(Boolean).join(' • ') : '';
}
function syncAutoPresets() {
  if (S.syncTheme) S.presets.louange.sub = PG.theme || '';
  S.presets.annonces.sub = nextSlot();
  S.presets.dimes.sub = S.donation;
}
function renderPresets() {
  const box = $('presets'); box.innerHTML = '';
  PRESETS.forEach(([k, label], i) => {
    const p = S.presets[k], d = document.createElement('div'); d.className = 'card';
    d.innerHTML = '<h5>' + (i + 1) + '. ' + E(label) + '</h5>' +
      '<input data-f="pill" placeholder="Pilule (étiquette)" spellcheck="true" lang="fr"><input data-f="title" placeholder="Titre / nom" style="margin-top:3px" spellcheck="true" lang="fr"><input data-f="sub" placeholder="Sous-titre" style="margin-top:3px" spellcheck="true" lang="fr">' +
      '<div class="row"><button class="pri" data-a="prev">👁 Aperçu</button><button class="go" data-a="live">▶ Afficher</button></div>';
    d.querySelectorAll('input').forEach(inp => {
      inp.value = p[inp.dataset.f] || '';
      inp.oninput = () => {
        const f = inp.dataset.f;
        p[f] = inp.value; saveS();
        if (preview && preview.kind === 'lower' && preview.presetKey === k) {
          preview[f] = inp.value; MCCS.send({ t: 'update', target: 'preview', payload: preview }); refreshInfo();
        }
        if (live && live.kind === 'lower' && live.presetKey === k) {
          live[f] = inp.value;
          const saved = MCCS.ls.get('mccs.live', null);
          MCCS.ls.set('mccs.live', { payload: live, at: (saved && saved.at) || Date.now() });
          MCCS.send({ t: 'update', target: 'live', payload: live }); refreshInfo();
        }
      };
    });
    d.querySelector('[data-a=prev]').onclick = () => previewPreset(k);
    d.querySelector('[data-a=live]').onclick = () => { previewPreset(k); goLive(); };
    box.appendChild(d);
  });
}
function previewPreset(k) {
  const p = S.presets[k];
  setPreview({
    kind: 'lower', presetKey: k, pill: p.pill, title: p.title, sub: p.sub,
    qr: (k === 'dimes' && S.donationQr && S.donationUrl) ? S.donationUrl : '',
    logo: ST.logoMode, autoHide: ST.autoHide
  });
}
if ($('btnSpellPresets')) $('btnSpellPresets').onclick = () => {
  let n = 0;
  PRESETS.forEach(([k]) => {
    const p = S.presets[k];
    if (!p) return;
    ['pill', 'title', 'sub'].forEach(f => { const r = MCCS.spellcheckFr(p[f]); n += r.count; p[f] = r.text; });
  });
  const rd = MCCS.spellcheckFr(S.donation || '');
  n += rd.count;
  S.donation = rd.text;
  if ($('donation')) $('donation').value = S.donation;
  saveS(); renderPresets();
  toast(n ? (n + ' correction(s) appliquée(s) aux bandeaux.') : 'Orthographe des bandeaux déjà propre.');
};

/* ---------- Visuels PNG (badges & filigrane coin) ---------- */
let visuels = [], selVis = null, visGen = 0;
async function loadVisuels() {
  let base = [];
  try { const r = await fetch('visuels/index.json', { cache: 'no-store' }); if (r.ok) base = await r.json(); } catch (e) {}
  let custom = [], byId = new Set();
  if (location.protocol.startsWith('http')) {
    try {
      const r = await fetch('/api/visuels', { cache: 'no-store' });
      if (r.ok) { custom = await r.json(); custom.forEach(x => byId.add(x.id)); }
    } catch (e) {}
  }
  try {
    (await MCCS.idb.all('visuels')).forEach(x => {
      if (!byId.has(x.key)) custom.push({ id: x.key, label: x.value.label || x.key, role: 'badge', custom: true });
    });
  } catch (e) {}
  visuels = base.concat(custom);
  const sel = $('selCorner'), savedCorner = MCCS.ls.get('mccs.corner', null), pref = MCCS.ls.get('mccs.cornerId', null);
  sel.innerHTML = visuels.map(v => '<option value="' + E(v.id) + '">' + E(v.label) + '</option>').join('');
  const def = (savedCorner && savedCorner.id) || pref || (visuels.find(v => v.role === 'corner') || visuels[0] || {}).id;
  if (def && visuels.some(v => v.id === def)) sel.value = def;
  $('chkCorner').checked = !!savedCorner;
  populateVerseBgSelects();
  renderVisuels();
}
function populateVerseBgSelects() {
  const opts = '<option value="">Aucun (transparent)</option>' + visuels.map(v => '<option value="' + E(v.id) + '">' + E(v.label) + '</option>').join('');
  const curId = (ST.verseBg && ST.verseBg.id) || '';
  ['selVerseBg', 'selVerseBgQuick'].forEach(id => {
    const el = $(id); if (!el) return;
    el.innerHTML = opts;
    el.value = visuels.some(v => v.id === curId) ? curId : '';
  });
}
async function autoFitVerseFrame(url) {
  if (!url) return false;
  return new Promise(res => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      try {
        const w = 960, h = 540;
        const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
        const cx = cv.getContext('2d');
        cx.clearRect(0, 0, w, h);
        cx.drawImage(img, 0, 0, w, h);
        const d = cx.getImageData(0, 0, w, h).data;
        let minX = w, minY = h, maxX = -1, maxY = -1;
        for (let y = 0; y < h; y++) {
          for (let x = 0; x < w; x++) {
            if (d[(y * w + x) * 4 + 3] > 20) {
              if (x < minX) minX = x; if (x > maxX) maxX = x;
              if (y < minY) minY = y; if (y > maxY) maxY = y;
            }
          }
        }
        if (maxX <= minX || maxY <= minY) { res(false); return; }
        const bx0 = minX / w * 1920, by0 = minY / h * 1080, bx1 = (maxX + 1) / w * 1920, by1 = (maxY + 1) / h * 1080;
        const boxW = bx1 - bx0, boxH = by1 - by0;
        if (boxW < 1850 || boxH < 960) {
          ST.verseLeft = Math.round(Math.max(20, bx0 + 26));
          ST.verseRight = Math.round(Math.max(20, (1920 - bx1) + 24));
          ST.verseTopPx = Math.round(Math.max(10, by0 + 18));
          ST.verseMaxH = Math.round(Math.max(100, boxH - 28));
          ST.verseY = Math.round(Math.max(10, 1080 - by1 + 14));
          ST.verseFont = Math.min(Number(ST.verseFont || 44), 28);
          ST.verseGradient = false;
          // Détection de logos clairs dans le coin haut-droit du cadre
          const lxStart = Math.max(minX, Math.round((bx1 - 360) / 1920 * w));
          const lyEnd = Math.min(maxY, Math.round((by0 + 95) / 1080 * h));
          let logoLeft = w;
          for (let y = Math.round((by0 + 10) / 1080 * h); y < lyEnd; y++) {
            for (let x = lxStart; x < maxX - 4; x++) {
              const i = (y * w + x) * 4;
              if (d[i + 3] > 180 && (d[i] + d[i + 1] + d[i + 2]) > 560) {
                if (x < logoLeft) logoLeft = x;
              }
            }
          }
          ST.verseRefPad = logoLeft < w ? Math.round(Math.max(0, bx1 - (logoLeft / w * 1920) + 18)) : 0;
          if (ST.verseRefPad > 0) ST.verseAlign = 'left';
          saveStyle(); initStyleUI();
          res(true);
          return;
        }
      } catch (e) {}
      res(false);
    };
    img.onerror = () => res(false);
    img.src = url;
  });
}
async function renderVisuels() {
  const gen = ++visGen, box = $('visGrid');
  const items = await Promise.all(visuels.map(async v => ({ v, url: await MCCS.visuelURL(v) })));
  if (gen !== visGen) return;
  box.innerHTML = '';
  for (const { v, url } of items) {
    if (!url) continue;
    const d = document.createElement('div'); d.className = 'vis' + (selVis === v.id ? ' sel' : '');
    d.innerHTML = '<img alt=""><div class="cap"></div><button class="addlay" title="Ajouter en calque libre (plusieurs sur scène)">＋ Calque</button>' + (v.custom ? '<button class="del" title="Supprimer">✕</button>' : '');
    d.querySelector('img').src = url;
    d.querySelector('.cap').textContent = v.label; d.title = v.label;
    d.onclick = async ev => {
      if (ev.target.classList.contains('addlay')) {
        ev.stopPropagation();
        addLayerFromVisuel(v);
        return;
      }
      if (ev.target.classList.contains('del')) {
        if (v.customFile && location.protocol.startsWith('http')) {
          try { await fetch('/api/visuel/' + encodeURIComponent(v.id), { method: 'DELETE' }); } catch (e) {}
        } else { await MCCS.idb.del('visuels', v.id); }
        await loadVisuels();
        return;
      }
      selVis = v.id;
      box.querySelectorAll('.vis').forEach(x => x.classList.remove('sel')); d.classList.add('sel');
      setPreview({ kind: 'sticker', id: v.id, file: v.file || null, customFile: v.customFile || null, label: v.label, autoHide: +$('visHide').value });
    };
    box.appendChild(d);
  }
}
$('btnOpenLayersFromVis').onclick = () => showTab(5);
function pushCorner() {
  const on = $('chkCorner').checked, id = $('selCorner').value;
  MCCS.ls.set('mccs.cornerId', id);
  const item = on ? visuels.find(v => v.id === id) : null;
  const payload = item ? { id: item.id, file: item.file || null, customFile: item.customFile || null, label: item.label } : null;
  MCCS.ls.set('mccs.corner', payload);
  MCCS.send({ t: 'corner', payload }, { corner: payload });
  if (typeof syncCornerWarn === 'function') syncCornerWarn();
}
$('chkCorner').onchange = pushCorner;
$('selCorner').onchange = () => { if ($('chkCorner').checked) pushCorner(); else MCCS.ls.set('mccs.cornerId', $('selCorner').value); };
async function convertCornerToFreeLayer() {
  const curC = MCCS.ls.get('mccs.corner', null);
  const id = (curC && curC.id) || $('selCorner').value;
  const item = visuels.find(v => v.id === id) || curC;
  $('chkCorner').checked = false;
  MCCS.ls.set('mccs.corner', null);
  MCCS.send({ t: 'corner', payload: null }, { corner: null });
  syncCornerWarn();
  if (item) {
    await addLayerFromVisuel(item);
    showTab(5);
  }
}
$('btnCornerToLayer').onclick = convertCornerToFreeLayer;
$('btnWarnConvCorner').onclick = convertCornerToFreeLayer;
$('btnWarnOffCorner').onclick = () => {
  $('chkCorner').checked = false;
  MCCS.ls.set('mccs.corner', null);
  MCCS.send({ t: 'corner', payload: null }, { corner: null });
  syncCornerWarn();
  toast('Logo coin fixe masqué.');
};
$('btnImportVis').onclick = () => $('fileVis').click();
$('fileVis').onchange = async e => {
  for (const f of e.target.files) {
    if (location.protocol.startsWith('http')) {
      try {
        const r = await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(f.name) }, body: f });
        if (r.ok) continue;
      } catch (err) {}
    }
    const id = 'v_' + MCCS.uid(), label = f.name.replace(/\.[^.]+$/, '');
    await MCCS.idb.put('visuels', id, { label, blob: f });
  }
  e.target.value = ''; await loadVisuels(); toast('Visuel(s) importé(s) et partagé(s) avec OBS.');
};

