// dock/core.js — Noyau UI, aperçu/direct, SSE et navigation par onglets
'use strict';

const $ = id => document.getElementById(id);
const E = MCCS.esc, norm = MCCS.norm;
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
let toastT = null;
function toast(msg, err) {
  const el = $('toast'); if (!el) return;
  el.textContent = msg; el.className = 'on' + (err ? ' err' : '');
  clearTimeout(toastT); toastT = setTimeout(() => el.classList.remove('on'), err ? 4500 : 2800);
}
function askConfirm(title, text) {
  return new Promise(res => {
    $('cfTitle').textContent = title || 'Confirmation';
    $('cfText').textContent = text || '';
    $('cfModal').classList.add('on');
    const done = v => { $('cfModal').classList.remove('on'); $('cfOk').onclick = $('cfCancel').onclick = null; res(v); };
    $('cfOk').onclick = () => done(true);
    $('cfCancel').onclick = () => done(false);
  });
}
function askInput(title, val) {
  return new Promise(res => {
    $('edTitle').textContent = title || 'Modifier';
    $('edInput').value = val || '';
    $('edModal').classList.add('on');
    setTimeout(() => $('edInput').focus(), 20);
    const done = v => { $('edModal').classList.remove('on'); $('edOk').onclick = $('edCancel').onclick = $('edInput').onkeydown = null; res(v); };
    $('edOk').onclick = () => done($('edInput').value);
    $('edCancel').onclick = () => done(null);
    $('edInput').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); done($('edInput').value); } else if (e.key === 'Escape') { e.preventDefault(); done(null); } };
  });
}
let SESSION = { role: 'operator', tabletMode: false, tabletUrl: '' };
let OBS_SRV = { connected: false, scenes: [], scene: '', streaming: false, streamTimecode: '00:00:00', recording: false, recordTimecode: '00:00:00' };
const proposals = [];
let S = MCCS.getSettings(), ST = MCCS.getStyle(), PG = MCCS.getProgramme();
const saveS = debounce(() => { MCCS.ls.set('mccs.settings', S); MCCS.send({ t: 'settings' }, { settings: S }); }, 250);
const saveStyle = () => { MCCS.ls.set('mccs.style', ST); MCCS.send({ t: 'style' }, { style: ST }); if (typeof drawLayerStage === 'function') drawLayerStage(); };
let activeTab = +MCCS.ls.get('mccs.tab', 0);

/* =====================================================================
   APERÇU / DIRECT
   ===================================================================== */
let preview = null, live = MCCS.ls.get('mccs.live', null), liveMedia = MCCS.ls.get('mccs.media', null);
live = live && live.payload ? live.payload : null;

function summary(p) {
  if (!p) return '';
  if (p.kind === 'verse') return p.ref;
  if (p.kind === 'song') return (p.title ? p.title + ' — ' : '') + (p.lines || []).join(' / ');
  if (p.kind === 'sticker') return 'Visuel : ' + (p.label || '');
  if (p.kind === 'media') return 'Média : ' + (p.name || p.rel || '');
  return (p.pill ? p.pill + ' — ' : '') + (p.title || '');
}
function refreshInfo() {
  $('prevInfo').textContent = summary(preview).slice(0, 48);
  const liveTxt = [summary(live), summary(liveMedia)].filter(Boolean).join(' · ');
  $('liveInfo').textContent = liveTxt.slice(0, 48);
  $('monLive').classList.toggle('on', !!(live || liveMedia));
}
/** Charge l'aperçu privé (ou envoie directement à l'antenne si Mode Studio désactivé). */
function setPreview(p, opts) {
  preview = p;
  if (p && p.kind === 'media') {
    MCCS.send({ t: 'clear', target: 'preview' });
    MCCS.send({ t: 'media', target: 'preview', payload: p });
  } else {
    MCCS.send({ t: 'media', target: 'preview', payload: null });
    MCCS.send({ t: p ? 'show' : 'clear', target: 'preview', payload: p });
  }
  refreshInfo();
  if (S.studioMode === false && p && SESSION.role === 'operator' && !(opts && opts.noLive)) {
    goLive();
  }
}
function applyStudioMode() {
  const isOp = SESSION.role === 'operator';
  const on = !isOp || S.studioMode !== false;
  document.body.classList.toggle('no-studio', !on);
  const btn = $('btnStudioMode'), chk = $('chkStudioMode');
  if (btn) {
    btn.style.display = isOp ? '' : 'none';
    const lbl = btn.querySelector('.lbl');
    const txt = on ? 'Mode Studio ON' : 'Direct (sans Aperçu)';
    if (lbl) lbl.textContent = txt; else btn.textContent = txt;
    btn.className = 'badge ' + (on ? 'ok' : 'err');
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  if (chk) chk.checked = S.studioMode !== false;
  setTimeout(fitFrames, 40);
}
function applySimpleMode() {
  const simple = !!S.simpleMode;
  document.body.classList.toggle('simple-ui', simple);
  const btn = $('btnSimpleMode'), chk = $('chkSimpleMode');
  if (btn) {
    const lbl = btn.querySelector('.lbl');
    const txt = simple ? 'Mode Débutant' : 'Interface Pro';
    if (lbl) lbl.textContent = txt; else btn.textContent = txt;
    btn.className = 'badge ' + (simple ? 'ok' : '');
    btn.setAttribute('aria-pressed', simple ? 'true' : 'false');
  }
  if (chk) chk.checked = simple;
  if (simple) {
    const activeSt = document.querySelector('#subtabs button.on.pro-only');
    if (activeSt) { const st0 = document.querySelector('#subtabs button[data-st="0"]'); if (st0) st0.click(); }
  }
  setTimeout(fitFrames, 40);
}
if ($('btnSimpleMode')) $('btnSimpleMode').onclick = () => {
  S.simpleMode = !S.simpleMode;
  saveS(); applySimpleMode();
  toast(S.simpleMode ? 'Mode Débutant activé (interface simplifiée, réglages préservés).' : 'Interface Pro complète réactivée.');
};
$('btnStudioMode').onclick = () => {
  if (SESSION.role !== 'operator') return;
  S.studioMode = (S.studioMode === false);
  saveS(); applyStudioMode();
  toast(S.studioMode ? 'Mode Studio activé (écran Aperçu visible).' : 'Mode Studio désactivé (diffusion directe au clic).');
};
/** Envoi à l'antenne : uniquement depuis une action manuelle (touche Entrée / bouton Afficher). */
function goLive() {
  if (!preview || SESSION.role !== 'operator') return;
  if (preview.kind === 'media') {
    liveMedia = Object.assign({}, preview);
    MCCS.ls.set('mccs.media', liveMedia);
    MCCS.send({ t: 'media', target: 'live', payload: liveMedia }, { media: liveMedia });
    refreshInfo();
    return;
  }
  live = Object.assign({}, preview);
  const at = Date.now();
  const rec = { payload: live, at };
  MCCS.ls.set('mccs.live', rec);
  MCCS.send({ t: 'show', target: 'live', payload: Object.assign({ at }, live) }, { live: rec });
  if (live.kind === 'verse') recordRecentVerse(live);
  refreshInfo();
}
function clearMedia() {
  if (SESSION.role !== 'operator') return;
  liveMedia = null; MCCS.ls.set('mccs.media', null);
  MCCS.send({ t: 'media', target: 'live', payload: null }, { media: null });
  refreshInfo();
}
function clearLive() {
  if (SESSION.role !== 'operator') return;
  if (live) {
    live = null; MCCS.ls.set('mccs.live', null);
    MCCS.send({ t: 'clear', target: 'live' }, { live: null });
    if (S.studioMode === false && preview) setPreview(null, { noLive: true });
    refreshInfo();
  } else if (liveMedia) clearMedia();
}
function closeVerseNow() {
  if (SESSION.role !== 'operator') return;
  if (live && live.kind === 'verse') clearLive();
  else if (live) clearLive();
  if (preview && preview.kind === 'verse') setPreview(null, { noLive: true });
  refreshInfo();
}
MCCS.on(m => {
  if (m.t === 'hello' && m.target === 'preview') {
    if (preview && preview.kind === 'media') MCCS.send({ t: 'media', target: 'preview', payload: preview });
    else MCCS.send({ t: preview ? 'show' : 'clear', target: 'preview', payload: preview });
  }
  if (m.t === 'autohidden') { live = null; MCCS.ls.set('mccs.live', null); refreshInfo(); }
  if (m.t === 'visuels') loadVisuels();
  if (m.t === 'conducteur') loadConducteur();
  if (m.t === 'chants') loadSongs(true);
  if (m.t === 'intervenants') loadSpeakers(true);
  if (m.t === 'programme') { PG = MCCS.getProgramme(); initPG(); syncAutoPresets(); renderPresets(); }
  if (m.t === 'style') { ST = MCCS.getStyle(); if (MCCS.applyDockAccent) MCCS.applyDockAccent(ST); initStyleUI(); initThemeUI(); if (typeof drawLayerStage === 'function') drawLayerStage(); }
  if (m.t === 'fonts' && MCCS.loadCustomFonts) { MCCS.loadCustomFonts().then(() => { if (typeof loadCustomFontsUI === 'function') loadCustomFontsUI(); }); }
  if (m.t === 'layers') { if (Array.isArray(m.payload)) MCCS.ls.set('mccs.layers', m.payload); loadLayers(); }
  if (m.t === 'corner') { if ('payload' in m) MCCS.ls.set('mccs.corner', m.payload); $('chkCorner').checked = !!m.payload; if (typeof syncCornerWarn === 'function') syncCornerWarn(); if (typeof syncRailCorner === 'function') syncRailCorner(); }
  if (m.t === 'settings') { S = MCCS.getSettings(); renderPresets(); applyStudioMode(); applySimpleMode(); }
  if (m.t === 'obs_status' && m.data) applyObsBridge(m.data);
  if (m.t === 'proposal' && m.proposal && SESSION.role === 'operator') addProposal(m.proposal);
  if (m.t === 'recentVerses') loadRecentVerses();
  if (m.t === 'countdown') loadCountdownUI();
  if (m.t === 'ticker') loadTickerUI();
  if (m.t === 'sermon') loadSermonUI();
  if (m.t === 'stageTimer') loadStageControls();
  if (m.t === 'sites') renderSites();
  if (m.t === 'outputStatus' && typeof applyOutputStatus === 'function') applyOutputStatus(m.payload);
  if (m.t === 'wifiStatus' && typeof applyWifiStatus === 'function') applyWifiStatus(m.payload, { fromSse: true });
  if (m.t === 'ytLive' && typeof applyYtLiveStatus === 'function') applyYtLiveStatus(m.payload);
});

/* moniteurs : mise à l'échelle des iframes 1920×1080 */
function fitFrames() {
  document.querySelectorAll('.frame').forEach(f => {
    const i = f.querySelector('iframe'); if (i) i.style.transform = 'scale(' + (f.clientWidth / 1920) + ')';
  });
}
new ResizeObserver(fitFrames).observe(document.body);
$('btnBig').onclick = () => { $('monitors').classList.toggle('big'); fitFrames(); setTimeout(fitFrames, 50); };

/* =====================================================================
   NAVIGATION / ONGLETS / CLAVIER
   ===================================================================== */
function showTab(i) {
  activeTab = i; MCCS.ls.set('mccs.tab', i);
  document.querySelectorAll('#tabs button').forEach(b => {
    const on = +b.dataset.tab === i;
    b.classList.toggle('on', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  document.querySelectorAll('.pane').forEach((p, k) => p.classList.toggle('on', k === i));
  if (i === 3) setTimeout(fitFrames, 30);
  updateHint();
}
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => showTab(+b.dataset.tab));

function navigate(dir) { if (activeTab === 0) stepVerse(dir); else if (activeTab === 1) stepUnit(dir); else if (activeTab === 6) stepCd(dir); }
$('btnPrev').onclick = () => navigate(-1);
$('btnNext').onclick = () => navigate(1);
$('btnLive').onclick = goLive;
$('btnClear').onclick = clearLive;
// Laisse le focus intact au clavier (e.detail === 0), retire le focus uniquement après un clic souris
document.addEventListener('click', e => { if (e.detail > 0) { const b = e.target.closest('button'); if (b) b.blur(); } });
document.addEventListener('change', e => { if (e.target.tagName === 'SELECT') e.target.blur(); });   // libère les raccourcis clavier

document.addEventListener('keydown', e => {
  const t = e.target, tag = t.tagName;
  const typing = (tag === 'INPUT' && !['checkbox', 'radio', 'range', 'button', 'file'].includes(t.type)) || tag === 'TEXTAREA' || tag === 'SELECT';
  if (e.key === 'Escape') {
    if ($('wifiModal') && $('wifiModal').classList.contains('on')) closeWifiModal();
    else if ($('edModal').classList.contains('on')) $('edCancel').click();
    else if ($('cfModal').classList.contains('on')) $('cfCancel').click();
    else clearLive();
    e.preventDefault(); return;
  }
  if ((e.key === 'Enter' || e.key === ' ') && t.classList && t.classList.contains('it') && !typing) {
    e.preventDefault(); t.click(); return;
  }
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { goLive(); e.preventDefault(); return; }
  if (typing) return;
  if (e.key === 'ArrowUp' || e.key === 'Backspace') { navigate(-1); e.preventDefault(); }
  else if (e.key === 'ArrowDown' || e.key === ' ') { navigate(1); e.preventDefault(); }
  else if (e.key === 'Enter') { goLive(); e.preventDefault(); }
});

function updateHint() {
  let h = '';
  if (activeTab === 0 && P.id) h = 'Suivant : ' + nextVerseText();
  else if (activeTab === 1 && Sg.units.length) { const n = Sg.units[Sg.idx + 1]; h = n ? 'Suivant : ' + n.lines.join(' / ') : 'Dernière ligne du chant'; }
  else if (activeTab === 6 && CD.items.length) { const n = CD.items[CD.idx + 1]; h = n ? 'Suivant : ' + n.label : 'Fin du conducteur'; }
  $('nextHint').textContent = h; $('nextHint').title = h;
}

