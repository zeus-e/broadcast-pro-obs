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
  if ($('vLowerStyle')) {
    $('vLowerStyle').value = ST.lowerStyle || 'classic';
    $('vLowerStyle').onchange = () => { ST.lowerStyle = $('vLowerStyle').value; saveStyle(); };
  }
  $('vOverlayPos').value = ST.overlayPos || 'bottom';
  $('vAnimStyle').value = ST.animStyle || 'slide';
  const op = ST.cardOpacity != null ? ST.cardOpacity : 96;
  $('vCardOp').value = op; $('vOpV').textContent = op;
  if (MCCS.applyDockAccent) MCCS.applyDockAccent(ST);
  updateFontPreview();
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
  $('vFontFamily').onchange = () => { ST.fontFamily = $('vFontFamily').value; saveStyle(); updateFontPreview(); };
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
const SLOTS = [['fow', 'Logo gauche (principal)'], ['mccs', 'Logo droite (secondaire)'], ['icon1', 'Petite icône 1'], ['icon2', 'Petite icône 2'], ['icon3', 'Petite icône 3'], ['bg', 'Image de fond']];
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
const OB_SLOTS = [['fow', 'Logo principal (gauche)'], ['mccs', 'Logo secondaire (droite)'], ['bg', 'Image de fond (optionnelle)']];
let obLogoTarget = null;
async function renderObLogos() {
  const box = $('obLogoPickers');
  if (!box) return;
  box.innerHTML = '';
  for (const [k, label] of OB_SLOTS) {
    const custom = await MCCS.hasCustomLogo(k);
    const url = custom ? await MCCS.logoURL(k) : null;
    const row = document.createElement('div');
    row.className = 'ob-logo-row';
    row.innerHTML = '<img alt=""><span>' + E(label) + '</span>' +
      '<button type="button" class="sm pri" data-a="pick">Choisir</button>' +
      (custom ? '<button type="button" class="sm" data-a="del">Retirer</button>' : '');
    const img = row.querySelector('img');
    if (url) img.src = url; else img.style.visibility = 'hidden';
    row.querySelector('[data-a=pick]').onclick = () => { obLogoTarget = k; $('obLogoFile').click(); };
    const delBtn = row.querySelector('[data-a=del]');
    if (delBtn) delBtn.onclick = async () => { await MCCS.saveLogo(k, null); await renderObLogos(); await renderLogoSlots(); };
    box.appendChild(row);
  }
}
if ($('obLogoFile')) $('obLogoFile').onchange = async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (f && obLogoTarget) {
    await MCCS.saveLogo(obLogoTarget, f);
    await renderObLogos();
    await renderLogoSlots();
  }
};
function setObStep(step) {
  if ($('obStep1')) $('obStep1').style.display = step === 1 ? '' : 'none';
  if ($('obStep2')) $('obStep2').style.display = step === 2 ? '' : 'none';
}
function normHex(val) {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((val || '').trim());
  return m ? ('#' + m[1].toUpperCase()) : null;
}
function syncObColors(th) {
  const bg = normHex(th && th.nuit) || '#141A5E';
  const band = normHex(th && (th.roi2 || th.roi1)) || '#15329C';
  const acc = normHex(th && th.or) || '#F5D033';
  if ($('obColBg')) $('obColBg').value = bg;
  if ($('obHexBg')) $('obHexBg').value = bg;
  if ($('obColBand')) $('obColBand').value = band;
  if ($('obHexBand')) $('obHexBand').value = band;
  if ($('obColAccent')) $('obColAccent').value = acc;
  if ($('obHexAccent')) $('obHexAccent').value = acc;
}
function bindObColorPair(colId, hexId) {
  const col = $(colId), hex = $(hexId);
  if (!col || !hex) return;
  col.oninput = () => {
    hex.value = col.value.toUpperCase();
    if ($('obTheme')) $('obTheme').value = 'custom';
  };
  hex.oninput = () => {
    const h = normHex(hex.value);
    if (h) {
      col.value = h;
      if ($('obTheme')) $('obTheme').value = 'custom';
    }
  };
}
bindObColorPair('obColBg', 'obHexBg');
bindObColorPair('obColBand', 'obHexBand');
bindObColorPair('obColAccent', 'obHexAccent');
if ($('obTheme')) $('obTheme').onchange = () => {
  const tp = MCCS.THEME_PRESETS[$('obTheme').value];
  if (tp) syncObColors(tp);
};
if ($('obNext')) $('obNext').onclick = () => setObStep(2);
if ($('obBack')) $('obBack').onclick = () => setObStep(1);

if ($('obDual')) $('obDual').onchange = () => {
  if ($('obRowV2')) $('obRowV2').style.display = $('obDual').checked ? '' : 'none';
};

async function openOnboarding() {
  $('obOrg0').value = PG.orgLines[0] === 'VOTRE ÉGLISE' ? '' : (PG.orgLines[0] || '');
  $('obOrg1').value = PG.orgLines[1] === 'MINISTÈRE CHRÉTIEN' ? '' : (PG.orgLines[1] || '');
  $('obOrg2').value = PG.orgLines[2] === 'VOTRE VILLE' ? '' : (PG.orgLines[2] || '');
  $('obAddr').value = PG.address === 'ADRESSE DE VOTRE ÉGLISE' ? '' : (PG.address || '');
  if ($('obBibV1') && $('obBibV2')) {
    const blist = (typeof B !== 'undefined' && Array.isArray(B.list) && B.list.length)
      ? B.list
      : [{ code: 'LSG1910', language: 'Français' }, { code: 'KJV1769', language: 'English' }];
    const opts = blist.map(b => '<option value="' + E(b.code) + '">' + E(b.code + ' - ' + (b.language || b.name || b.code)) + '</option>').join('');
    $('obBibV1').innerHTML = opts;
    $('obBibV2').innerHTML = opts;
    if (S.bibleV1 && [...$('obBibV1').options].some(o => o.value === S.bibleV1)) $('obBibV1').value = S.bibleV1;
    if (S.bibleV2 && [...$('obBibV2').options].some(o => o.value === S.bibleV2)) $('obBibV2').value = S.bibleV2;
    else if (blist[1]) $('obBibV2').value = blist[1].code;
    if ($('obDual')) $('obDual').checked = !!S.dual;
    if ($('obRowV2')) $('obRowV2').style.display = S.dual ? '' : 'none';
  }
  $('obTheme').innerHTML = Object.entries(MCCS.THEME_PRESETS).map(([k, v]) => '<option value="' + k + '">' + E(v.label) + '</option>').join('') +
    '<option value="custom">Couleurs personnalisées</option>';
  const curId = ST.themeId === 'custom' ? 'custom' : (ST.themeId && MCCS.THEME_PRESETS[ST.themeId] ? ST.themeId : 'mccs');
  $('obTheme').value = curId;
  syncObColors(ST.theme || MCCS.THEME_PRESETS[curId] || MCCS.PALETTE);
  if ($('obDonTxt')) $('obDonTxt').value = S.donation === 'Virement / IBAN • Sur place' ? '' : (S.donation || '');
  if ($('obDonUrl')) $('obDonUrl').value = S.donationUrl || '';
  if ($('obCornerOn')) $('obCornerOn').checked = !!MCCS.ls.get('mccs.corner', null);
  if ($('obSaveAsTpl')) $('obSaveAsTpl').checked = true;
  await renderObLogos();
  setObStep(1);
  $('obModal').classList.add('on');
}
$('btnOpenOb').onclick = openOnboarding;
const dismissOnboarding = () => { MCCS.ls.set('mccs.onboarded', true); MCCS.send({ t: 'onboarded' }, { onboarded: true }); $('obModal').classList.remove('on'); };
$('obSkip').onclick = dismissOnboarding;
if ($('obSkip1')) $('obSkip1').onclick = dismissOnboarding;
$('obSave').onclick = async () => {
  const o0 = $('obOrg0').value.trim() || 'VOTRE ÉGLISE', o1 = $('obOrg1').value.trim(), o2 = $('obOrg2').value.trim(), ad = $('obAddr').value.trim();
  PG.orgLines = [o0, o1, o2];
  if (ad) PG.address = ad;
  if ($('bdSub') && !$('bdSub').value.trim() && o2) $('bdSub').value = o2.toUpperCase();
  if ($('obBibV1') && $('obBibV1').value) S.bibleV1 = $('obBibV1').value;
  if ($('obDual')) S.dual = !!$('obDual').checked;
  if ($('obBibV2') && $('obBibV2').value) S.bibleV2 = $('obBibV2').value;
  const donTxt = $('obDonTxt') ? $('obDonTxt').value.trim() : '';
  const donUrl = $('obDonUrl') ? $('obDonUrl').value.trim() : '';
  if (donTxt) S.donation = donTxt;
  if ($('obDonUrl')) { S.donationUrl = donUrl; S.donationQr = !!donUrl; }
  if ($('donation')) $('donation').value = S.donation || '';
  if ($('donationUrl')) $('donationUrl').value = S.donationUrl || '';
  if ($('chkDonationQr')) $('chkDonationQr').checked = !!S.donationQr;
  S.presets.bienvenue.title = o0.toUpperCase();
  S.presets.bienvenue.sub = [o2, ad].filter(Boolean).join(' • ');
  S.presets.louange.title = 'GROUPE DE LOUANGE ' + o0.toUpperCase();
  const tid = $('obTheme').value, tp = MCCS.THEME_PRESETS[tid];
  if (tp) {
    ST.themeId = tid;
    ST.theme = { nuit: tp.nuit, roi1: tp.roi1, roi2: tp.roi2, indigo: tp.indigo, or: tp.or, orDeg: tp.orDeg, blanc: tp.blanc };
  } else {
    const bg = normHex($('obHexBg').value) || $('obColBg').value || '#141A5E';
    const band = normHex($('obHexBand').value) || $('obColBand').value || '#15329C';
    const acc = normHex($('obHexAccent').value) || $('obColAccent').value || '#F5D033';
    ST.themeId = 'custom';
    ST.theme = { nuit: bg, roi1: bg, roi2: band, indigo: band, or: acc, orDeg: acc, blanc: '#FFFFFF' };
  }
  const hasL = await MCCS.hasCustomLogo('fow'), hasR = await MCCS.hasCustomLogo('mccs');
  ST.logoMode = (hasL && hasR) ? 'both' : (hasL ? 'fow' : (hasR ? 'mccs' : 'none'));

  if ($('obCornerOn') && $('obCornerOn').checked && (hasL || hasR)) {
    try {
      const logoKey = hasL ? 'fow' : 'mccs';
      const lUrl = await MCCS.logoURL(logoKey);
      if (lUrl) {
        const blob = await (await fetch(lUrl)).blob();
        let item = null;
        if (location.protocol.startsWith('http')) {
          const fname = 'logo-coin-' + o0.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.png';
          const r = await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(fname) }, body: blob });
          const res = await r.json().catch(() => ({}));
          if (r.ok && res.item) item = res.item;
        }
        if (!item) {
          const id = 'v_' + MCCS.uid();
          await MCCS.idb.put('visuels', id, { label: 'Logo coin — ' + o0, blob });
          item = { id, label: 'Logo coin — ' + o0, custom: true };
        }
        const payload = { id: item.id, file: item.file || null, customFile: item.customFile || null, label: item.label };
        MCCS.ls.set('mccs.cornerId', item.id);
        MCCS.ls.set('mccs.corner', payload);
        MCCS.send({ t: 'corner', payload }, { corner: payload });
        if ($('chkCorner')) $('chkCorner').checked = true;
        if (typeof loadVisuels === 'function') await loadVisuels();
      }
    } catch (e) {}
  }

  MCCS.ls.set('mccs.onboarded', true);
  saveS(); saveStyle(); pushPG(); initPG(); initThemeUI(); initStyleUI();
  if (typeof initBibles === 'function') await initBibles();
  if ($('obSaveAsTpl') && $('obSaveAsTpl').checked && o0 !== 'VOTRE ÉGLISE') {
    await saveTemplate(o2 ? (o0 + ' — ' + o2) : o0);
  }
  MCCS.send({ t: 'onboarded' }, { onboarded: true });
  $('obModal').classList.remove('on');
  toast('Identité, thème et logos enregistrés !');
};

/* ---------- Typographie, Calligraphie & Polices importées ---------- */
function updateFontPreview() {
  const box = $('fontPreviewBox');
  if (!box) return;
  const th = (ST && ST.theme) || MCCS.PALETTE;
  box.style.fontFamily = MCCS.fontStack ? MCCS.fontStack(ST) : '';
  box.style.background = 'linear-gradient(135deg,' + (th.nuit || '#141A5E') + ',' + (th.roi1 || '#0B1D6E') + ')';
  box.style.color = th.blanc || '#FFFFFF';
}

async function loadCustomFontsUI() {
  const list = MCCS.loadCustomFonts ? await MCCS.loadCustomFonts() : [];
  const grp = $('optCustomFonts'), box = $('customFontList');
  if (grp) {
    grp.innerHTML = '';
    list.forEach(f => {
      const o = document.createElement('option');
      o.value = 'custom:' + f.family;
      o.textContent = f.name + ' (importée)';
      grp.appendChild(o);
    });
    if ($('vFontFamily')) {
      const wanted = ST.fontFamily || 'condensed';
      if ([...$('vFontFamily').options].some(o => o.value === wanted)) $('vFontFamily').value = wanted;
    }
  }
  if (box) {
    box.innerHTML = '';
    list.forEach(f => {
      const chip = document.createElement('span');
      chip.className = 'cfont-chip';
      const nm = document.createElement('span');
      nm.textContent = f.name;
      const del = document.createElement('button');
      del.type = 'button';
      del.title = 'Supprimer cette police';
      del.textContent = '✕';
      del.onclick = async () => {
        await fetch('/api/font/' + encodeURIComponent(f.id), { method: 'DELETE' });
        if (ST.fontFamily === 'custom:' + f.family) { ST.fontFamily = 'condensed'; saveStyle(); }
        await loadCustomFontsUI();
        updateFontPreview();
        toast('Police supprimée.');
      };
      chip.appendChild(nm); chip.appendChild(del);
      box.appendChild(chip);
    });
  }
  updateFontPreview();
}

if ($('btnImportFont')) $('btnImportFont').onclick = () => { if ($('fileCustomFont')) $('fileCustomFont').click(); };
if ($('fileCustomFont')) $('fileCustomFont').onchange = async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  try {
    const r = await fetch('/api/font', {
      method: 'POST',
      headers: { 'X-Filename': encodeURIComponent(f.name) },
      body: f
    });
    const d = await r.json();
    if (!r.ok || !d.ok) { toast(d.error || 'Import de police refusé.', true); return; }
    ST.fontFamily = 'custom:' + d.font.family;
    saveStyle();
    await loadCustomFontsUI();
    toast('Police importée et activée : ' + d.font.name);
  } catch (err) { toast('Import impossible : ' + err.message, true); }
};

/* ---------- Thème, Couleurs libres & Marque Blanche ---------- */
function initThemeUI() {
  const sel = $('selTheme');
  sel.innerHTML = Object.entries(MCCS.THEME_PRESETS).map(([k, v]) => '<option value="' + k + '">' + E(v.label) + '</option>').join('') + '<option value="custom">Personnalisé</option>';
  const syncPickers = () => {
    const th = ST.theme || MCCS.PALETTE;
    sel.value = ST.themeId || 'mccs';
    ['nuit', 'roi1', 'roi2', 'indigo', 'or', 'blanc'].forEach(k => { $('th_' + k).value = th[k] || MCCS.PALETTE[k]; });
    if ($('thFreeMain')) $('thFreeMain').value = th.nuit || '#141A5E';
    if ($('thFreeMainHex')) $('thFreeMainHex').value = (th.nuit || '#141A5E').toUpperCase();
    if ($('thFreeAcc')) $('thFreeAcc').value = th.or || '#F5D033';
    if ($('thFreeAccHex')) $('thFreeAccHex').value = (th.or || '#F5D033').toUpperCase();
    if ($('chkTintUi')) $('chkTintUi').checked = ST.tintUi !== false;
    if (MCCS.applyDockAccent) MCCS.applyDockAccent(ST);
    updateFontPreview();
  };
  syncPickers();
  const applyFreePair = (mainHex, accHex) => {
    if (!MCCS.deriveThemeFromPair) return;
    ST.themeId = 'custom';
    ST.theme = MCCS.deriveThemeFromPair(mainHex, accHex);
    syncPickers();
    saveStyle();
  };
  const bindFreePair = (colEl, hexEl, isMain) => {
    if (colEl) colEl.oninput = () => {
      if (hexEl) hexEl.value = colEl.value.toUpperCase();
      applyFreePair($('thFreeMain').value, $('thFreeAcc').value);
    };
    if (hexEl) hexEl.oninput = () => {
      const m = /^#?[0-9a-f]{6}$/i.exec(hexEl.value.trim());
      if (!m) return;
      const v = (hexEl.value.trim().startsWith('#') ? '' : '#') + hexEl.value.trim().toUpperCase();
      if (colEl) colEl.value = v;
      applyFreePair(isMain ? v : $('thFreeMain').value, isMain ? $('thFreeAcc').value : v);
    };
  };
  bindFreePair($('thFreeMain'), $('thFreeMainHex'), true);
  bindFreePair($('thFreeAcc'), $('thFreeAccHex'), false);
  if ($('chkTintUi')) $('chkTintUi').onchange = () => {
    ST.tintUi = $('chkTintUi').checked;
    if (MCCS.applyDockAccent) MCCS.applyDockAccent(ST);
    saveStyle();
  };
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
      syncPickers();
      saveStyle();
    };
  });
  $('btnThemeReset').onclick = () => { ST.themeId = 'mccs'; ST.theme = Object.assign({}, MCCS.PALETTE); syncPickers(); saveStyle(); };
}

/* ---------- Templates, Multi-Équipes & Pack Église (Export / Import complet v2) ---------- */
function initStarterTemplates() {
  const sel = $('tplStarterSel');
  if (!sel || !MCCS.TEMPLATE_STARTERS) return;
  sel.innerHTML = Object.entries(MCCS.TEMPLATE_STARTERS)
    .map(([k, v]) => '<option value="' + k + '">' + E(v.label) + '</option>').join('');
}
initStarterTemplates();
if ($('btnTplStarter')) $('btnTplStarter').onclick = () => {
  const key = $('tplStarterSel') ? $('tplStarterSel').value : '';
  const tpl = MCCS.TEMPLATE_STARTERS && MCCS.TEMPLATE_STARTERS[key];
  if (!tpl) return;
  const tp = MCCS.THEME_PRESETS[tpl.themeId];
  ST.themeId = tpl.themeId;
  if (tp) ST.theme = { nuit: tp.nuit, roi1: tp.roi1, roi2: tp.roi2, indigo: tp.indigo, or: tp.or, orDeg: tp.orDeg, blanc: tp.blanc };
  ST.fontFamily = tpl.fontFamily;
  ST.overlayPos = tpl.overlayPos;
  ST.animStyle = tpl.animStyle;
  ST.cardOpacity = tpl.cardOpacity;
  saveStyle(); initThemeUI(); initStyleUI();
  toast('Modèle appliqué : ' + tpl.label);
};

function renderSites() {
  const sites = MCCS.ls.get('mccs.sites', {});
  const keys = Object.keys(sites).sort((a, b) => a.localeCompare(b, 'fr'));
  const active = MCCS.ls.get('mccs.activeSite', '');
  const sel = $('siteSel');
  if (sel) {
    sel.innerHTML = keys.length
      ? keys.map(k => '<option value="' + E(k) + '">' + E(k) + '</option>').join('')
      : '<option value="">(aucun template enregistré)</option>';
    if (active && sites[active]) sel.value = active;
  }
  const qsel = $('tplQuickSel');
  if (qsel) {
    let opts = keys.length
      ? (active && sites[active] ? '' : '<option value="">🎨 Template actuel</option>') +
        keys.map(k => '<option value="' + E(k) + '">🎨 ' + E(k) + '</option>').join('')
      : '<option value="">🎨 Template par défaut</option>';
    opts += '<option value="__new__">＋ Nouveau template…</option>';
    qsel.innerHTML = opts;
    qsel.value = (active && sites[active]) ? active : '';
  }
}

async function saveTemplate(key) {
  const logos = {};
  for (const k of MCCS.LOGO_KEYS) {
    const url = await MCCS.logoURL(k, { dataURL: true });
    if (url && url.startsWith('data:') && !url.startsWith('data:image/svg+xml')) logos[k] = url;
  }
  const sites = MCCS.ls.get('mccs.sites', {});
  sites[key] = {
    style: MCCS.clone(ST), programme: MCCS.clone(PG), settings: MCCS.clone(S),
    logos, corner: MCCS.ls.get('mccs.corner', null), layers: MCCS.ls.get('mccs.layers', []),
    sermon: MCCS.ls.get('mccs.sermon', null), savedAt: new Date().toISOString()
  };
  MCCS.ls.set('mccs.sites', sites);
  MCCS.ls.set('mccs.activeSite', key);
  MCCS.send({ t: 'sites' }, { sites, activeSite: key });
  renderSites();
  if ($('profMsg')) $('profMsg').textContent = 'Template « ' + key + ' » enregistré (' + Object.keys(sites).length + ' template(s) sur ce poste).';
  toast('Template « ' + key + ' » enregistré.');
}

async function loadTemplate(key) {
  const sites = MCCS.ls.get('mccs.sites', {}), p = sites[key];
  if (!p) { toast('Enregistrez d\'abord un template.', true); return; }
  if (p.style) { ST = Object.assign({}, MCCS.DEFAULT_STYLE, p.style); MCCS.ls.set('mccs.style', ST); }
  if (p.programme) { PG = Object.assign({}, MCCS.DEFAULT_PROGRAMME, p.programme); MCCS.ls.set('mccs.programme', PG); }
  if (p.settings) { S = Object.assign({}, MCCS.DEFAULT_SETTINGS, p.settings); saveS(); }
  if (p.logos) {
    for (const k of MCCS.LOGO_KEYS) await MCCS.saveLogo(k, null);
    for (const [k, dataUrl] of Object.entries(p.logos)) { const blob = await (await fetch(dataUrl)).blob(); await MCCS.saveLogo(k, blob); }
  }
  if ('corner' in p) {
    MCCS.ls.set('mccs.corner', p.corner);
    if (p.corner && p.corner.id) MCCS.ls.set('mccs.cornerId', p.corner.id);
    MCCS.send({ t: 'corner', payload: p.corner }, { corner: p.corner });
    if ($('chkCorner')) $('chkCorner').checked = !!p.corner;
  }
  if (Array.isArray(p.layers)) { Layers.list = MCCS.clone(p.layers); saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps(); }
  if (p.sermon) { MCCS.ls.set('mccs.sermon', p.sermon); MCCS.send({ t: 'sermon' }, { sermon: p.sermon }); loadSermonUI(); }
  if ($('donation')) $('donation').value = S.donation || '';
  if ($('donationUrl')) $('donationUrl').value = S.donationUrl || '';
  if ($('chkDonationQr')) $('chkDonationQr').checked = !!S.donationQr;
  if ($('syncTheme')) $('syncTheme').checked = !!S.syncTheme;
  if ($('spRole') && S.speakerRole) $('spRole').value = S.speakerRole;
  MCCS.ls.set('mccs.activeSite', key);
  MCCS.send({ t: 'style' }, { style: ST });
  MCCS.send({ t: 'programme', data: PG }, { programme: PG, activeSite: key });
  initStyleUI(); initThemeUI(); initPG(); syncAutoPresets(); renderPresets();
  await renderLogoSlots();
  if (typeof loadVisuels === 'function') await loadVisuels();
  if (typeof initBibles === 'function') await initBibles();
  renderSites();
  if ($('profMsg')) $('profMsg').textContent = 'Template actif : « ' + key + ' ».';
  toast('Template « ' + key + ' » activé.');
}

async function promptSaveTemplate() {
  const defName = (PG.orgLines && PG.orgLines[0] && PG.orgLines[0] !== 'VOTRE ÉGLISE' ? PG.orgLines[0] : '') ||
    (PG.orgLines && PG.orgLines[2]) || 'Mon Template';
  const name = await askInput('Enregistrer ce template (église / équipe / culte)', defName);
  if (!name || !name.trim()) return false;
  await saveTemplate(name.trim());
  return true;
}

$('btnSiteSave').onclick = promptSaveTemplate;
$('btnSiteLoad').onclick = () => loadTemplate($('siteSel').value);
if ($('btnSiteRename')) $('btnSiteRename').onclick = async () => {
  const key = $('siteSel').value;
  if (!key) { toast('Sélectionnez d\'abord un template.', true); return; }
  const nv = await askInput('Renommer ce template', key);
  if (!nv || !nv.trim() || nv.trim() === key) return;
  const newKey = nv.trim(), sites = MCCS.ls.get('mccs.sites', {});
  if (sites[newKey]) { toast('Un template porte déjà ce nom.', true); return; }
  sites[newKey] = sites[key];
  delete sites[key];
  MCCS.ls.set('mccs.sites', sites);
  const patch = { sites };
  if (MCCS.ls.get('mccs.activeSite', '') === key) { MCCS.ls.set('mccs.activeSite', newKey); patch.activeSite = newKey; }
  MCCS.send({ t: 'sites' }, patch);
  renderSites();
  toast('Template renommé en « ' + newKey + ' ».');
};
$('btnSiteDel').onclick = async () => {
  const key = $('siteSel').value; if (!key) return;
  if (await askConfirm('Supprimer ce template', 'Retirer « ' + key + ' » des templates enregistrés ?')) {
    const sites = MCCS.ls.get('mccs.sites', {}); delete sites[key]; MCCS.ls.set('mccs.sites', sites);
    const patch = { sites };
    if (MCCS.ls.get('mccs.activeSite', '') === key) { MCCS.ls.set('mccs.activeSite', ''); patch.activeSite = ''; }
    MCCS.send({ t: 'sites' }, patch); renderSites();
  }
};
if ($('tplQuickSel')) $('tplQuickSel').onchange = async () => {
  const v = $('tplQuickSel').value;
  if (v === '__new__') {
    const ok = await promptSaveTemplate();
    if (!ok) renderSites();
    return;
  }
  if (v) await loadTemplate(v);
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
    const b = $('btnOutQuick'), lbl = b.querySelector('.lbl'), txt = OUT_UI.open ? 'Écran 2 ON' : 'Écran 2';
    b.style.display = isOp ? '' : 'none';
    if (lbl) lbl.textContent = txt; else b.textContent = txt;
    b.className = 'badge ' + (OUT_UI.open ? 'ok' : '');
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

/* ---------- Hub Partage Wi-Fi (Tablette & Écrans de la salle) ---------- */
const WIFI_UI = { enabled: false, ip: '127.0.0.1', ips: [], port: 8800, remoteCount: 0, remoteIps: [], urls: {}, error: '', tab: 'overlayTheme' };
const WIFI_DESC = {
  overlayTheme: '🎬 Écran Salle (Thème Église) : idéal sur une Smart TV, tablette ou 2ᵉ PC connecté au même Wi-Fi (lecture seule, sans fil).',
  overlayBlack: '📽 Écran Salle (Fond Noir) : projection directe pour vidéoprojecteur sans fil ou mélangeur ATEM (lecture seule).',
  retour: '🎤 Retour Scène (Pasteur & Louange) : paroles/versets en gros caractères + minuteur et messages privés de la régie.',
  programme: '📅 Programme HD : affiche en direct les jours, horaires et thème de la semaine sur un écran d\'accueil.',
  intercom: '💬 Intercom Équipe (WhatsApp Église) : chat privé 1-à-1 et groupes (Modérateur, Musiciens, Chantres, Sono). Comptes permanents, messages effacés au redémarrage.',
  chaire: '🎤 Tablette Chaire (Modérateur sur le podium) : chronomètre en grand + consignes de la régie sans bruit + réponses en 1 clic.',
  tablet: '📱 Tablette Assistant : permet à un membre sur le même Wi-Fi de proposer des versets/chants vers l\'Aperçu (jeton sécurisé).'
};

function renderWifiQrArea() {
  const activeUrl = (WIFI_UI.enabled && WIFI_UI.urls) ? (WIFI_UI.urls[WIFI_UI.tab] || '') : '';
  document.querySelectorAll('#wifiScreenTabs button[data-wt]').forEach(b => {
    const on = b.dataset.wt === WIFI_UI.tab;
    b.classList.toggle('on', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  if ($('wifiTargetDesc')) {
    $('wifiTargetDesc').textContent = WIFI_UI.enabled
      ? (WIFI_DESC[WIFI_UI.tab] || '')
      : 'Activez le partage Wi-Fi ci-dessus pour générer les QR Codes et adresses IP pour vos écrans de salle.';
  }
  if ($('wifiUrlCode')) $('wifiUrlCode').textContent = activeUrl || 'Partage Wi-Fi désactivé';
  if ($('wifiQrImg')) {
    if (activeUrl && window.MCCS_QR) {
      $('wifiQrImg').src = MCCS_QR.toDataURL(activeUrl, '#141A5E', '#FFFFFF');
      $('wifiQrImg').style.display = '';
    } else {
      $('wifiQrImg').style.display = 'none';
    }
  }
  if ($('btnWifiCopy')) $('btnWifiCopy').disabled = !activeUrl;
  if ($('btnWifiTest')) $('btnWifiTest').disabled = !activeUrl;
  if ($('btnWifiRotate')) $('btnWifiRotate').style.display = (WIFI_UI.enabled && WIFI_UI.tab === 'tablet') ? '' : 'none';
}

function applyWifiStatus(d, opts = {}) {
  if (!d) return;
  const prevEnabled = WIFI_UI.enabled;
  if ('enabled' in d) WIFI_UI.enabled = !!d.enabled;
  if (d.ip) WIFI_UI.ip = d.ip;
  if (Array.isArray(d.ips)) WIFI_UI.ips = d.ips;
  if (d.port) WIFI_UI.port = +d.port;
  if ('remoteCount' in d) WIFI_UI.remoteCount = +d.remoteCount || 0;
  if (Array.isArray(d.remoteIps)) WIFI_UI.remoteIps = d.remoteIps;
  if ('error' in d) WIFI_UI.error = d.error || '';
  if (!WIFI_UI.enabled) {
    WIFI_UI.urls = {};
  } else if (d.urls && typeof d.urls === 'object') {
    const savedTok = WIFI_UI.urls && WIFI_UI.urls.tablet;
    WIFI_UI.urls = Object.assign({}, d.urls);
    if (!WIFI_UI.urls.tablet && savedTok && opts.fromSse) WIFI_UI.urls.tablet = savedTok;
  }

  const isOp = SESSION.role === 'operator';
  if (opts.fromSse && isOp && WIFI_UI.enabled && (!WIFI_UI.urls.tablet || !prevEnabled)) {
    loadWifiShare();
  }

  if ($('btnWifiQuick')) {
    const b = $('btnWifiQuick'), lbl = b.querySelector('.lbl');
    const txt = WIFI_UI.enabled ? ('Wi-Fi' + (WIFI_UI.remoteCount > 0 ? ' (' + WIFI_UI.remoteCount + ')' : ' ON')) : 'Wi-Fi';
    b.style.display = isOp ? '' : 'none';
    if (lbl) lbl.textContent = txt; else b.textContent = txt;
    b.className = 'badge ' + (WIFI_UI.enabled ? 'ok' : '');
  }
  if ($('wifiInlineBadge')) {
    $('wifiInlineBadge').textContent = WIFI_UI.enabled ? ('ACTIF · ' + WIFI_UI.ip) : 'INACTIF';
    $('wifiInlineBadge').className = 'fix badge ' + (WIFI_UI.enabled ? 'ok' : '');
  }
  if ($('btnWifiToggleInline')) {
    $('btnWifiToggleInline').textContent = WIFI_UI.enabled ? '■ Couper le Wi-Fi' : '📡 Activer le partage Wi-Fi';
    $('btnWifiToggleInline').className = WIFI_UI.enabled ? 'stop' : 'pri';
  }
  if ($('wifiSummaryTxt')) {
    if (WIFI_UI.error) $('wifiSummaryTxt').textContent = '⚠ ' + WIFI_UI.error;
    else if (WIFI_UI.enabled) {
      $('wifiSummaryTxt').textContent = 'Réseau actif sur http://' + WIFI_UI.ip + ':' + WIFI_UI.port +
        ' · ' + WIFI_UI.remoteCount + ' écran(s) connecté(s). Ouvrez « QR Codes & Écrans… » pour projeter en salle.';
    } else {
      $('wifiSummaryTxt').textContent = 'Activez le partage Wi-Fi en 1 clic pour projeter sur vos TV/tablettes de salle ou piloter la Bible à distance sur le même réseau Wi-Fi.';
    }
  }
  if ($('wifiStateBadge')) {
    $('wifiStateBadge').textContent = WIFI_UI.enabled ? ('ACTIF · ' + WIFI_UI.ip + ':' + WIFI_UI.port) : 'INACTIF';
    $('wifiStateBadge').className = 'badge ' + (WIFI_UI.enabled ? 'ok' : '');
  }
  if ($('wifiClientsBadge')) {
    const cnt = WIFI_UI.remoteCount;
    $('wifiClientsBadge').textContent = cnt + ' écran' + (cnt > 1 ? 's connectés' : ' connecté');
    $('wifiClientsBadge').className = 'badge ' + (cnt > 0 ? 'ok' : '');
    $('wifiClientsBadge').title = WIFI_UI.remoteIps.length ? ('IP connectées : ' + WIFI_UI.remoteIps.join(', ')) : 'Aucun écran Wi-Fi connecté pour le moment';
  }
  if ($('btnWifiToggle')) {
    $('btnWifiToggle').textContent = WIFI_UI.enabled ? '■ Couper le partage Wi-Fi' : '📡 Activer le partage Wi-Fi';
    $('btnWifiToggle').className = 'fix ' + (WIFI_UI.enabled ? 'stop' : 'pri');
  }
  if ($('selWifiIp')) {
    const sel = $('selWifiIp');
    sel.innerHTML = '';
    const list = WIFI_UI.ips.length ? WIFI_UI.ips : [];
    if (!list.length) {
      const o = document.createElement('option');
      o.value = '';
      o.textContent = 'Aucune carte Wi-Fi / Ethernet détectée';
      sel.appendChild(o);
    } else {
      list.forEach(ip => {
        const o = document.createElement('option');
        o.value = ip;
        o.textContent = ip + ' (port ' + WIFI_UI.port + ')';
        sel.appendChild(o);
      });
      if (list.includes(WIFI_UI.ip)) sel.value = WIFI_UI.ip;
    }
  }
  if ($('wifiFirewallMsg')) {
    $('wifiFirewallMsg').textContent = WIFI_UI.error
      ? ('⚠ ' + WIFI_UI.error)
      : '💡 Branchez les téléphones, tablettes et écrans TV sur le même réseau Wi-Fi. Si Windows affiche une alerte pare-feu, autorisez le réseau privé.';
  }
  renderWifiQrArea();
}

async function loadWifiShare() {
  try {
    const r = await fetch('/api/wifi-share', { cache: 'no-store' });
    if (r.ok) applyWifiStatus(await r.json());
  } catch (e) {}
}

async function wifiAction(action, extra = {}) {
  if (SESSION.role !== 'operator') return;
  try {
    const r = await fetch('/api/wifi-share', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(Object.assign({ action }, extra))
    });
    const d = await r.json();
    applyWifiStatus(d);
    if (d.error) toast(d.error, true);
    else if (action === 'enable' || (action === 'toggle' && d.enabled)) toast('Partage Wi-Fi actif sur ' + d.ip + ':' + d.port);
    else if (action === 'disable' || (action === 'toggle' && !d.enabled)) toast('Partage Wi-Fi coupé.');
    else if (action === 'rotate') toast('Nouveau jeton tablette généré.');
  } catch (e) {
    toast('Partage Wi-Fi indisponible (serveur local requis).', true);
  }
}

function openWifiModal() {
  if (!$('wifiModal')) return;
  $('wifiModal').classList.add('on');
  loadWifiShare();
}
function closeWifiModal() {
  if ($('wifiModal')) $('wifiModal').classList.remove('on');
}

if ($('btnWifiQuick')) $('btnWifiQuick').onclick = openWifiModal;
if ($('btnOpenWifiHub')) $('btnOpenWifiHub').onclick = openWifiModal;
if ($('btnWifiClose')) $('btnWifiClose').onclick = closeWifiModal;
if ($('wifiModal')) $('wifiModal').onclick = e => { if (e.target === $('wifiModal')) closeWifiModal(); };
if ($('btnWifiToggle')) $('btnWifiToggle').onclick = () => wifiAction('toggle');
if ($('btnWifiToggleInline')) $('btnWifiToggleInline').onclick = () => wifiAction('toggle');
if ($('btnWifiRotate')) $('btnWifiRotate').onclick = () => wifiAction('rotate');
if ($('selWifiIp')) $('selWifiIp').onchange = () => { if ($('selWifiIp').value) wifiAction('set_ip', { ip: $('selWifiIp').value }); };
if ($('wifiScreenTabs')) $('wifiScreenTabs').onclick = e => {
  const b = e.target.closest('button[data-wt]');
  if (!b) return;
  WIFI_UI.tab = b.dataset.wt;
  renderWifiQrArea();
};
if ($('btnWifiCopy')) $('btnWifiCopy').onclick = async () => {
  const u = (WIFI_UI.enabled && WIFI_UI.urls) ? (WIFI_UI.urls[WIFI_UI.tab] || '') : '';
  if (!u) return;
  try { await navigator.clipboard.writeText(u); toast('Lien Wi-Fi copié : ' + u); }
  catch (e) { toast('Copiez le lien affiché sous le QR Code.'); }
};
if ($('btnWifiTest')) $('btnWifiTest').onclick = () => {
  const u = (WIFI_UI.enabled && WIFI_UI.urls) ? (WIFI_UI.urls[WIFI_UI.tab] || '') : '';
  if (u) window.open(u, '_blank');
};

/* ---------- Assistant OBS Studio ---------- */
function renderObsAdvice(d) {
  const box = $('obsAdviceBox');
  if (!box) return;
  box.innerHTML = '';
  if (!d || !d.exists) { box.style.display = 'none'; return; }

  const vids = d.detectedVideos || [];
  const auds = d.detectedAudio || [];
  const prim = d.primaryCollection;
  const props = d.proposals || [];
  if (!vids.length && !auds.length && !props.length) { box.style.display = 'none'; return; }

  const chips = document.createElement('div');
  chips.className = 'obs-chips';
  vids.forEach(v => {
    const sp = document.createElement('span');
    sp.className = 'badge ok';
    const isNdi = String(v.kind || '').toLowerCase().includes('ndi');
    sp.textContent = (isNdi ? '📡 ' : '🎥 ') + v.name;
    chips.appendChild(sp);
  });
  auds.forEach(a => {
    const sp = document.createElement('span');
    sp.className = 'badge';
    sp.textContent = '🎙 ' + a.name;
    chips.appendChild(sp);
  });
  if (prim) {
    const sp = document.createElement('span');
    const miss = (prim.missingOverlay || []).length;
    sp.className = 'badge ' + (miss ? 'warn' : 'ok');
    sp.textContent = miss
      ? ('⚠ « ' + prim.name + ' » : ' + miss + '/' + prim.scenes + ' scènes sans overlay')
      : ('✓ « ' + prim.name + ' » prête');
    chips.appendChild(sp);
  }
  box.appendChild(chips);

  props.forEach(pr => {
    const row = document.createElement('div');
    row.className = 'obs-prop';
    const info = document.createElement('div');
    info.className = 'obs-prop-info';
    const b = document.createElement('b'); b.textContent = pr.title || '';
    const sub = document.createElement('div'); sub.className = 'mut'; sub.textContent = pr.desc || '';
    info.appendChild(b); info.appendChild(sub);
    const btn = document.createElement('button');
    btn.className = 'sm pri fix';
    btn.textContent = pr.actionLabel || 'Appliquer';
    btn.onclick = () => installObsMode(pr.mode || 'both');
    row.appendChild(info); row.appendChild(btn);
    box.appendChild(row);
  });
  box.style.display = 'flex';
}

function maybeShowStartupObsBanner(d) {
  const ban = $('obsStartupBanner');
  if (!ban || !d || !d.exists) return;
  const prim = d.primaryCollection;
  const miss = prim && Array.isArray(prim.missingOverlay) ? prim.missingOverlay.length : 0;
  if (!miss || !(d.proposals || []).length) { ban.style.display = 'none'; return; }

  const sig = (prim.name || '') + '|' + miss + '|' + (d.detectedVideos || []).length;
  if (MCCS.ls.get('mccs.obsBannerDismissed', '') === sig) return;

  const cams = (d.detectedVideos || []).map(v => v.name).slice(0, 2);
  const camTxt = cams.length ? ' (sources détectées : ' + cams.join(', ') + ')' : '';
  ban.innerHTML = '';
  const txt = document.createElement('div');
  txt.className = 'obs-b-txt';
  txt.innerHTML = '<b>🎬 OBS détecté :</b> ' + miss + '/' + prim.scenes + ' scènes de « ' + E(prim.name) +
    ' » n\'ont pas encore Broadcast Pro' + E(camTxt) + '.';
  const btnGo = document.createElement('button');
  btnGo.className = 'sm pri fix';
  btnGo.textContent = '✨ Configurer avec mes caméras';
  btnGo.onclick = () => {
    showTab(4);
    const st3 = document.querySelector('#subtabs button[data-st="3"]');
    if (st3) st3.click();
    ban.style.display = 'none';
  };
  const btnNo = document.createElement('button');
  btnNo.className = 'sm fix';
  btnNo.textContent = 'Plus tard';
  btnNo.onclick = () => { MCCS.ls.set('mccs.obsBannerDismissed', sig); ban.style.display = 'none'; };
  ban.appendChild(txt); ban.appendChild(btnGo); ban.appendChild(btnNo);
  ban.style.display = 'flex';
}

async function runObsScan({ silentStartup = false } = {}) {
  try {
    const d = await (await fetch('/api/obs-scan', { cache: 'no-store' })).json();
    if (!d.exists) {
      if (!silentStartup) $('obsMsg').textContent = 'Dossier OBS introuvable (' + d.dir + ').';
      return d;
    }
    const vids = (d.detectedVideos || []).length;
    const auds = (d.detectedAudio || []).length;
    const baseCols = (d.collections || []).filter(c => !c.isMccsCopy);
    $('obsMsg').textContent = baseCols.length + ' collection(s) OBS trouvée(s), ' +
      vids + ' source(s) caméra/NDI, ' + auds + ' source(s) audio' +
      (d.obsRunning ? ' — ⚠ Fermez OBS avant d\'installer.' : ' — OBS fermé, prêt à installer.');
    renderObsAdvice(d);
    if (silentStartup) maybeShowStartupObsBanner(d);
    return d;
  } catch (e) {
    if (!silentStartup) $('obsMsg').textContent = 'Assistant OBS disponible avec le serveur local.';
    return null;
  }
}

async function installObsMode(mode = 'both') {
  try {
    const d = await (await fetch('/api/obs-install', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode })
    })).json();
    $('obsMsg').textContent = 'Installé dans OBS : ' + (d.installed || []).join(', ') +
      (d.obsRunning ? ' (redémarrez OBS > Collection de scènes).' : ' (ouvrez OBS > Collection de scènes).');
    if ($('obsStartupBanner')) $('obsStartupBanner').style.display = 'none';
    toast(d.obsRunning ? 'Scènes créées — redémarrez OBS > Collection de scènes.' : 'Scènes OBS prêtes !');
    await runObsScan({ silentStartup: false });
  } catch (e) {
    $('obsMsg').textContent = 'Erreur installation OBS : ' + e.message;
  }
}

$('btnObsScan').onclick = () => runObsScan({ silentStartup: false });
$('btnObsInstall').onclick = () => installObsMode('both');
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

