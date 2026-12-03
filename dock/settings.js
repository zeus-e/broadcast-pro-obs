// dock/settings.js — Apparence, thèmes, multi-sièges et assistant OBS
'use strict';

/* =====================================================================
   5. STYLE & MICRO
   ===================================================================== */
function initStyleUI() {
  $('vFont').value = ST.verseFont; $('vFontV').textContent = ST.verseFont;
  $('vFont').oninput = () => { ST.verseFont = +$('vFont').value; $('vFontV').textContent = ST.verseFont; saveStyle(); };
  const bindSel = (id, key) => { $(id).value = ST[key]; $(id).onchange = () => { ST[key] = $(id).value; saveStyle(); }; };
  const bindChk = (id, key) => { $(id).checked = !!ST[key]; $(id).onchange = () => { ST[key] = $(id).checked; saveStyle(); }; };
  bindSel('vAlign', 'verseAlign'); bindSel('vRef', 'refColor');
  bindChk('vTags', 'showTags'); bindChk('vNums', 'showVerseNumbers'); bindChk('vGrad', 'verseGradient');
  $('songFont').value = ST.songFont; $('songFontV').textContent = ST.songFont; $('songAlign').value = ST.songAlign; $('songGrad').checked = !!ST.songGradient;
  $('lgMode').value = ST.logoMode; $('lgHide').value = String(ST.autoHide);
  $('songMode').value = S.songMode = S.songMode || '2';
  $('vFontFamily').value = ST.fontFamily || 'condensed';
  $('vOverlayPos').value = ST.overlayPos || 'bottom';
  $('vAnimStyle').value = ST.animStyle || 'slide';
  const op = ST.cardOpacity != null ? ST.cardOpacity : 96;
  $('vCardOp').value = op; $('vOpV').textContent = op;
  $('chkStudioMode').checked = S.studioMode !== false;
  $('chkStudioMode').onchange = () => {
    S.studioMode = $('chkStudioMode').checked;
    saveS(); applyStudioMode();
    toast(S.studioMode ? 'Mode Studio activé (écran Aperçu visible).' : 'Mode Studio désactivé (diffusion directe).');
  };
  if ($('chkSimpleMode')) {
    $('chkSimpleMode').checked = !!S.simpleMode;
    $('chkSimpleMode').onchange = () => {
      S.simpleMode = $('chkSimpleMode').checked;
      saveS(); applySimpleMode();
      toast(S.simpleMode ? 'Mode Débutant activé (interface épurée, réglages conservés).' : 'Interface Pro complète activée.');
    };
  }
  const vL = ST.verseLeft != null ? ST.verseLeft : 80, vR = ST.verseRight != null ? ST.verseRight : 80, vY = ST.verseY != null ? ST.verseY : 64;
  const vTop = Number(ST.verseTopPx || 0), vMaxH = Number(ST.verseMaxH || 560), vRefPad = Number(ST.verseRefPad || 0);
  $('vLeft').value = vL; $('vLeftV').textContent = vL;
  $('vRight').value = vR; $('vRightV').textContent = vR;
  $('vY').value = vY; $('vYV').textContent = vY;
  $('vTopPx').value = vTop; $('vTopPxV').textContent = vTop;
  $('vMaxH').value = vMaxH; $('vMaxHV').textContent = vMaxH;
  $('vRefPad').value = vRefPad; $('vRefPadV').textContent = vRefPad;
  $('vBgAlways').checked = !!ST.verseBgAlways;
  populateVerseBgSelects();
  bindSel('vFontFamily', 'fontFamily'); bindSel('vOverlayPos', 'overlayPos'); bindSel('vAnimStyle', 'animStyle');
  $('vCardOp').oninput = () => { ST.cardOpacity = +$('vCardOp').value; $('vOpV').textContent = ST.cardOpacity; saveStyle(); };
  $('vLeft').oninput = () => { ST.verseLeft = +$('vLeft').value; $('vLeftV').textContent = ST.verseLeft; saveStyle(); };
  $('vRight').oninput = () => { ST.verseRight = +$('vRight').value; $('vRightV').textContent = ST.verseRight; saveStyle(); };
  $('vY').oninput = () => { ST.verseY = +$('vY').value; $('vYV').textContent = ST.verseY; saveStyle(); };
  $('vTopPx').oninput = () => { ST.verseTopPx = +$('vTopPx').value; $('vTopPxV').textContent = ST.verseTopPx; saveStyle(); };
  $('vMaxH').oninput = () => { ST.verseMaxH = +$('vMaxH').value; $('vMaxHV').textContent = ST.verseMaxH; saveStyle(); };
  $('vRefPad').oninput = () => { ST.verseRefPad = +$('vRefPad').value; $('vRefPadV').textContent = ST.verseRefPad; saveStyle(); };
  $('vBgAlways').onchange = () => { ST.verseBgAlways = $('vBgAlways').checked; saveStyle(); };
  const onSelectVerseBg = async vid => {
    const it = vid ? visuels.find(v => v.id === vid) : null;
    ST.verseBg = it ? { id: it.id, file: it.file || null, customFile: it.customFile || null, label: it.label } : null;
    if (!it) { ST.verseTopPx = 0; ST.verseMaxH = 560; ST.verseRefPad = 0; }
    else {
      const u = await MCCS.visuelURL(it);
      if (u && await autoFitVerseFrame(u)) { toast('Cadre Bible calibré automatiquement.'); return; }
    }
    saveStyle(); initStyleUI();
  };
  $('selVerseBg').onchange = () => onSelectVerseBg($('selVerseBg').value);
  $('selVerseBgQuick').onchange = () => onSelectVerseBg($('selVerseBgQuick').value);
  $('btnImportVerseBg').onclick = $('btnImportVerseBgQuick').onclick = () => $('fileVerseBg').click();
  $('fileVerseBg').onchange = async e => {
    const f = e.target.files[0]; e.target.value = ''; if (!f) return;
    let item = null;
    if (location.protocol.startsWith('http')) {
      try {
        const r = await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(f.name) }, body: f });
        const d = await r.json();
        if (r.ok && d.item) item = d.item;
      } catch (err) {}
    }
    if (!item) {
      const id = 'v_' + MCCS.uid(), label = f.name.replace(/\.[^.]+$/, '');
      await MCCS.idb.put('visuels', id, { label, blob: f });
      item = { id, label, custom: true };
    }
    await loadVisuels();
    await onSelectVerseBg(item.id);
  };
  $('btnAutoFitBg').onclick = async () => {
    if (!ST.verseBg) { toast('Sélectionnez d\'abord un cadre Bible.', true); return; }
    const u = await MCCS.visuelURL(ST.verseBg);
    if (u && await autoFitVerseFrame(u)) toast('Texte Bible ajusté dans le cadre.');
    else toast('Image plein écran (ajustez les marges manuellement).');
  };
  const applyBibPreset = k => {
    if (k === 'full') Object.assign(ST, { verseLeft: 80, verseRight: 80, verseY: 64, verseTopPx: 0, verseMaxH: 560, verseRefPad: 0, overlayPos: 'bottom' });
    else if (k === 'rightOfGif') Object.assign(ST, { verseLeft: 500, verseRight: 80, verseY: 64, verseTopPx: 0, verseMaxH: 360, verseRefPad: 0, overlayPos: 'bottom' });
    else if (k === 'leftOfGif') Object.assign(ST, { verseLeft: 80, verseRight: 500, verseY: 64, verseTopPx: 0, verseMaxH: 360, verseRefPad: 0, overlayPos: 'bottom' });
    else if (k === 'top') Object.assign(ST, { verseLeft: 120, verseRight: 120, verseY: 64, verseTopPx: 0, verseMaxH: 420, verseRefPad: 0, overlayPos: 'top' });
    saveStyle(); initStyleUI(); toast('Zone Bible ajustée.');
  };
  $('vPosPresets').querySelectorAll('button').forEach(b => b.onclick = () => applyBibPreset(b.dataset.vp));
  $('bibQuickPos').querySelectorAll('button[data-vp]').forEach(b => b.onclick = () => applyBibPreset(b.dataset.vp));
  $('btnBibPlaceStage').onclick = () => showTab(5);
}
const SLOTS = [['fow', 'Logo gauche (ex. FOW)'], ['mccs', 'Logo droite (ex. MCCS)'], ['icon1', 'Petite icône 1'], ['icon2', 'Petite icône 2'], ['icon3', 'Petite icône 3'], ['bg', 'Image de fond']];
let logoTarget = null;
async function renderLogoSlots() {
  const box = $('logoSlots'); box.innerHTML = '';
  for (const [k, label] of SLOTS) {
    const url = await MCCS.logoURL(k), r = document.createElement('div'); r.className = 'logo-slot';
    r.innerHTML = '<img alt="">' + '<span>' + E(label) + '</span><button class="sm pri" data-a="imp">Importer</button><button class="sm" data-a="rm">Retirer</button>';
    if (url) r.querySelector('img').src = url; else r.querySelector('img').style.visibility = 'hidden';
    r.querySelector('[data-a=imp]').onclick = () => { logoTarget = k; $('fileLogo').click(); };
    r.querySelector('[data-a=rm]').onclick = async () => { await MCCS.saveLogo(k, null); renderLogoSlots(); };
    box.appendChild(r);
  }
}
$('fileLogo').onchange = async e => {
  const f = e.target.files[0]; if (f && logoTarget) { await MCCS.saveLogo(logoTarget, f); renderLogoSlots(); }
  e.target.value = '';
};

/* ---------- Sous-onglets Style & Église + Onboarding client ---------- */
$('subtabs').querySelectorAll('button').forEach(b => b.onclick = () => {
  const id = +b.dataset.st;
  $('subtabs').querySelectorAll('button').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
  document.querySelectorAll('.subpane').forEach((p, k) => p.classList.toggle('on', k === id));
});
function openOnboarding() {
  $('obOrg0').value = PG.orgLines[0] === 'VOTRE ÉGLISE' ? '' : (PG.orgLines[0] || '');
  $('obOrg1').value = PG.orgLines[1] || '';
  $('obOrg2').value = PG.orgLines[2] || '';
  $('obAddr').value = PG.address === 'ADRESSE DE VOTRE ÉGLISE' ? '' : (PG.address || '');
  $('obTheme').innerHTML = Object.entries(MCCS.THEME_PRESETS).map(([k, v]) => '<option value="' + k + '">' + E(v.label) + '</option>').join('');
  $('obTheme').value = ST.themeId && MCCS.THEME_PRESETS[ST.themeId] ? ST.themeId : 'mccs';
  $('obModal').classList.add('on');
}
$('btnOpenOb').onclick = openOnboarding;
$('obSkip').onclick = () => { MCCS.ls.set('mccs.onboarded', true); MCCS.send({ t: 'onboarded' }, { onboarded: true }); $('obModal').classList.remove('on'); };
$('obSave').onclick = () => {
  const o0 = $('obOrg0').value.trim() || 'VOTRE ÉGLISE', o1 = $('obOrg1').value.trim(), o2 = $('obOrg2').value.trim(), ad = $('obAddr').value.trim();
  PG.orgLines = [o0, o1, o2];
  if (ad) PG.address = ad;
  S.presets.bienvenue.title = o0.toUpperCase();
  S.presets.bienvenue.sub = [o2, ad].filter(Boolean).join(' • ');
  S.presets.louange.title = 'GROUPE DE LOUANGE ' + o0.toUpperCase();
  const tid = $('obTheme').value, tp = MCCS.THEME_PRESETS[tid];
  if (tp) { ST.themeId = tid; ST.theme = { nuit: tp.nuit, roi1: tp.roi1, roi2: tp.roi2, indigo: tp.indigo, or: tp.or, orDeg: tp.orDeg, blanc: tp.blanc }; }
  MCCS.ls.set('mccs.onboarded', true);
  saveS(); saveStyle(); pushPG(); initPG(); initThemeUI();
  MCCS.send({ t: 'onboarded' }, { onboarded: true });
  $('obModal').classList.remove('on');
};

/* ---------- Thème & Marque Blanche ---------- */
function initThemeUI() {
  const sel = $('selTheme');
  sel.innerHTML = Object.entries(MCCS.THEME_PRESETS).map(([k, v]) => '<option value="' + k + '">' + E(v.label) + '</option>').join('') + '<option value="custom">Personnalisé</option>';
  const syncPickers = () => {
    const th = ST.theme || MCCS.PALETTE;
    sel.value = ST.themeId || 'mccs';
    ['nuit', 'roi1', 'roi2', 'indigo', 'or', 'blanc'].forEach(k => { $('th_' + k).value = th[k] || MCCS.PALETTE[k]; });
  };
  syncPickers();
  sel.onchange = () => {
    const p = MCCS.THEME_PRESETS[sel.value];
    ST.themeId = sel.value;
    if (p) { ST.theme = { nuit: p.nuit, roi1: p.roi1, roi2: p.roi2, indigo: p.indigo, or: p.or, orDeg: p.orDeg, blanc: p.blanc }; syncPickers(); }
    saveStyle();
  };
  ['nuit', 'roi1', 'roi2', 'indigo', 'or', 'blanc'].forEach(k => {
    $('th_' + k).oninput = () => {
      ST.themeId = 'custom'; sel.value = 'custom';
      ST.theme = Object.assign({}, ST.theme || MCCS.PALETTE, { [k]: $('th_' + k).value });
      if (k === 'or') ST.theme.orDeg = $('th_or').value;
      saveStyle();
    };
  });
  $('btnThemeReset').onclick = () => { ST.themeId = 'mccs'; ST.theme = Object.assign({}, MCCS.PALETTE); syncPickers(); saveStyle(); };
}

/* ---------- Multi-Sièges & Pack Église (Export / Import complet v2) ---------- */
function renderSites() {
  const sites = MCCS.ls.get('mccs.sites', {});
  const sel = $('siteSel'), keys = Object.keys(sites).sort((a, b) => a.localeCompare(b, 'fr'));
  sel.innerHTML = keys.length
    ? keys.map(k => '<option value="' + E(k) + '">' + E(k) + '</option>').join('')
    : '<option value="">(aucun siège enregistré)</option>';
}
$('btnSiteSave').onclick = async () => {
  const defName = (PG.orgLines && PG.orgLines[2]) || (PG.orgLines && PG.orgLines[0]) || 'Nouveau Siège';
  const name = await askInput('Enregistrer ce Siège', defName);
  if (!name || !name.trim()) return;
  const key = name.trim();
  const logos = {};
  for (const k of MCCS.LOGO_KEYS) {
    const url = await MCCS.logoURL(k, { dataURL: true });
    if (url && url.startsWith('data:') && !url.startsWith('data:image/svg+xml')) logos[k] = url;
  }
  const sites = MCCS.ls.get('mccs.sites', {});
  sites[key] = {
    style: MCCS.clone(ST), programme: MCCS.clone(PG), settings: MCCS.clone(S),
    logos, corner: MCCS.ls.get('mccs.corner', null), layers: MCCS.ls.get('mccs.layers', []), sermon: MCCS.ls.get('mccs.sermon', null)
  };
  MCCS.ls.set('mccs.sites', sites);
  MCCS.send({ t: 'sites' }, { sites });
  renderSites(); $('siteSel').value = key;
  toast('Siège « ' + key + ' » enregistré.');
};
$('btnSiteLoad').onclick = async () => {
  const key = $('siteSel').value, sites = MCCS.ls.get('mccs.sites', {}), p = sites[key];
  if (!p) { toast('Enregistrez d\'abord un siège.', true); return; }
  if (p.style) { ST = Object.assign({}, MCCS.DEFAULT_STYLE, p.style); MCCS.ls.set('mccs.style', ST); }
  if (p.programme) { PG = Object.assign({}, MCCS.DEFAULT_PROGRAMME, p.programme); MCCS.ls.set('mccs.programme', PG); }
  if (p.settings) { S = Object.assign({}, MCCS.DEFAULT_SETTINGS, p.settings); saveS(); }
  if (p.logos) {
    for (const k of MCCS.LOGO_KEYS) await MCCS.saveLogo(k, null);
    for (const [k, dataUrl] of Object.entries(p.logos)) { const blob = await (await fetch(dataUrl)).blob(); await MCCS.saveLogo(k, blob); }
  }
  if ('corner' in p) { MCCS.ls.set('mccs.corner', p.corner); MCCS.send({ t: 'corner', payload: p.corner }, { corner: p.corner }); }
  if (Array.isArray(p.layers)) { Layers.list = MCCS.clone(p.layers); saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps(); }
  if (p.sermon) { MCCS.ls.set('mccs.sermon', p.sermon); MCCS.send({ t: 'sermon' }, { sermon: p.sermon }); loadSermonUI(); }
  MCCS.send({ t: 'style' }, { style: ST }); MCCS.send({ t: 'programme', data: PG }, { programme: PG });
  initStyleUI(); initThemeUI(); initPG(); syncAutoPresets(); renderPresets(); await renderLogoSlots(); await loadVisuels();
  toast('Siège « ' + key + ' » activé.');
};
$('btnSiteDel').onclick = async () => {
  const key = $('siteSel').value; if (!key) return;
  if (await askConfirm('Supprimer ce siège', 'Retirer « ' + key + ' » des sièges enregistrés ?')) {
    const sites = MCCS.ls.get('mccs.sites', {}); delete sites[key]; MCCS.ls.set('mccs.sites', sites); MCCS.send({ t: 'sites' }, { sites }); renderSites();
  }
};

$('btnProfExport').onclick = async () => {
  const logos = {};
  for (const k of MCCS.LOGO_KEYS) {
    const url = await MCCS.logoURL(k, { dataURL: true });
    if (url && url.startsWith('data:') && !url.startsWith('data:image/svg+xml')) logos[k] = url;
  }
  const chants = (await MCCS.idb.all('chants')).map(x => x.value);
  const intervenants = (await MCCS.idb.all('intervenants')).map(x => x.value);
  const customVisuels = [];
  for (const v of visuels.filter(x => x.custom)) {
    const u = await MCCS.visuelURL(v); if (!u) continue;
    try { customVisuels.push({ label: v.label, name: (v.customFile || v.label + '.png'), dataUrl: await MCCS.blobToDataURL(await (await fetch(u)).blob()) }); } catch (e) {}
  }
  const pack = {
    format: 'mccs-broadcast-profile-v2', exportedAt: new Date().toISOString(),
    style: ST, programme: PG, settings: S, logos, chants, intervenants,
    conducteur: CD.items, sermon: MCCS.ls.get('mccs.sermon', null), corner: MCCS.ls.get('mccs.corner', null), layers: MCCS.ls.get('mccs.layers', []), customVisuels
  };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(pack, null, 2)], { type: 'application/json' }));
  a.download = 'pack-siege-' + (PG.orgLines[0] || 'eglise').toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.json';
  document.body.appendChild(a); a.click(); a.remove();
  $('profMsg').textContent = 'Pack Siège exporté (' + chants.length + ' chants, ' + intervenants.length + ' intervenants, ' + Object.keys(logos).length + ' logos, ' + customVisuels.length + ' visuels).';
};
$('btnProfImport').onclick = () => $('fileProfile').click();
$('fileProfile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const p = JSON.parse(await f.text());
    if (p.format !== 'mccs-broadcast-profile-v1' && p.format !== 'mccs-broadcast-profile-v2') throw new Error('fichier de profil non reconnu');
    const siteLabel = (p.programme && p.programme.orgLines && p.programme.orgLines[0]) || f.name;
    if (!await askConfirm('Importer ce Pack Siège ?', 'Remplacer le thème, le programme, les logos, chants et intervenants actuels par « ' + siteLabel + ' » ?')) { e.target.value = ''; return; }
    if (p.style) { ST = Object.assign({}, MCCS.DEFAULT_STYLE, p.style); MCCS.ls.set('mccs.style', ST); }
    if (p.programme) { PG = Object.assign({}, MCCS.DEFAULT_PROGRAMME, p.programme); MCCS.ls.set('mccs.programme', PG); }
    if (p.settings) { S = Object.assign({}, MCCS.DEFAULT_SETTINGS, p.settings); saveS(); }
    if (p.logos) {
      for (const k of MCCS.LOGO_KEYS) await MCCS.saveLogo(k, null);
      for (const [k, dataUrl] of Object.entries(p.logos)) { const blob = await (await fetch(dataUrl)).blob(); await MCCS.saveLogo(k, blob); }
    }
    if (Array.isArray(p.chants)) { await MCCS.idb.clear('chants'); for (const c of p.chants) await MCCS.idb.put('chants', c.id, c); }
    if (Array.isArray(p.intervenants)) { await MCCS.idb.clear('intervenants'); for (const sp of p.intervenants) await MCCS.idb.put('intervenants', sp.id, sp); }
    if (Array.isArray(p.conducteur)) { CD.items = p.conducteur; saveCd(); renderCd(); }
    if (p.sermon) { MCCS.ls.set('mccs.sermon', p.sermon); MCCS.send({ t: 'sermon' }, { sermon: p.sermon }); loadSermonUI(); }
    if ('corner' in p) { MCCS.ls.set('mccs.corner', p.corner); MCCS.send({ t: 'corner', payload: p.corner }, { corner: p.corner }); }
    if (Array.isArray(p.layers)) { Layers.list = MCCS.clone(p.layers); saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps(); }
    if (Array.isArray(p.customVisuels)) {
      for (const cv of p.customVisuels) {
        const blob = await (await fetch(cv.dataUrl)).blob();
        if (location.protocol.startsWith('http')) await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(cv.name || 'visuel.png') }, body: blob });
        else await MCCS.idb.put('visuels', 'v_' + MCCS.uid(), { label: cv.label, blob });
      }
    }
    MCCS.send({ t: 'style' }, { style: ST }); MCCS.send({ t: 'programme', data: PG }, { programme: PG });
    initStyleUI(); initThemeUI(); initPG(); syncAutoPresets(); renderPresets(); await loadSongs(); await syncSongsServer(); await loadSpeakers(); await syncSpeakersServer(); await renderLogoSlots(); await loadVisuels();
    $('profMsg').textContent = 'Pack Siège importé avec succès.';
    toast('Pack Siège importé.');
  } catch (err) { toast('Import du profil impossible : ' + err.message, true); }
  e.target.value = '';
};

/* ---------- Sortie directe Écran 2 / Vidéoprojecteur / ATEM ---------- */
const OUT_UI = { supported: false, open: false, screens: [], screenIdx: 1, fullscreen: true, bg: 'black' };
function applyOutputStatus(d) {
  if (!d) return;
  if ('supported' in d) OUT_UI.supported = !!d.supported;
  if ('open' in d) OUT_UI.open = !!d.open;
  if (Array.isArray(d.screens)) OUT_UI.screens = d.screens;
  if ('screenIdx' in d && d.screenIdx != null) OUT_UI.screenIdx = +d.screenIdx;
  if ('fullscreen' in d) OUT_UI.fullscreen = !!d.fullscreen;
  if (d.bg) OUT_UI.bg = d.bg;
  const selSc = $('selOutScreen');
  if (selSc) {
    selSc.innerHTML = '';
    const list = OUT_UI.screens.length ? OUT_UI.screens : [{ idx: 0, label: 'Écran principal (mode fenêtre)' }];
    list.forEach(sc => {
      const o = document.createElement('option');
      o.value = String(sc.idx);
      o.textContent = sc.label;
      selSc.appendChild(o);
    });
    const wanted = String(Math.min(OUT_UI.screenIdx, list.length - 1));
    if ([...selSc.options].some(o => o.value === wanted)) selSc.value = wanted;
  }
  if ($('selOutBg')) $('selOutBg').value = OUT_UI.bg;
  if ($('chkOutFull')) $('chkOutFull').checked = OUT_UI.fullscreen;
  const isOp = SESSION.role === 'operator';
  if ($('btnOutQuick')) {
    $('btnOutQuick').style.display = isOp ? '' : 'none';
    $('btnOutQuick').textContent = OUT_UI.open ? '📽 Écran 2 ON' : '📽 Écran 2';
    $('btnOutQuick').className = 'badge ' + (OUT_UI.open ? 'ok' : '');
  }
  if ($('btnOutToggle')) {
    $('btnOutToggle').textContent = OUT_UI.open ? '■ Fermer Écran 2' : '📽 Ouvrir Écran 2';
    $('btnOutToggle').className = OUT_UI.open ? 'stop' : 'pri';
  }
  if ($('outMsg')) {
    const netHint = SESSION.networkOverlayUrl ? ' · URL réseau (2ᵉ PC / NDI) : ' + SESSION.networkOverlayUrl : '';
    if (!OUT_UI.supported) $('outMsg').textContent = 'Mode navigateur : utilisez « ↗ Web » pour ouvrir une fenêtre plein écran' + netHint;
    else if (OUT_UI.open) $('outMsg').textContent = 'Sortie active (fond : ' + OUT_UI.bg + '). Le changement de fond s\'applique en direct' + netHint;
    else $('outMsg').textContent = OUT_UI.screens.length > 1
      ? OUT_UI.screens.length + ' écrans détectés : prêt pour projection salle / ATEM' + netHint
      : '1 écran détecté : s\'ouvrira en fenêtre déplaçable (960×540)' + netHint;
  }
}
async function loadOutputStatus() {
  try {
    const r = await fetch('/api/output-status', { cache: 'no-store' });
    if (r.ok) applyOutputStatus(await r.json());
  } catch (e) {}
}
async function sendOutputControl(action) {
  if (SESSION.role !== 'operator') return;
  try {
    const body = {
      action,
      bg: $('selOutBg') ? $('selOutBg').value : OUT_UI.bg,
      screenIdx: $('selOutScreen') ? +$('selOutScreen').value : OUT_UI.screenIdx,
      fullscreen: $('chkOutFull') ? $('chkOutFull').checked : OUT_UI.fullscreen
    };
    const r = await fetch('/api/output-control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    if (r.ok) applyOutputStatus(await r.json());
  } catch (e) { toast('Sortie Écran 2 indisponible.', true); }
}
function openOutputWebPopup() {
  const bg = $('selOutBg') ? $('selOutBg').value : OUT_UI.bg;
  window.open('overlay.html?target=live&out=1&fit=1&outBg=' + encodeURIComponent(bg), 'mccs_output_screen', 'width=1280,height=720');
}
if ($('btnOutToggle')) $('btnOutToggle').onclick = () => OUT_UI.supported ? sendOutputControl('toggle') : openOutputWebPopup();
if ($('btnOutQuick')) $('btnOutQuick').onclick = () => OUT_UI.supported ? sendOutputControl('toggle') : openOutputWebPopup();
if ($('btnOutPop')) $('btnOutPop').onclick = openOutputWebPopup;
if ($('selOutBg')) $('selOutBg').onchange = () => sendOutputControl('config');
if ($('selOutScreen')) $('selOutScreen').onchange = () => sendOutputControl(OUT_UI.open ? 'open' : 'config');
if ($('chkOutFull')) $('chkOutFull').onchange = () => sendOutputControl(OUT_UI.open ? 'open' : 'config');

/* ---------- Assistant OBS Studio ---------- */
$('btnObsScan').onclick = async () => {
  try {
    const d = await (await fetch('/api/obs-scan', { cache: 'no-store' })).json();
    if (!d.exists) { $('obsMsg').textContent = 'Dossier OBS introuvable (' + d.dir + ').'; return; }
    $('obsMsg').textContent = d.collections.length + ' collection(s) trouvée(s) : ' +
      d.collections.map(c => c.name + ' (' + c.scenes + ' scènes)').join(', ') +
      (d.obsRunning ? ' — ⚠ Fermez OBS avant d\'installer.' : ' — OBS fermé, prêt à installer.');
  } catch (e) { $('obsMsg').textContent = 'Assistant OBS disponible avec le serveur local.'; }
};
$('btnObsInstall').onclick = async () => {
  try {
    const d = await (await fetch('/api/obs-install', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'both' }) })).json();
    $('obsMsg').textContent = 'Installé dans OBS : ' + d.installed.join(', ') + (d.obsRunning ? ' (redémarrez OBS pour les voir dans Collection de scènes).' : ' (ouvrez OBS > Collection de scènes).');
  } catch (e) { $('obsMsg').textContent = 'Erreur installation OBS : ' + e.message; }
};
document.querySelectorAll('[data-cp]').forEach(b => b.onclick = async () => {
  const u = location.origin + '/' + b.dataset.cp;
  try { await navigator.clipboard.writeText(u); $('obsMsg').textContent = 'Copié : ' + u; toast('URL copiée : ' + u); }
  catch (e) { $('obsMsg').textContent = 'URL : ' + u; toast('URL affichée ci-dessus.'); }
});

/* ---------- État Open Source gratuit ---------- */
function renderLicence(d) {
  const pill = $('licPill');
  $('licMid').textContent = (d && d.machineId) || '—';
  pill.textContent = 'GRATUIT • MIT';
  pill.className = 'badge ok';
  $('licStatusTxt').textContent = 'ACTIF — Édition Gratuite & Open Source (Licence MIT)';
}
async function loadLicence() {
  try { const r = await fetch('/api/licence', { cache: 'no-store' }); if (r.ok) renderLicence(await r.json()); } catch (e) { renderLicence({}); }
}
$('licPill').onclick = () => { showTab(4); document.querySelector('#subtabs button[data-st="4"]').click(); };

