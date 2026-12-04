// dock/programme.js — Éditeur et diffusion du programme de la semaine
'use strict';

/* =====================================================================
   4. PROGRAMME LIVE
   ===================================================================== */
function refreshBrand() {
  const org = PG.orgLines && PG.orgLines[0] ? PG.orgLines[0].trim() : '';
  const custom = org && org.toUpperCase() !== 'VOTRE ÉGLISE';
  $('brandTitle').textContent = custom ? (org.toUpperCase() + ' — BROADCAST PRO') : 'BROADCAST PRO — RÉGIE CULTE';
  document.title = (custom ? org + ' — ' : '') + 'Broadcast Pro — Régie Culte';
}
const pushPG = () => { MCCS.ls.set('mccs.programme', PG); MCCS.send({ t: 'programme', data: PG }, { programme: PG }); syncAutoPresets(); renderPresets(); refreshBrand(); };
function bindPG(id, get, set) { const el = $(id); el.value = get(); el.oninput = () => { set(el.value); pushPG(); }; }
function renderDays() {
  const box = $('pgDays'); box.innerHTML = '';
  PG.days.forEach((d, i) => {
    const r = document.createElement('div'); r.className = 'dayrow';
    r.innerHTML = '<input data-f="day" placeholder="Jour" spellcheck="true" lang="fr"><input data-f="title" placeholder="Événement" spellcheck="true" lang="fr"><input data-f="time" placeholder="Horaire">' +
      '<div class="ctl"><button class="sm" data-a="up">↑</button><button class="sm" data-a="dn">↓</button><button class="sm stop" data-a="rm">✕</button></div>';
    r.querySelectorAll('input').forEach(inp => { inp.value = d[inp.dataset.f] || ''; inp.oninput = () => { d[inp.dataset.f] = inp.value; pushPG(); }; });
    r.querySelector('[data-a=up]').onclick = () => { if (i > 0) { [PG.days[i - 1], PG.days[i]] = [PG.days[i], PG.days[i - 1]]; pushPG(); renderDays(); } };
    r.querySelector('[data-a=dn]').onclick = () => { if (i < PG.days.length - 1) { [PG.days[i + 1], PG.days[i]] = [PG.days[i], PG.days[i + 1]]; pushPG(); renderDays(); } };
    r.querySelector('[data-a=rm]').onclick = () => { PG.days.splice(i, 1); pushPG(); renderDays(); };
    box.appendChild(r);
  });
}
$('pgAdd').onclick = () => { PG.days.push({ id: MCCS.uid(), day: 'JOUR', title: 'ÉVÉNEMENT', time: '' }); pushPG(); renderDays(); };
$('pgReset').onclick = async () => { if (await askConfirm('Réinitialiser le programme', 'Rétablir le programme d\'origine ?')) { PG = MCCS.clone(MCCS.DEFAULT_PROGRAMME); initPG(); pushPG(); } };
if ($('btnSpellPg')) $('btnSpellPg').onclick = () => {
  let n = 0;
  PG.orgLines = (PG.orgLines || []).map(x => { const r = MCCS.spellcheckFr(x); n += r.count; return r.text; });
  ['title', 'theme', 'address'].forEach(k => { const r = MCCS.spellcheckFr(PG[k]); n += r.count; PG[k] = r.text; });
  (PG.days || []).forEach(d => {
    ['day', 'title'].forEach(f => { const r = MCCS.spellcheckFr(d[f]); n += r.count; d[f] = r.text; });
  });
  initPG(); pushPG();
  toast(n ? (n + ' correction(s) appliquée(s) au programme.') : 'Orthographe du programme déjà propre.');
};
function initPG() {
  [0, 1, 2].forEach(i => bindPG('pgOrg' + i, () => PG.orgLines[i] || '', v => { PG.orgLines[i] = v; }));
  bindPG('pgTitle', () => PG.title, v => PG.title = v);
  bindPG('pgTheme', () => PG.theme, v => PG.theme = v);
  bindPG('pgAddress', () => PG.address, v => PG.address = v);
  if (!PG.design || typeof PG.design !== 'object') PG.design = MCCS.clone(MCCS.DEFAULT_PROGRAMME.design);
  const dg = PG.design;
  const syncColVis = () => { if ($('pgColsRow')) $('pgColsRow').style.display = dg.customColors ? 'flex' : 'none'; };
  const bindSel = (id, key) => { const el = $(id); if (!el) return; el.value = dg[key]; el.onchange = () => { dg[key] = el.value; pushPG(); }; };
  const bindRng = (id, key, unit) => {
    const el = $(id), sp = $(id + 'V'); if (!el) return;
    el.value = dg[key]; if (sp) sp.textContent = dg[key] + (unit || '');
    el.oninput = () => { dg[key] = +el.value; if (sp) sp.textContent = dg[key] + (unit || ''); pushPG(); };
  };
  const bindChk = (id, key, extra) => {
    const el = $(id); if (!el) return;
    el.checked = !!dg[key];
    el.onchange = () => { dg[key] = el.checked; if (extra) extra(); pushPG(); };
  };
  const bindCol = (id, key) => {
    const el = $(id); if (!el) return;
    el.value = dg[key] || '#141A5E';
    el.oninput = () => { dg[key] = el.value; pushPG(); };
  };
  if ($('pgFontCustom') && location.protocol.startsWith('http')) {
    fetch('/api/fonts', { cache: 'no-store' }).then(r => r.ok ? r.json() : []).then(list => {
      const og = $('pgFontCustom');
      if (!og || !Array.isArray(list)) return;
      og.innerHTML = '';
      list.forEach(f => {
        const o = document.createElement('option');
        o.value = 'custom:' + (f.family || '');
        o.textContent = f.family || 'Police';
        og.appendChild(o);
      });
      if ($('pgFont') && dg.font) $('pgFont').value = dg.font;
    }).catch(() => {});
  }
  bindSel('pgLayout', 'layout');
  bindSel('pgFont', 'font');
  bindRng('pgTitleSize', 'titleSize', ' px');
  bindRng('pgThemeSize', 'themeSize', ' px');
  bindRng('pgCardScale', 'cardScale', ' %');
  bindRng('pgVeilOp', 'veilOpacity', ' %');
  bindChk('pgShowIcons', 'showIcons');
  bindChk('pgShowLogos', 'showLogos');
  bindChk('pgShowTheme', 'showTheme');
  bindChk('pgShowAddr', 'showAddress');
  bindChk('pgCustomCols', 'customColors', syncColVis);
  bindCol('pgColBg', 'bgColor');
  bindCol('pgColCard', 'cardColor');
  bindCol('pgColAcc', 'accentColor');
  syncColVis();
  renderDays();
  refreshBrand();
}
$('pgPng').onclick = async () => {
  $('pgMsg').textContent = 'Génération du PNG…';
  const progUrl = location.origin + '/programme.html';
  try {
    const fr = document.querySelector('#progFrame iframe').contentWindow;
    const blob = await fr.exportProgrammeBlob();
    const url = URL.createObjectURL(blob), a = document.createElement('a');
    const slug = (PG.orgLines && PG.orgLines[0] ? PG.orgLines[0] : 'eglise').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    a.href = url; a.download = 'programme-de-la-semaine-' + (slug || 'eglise') + '.png'; document.body.appendChild(a); a.click(); a.remove();
    let copied = false;
    try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]); copied = true; } catch (e) {}
    $('pgMsg').textContent = 'PNG 1920×1080 généré' + (copied ? ' (copié aussi dans le presse-papiers)' : '') + '. Si OBS ne propose pas de téléchargement, ouvrez ' + progUrl + ' dans votre navigateur (bouton « Exporter en PNG »).';
  } catch (e) { $('pgMsg').textContent = 'Export impossible ici (' + e.message + '). Ouvrez ' + progUrl + ' dans votre navigateur et utilisez « Exporter en PNG ».'; }
};

