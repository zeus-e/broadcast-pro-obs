// dock/media-layers.js — Médiathèque locale, visuels et éditeur multi-calques 16:9
'use strict';

/* =====================================================================
   6. MÉDIATHÈQUE (AFFICHE MCCS)
   ===================================================================== */
const Med = { items: [], kind: '', sel: '' };
const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(1) + ' Mo' : Math.round(b / 1024) + ' Ko';

async function loadMediaList() {
  try {
    const r = await fetch('/api/media', { cache: 'no-store' });
    if (!r.ok) return;
    const d = await r.json();
    applyMediaData(d);
  } catch (e) { $('medInfo').textContent = 'Serveur requis pour la médiathèque.'; }
}
function applyMediaData(d) {
  $('medDir').value = d.dir || '(aucun dossier choisi)';
  Med.items = d.items || [];
  const folders = [...new Set(Med.items.map(x => x.folder).filter(Boolean))].sort();
  const curSub = $('medSub').value;
  $('medSub').innerHTML = '<option value="">Tous dossiers (' + Med.items.length + ')</option><option value=".">Racine</option>' +
    folders.map(f => '<option value="' + E(f) + '">' + E(f) + '</option>').join('');
  if ([...$('medSub').options].some(o => o.value === curSub)) $('medSub').value = curSub;
  renderMediaGrid();
}
function buildMediaPayload(m) {
  return {
    kind: 'media', mediaKind: m.kind, rel: m.rel, name: m.name,
    loop: $('medLoop').checked, sound: $('medSound').checked,
    transparent: $('medTrans').checked, fit: $('medCover').checked ? 'cover' : 'contain'
  };
}
function renderMediaGrid() {
  const q = norm($('medSearch').value), sub = $('medSub').value, box = $('medGrid');
  const list = Med.items.filter(x => (!Med.kind || x.kind === Med.kind) &&
    (!sub || (sub === '.' ? !x.folder : x.folder === sub)) &&
    (!q || norm(x.rel).includes(q)));
  box.innerHTML = '';
  if (!list.length) { box.innerHTML = '<div class="mut" style="grid-column:1/-1">Aucun média trouvé.</div>'; return; }
  list.forEach(m => {
    const d = document.createElement('div'); d.className = 'vis' + (Med.sel === m.rel ? ' sel' : '');
    const url = '/media/' + m.rel.split('/').map(encodeURIComponent).join('/');
    if (m.kind === 'video') d.innerHTML = '<div class="vthumb">🎬 MP4<span>' + E(fmtSize(m.size)) + '</span></div><div class="cap"></div>';
    else d.innerHTML = '<img loading="lazy" alt=""><div class="cap"></div><button class="addlay" title="Superposer et placer librement sur la scène">＋ Calque</button>';
    if (m.kind !== 'video') d.querySelector('img').src = url;
    d.querySelector('.cap').textContent = m.name; d.title = m.rel + ' (' + fmtSize(m.size) + ')';
    d.onclick = ev => {
      if (ev.target.classList.contains('addlay')) {
        ev.stopPropagation();
        addLayerFromMedia(m);
        return;
      }
      Med.sel = m.rel;
      box.querySelectorAll('.vis').forEach(x => x.classList.remove('sel')); d.classList.add('sel');
      setPreview(buildMediaPayload(m));
    };
    box.appendChild(d);
  });
}
$('medKind').querySelectorAll('button').forEach(b => b.onclick = () => {
  Med.kind = b.dataset.k;
  $('medKind').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
  renderMediaGrid();
});
$('medSearch').addEventListener('input', debounce(renderMediaGrid, 150));
$('medSub').onchange = renderMediaGrid;
$('btnMedRefresh').onclick = loadMediaList;
$('btnMedStop').onclick = clearMedia;
$('btnMedPick').onclick = async () => {
  try {
    const r = await fetch('/api/pick-folder', { method: 'POST' });
    const d = await r.json();
    if (d.ok) applyMediaData(d);
  } catch (e) {}
};
['medLoop', 'medSound', 'medTrans', 'medCover'].forEach(id => $(id).onchange = () => {
  if (preview && preview.kind === 'media') {
    const m = Med.items.find(x => x.rel === preview.rel);
    if (m) setPreview(buildMediaPayload(m));
  }
});

/* ---------- Multi-calques libres GIF / Images sur scène ---------- */
const Layers = { list: [], sel: null, tok: 0 };
const LAYER_SLOTS = [[3, 66], [76, 4], [3, 4], [76, 66], [39, 10]];

async function resolveLayerUrl(item) {
  if (!item) return '';
  if (item.srcType === 'media' && item.rel) return '/media/' + item.rel.split('/').map(encodeURIComponent).join('/');
  if (item.srcType === 'visuel' && item.vis) return (await MCCS.visuelURL(item.vis)) || '';
  return '';
}
const pushLayersLive = debounce(() => {
  MCCS.ls.set('mccs.layers', Layers.list);
  MCCS.send({ t: 'layers', payload: Layers.list });
}, 70);
function saveLayers() {
  MCCS.ls.set('mccs.layers', Layers.list);
  MCCS.send({ t: 'layers', payload: Layers.list }, { layers: Layers.list });
}
function loadLayers() {
  const arr = MCCS.ls.get('mccs.layers', []);
  Layers.list = Array.isArray(arr) ? arr : [];
  if (Layers.sel && !Layers.list.find(x => x.id === Layers.sel)) Layers.sel = null;
  if (!Layers.sel && Layers.list.length) Layers.sel = Layers.list[0].id;
  syncCornerWarn(); drawLayerStage(); renderLayerList(); updateLayerProps();
}
function addLayerItem(partial) {
  const pos = LAYER_SLOTS[Layers.list.length % LAYER_SLOTS.length];
  const item = Object.assign({ id: 'lay_' + MCCS.uid(), x: pos[0], y: pos[1], w: 20, opacity: 100, visible: true }, partial);
  Layers.list.push(item);
  Layers.sel = item.id;
  saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
  toast('Calque ajouté : ' + item.name);
}
function addLayerFromMedia(m) {
  addLayerItem({ name: m.name, srcType: 'media', rel: m.rel });
}
async function addLayerFromVisuel(v) {
  addLayerItem({ name: v.label, srcType: 'visuel', vis: { id: v.id, file: v.file || null, customFile: v.customFile || null }, behind: false });
  const added = Layers.list[Layers.list.length - 1];
  if (added && !/\.gif$/i.test(v.file || v.customFile || v.label || '')) await trimTransparentLayer(added);
}
function syncCornerWarn() {
  const bar = $('cornerWarnBar'), txt = $('cornerWarnTxt'); if (!bar) return;
  const c = MCCS.ls.get('mccs.corner', null);
  bar.style.display = c ? 'flex' : 'none';
  if (c && txt) txt.textContent = 'Logo coin fixe actif : ' + (c.label || c.id || 'Logo');
}
async function drawBibZoneOnStage() {
  const bz = $('layerBibZone'), bgEl = $('layerStageBibBg'); if (!bz) return;
  if (bgEl) {
    const u = ST.verseBg ? await MCCS.visuelURL(ST.verseBg) : '';
    if (u) { bgEl.src = u; bgEl.style.display = 'block'; } else { bgEl.style.display = 'none'; bgEl.removeAttribute('src'); }
  }
  const vL = Math.max(20, Math.min(1600, Number(ST.verseLeft != null ? ST.verseLeft : 80)));
  const vR = Math.max(10, Math.min(1600, Number(ST.verseRight != null ? ST.verseRight : 80)));
  const vY = Math.max(10, Math.min(800, Number(ST.verseY != null ? ST.verseY : 64)));
  const vTop = Number(ST.verseTopPx || 0), vMaxH = Math.max(90, Math.min(650, Number(ST.verseMaxH || 560)));
  bz.style.left = (vL / 1920 * 100).toFixed(2) + '%';
  bz.style.right = (vR / 1920 * 100).toFixed(2) + '%';
  bz.style.height = (Math.min(50, vMaxH / 1080 * 100)).toFixed(2) + '%';
  if (vTop > 0) { bz.style.top = (vTop / 1080 * 100).toFixed(2) + '%'; bz.style.bottom = 'auto'; }
  else if (ST.overlayPos === 'top') { bz.style.top = (vY / 1080 * 100).toFixed(2) + '%'; bz.style.bottom = 'auto'; }
  else { bz.style.bottom = (vY / 1080 * 100).toFixed(2) + '%'; bz.style.top = 'auto'; }
}
const bzEl = $('layerBibZone');
if (bzEl) bzEl.onpointerdown = ev => {
  const isL = ev.target.classList.contains('bz-l'), isR = ev.target.classList.contains('bz-r'), isB = ev.target.classList.contains('bz-b');
  ev.preventDefault(); ev.stopPropagation();
  const stg = $('layerStage').getBoundingClientRect();
  const sx = ev.clientX, sy = ev.clientY;
  const oL = Number(ST.verseLeft != null ? ST.verseLeft : 80);
  const oR = Number(ST.verseRight != null ? ST.verseRight : 80);
  const oMaxH = Number(ST.verseMaxH || 240);
  const oTop = Number(ST.verseTopPx || 0) > 0
    ? Number(ST.verseTopPx)
    : (ST.overlayPos === 'top' ? Number(ST.verseY || 64) : Math.max(20, 1080 - Number(ST.verseY || 64) - Math.min(480, oMaxH)));
  if (bzEl.setPointerCapture) { try { bzEl.setPointerCapture(ev.pointerId); } catch (e) {} }
  const onMove = mv => {
    const dxPx = ((mv.clientX - sx) / stg.width) * 1920;
    const dyPx = ((mv.clientY - sy) / stg.height) * 1080;
    if (isL) {
      ST.verseLeft = Math.round(Math.max(20, Math.min(1600 - oR, oL + dxPx)) / 10) * 10;
    } else if (isR) {
      ST.verseRight = Math.round(Math.max(10, Math.min(1600 - oL, oR - dxPx)) / 10) * 10;
    } else if (isB) {
      ST.verseTopPx = Math.round(oTop);
      ST.verseMaxH = Math.round(Math.max(90, Math.min(650, oMaxH + dyPx)) / 10) * 10;
    } else {
      const wSpan = 1920 - oL - oR;
      const nL = Math.round(Math.max(20, Math.min(1920 - 20 - wSpan, oL + dxPx)) / 10) * 10;
      ST.verseLeft = nL;
      ST.verseRight = Math.max(10, 1920 - nL - wSpan);
      ST.verseTopPx = Math.round(Math.max(10, Math.min(960, oTop + dyPx)) / 10) * 10;
      ST.verseMaxH = Math.round(Math.min(650, Math.max(90, oMaxH)));
    }
    drawBibZoneOnStage();
    $('vLeft').value = ST.verseLeft; $('vLeftV').textContent = ST.verseLeft;
    $('vRight').value = ST.verseRight; $('vRightV').textContent = ST.verseRight;
    $('vTopPx').value = ST.verseTopPx || 0; $('vTopPxV').textContent = ST.verseTopPx || 0;
    $('vMaxH').value = ST.verseMaxH || 560; $('vMaxHV').textContent = ST.verseMaxH || 560;
  };
  const onUp = () => {
    bzEl.removeEventListener('pointermove', onMove);
    bzEl.removeEventListener('pointerup', onUp);
    bzEl.removeEventListener('pointercancel', onUp);
    saveStyle();
  };
  bzEl.addEventListener('pointermove', onMove);
  bzEl.addEventListener('pointerup', onUp);
  bzEl.addEventListener('pointercancel', onUp);
};
function bindStageDrag(el, item) {
  el.onpointerdown = ev => {
    const isRes = ev.target.classList.contains('lres');
    ev.preventDefault(); ev.stopPropagation();
    Layers.sel = item.id;
    $('layerStage').querySelectorAll('.lbox').forEach(b => b.classList.toggle('sel', b.dataset.lid === item.id));
    renderLayerList(); updateLayerProps();
    const stg = $('layerStage').getBoundingClientRect();
    const sx = ev.clientX, sy = ev.clientY, ox = item.x, oy = item.y, ow = item.w;
    if (el.setPointerCapture) { try { el.setPointerCapture(ev.pointerId); } catch (e) {} }
    const onMove = mv => {
      const dx = ((mv.clientX - sx) / stg.width) * 100;
      const dy = ((mv.clientY - sy) / stg.height) * 100;
      if (isRes) {
        item.w = Math.round(Math.max(3, Math.min(140, ow + dx)));
        el.style.width = item.w + '%';
      } else {
        item.x = Math.round(Math.max(-40, Math.min(105, ox + dx)));
        item.y = Math.round(Math.max(-40, Math.min(105, oy + dy)));
        el.style.left = item.x + '%';
        el.style.top = item.y + '%';
      }
      updateLayerProps(); pushLayersLive();
    };
    const onUp = () => {
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerup', onUp);
      el.removeEventListener('pointercancel', onUp);
      saveLayers();
    };
    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerup', onUp);
    el.addEventListener('pointercancel', onUp);
  };
}
async function drawLayerStage() {
  const stg = $('layerStage'), tok = ++Layers.tok;
  if (!stg) return;
  $('layCount').textContent = String(Layers.list.length);
  drawBibZoneOnStage();
  const resolved = await Promise.all(Layers.list.map(async it => ({ it, url: it.visible === false ? '' : await resolveLayerUrl(it) })));
  if (tok !== Layers.tok) return;
  stg.querySelectorAll('.lbox').forEach(b => b.remove());
  resolved.forEach(({ it, url }, idx) => {
    if (!url) return;
    const box = document.createElement('div');
    box.className = 'lbox' + (it.id === Layers.sel ? ' sel' : '');
    box.dataset.lid = it.id;
    box.style.left = it.x + '%'; box.style.top = it.y + '%'; box.style.width = it.w + '%';
    box.style.opacity = String((it.opacity != null ? it.opacity : 100) / 100);
    box.style.zIndex = String(it.id === Layers.sel ? 40 : idx + 2);
    box.innerHTML = '<img alt=""><div class="lres" title="Redimensionner"></div>';
    box.querySelector('img').src = url;
    bindStageDrag(box, it);
    stg.appendChild(box);
  });
}
function updateLayerProps() {
  const p = $('layerProps'), cur = Layers.list.find(x => x.id === Layers.sel);
  if (!cur) { p.style.display = 'none'; return; }
  p.style.display = '';
  $('laySelName').textContent = cur.name || 'Calque';
  $('btnLayZPos').textContent = cur.behind === false ? '🔼 Sur texte' : '🔽 Sous texte';
  $('layX').value = cur.x; $('layXV').textContent = cur.x;
  $('layY').value = cur.y; $('layYV').textContent = cur.y;
  $('layW').value = cur.w; $('layWV').textContent = cur.w;
  const op = cur.opacity != null ? cur.opacity : 100;
  $('layOp').value = op; $('layOpV').textContent = op;
}
async function trimTransparentLayer(cur) {
  const url = await resolveLayerUrl(cur); if (!url) return false;
  return new Promise(res => {
    const img = new Image(); img.crossOrigin = 'anonymous';
    img.onload = async () => {
      try {
        const w = img.naturalWidth, h = img.naturalHeight;
        const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
        const cx = cv.getContext('2d'); cx.drawImage(img, 0, 0);
        const d = cx.getImageData(0, 0, w, h).data;
        let x0 = w, y0 = h, x1 = -1, y1 = -1;
        for (let y = 0; y < h; y++) {
          for (let x = 0; x < w; x++) {
            if (d[(y * w + x) * 4 + 3] > 15) {
              if (x < x0) x0 = x; if (x > x1) x1 = x;
              if (y < y0) y0 = y; if (y > y1) y1 = y;
            }
          }
        }
        if (x1 <= x0 || y1 <= y0 || (x0 < 6 && y0 < 6 && x1 > w - 6 && y1 > h - 6)) { res(false); return; }
        const nw = x1 - x0 + 1, nh = y1 - y0 + 1;
        const c2 = document.createElement('canvas'); c2.width = nw; c2.height = nh;
        c2.getContext('2d').drawImage(img, x0, y0, nw, nh, 0, 0, nw, nh);
        const blob = await new Promise(r => c2.toBlob(r, 'image/png'));
        let visObj = null;
        if (location.protocol.startsWith('http')) {
          const resp = await fetch('/api/visuel', { method: 'POST', headers: { 'X-Filename': encodeURIComponent((cur.name || 'calque') + '_trim.png') }, body: blob });
          const jd = await resp.json();
          if (resp.ok && jd.item) visObj = { id: jd.item.id, file: null, customFile: jd.item.customFile };
        }
        if (!visObj) {
          const vid = 'v_' + MCCS.uid();
          await MCCS.idb.put('visuels', vid, { label: (cur.name || 'Calque') + ' (recadré)', blob });
          visObj = { id: vid, file: null, customFile: null };
        }
        cur.x = Math.max(0, Math.min(90, Math.round((x0 / w) * 100)));
        cur.y = Math.max(0, Math.min(90, Math.round((y0 / h) * 100)));
        cur.w = Math.max(12, Math.min(100, Math.round((nw / w) * 100)));
        cur.srcType = 'visuel'; cur.vis = visObj; delete cur.rel;
        await loadVisuels(); saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
        res(true);
      } catch (e) { res(false); }
    };
    img.onerror = () => res(false);
    img.src = url;
  });
}
async function renderLayerList() {
  const box = $('layerList'); if (!box) return;
  $('layCount').textContent = String(Layers.list.length);
  box.innerHTML = '';
  if (!Layers.list.length) {
    box.innerHTML = '<div class="it mut">Aucun calque actif. Cliquez « ＋ Calque » sur n\'importe quel GIF ou image ci-dessous.</div>';
    return;
  }
  for (let i = 0; i < Layers.list.length; i++) {
    const it = Layers.list[i], url = await resolveLayerUrl(it);
    const d = document.createElement('div');
    d.className = 'it' + (it.id === Layers.sel ? ' sel' : '');
    d.innerHTML = '<img alt=""><span class="t"></span>' +
      '<button class="sm" data-la="vis" title="Afficher/Masquer">' + (it.visible !== false ? '👁' : '🚫') + '</button>' +
      '<button class="sm" data-la="up" title="Avant-plan">↑</button>' +
      '<button class="sm" data-la="dn" title="Arrière-plan">↓</button>' +
      '<button class="sm stop" data-la="rm" title="Retirer">✕</button>';
    if (url) d.querySelector('img').src = url;
    d.querySelector('.t').textContent = (it.name || 'Calque') + ' (' + (it.behind === false ? 'sur' : 'sous') + ' · ' + it.x + '%, ' + it.y + '%)';
    d.onclick = ev => {
      const b = ev.target.closest('button');
      if (b) {
        ev.stopPropagation();
        const a = b.dataset.la;
        if (a === 'vis') it.visible = (it.visible === false);
        else if (a === 'up' && i < Layers.list.length - 1) [Layers.list[i], Layers.list[i + 1]] = [Layers.list[i + 1], Layers.list[i]];
        else if (a === 'dn' && i > 0) [Layers.list[i], Layers.list[i - 1]] = [Layers.list[i - 1], Layers.list[i]];
        else if (a === 'rm') { Layers.list.splice(i, 1); if (Layers.sel === it.id) Layers.sel = Layers.list[0] ? Layers.list[0].id : null; }
        saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
        return;
      }
      Layers.sel = it.id; drawLayerStage(); renderLayerList(); updateLayerProps();
    };
    box.appendChild(d);
  }
}
const bindLaySlider = (id, key, lbl) => {
  $(id).oninput = () => {
    const cur = Layers.list.find(x => x.id === Layers.sel); if (!cur) return;
    cur[key] = +$(id).value; $(lbl).textContent = cur[key];
    const b = $('layerStage').querySelector('.lbox[data-lid="' + cur.id + '"]');
    if (b) {
      if (key === 'x') b.style.left = cur.x + '%';
      else if (key === 'y') b.style.top = cur.y + '%';
      else if (key === 'w') b.style.width = cur.w + '%';
      else if (key === 'opacity') b.style.opacity = String(cur.opacity / 100);
    }
    pushLayersLive();
  };
  $(id).onchange = () => { saveLayers(); renderLayerList(); };
};
bindLaySlider('layX', 'x', 'layXV');
bindLaySlider('layY', 'y', 'layYV');
bindLaySlider('layW', 'w', 'layWV');
bindLaySlider('layOp', 'opacity', 'layOpV');
$('layerProps').querySelectorAll('[data-lpos]').forEach(b => b.onclick = () => {
  const cur = Layers.list.find(x => x.id === Layers.sel); if (!cur) return;
  const p = b.dataset.lpos, m = 3, rx = Math.max(0, 97 - cur.w), by = Math.max(0, 88 - Math.round(cur.w * 0.56));
  if (p === 'tl') { cur.x = m; cur.y = m; }
  else if (p === 'tr') { cur.x = rx; cur.y = m; }
  else if (p === 'bl') { cur.x = m; cur.y = by; }
  else if (p === 'br') { cur.x = rx; cur.y = by; }
  else if (p === 'full') { cur.x = 0; cur.y = 0; cur.w = 100; }
  else { cur.x = Math.max(0, Math.round((100 - cur.w) / 2)); cur.y = 35; }
  saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
});
$('btnLayZPos').onclick = () => {
  const cur = Layers.list.find(x => x.id === Layers.sel); if (!cur) return;
  cur.behind = (cur.behind === false);
  saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
};
$('btnLayTrim').onclick = async () => {
  const cur = Layers.list.find(x => x.id === Layers.sel); if (!cur) return;
  if (await trimTransparentLayer(cur)) toast('Bords transparents recadrés : vous pouvez maintenant le déplacer/redimensionner librement !');
  else toast('Aucun bord vide à recadrer.');
};
$('btnLayFitBible').onclick = () => {
  const cur = Layers.list.find(x => x.id === Layers.sel); if (!cur) return;
  const boxEl = $('layerStage').querySelector('.lbox[data-lid="' + cur.id + '"] img');
  const stg = $('layerStage').getBoundingClientRect();
  let hPx = Math.round(cur.w * 10.8 * 0.35);
  if (boxEl && stg.height > 0) hPx = Math.round((boxEl.getBoundingClientRect().height / stg.height) * 1080);
  ST.verseLeft = Math.round(Math.max(20, cur.x / 100 * 1920 + 24));
  ST.verseRight = Math.round(Math.max(10, 1920 - ((cur.x + cur.w) / 100 * 1920) + 24));
  ST.verseTopPx = Math.round(Math.max(10, cur.y / 100 * 1080 + 14));
  ST.verseMaxH = Math.round(Math.max(90, hPx - 24));
  ST.verseFont = Math.min(Number(ST.verseFont || 44), 28);
  ST.verseGradient = false;
  saveStyle(); initStyleUI(); drawBibZoneOnStage();
  toast('Bible calée à l\'intérieur de « ' + (cur.name || 'calque') + ' ».');
};
$('btnBibReset').onclick = () => {
  Object.assign(ST, { verseBg: null, verseBgAlways: false, verseLeft: 80, verseRight: 80, verseY: 64, verseTopPx: 0, verseMaxH: 560, verseRefPad: 0, verseAlign: 'left', verseGradient: true, overlayPos: 'bottom' });
  saveStyle(); initStyleUI(); drawBibZoneOnStage(); toast('Position Bible réinitialisée.');
};
$('btnLayImport').onclick = () => $('fileLayImport').click();
$('fileLayImport').onchange = async e => {
  const files = [...e.target.files]; e.target.value = '';
  for (const f of files) {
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
    addLayerItem({ name: item.label, srcType: 'visuel', vis: { id: item.id, file: null, customFile: item.customFile || null }, behind: false });
    const added = Layers.list[Layers.list.length - 1];
    if (added && !/\.gif$/i.test(f.name)) await trimTransparentLayer(added);
  }
};
$('btnLayShowAll').onclick = () => { Layers.list.forEach(x => x.visible = true); saveLayers(); drawLayerStage(); renderLayerList(); };
$('btnLayHideAll').onclick = () => { Layers.list.forEach(x => x.visible = false); saveLayers(); drawLayerStage(); renderLayerList(); };
$('btnLayClear').onclick = async () => {
  if (!Layers.list.length) return;
  if (await askConfirm('Vider les calques libres', 'Retirer tous les GIF/images libres de la scène ?')) {
    Layers.list = []; Layers.sel = null; saveLayers(); drawLayerStage(); renderLayerList(); updateLayerProps();
  }
};

