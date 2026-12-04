/* ==========================================================================
   common.js — Noyau partagé (MCCS Broadcast Pro)
   - Charte graphique + thèmes marque blanche éditables
   - Temps réel multi-moteurs : BroadcastChannel + localStorage + relais SSE (/api/events)
   - Persistance : serveur local (data/state_regie.json + logos) + IndexedDB + localStorage
   ========================================================================== */
(function (global) {
  'use strict';

  const PALETTE = Object.freeze({
    nuit: '#141A5E', roi1: '#0B1D6E', roi2: '#15329C', indigo: '#2A175E',
    or: '#F5D033', orDeg: '#D4AF37', blanc: '#FFFFFF'
  });

  const THEME_PRESETS = Object.freeze({
    mccs:     { label: 'Bleu & Or (Classique)',      nuit: '#141A5E', roi1: '#0B1D6E', roi2: '#15329C', indigo: '#2A175E', or: '#F5D033', orDeg: '#D4AF37', blanc: '#FFFFFF' },
    pourpre:  { label: 'Pourpre Royal & Or',         nuit: '#260D3D', roi1: '#1A0830', roi2: '#4B1D7A', indigo: '#3C135E', or: '#F5D033', orDeg: '#D4AF37', blanc: '#FFFFFF' },
    emeraude: { label: 'Émeraude & Or',              nuit: '#0C3328', roi1: '#07241B', roi2: '#125E49', indigo: '#0E4234', or: '#F5D033', orDeg: '#D4AF37', blanc: '#FFFFFF' },
    bordeaux: { label: 'Bordeaux & Champagne',       nuit: '#45111E', roi1: '#2B0811', roi2: '#7A1E34', indigo: '#571426', or: '#F3D37A', orDeg: '#C9A449', blanc: '#FFFFFF' },
    noir_or:  { label: 'Noir Broadcast & Or',        nuit: '#12141A', roi1: '#0B0D12', roi2: '#252A38', indigo: '#1E2230', or: '#F5D033', orDeg: '#D4AF37', blanc: '#FFFFFF' }
  });

  const TEMPLATE_STARTERS = Object.freeze({
    classique:  { label: 'Culte Classique (Bleu & Or • Condensée)', themeId: 'mccs', fontFamily: 'condensed', overlayPos: 'bottom', animStyle: 'slide', cardOpacity: 96 },
    jeunesse:   { label: 'Jeunesse / Louange Moderne (Pourpre • Moderne)', themeId: 'pourpre', fontFamily: 'modern', overlayPos: 'bottom', animStyle: 'fade', cardOpacity: 92 },
    conference: { label: 'Conférence / Sobriété (Noir & Or • Classique)', themeId: 'noir_or', fontFamily: 'classic', overlayPos: 'bottom', animStyle: 'zoom', cardOpacity: 95 }
  });

  function hexRgb(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || '');
    return m ? (parseInt(m[1], 16) + ',' + parseInt(m[2], 16) + ',' + parseInt(m[3], 16)) : '11,29,110';
  }

  const FONT_STACKS = Object.freeze({
    condensed: "'Bahnschrift Condensed','Bahnschrift','Arial Narrow','Roboto Condensed','Helvetica Neue',Arial,sans-serif",
    modern: "'Segoe UI Variable','Segoe UI','Inter','Helvetica Neue',Arial,sans-serif",
    impact: "Impact,'Arial Black',sans-serif",
    classic: "Georgia,'Times New Roman',serif",
    editorial: "'Palatino Linotype','Book Antiqua',Palatino,Georgia,serif",
    calligraphy: "'Gabriola','Lucida Calligraphy','Palatino Linotype',cursive,serif",
    script: "'Segoe Script','Comic Sans MS','Brush Script MT',cursive",
    brush: "'Brush Script MT','Lucida Handwriting','Segoe Script',cursive"
  });

  function clamp01(v) { return Math.max(0, Math.min(1, v)); }
  function hexToRgbArr(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex || '').trim());
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [20, 26, 94];
  }
  function rgbToHex(r, g, b) {
    return '#' + [r, g, b].map(x => Math.max(0, Math.min(255, Math.round(x))).toString(16).padStart(2, '0')).join('').toUpperCase();
  }
  function mixHex(h1, h2, t) {
    const a = hexToRgbArr(h1), b = hexToRgbArr(h2), k = clamp01(t);
    return rgbToHex(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k);
  }
  function hexLum(hex) {
    const a = hexToRgbArr(hex).map(v => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * a[0] + 0.7152 * a[1] + 0.0722 * a[2];
  }
  function deriveThemeFromPair(primaryHex, accentHex) {
    const p = rgbToHex(...hexToRgbArr(primaryHex));
    const a = rgbToHex(...hexToRgbArr(accentHex));
    const darkBase = hexLum(p) > 0.35 ? mixHex(p, '#080B14', 0.62) : p;
    return {
      nuit: mixHex(darkBase, '#070910', 0.22),
      roi1: mixHex(darkBase, '#050812', 0.42),
      roi2: mixHex(darkBase, '#FFFFFF', 0.16),
      indigo: mixHex(darkBase, a, 0.12),
      or: a,
      orDeg: mixHex(a, '#000000', 0.15),
      blanc: '#FFFFFF'
    };
  }
  function fontStack(st) {
    const f = (st && st.fontFamily) || 'condensed';
    if (f.startsWith('custom:')) {
      const fam = f.slice(7).replace(/["\\]/g, '').trim();
      if (fam) return '"' + fam + '","Segoe UI",sans-serif';
    }
    return FONT_STACKS[f] || FONT_STACKS.condensed;
  }
  function applyDockAccent(st) {
    const root = document.documentElement.style;
    if (!st || st.tintUi === false) {
      ['--or', '--or2', '--roi', '--roi-hi', '--line-hi'].forEach(p => root.removeProperty(p));
      return;
    }
    const th = Object.assign({}, PALETTE, st.theme || {});
    const acc = th.or || PALETTE.or;
    const pri = th.roi2 || th.nuit || PALETTE.roi2;
    const brightPri = hexLum(pri) < 0.06 ? mixHex(pri, acc, 0.22) : pri;
    root.setProperty('--or', acc);
    root.setProperty('--or2', th.orDeg || mixHex(acc, '#000000', 0.15));
    root.setProperty('--roi', brightPri);
    root.setProperty('--roi-hi', mixHex(brightPri, '#FFFFFF', 0.18));
    root.setProperty('--line-hi', 'rgba(' + hexRgb(acc) + ',.48)');
  }
  let _viewTok = '', _tabTok = '';
  try {
    const h = (global.location && global.location.hash) ? global.location.hash.slice(1) : '';
    if (h.startsWith('v=')) {
      _viewTok = h.slice(2);
      sessionStorage.setItem('mccs.viewTok', _viewTok);
      if (global.history && global.history.replaceState) {
        global.history.replaceState(null, '', global.location.pathname + global.location.search);
      }
    } else if (h && !h.includes('=')) {
      _tabTok = h;
      sessionStorage.setItem('mccs.tabTok', _tabTok);
    } else {
      _viewTok = sessionStorage.getItem('mccs.viewTok') || '';
      _tabTok = sessionStorage.getItem('mccs.tabTok') || '';
    }
  } catch (e) {}
  function authHeaders() {
    const hdr = {};
    if (_viewTok) hdr['X-View-Token'] = _viewTok;
    if (_tabTok) hdr['X-Tablet-Token'] = _tabTok;
    return hdr;
  }
  const _viewReady = (global.location && String(global.location.protocol || '').startsWith('http') && (_viewTok || _tabTok) && typeof fetch === 'function')
    ? fetch('/api/view-session', { method: 'POST', headers: authHeaders() }).catch(() => {})
    : Promise.resolve();

  async function loadCustomFonts() {
    if (!location.protocol.startsWith('http')) return [];
    try {
      await _viewReady;
      const r = await fetch('/api/fonts', { cache: 'no-store', headers: authHeaders() });
      if (!r.ok) return [];
      const list = await r.json();
      if (!Array.isArray(list)) return [];
      let stEl = document.getElementById('mccsCustomFonts');
      if (!stEl) {
        stEl = document.createElement('style');
        stEl.id = 'mccsCustomFonts';
        document.head.appendChild(stEl);
      }
      stEl.textContent = list.map(f =>
        '@font-face{font-family:"' + String(f.family || '').replace(/["\\]/g, '') +
        '";src:url("' + String(f.url || '').replace(/["\\]/g, '') + '");font-display:swap;}'
      ).join('\n');
      return list;
    } catch (e) { return []; }
  }
  const SPELL_DICT = Object.freeze({
    eglise: 'église', eglises: 'églises', priere: 'prière', prieres: 'prières',
    chretien: 'chrétien', chretiens: 'chrétiens', chretienne: 'chrétienne', chretiennes: 'chrétiennes',
    jesus: 'Jésus', jehovah: 'Jéhovah', eternel: 'Éternel',
    evangile: 'évangile', evangelique: 'évangélique', evangelisation: 'évangélisation', evangeliste: 'évangéliste',
    prophetie: 'prophétie', prophete: 'prophète', prophetesse: 'prophétesse', apotre: 'apôtre', apotres: 'apôtres',
    missionaire: 'missionnaire', missionaires: 'missionnaires',
    internationnal: 'international', internationnale: 'internationale',
    internationaux: 'internationaux', internationnaux: 'internationaux',
    predicateur: 'prédicateur', predicatrice: 'prédicatrice', predication: 'prédication',
    revelation: 'révélation', benir: 'bénir', beni: 'béni', benie: 'bénie', benediction: 'bénédiction',
    glorifie: 'glorifié', sanctifie: 'sanctifié', consacree: 'consacrée', consacre: 'consacré',
    adorons: 'adorons', celebration: 'célébration', celebrer: 'célébrer',
    bapteme: 'baptême', dimes: 'dîmes', dime: 'dîme', genese: 'Genèse',
    psaumes: 'Psaumes', ezechiel: 'Ézéchiel', jeremie: 'Jérémie', esaie: 'Ésaïe',
    timothee: 'Timothée', thessaloniciens: 'Thessaloniciens',
    assemblee: 'assemblée', frere: 'frère', freres: 'frères', soeur: 'sœur', soeurs: 'sœurs',
    evenement: 'événement', evenements: 'événements', temoignage: 'témoignage', temoignages: 'témoignages',
    veillee: 'veillée',
    siege: 'siège', moderation: 'modération', moderateur: 'modérateur', moderatrice: 'modératrice',
    bienvenue: 'bienvenue', intercesseur: 'intercesseur', deliverance: 'délivrance', delivrance: 'délivrance',
    guerison: 'guérison', fidelite: 'fidélité', misericorde: 'miséricorde', grace: 'grâce',
    pere: 'père', mere: 'mère', ame: 'âme', ames: 'âmes', fete: 'fête',
    ete: 'été', deja: 'déjà', tres: 'très', apres: 'après', aupres: 'auprès',
    peutetre: 'peut-être', coute: 'coûte', tete: 'tête', coeur: 'cœur', coeurs: 'cœurs',
    oeuvre: 'œuvre', oeuvres: 'œuvres', etre: 'être', pres: 'près'
  });
  function matchCase(src, tgt) {
    if (src === src.toUpperCase() && src !== src.toLowerCase()) return tgt.toUpperCase();
    if (src[0] === src[0].toUpperCase()) return tgt[0].toUpperCase() + tgt.slice(1);
    return tgt;
  }
  function spellcheckFr(text) {
    const raw = String(text == null ? '' : text);
    let count = 0;
    const out = raw.replace(/(https?:\/\/\S+|mailto:\S+|\b[a-zA-ZÀ-ÿ]+(?:'[a-zA-ZÀ-ÿ]+)?)/g, (tok) => {
      if (/^(https?:|mailto:)/i.test(tok) || /\d/.test(tok)) return tok;
      const rep = SPELL_DICT[tok.toLowerCase()];
      if (!rep) return tok;
      const next = matchCase(tok, rep);
      if (next !== tok) count++;
      return next;
    }).replace(/[ \t]{2,}/g, ' ');
    return { text: out, count };
  }

  const DEFAULT_STYLE = {
    themeId: 'mccs', theme: Object.assign({}, PALETTE),
    fontFamily: 'condensed', lowerStyle: 'classic', tintUi: true, overlayPos: 'bottom', animStyle: 'slide', cardOpacity: 96,
    verseFont: 44, verseAlign: 'left', refColor: 'or', showTags: true, showVerseNumbers: true, verseGradient: true,
    verseLeft: 80, verseRight: 80, verseY: 64, verseTopPx: 0, verseMaxH: 560, verseRefPad: 0,
    verseBg: null, verseBgAlways: false,
    songFont: 64, songAlign: 'center', songGradient: true,
    logoMode: 'both', autoHide: 12
  };

  const DEFAULT_PROGRAMME = {
    orgLines: ['VOTRE ÉGLISE', 'MINISTÈRE CHRÉTIEN', 'VOTRE VILLE'],
    title: 'PROGRAMME DE LA SEMAINE',
    theme: '« RACHETONS LE TEMPS ET TOURNONS CONSTAMMENT NOS YEUX VERS L’ÉTERNEL »',
    address: 'ADRESSE DE VOTRE ÉGLISE',
    days: [
      { id: 'd1', day: 'MARDI', title: 'JOURNÉE DE PRIÈRE', time: '19h-21h' },
      { id: 'd2', day: 'JEUDI', title: 'JOURNÉE DE PRIÈRE', time: '19h-21h' },
      { id: 'd3', day: 'VENDREDI', title: 'JOURNÉE DE PRIÈRE', time: '19h-21h' },
      { id: 'd4', day: 'SAMEDI', title: 'JOURNÉE DE PRIÈRE', time: '16h-18h' },
      { id: 'd5', day: 'DIMANCHE', title: 'CULTE D\'ADORATION', time: '10h-12h30' }
    ],
    design: {
      layout: 'classic', font: 'inherit', titleSize: 112, themeSize: 40,
      cardScale: 100, veilOpacity: 86, showIcons: true, showLogos: true,
      showTheme: true, showAddress: true, customColors: false,
      bgColor: '#0B1D6E', cardColor: '#141A5E', accentColor: '#F5D033'
    }
  };

  const DEFAULT_SETTINGS = {
    bibleV1: 'LSG1910', bibleV2: 'KJV1769', dual: false,
    studioMode: true, simpleMode: false,
    speakerRole: 'ORATEUR DU JOUR',
    donation: 'Virement / IBAN • Sur place',
    syncTheme: true,
    presets: {
      bienvenue: { pill: 'BIENVENUE À TOUS', title: 'BIENVENUE DANS LA MAISON DE DIEU', sub: 'Nous sommes heureux de vous accueillir' },
      orateur:   { pill: 'ORATEUR DU JOUR', title: '', sub: '' },
      louange:   { pill: 'LOUANGE & ADORATION', title: 'GROUPE DE LOUANGE', sub: '' },
      priere:    { pill: 'TEMPS DE PRIÈRE', title: 'INTERCESSION & PRIÈRE', sub: '' },
      dimes:     { pill: 'DÎMES & OFFRANDES', title: 'SOUTENIR L\'ŒUVRE DE DIEU', sub: '' },
      annonces:  { pill: 'ANNONCES DE LA SEMAINE', title: 'PROCHAIN RENDEZ-VOUS', sub: '' }
    }
  };

  /* ---------- localStorage ---------- */
  const ls = {
    get(key, def) {
      try { const v = localStorage.getItem(key); return v == null ? clone(def) : JSON.parse(v); }
      catch (e) { return clone(def); }
    },
    set(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {} }
  };
  function clone(o) { return o === undefined ? undefined : JSON.parse(JSON.stringify(o)); }
  function merge(def, val) { return Object.assign({}, clone(def), val || {}); }

  const getStyle = () => {
    const st = merge(DEFAULT_STYLE, ls.get('mccs.style', {}));
    st.theme = Object.assign({}, PALETTE, st.theme || {});
    return st;
  };
  const getTheme = () => getStyle().theme;
  function applyThemeVars(el, t) {
    const th = Object.assign({}, PALETTE, t || getTheme());
    const s = (el || document.documentElement).style;
    s.setProperty('--nuit', th.nuit); s.setProperty('--roi1', th.roi1); s.setProperty('--roi2', th.roi2);
    s.setProperty('--indigo', th.indigo); s.setProperty('--or', th.or); s.setProperty('--or-deg', th.orDeg);
    s.setProperty('--blanc', th.blanc); s.setProperty('--roi1-rgb', hexRgb(th.roi1));
    return th;
  }
  const getProgramme = () => {
    const p = merge(DEFAULT_PROGRAMME, ls.get('mccs.programme', {}));
    p.design = Object.assign(clone(DEFAULT_PROGRAMME.design), p.design || {});
    return p;
  };
  function getSettings() {
    const s = merge(DEFAULT_SETTINGS, ls.get('mccs.settings', {}));
    s.presets = Object.assign(clone(DEFAULT_SETTINGS.presets), s.presets || {});
    return s;
  }

  /* ---------- IndexedDB ---------- */
  const DB_NAME = 'mccs-regie', STORES = ['kv', 'chants', 'intervenants', 'logos', 'bibles', 'visuels'];
  let dbPromise = null;
  function db() {
    if (!dbPromise) dbPromise = new Promise((res, rej) => {
      const rq = indexedDB.open(DB_NAME, 2);
      rq.onupgradeneeded = () => { STORES.forEach(s => { if (!rq.result.objectStoreNames.contains(s)) rq.result.createObjectStore(s); }); };
      rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error);
    });
    return dbPromise;
  }
  async function tx(store, mode, fn) {
    const d = await db();
    return new Promise((res, rej) => {
      const t = d.transaction(store, mode), st = t.objectStore(store), out = fn(st);
      t.oncomplete = () => res(out && 'result' in out ? out.result : undefined);
      t.onerror = () => rej(t.error); t.onabort = () => rej(t.error);
    });
  }
  const idb = {
    get: (s, k) => tx(s, 'readonly', st => st.get(k)),
    put: (s, k, v) => tx(s, 'readwrite', st => st.put(v, k)),
    del: (s, k) => tx(s, 'readwrite', st => st.delete(k)),
    clear: (s) => tx(s, 'readwrite', st => st.clear()),
    async all(s) {
      const d = await db();
      return new Promise((res, rej) => {
        const out = [], rq = d.transaction(s, 'readonly').objectStore(s).openCursor();
        rq.onsuccess = () => { const c = rq.result; if (c) { out.push({ key: c.key, value: c.value }); c.continue(); } else res(out); };
        rq.onerror = () => rej(rq.error);
      });
    }
  };

  /* ---------- Logos (serveur partagé -> IndexedDB -> SVG neutre) ---------- */
  const LOGO_KEYS = ['fow', 'mccs', 'icon1', 'icon2', 'icon3', 'bg'];
  let serverLogos = new Set();
  function placeholderSVG(label) {
    const t = label.length > 4 ? 34 : 52;
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 215">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#D4AF37"/><stop offset="1" stop-color="#F5D033"/></linearGradient>' +
      '<linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0B1D6E"/><stop offset="1" stop-color="#15329C"/></linearGradient></defs>' +
      '<circle cx="100" cy="100" r="96" fill="url(#g)"/><circle cx="100" cy="100" r="86" fill="#141A5E"/><circle cx="100" cy="100" r="76" fill="url(#b)"/>' +
      '<text x="100" y="' + (100 + t * 0.35) + '" text-anchor="middle" font-family="Arial Narrow,Arial,sans-serif" font-weight="900" font-size="' + t + '" fill="#FFFFFF">' + label + '</text>' +
      '<path d="M40 168 L100 150 L160 168 L160 196 L100 180 L40 196 Z" fill="url(#g)"/></svg>');
  }
  function placeholderIcon(n) {
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#141A5E" stroke="#F5D033" stroke-width="5"/>' +
      '<text x="50" y="64" text-anchor="middle" font-family="Arial,sans-serif" font-weight="900" font-size="40" fill="#F5D033">' + n + '</text></svg>');
  }
  const PLACEHOLDERS = {
    fow: () => placeholderSVG('LOGO 1'), mccs: () => placeholderSVG('LOGO 2'),
    icon1: () => placeholderIcon(1), icon2: () => placeholderIcon(2), icon3: () => placeholderIcon(3), bg: () => null
  };
  const logoUrlCache = {};
  async function logoURL(key, opts) {
    opts = opts || {};
    let blob = null;
    if (serverLogos.has(key) && location.protocol.startsWith('http')) {
      try {
        await _viewReady;
        const r = await fetch('/api/logo/' + encodeURIComponent(key) + '?t=' + Date.now(), { cache: 'no-store', headers: authHeaders() });
        if (r.ok) blob = await r.blob();
      } catch (e) {}
    }
    if (!blob) { try { blob = await idb.get('logos', key); } catch (e) {} }
    if (blob) {
      if (opts.dataURL) return blobToDataURL(blob);
      if (logoUrlCache[key]) URL.revokeObjectURL(logoUrlCache[key]);
      return (logoUrlCache[key] = URL.createObjectURL(blob));
    }
    return PLACEHOLDERS[key] ? PLACEHOLDERS[key]() : null;
  }
  async function hasCustomLogo(key) {
    if (serverLogos.has(key)) return true;
    try { return !!(await idb.get('logos', key)); } catch (e) { return false; }
  }
  async function saveLogo(key, fileOrNull) {
    if (fileOrNull) await idb.put('logos', key, fileOrNull); else await idb.del('logos', key);
    if (location.protocol.startsWith('http')) {
      try {
        if (fileOrNull) { await fetch('/api/logo/' + encodeURIComponent(key), { method: 'POST', body: fileOrNull }); serverLogos.add(key); }
        else { await fetch('/api/logo/' + encodeURIComponent(key), { method: 'DELETE' }); serverLogos.delete(key); }
      } catch (e) {}
    }
    send({ t: 'logos' });
  }
  function blobToDataURL(blob) {
    return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(blob); });
  }

  /* ---------- Canal temps réel (BroadcastChannel + localStorage + SSE multi-moteurs) ---------- */
  const ORIGIN = 'o' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const bc = ('BroadcastChannel' in global) ? new BroadcastChannel('mccs-regie') : null;
  const handlers = new Set(), seenSet = new Set();
  function markSeen(id) {
    if (seenSet.has(id)) return false;
    seenSet.add(id);
    if (seenSet.size > 500) {
      const first = seenSet.values().next().value;
      seenSet.delete(first);
    }
    return true;
  }
  function applyStateToLS(st) {
    if (!st || typeof st !== 'object') return;
    if (Array.isArray(st.hasLogos)) serverLogos = new Set(st.hasLogos);
    ['style', 'programme', 'settings', 'live', 'media', 'corner', 'layers', 'onboarded', 'chants', 'intervenants', 'conducteur', 'recentVerses', 'countdown', 'ticker', 'sermon', 'stageMsg', 'stageTimer', 'sites', 'activeSite'].forEach(k => {
      if (k in st) ls.set('mccs.' + k, st[k]);
    });
  }
  async function loadServerState() {
    if (!location.protocol.startsWith('http')) return {};
    try {
      await _viewReady;
      const r = await fetch('/api/state', { cache: 'no-store', headers: authHeaders() });
      if (!r.ok) return {};
      const st = await r.json();
      applyStateToLS(st);
      return st;
    } catch (e) { return {}; }
  }
  function dispatch(m) {
    if (!m) return;
    if (!m._id) m._id = 'srv_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    if (!markSeen(m._id)) return;
    if (m.t === 'logos') {
      // Rafraîchit la liste des logos présents sur le serveur avant d'appeler les handlers
      loadServerState().then(() => handlers.forEach(h => { try { h(m); } catch (e) { console.error(e); } }));
      return;
    }
    handlers.forEach(h => { try { h(m); } catch (e) { console.error(e); } });
  }
  if (bc) bc.onmessage = e => dispatch(e.data);
  global.addEventListener('storage', e => {
    if (e.key === 'mccs.msg' && e.newValue) { try { dispatch(JSON.parse(e.newValue)); } catch (_) {} }
  });
  if (location.protocol.startsWith('http') && 'EventSource' in global) {
    _viewReady.then(() => {
      try {
        const es = new EventSource('/api/events');
        es.onmessage = ev => {
          try {
            const m = JSON.parse(ev.data);
            if (m._origin === ORIGIN) return;
            if (m.statePatch) applyStateToLS(m.statePatch);
            dispatch(m);
          } catch (e) {}
        };
      } catch (e) {}
    });
  }
  function send(msg, statePatch) {
    const m = Object.assign({}, msg, { _id: Date.now().toString(36) + Math.random().toString(36).slice(2), _origin: ORIGIN });
    markSeen(m._id);
    if (bc) bc.postMessage(m);
    try { localStorage.setItem('mccs.msg', JSON.stringify(m)); } catch (_) {}
    if (location.protocol.startsWith('http') && m.target !== 'preview') {
      const body = { msg: Object.assign({}, m, statePatch ? { statePatch } : {}) };
      if (statePatch) body.statePatch = statePatch;
      fetch('/api/cmd', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(() => {});
    }
  }
  function on(h) { handlers.add(h); return () => handlers.delete(h); }

  /* ---------- Utilitaires ---------- */
  function norm(s) {
    return String(s == null ? '' : s).toLowerCase()
      .replace(/œ/g, 'oe').replace(/æ/g, 'ae')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[’'`]/g, ' ').replace(/\s+/g, ' ').trim();
  }
  const uid = () => 'x' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function fitFont(el, startPx, minPx, maxH) {
    el.style.fontSize = startPx + 'px';
    if (el.scrollHeight <= maxH || startPx <= minPx) return startPx;
    let lo = minPx, hi = startPx, best = minPx;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      el.style.fontSize = mid + 'px';
      if (el.scrollHeight <= maxH) {
        best = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    el.style.fontSize = best + 'px';
    return best;
  }

  const visuelUrlCache = {};
  async function visuelURL(item) {
    if (!item) return null;
    if (item.customFile) return '/visuels_custom/' + encodeURIComponent(item.customFile);
    if (item.file) return 'visuels/' + item.file;
    if (visuelUrlCache[item.id]) return visuelUrlCache[item.id];
    try {
      const rec = await idb.get('visuels', item.id);
      if (rec && rec.blob) return (visuelUrlCache[item.id] = URL.createObjectURL(rec.blob));
    } catch (e) {}
    return null;
  }

  global.MCCS = {
    PALETTE, THEME_PRESETS, TEMPLATE_STARTERS, FONT_STACKS, DEFAULT_STYLE, DEFAULT_PROGRAMME, DEFAULT_SETTINGS,
    ls, clone, getStyle, getTheme, applyThemeVars, fontStack, deriveThemeFromPair, applyDockAccent, loadCustomFonts,
    spellcheckFr, getProgramme, getSettings, idb, authHeaders,
    LOGO_KEYS, logoURL, saveLogo, hasCustomLogo, visuelURL, blobToDataURL, loadServerState,
    send, on, norm, uid, esc, fitFont
  };
})(window);
