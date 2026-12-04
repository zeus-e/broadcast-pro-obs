// dock/stage-extras.js — Compte à rebours, ticker, badges PNG, retour scène & démarrage
'use strict';

/* ---------- Compte à rebours avant-culte + News Ticker + Mode Tablette ---------- */
let cdDockTimer = null;
function loadCountdownUI() {
  const cd = MCCS.ls.get('mccs.countdown', { running: false, endAt: 0, label: 'LE CULTE COMMENCE DANS', onProgramme: true, onOverlay: false });
  if (cd.label != null) $('cdownLabel').value = cd.label;
  $('cdownProg').checked = cd.onProgramme !== false;
  $('cdownOvr').checked = !!cd.onOverlay;
  clearInterval(cdDockTimer); cdDockTimer = null;
  if (!cd.running || !cd.endAt) { $('cdownStat').textContent = 'arrêté'; $('cdownStat').className = 'fix badge'; return; }
  const tick = () => {
    const s = Math.max(0, Math.ceil((cd.endAt - Date.now()) / 1000));
    const m = Math.floor(s / 60), sec = s % 60;
    $('cdownStat').textContent = String(m).padStart(2, '0') + ':' + String(sec).padStart(2, '0');
    $('cdownStat').className = 'fix badge ok';
    if (s <= 0 && cdDockTimer) { clearInterval(cdDockTimer); cdDockTimer = null; }
  };
  tick(); cdDockTimer = setInterval(tick, 500);
}
function pushCountdown(cd) {
  MCCS.ls.set('mccs.countdown', cd);
  MCCS.send({ t: 'countdown', payload: cd }, { countdown: cd });
  loadCountdownUI();
}
$('btnCdownStart').onclick = () => {
  let endAt = 0;
  const tVal = $('cdownTime').value;
  if (tVal && /^\d{2}:\d{2}$/.test(tVal)) {
    const [hh, mm] = tVal.split(':').map(Number);
    const tgt = new Date(); tgt.setHours(hh, mm, 0, 0);
    if (tgt.getTime() <= Date.now()) tgt.setDate(tgt.getDate() + 1);
    endAt = tgt.getTime();
  } else {
    const mins = Math.max(1, Math.min(180, +$('cdownMin').value || 10));
    endAt = Date.now() + mins * 60 * 1000;
  }
  pushCountdown({
    running: true, endAt, label: $('cdownLabel').value.trim(),
    onProgramme: $('cdownProg').checked, onOverlay: $('cdownOvr').checked
  });
  toast('Compte à rebours démarré.');
};
$('btnCdownStop').onclick = () => {
  pushCountdown({ running: false, endAt: 0, label: $('cdownLabel').value.trim(), onProgramme: $('cdownProg').checked, onOverlay: $('cdownOvr').checked });
  toast('Compte à rebours arrêté.');
};

function loadTickerUI() {
  const tk = MCCS.ls.get('mccs.ticker', { on: false, text: '', speed: 26 });
  $('chkTicker').checked = !!tk.on;
  if (tk.text != null) $('tickerTxt').value = tk.text;
  if (tk.speed) $('tickerSpeed').value = String(tk.speed);
}
function pushTicker() {
  const tk = { on: $('chkTicker').checked, text: $('tickerTxt').value.trim(), speed: +$('tickerSpeed').value || 26 };
  MCCS.ls.set('mccs.ticker', tk);
  MCCS.send({ t: 'ticker', payload: tk }, { ticker: tk });
}
$('chkTicker').onchange = pushTicker;
$('tickerSpeed').onchange = pushTicker;
$('btnTickerSend').onclick = () => { pushTicker(); toast('Bandeau défilant mis à jour.'); };

function renderProposals() {
  const box = $('proposals'); box.innerHTML = '';
  box.classList.toggle('on', proposals.length > 0);
  proposals.forEach(p => {
    const r = document.createElement('div'); r.className = 'prop';
    r.innerHTML = '<span>📱 <b>' + E(p.label) + '</b></span>' +
      '<button class="sm pri" data-a="prep">Préparer</button>' +
      '<button class="sm go" data-a="live">Diffuser</button>' +
      '<button class="sm stop" data-a="rm">✕</button>';
    r.querySelector('[data-a=prep]').onclick = () => { setPreview(MCCS.clone(p.payload), { noLive: true }); proposals.splice(proposals.indexOf(p), 1); renderProposals(); };
    r.querySelector('[data-a=live]').onclick = () => { setPreview(MCCS.clone(p.payload), { noLive: true }); goLive(); proposals.splice(proposals.indexOf(p), 1); renderProposals(); };
    r.querySelector('[data-a=rm]').onclick = () => { proposals.splice(proposals.indexOf(p), 1); renderProposals(); };
    box.appendChild(r);
  });
}
function addProposal(p) {
  if (!p || !p.payload) return;
  proposals.unshift(p);
  if (proposals.length > 8) proposals.pop();
  renderProposals();
  toast('Proposition reçue : ' + (p.label || ''));
}

$('btnPropose').onclick = async () => {
  if (!preview) { toast('Sélectionnez d\'abord un verset ou un chant.', true); return; }
  try {
    const r = await fetch('/api/propose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Tablet-Token': location.hash.slice(1) },
      body: JSON.stringify({ label: summary(preview), payload: preview })
    });
    const d = await r.json();
    if (r.ok && d.ok) toast('Proposition envoyée à la régie.');
    else toast(d.error || 'Envoi impossible.', true);
  } catch (e) { toast('Serveur injoignable.', true); }
};

async function initSession() {
  try {
    const hdrs = Object.assign({}, MCCS.authHeaders ? MCCS.authHeaders() : {}, { 'X-Tablet-Token': location.hash.slice(1) });
    const r = await fetch('/api/session', { cache: 'no-store', headers: hdrs });
    if (!r.ok) return;
    const d = await r.json();
    SESSION = d;
    if (d.obs) applyObsBridge(d.obs);
    if (d.role !== 'operator' && $('tplQuickSel')) $('tplQuickSel').style.display = 'none';
    if (d.role !== 'operator' && $('btnWifiQuick')) $('btnWifiQuick').style.display = 'none';
    if (d.role !== 'operator' && $('railQuick')) $('railQuick').style.display = 'none';
    if (d.wifi && typeof applyWifiStatus === 'function') applyWifiStatus(d.wifi);
    if (d.role === 'tablet') {
      $('brandTitle').textContent = 'ASSISTANT SALLE — TABLETTE';
      $('btnLive').style.display = $('btnClear').style.display = 'none';
      $('btnPropose').style.display = '';
      [2, 3, 4, 5, 6, 7, 8].forEach(t => { const b = document.querySelector('#tabs button[data-tab="' + t + '"]'); if (b) b.style.display = 'none'; });
      if (activeTab > 1) activeTab = 0;
      toast('Mode Assistant Tablette actif.');
    } else if (d.role === 'readonly') {
      $('brandTitle').textContent = 'LECTURE SEULE (JETON REQUIS)';
      $('btnLive').disabled = $('btnClear').disabled = true;
    } else if (d.tabletUrl && $('tabletQrBox')) {
      $('obsMsg').innerHTML = 'Mode Tablette Wi-Fi actif : <code>' + E(d.tabletUrl) + '</code>';
      $('tabletQrBox').style.display = 'flex';
      $('tabletUrlTxt').textContent = d.tabletUrl;
      if (window.MCCS_QR) $('tabletQrImg').src = MCCS_QR.toDataURL(d.tabletUrl, '#141A5E', '#FFFFFF');
      $('btnCopyTablet').onclick = async () => { try { await navigator.clipboard.writeText(d.tabletUrl); toast('Lien Tablette copié.'); } catch (e) {} };
    }
  } catch (e) {}
}

/* ---------- Studio Badges PNG + Plan de prédication + Retour Scène ---------- */
function drawBadgeCanvas(cv, W, H) {
  const c = cv.getContext('2d'), th = (ST && ST.theme) || MCCS.PALETTE;
  const sty = $('bdStyle').value, title = ($('bdTitle').value || '').trim().toUpperCase() || 'CULTE', sub = ($('bdSub').value || '').trim().toUpperCase();
  c.clearRect(0, 0, W, H);
  c.save(); c.scale(W / 1920, H / 1080);
  const rr = (x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); };
  if (sty === 'corner') {
    rr(1530, 36, 345, 76, 38); c.fillStyle = th.nuit; c.fill();
    c.lineWidth = 4; c.strokeStyle = th.or; c.stroke();
    c.fillStyle = th.blanc; c.font = '900 28px "Bahnschrift Condensed",Arial,sans-serif'; c.textAlign = 'center';
    c.fillText(title, 1702, sub ? 72 : 84, 316);
    if (sub) { c.fillStyle = th.or; c.font = '800 20px Arial,sans-serif'; c.fillText(sub, 1702, 98, 310); }
  } else if (sty === 'cyan') {
    rr(24, 900, 490, 96, 48); c.fillStyle = th.nuit; c.fill(); c.lineWidth = 6; c.strokeStyle = th.or; c.stroke();
    c.fillStyle = th.blanc; c.font = '900 40px "Bahnschrift Condensed",Arial,sans-serif'; c.textAlign = 'center'; c.fillText(title, 269, 962, 440);
    if (sub) { rr(94, 996, 350, 42, 21); c.fillStyle = th.or; c.fill(); c.fillStyle = th.nuit; c.font = '900 22px Arial,sans-serif'; c.fillText(sub, 269, 1025, 320); }
  } else if (sty === 'jaune') {
    c.fillStyle = th.or; c.beginPath(); c.moveTo(0, 906); c.lineTo(526, 906); c.lineTo(498, 996); c.lineTo(0, 996); c.closePath(); c.fill();
    c.fillStyle = th.nuit; c.beginPath(); c.moveTo(0, 914); c.lineTo(510, 914); c.lineTo(486, 988); c.lineTo(0, 988); c.closePath(); c.fill();
    c.fillStyle = th.blanc; c.font = '900 38px "Bahnschrift Condensed",Arial,sans-serif'; c.textAlign = 'left'; c.fillText(title, 28, 965, 450);
    if (sub) { c.fillStyle = th.or; c.beginPath(); c.moveTo(220, 996); c.lineTo(498, 996); c.lineTo(514, 1038); c.lineTo(234, 1038); c.closePath(); c.fill(); c.fillStyle = th.nuit; c.font = '900 21px Arial,sans-serif'; c.fillText(sub, 246, 1025, 245); }
  } else if (sty === 'contour') {
    rr(16, 888, 520, 108, 22); c.fillStyle = 'rgba(255,255,255,0.92)'; c.fill(); c.lineWidth = 5; c.strokeStyle = th.roi2; c.stroke();
    c.fillStyle = th.roi1; c.font = '900 42px "Bahnschrift Condensed",Arial,sans-serif'; c.textAlign = 'center'; c.fillText(title, 276, 956, 480);
    if (sub) { rr(146, 976, 260, 44, 12); c.fillStyle = th.roi2; c.fill(); c.fillStyle = th.blanc; c.font = '800 22px Arial,sans-serif'; c.fillText(sub, 276, 1006, 240); }
  } else {
    c.fillStyle = th.nuit; c.beginPath(); c.moveTo(30, 944); c.lineTo(480, 944); c.lineTo(445, 1006); c.lineTo(10, 1006); c.closePath(); c.fill();
    c.strokeStyle = th.or; c.lineWidth = 8; c.beginPath(); c.moveTo(70, 932); c.lineTo(492, 932); c.lineTo(446, 1018); c.moveTo(45, 1018); c.lineTo(420, 1018); c.stroke();
    c.fillStyle = th.blanc; c.font = '900 32px Arial,sans-serif'; c.textAlign = 'left'; c.fillText(title, 52, 987, 390);
    if (sub) { c.fillStyle = th.or; c.font = '800 18px Arial,sans-serif'; c.fillText(sub, 56, 1044, 380); }
  }
  c.restore();
}
const updateBadgePrev = () => drawBadgeCanvas($('bdPrev'), 384, 216);
['bdStyle', 'bdTitle', 'bdSub'].forEach(id => $(id).addEventListener('input', updateBadgePrev));
$('bdStyle').onchange = updateBadgePrev;
$('btnBdSave').onclick = async () => {
  const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080;
  drawBadgeCanvas(cv, 1920, 1080);
  const blob = await new Promise(res => cv.toBlob(res, 'image/png'));
  const label = (($('bdTitle').value || 'Badge') + ($('bdSub').value ? ' — ' + $('bdSub').value : '')).trim();
  const fname = label.replace(/[\\/:*?"<>|]+/g, '_') + '.png';
  if (location.protocol.startsWith('http')) {
    await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(fname) }, body: blob });
  } else {
    await MCCS.idb.put('visuels', 'v_' + MCCS.uid(), { label, blob });
  }
  await loadVisuels(); toast('Badge PNG 1920×1080 créé et ajouté.');
};

/* ---------- Plan de prédication ---------- */
let sermon = { title: '', points: [] };
function saveSermon() { MCCS.ls.set('mccs.sermon', sermon); MCCS.send({ t: 'sermon' }, { sermon }); }
function loadSermonUI() {
  const s = MCCS.ls.get('mccs.sermon', { title: '', points: [] });
  sermon = { title: s.title || '', points: Array.isArray(s.points) ? s.points : [] };
  $('sermonTitle').value = sermon.title;
  const box = $('sermonList'); box.innerHTML = '';
  if (!sermon.points.length) { box.innerHTML = '<div class="it mut">Aucun point saisi.</div>'; return; }
  sermon.points.forEach((pt, i) => {
    const d = document.createElement('div'); d.className = 'it';
    d.innerHTML = '<span class="n">' + (i + 1) + '</span><span class="t"></span>' +
      (pt.ref ? '<button class="sm" data-a="ref" title="Ouvrir le verset">📖</button>' : '') +
      '<button class="sm stop" data-a="rm">✕</button>';
    d.querySelector('.t').textContent = pt.text + (pt.ref ? ' (' + pt.ref + ')' : '');
    d.onclick = ev => {
      const b = ev.target.closest('button');
      if (b && b.dataset.a === 'rm') { ev.stopPropagation(); sermon.points.splice(i, 1); saveSermon(); loadSermonUI(); return; }
      if (b && b.dataset.a === 'ref') { ev.stopPropagation(); $('refInput').value = pt.ref; showTab(0); lookupRef(pt.ref); return; }
      setPreview({ kind: 'lower', pill: (sermon.title || 'POINT ' + (i + 1)).toUpperCase(), title: pt.text, sub: pt.ref || '', logo: ST.logoMode, autoHide: 0 });
    };
    box.appendChild(d);
  });
}
$('sermonTitle').oninput = () => { sermon.title = $('sermonTitle').value.trim(); saveSermon(); };
$('btnSermonAdd').onclick = () => {
  const text = $('sermonPtTxt').value.trim(); if (!text) return;
  sermon.points.push({ id: MCCS.uid(), text, ref: $('sermonPtRef').value.trim() });
  $('sermonPtTxt').value = ''; $('sermonPtRef').value = '';
  saveSermon(); loadSermonUI();
};

/* ---------- Retour Scène & Chrono prédicateur ---------- */
let stDockT = null;
function loadStageControls() {
  const tm = MCCS.ls.get('mccs.stageTimer', { running: false, startedAt: 0, elapsedMs: 0 });
  clearInterval(stDockT); stDockT = null;
  const draw = () => {
    const ms = (tm.elapsedMs || 0) + (tm.running && tm.startedAt ? Math.max(0, Date.now() - tm.startedAt) : 0);
    const s = Math.floor(ms / 1000), m = Math.floor(s / 60), sec = s % 60;
    $('stTimerBadge').textContent = String(m).padStart(2, '0') + ':' + String(sec).padStart(2, '0');
    $('stTimerBadge').className = 'fix badge' + (tm.running ? ' ok' : '');
    const rtb = $('btnRailTimer');
    if (rtb) {
      const lbl = rtb.querySelector('.lbl');
      const txt = String(m).padStart(2, '0') + ':' + String(sec).padStart(2, '0');
      if (lbl) lbl.textContent = txt; else rtb.textContent = txt;
      rtb.classList.toggle('ok', !!tm.running);
    }
  };
  draw(); if (tm.running) stDockT = setInterval(draw, 500);
}
function syncRailCorner() {
  const b = $('btnRailCorner'), chk = $('chkCorner');
  if (!b || !chk) return;
  const on = !!chk.checked;
  b.classList.toggle('ok', on);
  const lbl = b.querySelector('.lbl');
  if (lbl) lbl.textContent = on ? 'Logo coin ON' : 'Logo coin OFF';
}
if ($('btnRailCorner')) $('btnRailCorner').onclick = () => { if ($('chkCorner')) { $('chkCorner').click(); syncRailCorner(); } };
if ($('btnRailTimer')) $('btnRailTimer').onclick = () => {
  const tm = MCCS.ls.get('mccs.stageTimer', { running: false, startedAt: 0, elapsedMs: 0 });
  if (tm.running && $('btnStPause')) $('btnStPause').click();
  else if ($('btnStStart')) $('btnStStart').click();
};
if ($('btnRailSpeaker')) $('btnRailSpeaker').onclick = () => {
  if (S.presets && S.presets.orateur && S.presets.orateur.title) {
    previewPreset('orateur');
    toast('Bandeau orateur prêt (' + S.presets.orateur.title + ').');
  } else {
    showTab(2);
    toast('Sélectionnez d\'abord un intervenant.', true);
  }
};
function pushStageTimer(tm) { MCCS.ls.set('mccs.stageTimer', tm); MCCS.send({ t: 'stageTimer' }, { stageTimer: tm }); loadStageControls(); }
$('btnStStart').onclick = () => {
  const tm = MCCS.ls.get('mccs.stageTimer', { running: false, startedAt: 0, elapsedMs: 0 });
  if (!tm.running) pushStageTimer({ running: true, startedAt: Date.now(), elapsedMs: tm.elapsedMs || 0 });
};
$('btnStPause').onclick = () => {
  const tm = MCCS.ls.get('mccs.stageTimer', { running: false, startedAt: 0, elapsedMs: 0 });
  if (tm.running) pushStageTimer({ running: false, startedAt: 0, elapsedMs: (tm.elapsedMs || 0) + Math.max(0, Date.now() - tm.startedAt) });
};
$('btnStReset').onclick = () => pushStageTimer({ running: false, startedAt: 0, elapsedMs: 0 });
function sendStageMsg(txt) {
  const msg = txt ? { text: txt, at: Date.now() } : null;
  MCCS.ls.set('mccs.stageMsg', msg); MCCS.send({ t: 'stageMsg' }, { stageMsg: msg });
  toast(txt ? 'Message envoyé sur retour.html' : 'Message retour effacé.');
}
$('btnStSend').onclick = () => sendStageMsg($('stMsgTxt').value.trim());
$('btnStClear').onclick = () => { $('stMsgTxt').value = ''; sendStageMsg(''); };
$('stQuick').querySelectorAll('button').forEach(b => b.onclick = () => { $('stMsgTxt').value = b.dataset.m; sendStageMsg(b.dataset.m); });

/* =====================================================================
   DÉMARRAGE
   ===================================================================== */
(async function init() {
  await MCCS.loadServerState();
  await initSession();
  S = MCCS.getSettings(); ST = MCCS.getStyle(); PG = MCCS.getProgramme();
  const lm = MCCS.ls.get('mccs.live', null); live = lm && lm.payload ? lm.payload : null;
  liveMedia = MCCS.ls.get('mccs.media', null);
  syncAutoPresets(); S.presets.orateur.pill = S.speakerRole;
  const sp = MCCS.ls.get('mccs.speaker', null);
  if (MCCS.loadCustomFonts) await MCCS.loadCustomFonts();
  initStyleUI(); if (typeof loadCustomFontsUI === 'function') await loadCustomFontsUI(); applyStudioMode(); applySimpleMode(); initThemeUI(); initPG(); renderPresets(); loadConducteur(); loadLayers();
  if (typeof syncRailCorner === 'function') syncRailCorner();
  loadRecentVerses(); loadCountdownUI(); loadTickerUI(); loadSermonUI(); loadStageControls(); renderSites(); updateBadgePrev();
  $('spRole').value = S.speakerRole; $('donation').value = S.donation; $('donationUrl').value = S.donationUrl || ''; $('chkDonationQr').checked = !!S.donationQr; $('syncTheme').checked = !!S.syncTheme;
  await loadLicence(); await loadOutputStatus(); if (SESSION.role === 'operator' && typeof loadWifiShare === 'function') await loadWifiShare(); if (SESSION.role === 'operator' && typeof loadYtLive === 'function') await loadYtLive(); if (SESSION.role === 'operator' && typeof initIntercomDock === 'function') await initIntercomDock(); await initBibles(); await loadSongs(); await loadSpeakers(); await loadVisuels(); await loadMediaList(); await renderLogoSlots();
  const cs = speakers.find(x => x.id === sp); if (cs) { S.presets.orateur.title = fullName(cs); renderPresets(); }
  if (SESSION.role === 'operator' && PG.orgLines && PG.orgLines[0] === 'VOTRE ÉGLISE' && !MCCS.ls.get('mccs.onboarded', false)) openOnboarding();
  if (SESSION.role === 'operator' && obsCfg.auto) ObsWS.connect();
  if (SESSION.role === 'operator' && typeof runObsScan === 'function') setTimeout(() => runObsScan({ silentStartup: true }), 900);
  if (location.port && location.port !== '8800') toast('Port ' + location.port + ' actif — vérifiez vos URL de sources dans OBS.', false);
  refreshMics(); showTab(activeTab); refreshInfo(); setTimeout(fitFrames, 60); setTimeout(fitFrames, 400);
})();
