// dock/bible.js — Bibles, navigateur BibleShow (66 livres) et recherche
'use strict';

/* =====================================================================
   1. PAROLE (BIBLE)
   ===================================================================== */
const B = { list: [], data: {}, fts: null, ftsFor: null, ftsGen: 0 };
const P = { id: 0, ch: 0, a: 0, b: 0 };
const bibleMeta = code => B.list.find(x => x.code === code);

function renderRecentVerses() {
  const arr = MCCS.ls.get('mccs.recentVerses', []);
  const box = $('recentBox'), list = $('recentList');
  if (!Array.isArray(arr) || !arr.length) { box.style.display = 'none'; return; }
  box.style.display = '';
  list.innerHTML = '';
  arr.forEach(r => {
    const c = document.createElement('span'); c.className = 'chip';
    c.textContent = r.ref || 'Verset';
    c.onclick = () => {
      if (r.id && r.ch) openPassage(r.id, r.ch, r.a, r.b);
      else if (r.payload) setPreview(MCCS.clone(r.payload));
    };
    list.appendChild(c);
  });
}
function loadRecentVerses() { renderRecentVerses(); }
function recordRecentVerse(v) {
  if (!v || !v.ref) return;
  let arr = MCCS.ls.get('mccs.recentVerses', []);
  if (!Array.isArray(arr)) arr = [];
  arr = arr.filter(x => x.ref !== v.ref);
  arr.unshift({ ref: v.ref, id: P.id, ch: P.ch, a: P.a, b: P.b, payload: MCCS.clone(v) });
  arr = arr.slice(0, 15);
  MCCS.ls.set('mccs.recentVerses', arr);
  MCCS.send({ t: 'recentVerses' }, { recentVerses: arr });
  renderRecentVerses();
}

async function initBibles() {
  let list = [];
  try { const r = await fetch('bibles/index.json', { cache: 'no-store' }); if (r.ok) list = await r.json(); } catch (e) {}
  try {
    (await MCCS.idb.all('bibles')).forEach(({ key, value }) => {
      if (!list.find(x => x.code === key)) list.push({ code: key, abbr: value.abbr, name: value.name, language: value.language, lang: value.lang, file: null });
    });
  } catch (e) {}
  B.list = list;
  const opt = b => '<option value="' + E(b.code) + '">' + E(b.code + ' - ' + (b.language || b.name)) + '</option>';
  $('selV1').innerHTML = list.map(opt).join('');
  $('selV2').innerHTML = list.map(opt).join('');
  $('noBible').style.display = list.length ? 'none' : 'block';
  if (list.length) {
    if (!bibleMeta(S.bibleV1)) S.bibleV1 = list[0].code;
    if (!bibleMeta(S.bibleV2)) S.bibleV2 = (list[1] || list[0]).code;
    $('selV1').value = S.bibleV1; $('selV2').value = S.bibleV2;
  }
  $('chkDual').checked = !!S.dual; $('rowV2').style.display = S.dual ? '' : 'none';
  $('bibNav').style.display = list.length ? '' : 'none';
  renderBibVersions();
  if (list.length) {
    await getBible(S.bibleV1);
    renderBooksGrid();
    await setBibView(Nav.view || 'books');
  }
}
async function getBible(code) {
  if (B.data[code] !== undefined) return B.data[code];
  const m = bibleMeta(code); let d = null;
  if (m && m.file) { try { const r = await fetch('bibles/' + m.file); if (r.ok) d = await r.json(); } catch (e) {} }
  if (!d) { try { d = await MCCS.idb.get('bibles', code); } catch (e) {} }
  return (B.data[code] = d || null);
}
const maxVerse = (bible, id, ch) => bible && bible.verses[id] && bible.verses[id][ch] ? Math.max(...Object.keys(bible.verses[id][ch]).map(Number)) : 0;
const maxChapter = (bible, id) => bible && bible.verses[id] ? Math.max(...Object.keys(bible.verses[id]).map(Number)) : 0;

/* Navigateur biblique style BibleShow (Livres -> Chapitres -> Versets -> Texte) */
const BOOK_ABBR = [
  'Gn','Ex','Lv','Nb','Dt','Jos','Jg','Rt','1S','2S','1R','2R','1Ch','2Ch','Esd','Né','Est',
  'Jb','Ps','Pr','Ec','Ct','Es','Jr','Lm','Éz','Dn','Os','Jl','Am','Ab','Jon','Mi','Na','Ha','So','Ag','Za','Ml',
  'Mt','Mc','Lc','Jn','Ac','Rm','1Co','2Co','Ga','Ép','Ph','Col','1Th','2Th','1Tm','2Tm','Tt','Phm','Hé',
  'Jc','1P','2P','1Jn','2Jn','3Jn','Jd','Ap'
];
const bookCat = id => id <= 5 ? 'pent' : (id <= 17 || id === 44) ? 'hist' : id <= 22 ? 'poet'
  : (id <= 27 || id === 66) ? 'majp' : id <= 39 ? 'minp' : id <= 43 ? 'evan' : id <= 58 ? 'paul' : 'gene';
const Nav = { view: 'books', book: 0, ch: 0 };

function activeLang() {
  const m = bibleMeta(S.bibleV1);
  return (m && m.lang) || 'fr';
}
function activeAbbr() {
  const m = bibleMeta(S.bibleV1);
  return (m && (m.abbr || m.code)) || S.bibleV1 || '';
}
function renderBibVersions() {
  const bar = $('bibVerBar'); if (!bar) return;
  bar.innerHTML = '';
  B.list.forEach(b => {
    const btn = document.createElement('button');
    btn.className = 'sm' + (b.code === S.bibleV1 ? ' on' : '');
    btn.textContent = b.abbr || b.code;
    btn.title = b.name || b.code;
    btn.onclick = () => switchV1(b.code);
    bar.appendChild(btn);
  });
}
async function switchV1(code) {
  if (!code || code === S.bibleV1) return;
  S.bibleV1 = code; $('selV1').value = code; saveS(); B.ftsFor = null;
  renderBibVersions();
  await getBible(S.bibleV1);
  renderBooksGrid();
  if (P.id && Nav.view === 'text') await openPassage(P.id, P.ch, P.a, P.b);
  else await setBibView(Nav.view);
}
function renderBooksGrid() {
  const lang = activeLang(), at = $('bibGridAT'), nt = $('bibGridNT');
  at.innerHTML = ''; nt.innerHTML = '';
  for (let id = 1; id <= 66; id++) {
    const btn = document.createElement('button');
    btn.className = 'bk bk-' + bookCat(id) + (id === Nav.book ? ' sel' : '');
    btn.textContent = BOOK_ABBR[id - 1];
    btn.title = BibleRef.bookName(id, lang) + (lang !== 'fr' ? ' (' + BibleRef.bookName(id, 'fr') + ')' : '');
    btn.onclick = async () => { Nav.book = id; Nav.ch = 0; renderBooksGrid(); await setBibView('chapters'); };
    (id <= 39 ? at : nt).appendChild(btn);
  }
}
async function renderChaptersGrid() {
  const grid = $('bibChapsGrid'); grid.innerHTML = '';
  if (!Nav.book) return;
  const b1 = await getBible(S.bibleV1), mc = maxChapter(b1, Nav.book) || (BOOKS[Nav.book - 1] && BOOKS[Nav.book - 1].chapters) || 1;
  for (let c = 1; c <= mc; c++) {
    const btn = document.createElement('button');
    btn.className = 'numbtn' + (Nav.book === P.id && c === Nav.ch ? ' sel' : '');
    btn.textContent = c;
    btn.onclick = async () => { Nav.ch = c; await setBibView('verses'); };
    grid.appendChild(btn);
  }
}
async function renderVersesGrid() {
  const grid = $('bibVersesGrid'); grid.innerHTML = '';
  if (!Nav.book || !Nav.ch) return;
  const b1 = await getBible(S.bibleV1), mv = maxVerse(b1, Nav.book, Nav.ch);
  $('btnAllVerses').textContent = 'Tous les versets (1–' + mv + ')';
  for (let v = 1; v <= mv; v++) {
    const btn = document.createElement('button');
    const isSel = Nav.book === P.id && Nav.ch === P.ch && v >= P.a && v <= P.b;
    btn.className = 'numbtn' + (isSel ? ' sel' : '');
    btn.textContent = v;
    btn.onclick = () => openPassage(Nav.book, Nav.ch, v, v);
    grid.appendChild(btn);
  }
}
function updateNavTitle() {
  const ab = activeAbbr(), tag = ab ? ' (' + ab + ')' : '', lang = activeLang();
  const bkName = Nav.book ? BibleRef.bookName(Nav.book, lang) : '';
  if (Nav.view === 'books') $('bibNavTitle').textContent = 'Livres' + tag;
  else if (Nav.view === 'chapters') $('bibNavTitle').textContent = bkName + tag;
  else if (Nav.view === 'verses') $('bibNavTitle').textContent = bkName + ' ' + Nav.ch + tag;
  else $('bibNavTitle').textContent = (P.id ? BibleRef.bookName(P.id, lang) + ' ' + rangeLabel() : bkName) + tag;
}
async function setBibView(view) {
  Nav.view = view;
  $('bibBooksView').style.display = view === 'books' ? '' : 'none';
  $('bibChapsView').style.display = view === 'chapters' ? '' : 'none';
  $('bibVersesView').style.display = view === 'verses' ? '' : 'none';
  $('bibTextView').style.display = view === 'text' ? '' : 'none';
  $('bibTabChaps').disabled = !Nav.book;
  $('bibTabVerses').disabled = !(Nav.book && Nav.ch);
  $('bibTabText').disabled = !(P.id && P.ch);
  document.querySelectorAll('#bibNavFoot .btab').forEach(b => b.classList.toggle('on', b.dataset.bv === view));
  if (view === 'books') renderBooksGrid();
  else if (view === 'chapters') await renderChaptersGrid();
  else if (view === 'verses') await renderVersesGrid();
  updateNavTitle();
}
document.querySelectorAll('#bibNavFoot .btab').forEach(b => b.onclick = () => setBibView(b.dataset.bv));
$('btnBackBooks').onclick = () => setBibView('books');
$('btnBackChaps').onclick = () => setBibView('chapters');
$('btnBackVerses').onclick = () => { Nav.book = P.id || Nav.book; Nav.ch = P.ch || Nav.ch; setBibView('verses'); };
$('btnAllVerses').onclick = async () => {
  const b1 = await getBible(S.bibleV1), mv = maxVerse(b1, Nav.book, Nav.ch);
  if (mv) openPassage(Nav.book, Nav.ch, 1, mv);
};
$('btnVPrev').onclick = () => stepVerse(-1);
$('btnVNext').onclick = () => stepVerse(1);

$('selV1').onchange = () => switchV1($('selV1').value);
$('selV2').onchange = async () => { S.bibleV2 = $('selV2').value; saveS(); if (P.id) { await renderChapter(); await updateVersePreview(); } };
$('chkDual').onchange = async () => { S.dual = $('chkDual').checked; $('rowV2').style.display = S.dual ? '' : 'none'; saveS(); if (P.id) { await renderChapter(); await updateVersePreview(); } };
$('btnImportBible').onclick = $('btnImportBible2').onclick = () => $('fileBible').click();
$('fileBible').onchange = async e => {
  for (const f of e.target.files) {
    try {
      if (/\.bib$/i.test(f.name)) {
        $('bibMsg').textContent = 'Conversion de ' + f.name + ' en cours…';
        const buf = await f.arrayBuffer();
        const r = await fetch('/api/import-bib', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(f.name) }, body: buf });
        const res = await r.json();
        if (!r.ok || !res.ok) throw new Error(res.error || 'conversion impossible');
        $('bibMsg').textContent = f.name + ' convertie (' + res.meta.verseCount + ' versets).';
      } else {
        const d = JSON.parse(await f.text());
        if (!d.verses) throw new Error('format inattendu');
        const code = d.code || f.name.replace(/\.json$/i, '');
        await MCCS.idb.put('bibles', code, Object.assign({ abbr: code.slice(0, 3).toUpperCase(), lang: 'fr' }, d));
        $('bibMsg').textContent = f.name + ' importée.';
      }
    } catch (err) { toast('Import impossible (' + f.name + ') : ' + err.message, true); $('bibMsg').textContent = ''; }
  }
  e.target.value = ''; B.data = {}; await initBibles();
};

async function openPassage(id, ch, a, b, opts) {
  const b1 = await getBible(S.bibleV1), ref = bibleRefLabelBase(id, ch);
  if (!b1 || !b1.verses[id] || !b1.verses[id][ch]) { $('refMsg').textContent = 'Passage introuvable : ' + ref; return false; }
  const mv = maxVerse(b1, id, ch);
  a = Math.min(Math.max(a || 1, 1), mv); b = Math.min(Math.max(b || a, a), mv);
  Object.assign(P, { id, ch, a, b });
  Nav.book = id; Nav.ch = ch;
  $('refMsg').textContent = ref + (a === b ? ':' + a : ':' + a + '-' + b) + (S.studioMode === false ? ' — envoyé en direct.' : ' — chargé en aperçu (Entrée = antenne).');
  await renderChapter();
  await setBibView('text');
  await updateVersePreview(opts);
  return true;
}
const bibleRefLabelBase = (id, ch) => BibleRef.bookName(id, 'fr') + ' ' + ch;

async function renderChapter() {
  const b1 = await getBible(S.bibleV1), b2 = S.dual && S.bibleV2 ? await getBible(S.bibleV2) : null;
  const box = $('verseList'), ch = b1.verses[P.id][P.ch], ch2 = b2 && b2.verses[P.id] && b2.verses[P.id][P.ch];
  const ab2 = b2 ? (b2.abbr || (bibleMeta(S.bibleV2) || {}).abbr || S.bibleV2) : '';
  const nums = Object.keys(ch).map(Number).sort((x, y) => x - y);
  const isOp = SESSION.role === 'operator';
  box.innerHTML = '';
  nums.forEach(n => {
    const d = document.createElement('div'); d.className = 'it' + (n >= P.a && n <= P.b ? ' sel' : ''); d.dataset.v = n; d.tabIndex = 0; d.setAttribute('role', 'button');
    const meta = document.createElement('div'); meta.className = 'vmeta';
    const vnum = document.createElement('span'); vnum.className = 'vnum'; vnum.textContent = P.ch + ':' + n;
    meta.appendChild(vnum);
    if (isOp) {
      const act = document.createElement('div'); act.className = 'vact';
      const bGo = document.createElement('button'); bGo.className = 'go'; bGo.textContent = '▶'; bGo.title = 'Diffuser ce verset à l\'antenne';
      bGo.onclick = async ev => { ev.stopPropagation(); P.a = P.b = n; await updateVersePreview({ noLive: true }); goLive(); };
      const bAdd = document.createElement('button'); bAdd.className = 'pri'; bAdd.textContent = '＋'; bAdd.title = 'Ajouter au conducteur';
      bAdd.onclick = async ev => {
        ev.stopPropagation();
        const pl = await buildRangePayload(P.id, P.ch, n, n);
        if (!pl) return;
        CD.items.push({ id: MCCS.uid(), type: 'verse', label: pl.ref, payload: pl });
        saveCd(); renderCd(); toast('Ajouté au conducteur : ' + pl.ref);
      };
      act.appendChild(bGo); act.appendChild(bAdd);
      meta.appendChild(act);
    }
    const txt = document.createElement('div'); txt.className = 't';
    const t1 = document.createElement('div'); t1.textContent = ch[n];
    txt.appendChild(t1);
    if (ch2 && ch2[n]) {
      const t2 = document.createElement('div'); t2.className = 'vsub'; t2.textContent = '[' + ab2 + '] ' + ch2[n];
      txt.appendChild(t2);
    }
    d.appendChild(meta); d.appendChild(txt);
    d.onclick = ev => { if (ev.shiftKey && P.a) { P.b = Math.max(n, P.a); if (n < P.a) { P.b = P.a; P.a = n; } } else { P.a = P.b = n; } markSel(); updateVersePreview(); };
    d.ondblclick = () => { if (SESSION.role === 'operator') goLive(); };
    box.appendChild(d);
  });
  $('chapTitle').textContent = BibleRef.bookName(P.id, activeLang()) + ' — chapitre ' + P.ch;
  markSel(true);
}
function markSel(scroll) {
  let first = null;
  $('verseList').childNodes.forEach(d => { const n = +d.dataset.v, on = n >= P.a && n <= P.b; d.classList.toggle('sel', on); if (on && !first) first = d; });
  if (scroll && first) first.scrollIntoView({ block: 'nearest' });
}
function rangeLabel(ch, a, b) {
  const C = ch !== undefined ? ch : P.ch, A = a !== undefined ? a : P.a, B = b !== undefined ? b : P.b;
  return C + ':' + (A === B ? A : A + '-' + B);
}

async function buildRangePayload(id, ch, a, b) {
  const codes = [S.bibleV1].concat(S.dual && S.bibleV2 ? [S.bibleV2] : []);
  const versions = [], names = [];
  for (const code of codes) {
    const bi = await getBible(code); if (!bi) continue;
    const parts = [];
    for (let n = a; n <= b; n++) { const t = bi.verses[id] && bi.verses[id][ch] && bi.verses[id][ch][n]; if (t) parts.push({ n, t }); }
    if (!parts.length) continue;
    versions.push({ abbr: bi.abbr || (bibleMeta(code) || {}).abbr || code, parts });
    const nm = BibleRef.bookName(id, bi.lang || (bibleMeta(code) || {}).lang || 'fr');
    if (!names.includes(nm)) names.push(nm);
  }
  if (!versions.length) return null;
  return { kind: 'verse', ref: names.join(' • ') + ' ' + rangeLabel(ch, a, b), versions };
}
const buildVersePayload = () => buildRangePayload(P.id, P.ch, P.a, P.b);
async function updateVersePreview(opts) {
  const p = await buildVersePayload();
  setPreview(p, opts); markSel(true); updateHint(); updateNavTitle();
}
function nextVerseText() {
  return BibleRef.bookName(P.id, 'fr') + ' ' + P.ch + ':' + (P.b + 1);
}
async function stepVerse(dir) {
  if (!P.id) return;
  const b1 = await getBible(S.bibleV1); if (!b1) return;
  let ch = P.ch, v;
  if (dir > 0) { v = P.b + 1; if (v > maxVerse(b1, P.id, ch)) { if (b1.verses[P.id][ch + 1]) { ch++; v = 1; } else return; } }
  else { v = P.a - 1; if (v < 1) { if (b1.verses[P.id][ch - 1]) { ch--; v = maxVerse(b1, P.id, ch); } else return; } }
  await openPassage(P.id, ch, v, v);
}

async function ensureBibleFts(code, b1) {
  if (B.ftsFor === code && Array.isArray(B.fts)) return true;
  const gen = ++B.ftsGen;
  const out = [];
  let count = 0;
  for (const bk in b1.verses) {
    const bNum = +bk;
    const chs = b1.verses[bk];
    for (const c in chs) {
      const cNum = +c;
      const vs = chs[c];
      for (const v in vs) {
        const txt = vs[v];
        out.push({ b: bNum, c: cNum, v: +v, t: txt, n: norm(txt) });
        if (++count % 1500 === 0) {
          if (count === 1500 && $('refMsg')) $('refMsg').textContent = 'Indexation recherche…';
          await new Promise(r => setTimeout(r, 0));
          if (B.ftsGen !== gen || S.bibleV1 !== code) return false;
        }
      }
    }
  }
  if (B.ftsGen !== gen || S.bibleV1 !== code) return false;
  B.fts = out;
  B.ftsFor = code;
  return true;
}

/* recherche : référence puis plein texte */
async function runSearch(q) {
  q = q.trim(); if (!q) { $('results').style.display = 'none'; return false; }
  const ref = BibleRef.parseReference(q);
  if (ref) {
    $('results').style.display = 'none';
    return openPassage(ref.id, ref.chapter, ref.v1, ref.v2);
  }
  const code = S.bibleV1;
  const b1 = await getBible(code); if (!b1) { $('refMsg').textContent = 'Aucune Bible chargée.'; return false; }
  const okFts = await ensureBibleFts(code, b1);
  if (!okFts || ($('refInput') && $('refInput').value.trim() !== q)) return false;
  const toks = norm(q).split(' ').filter(t => t.length > 1);
  if (!toks.length) return false;
  const res = B.fts.filter(r => toks.every(t => r.n.includes(t))), shown = res.slice(0, 120);
  const box = $('results'); box.style.display = ''; box.innerHTML = '';
  $('refMsg').textContent = res.length + ' verset(s) trouvé(s)' + (res.length > shown.length ? ' (120 premiers)' : '') + ' — cliquez pour charger en aperçu.';
  shown.forEach(r => {
    const d = document.createElement('div'); d.className = 'it';
    d.innerHTML = '<span class="n" style="min-width:90px;text-align:left"></span><span class="t"></span>';
    d.firstChild.textContent = BibleRef.bookName(r.b, b1.lang || 'fr') + ' ' + r.c + ':' + r.v;
    d.lastChild.textContent = r.t.length > 130 ? r.t.slice(0, 130) + '…' : r.t;
    d.onclick = () => openPassage(r.b, r.c, r.v, r.v);
    box.appendChild(d);
  });
  return true;
}
let lastQuery = '';
$('refInput').addEventListener('input', debounce(() => { const q = $('refInput').value; if (q.trim().length >= 2) { lastQuery = q; runSearch(q); } }, 400));
$('refInput').addEventListener('keydown', async e => {
  if (e.key !== 'Enter' || e.ctrlKey) return;
  e.preventDefault();
  const q = $('refInput').value;
  if (q === lastQuery && preview && preview.kind === 'verse') goLive();     // 2ᵉ Entrée = antenne
  else { lastQuery = q; await runSearch(q); }
});
if ($('btnBibClose')) $('btnBibClose').onclick = () => {
  if (typeof closeVerseNow === 'function') closeVerseNow(); else clearLive();
  document.querySelectorAll('#verseList .sel').forEach(el => el.classList.remove('sel'));
};

