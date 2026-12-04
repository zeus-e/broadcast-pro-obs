// tests/bench_frontend.js — Micro-benchmarks CPU/mémoire du frontend + Bible 31k versets
'use strict';

const fs = require('fs');
const path = require('path');

const memStore = new Map();
global.window = global;
global.location = { protocol: 'file:' };
global.localStorage = {
  getItem: k => (memStore.has(k) ? memStore.get(k) : null),
  setItem: (k, v) => memStore.set(k, String(v))
};
global.addEventListener = () => {};
global.BroadcastChannel = function MockBC() {
  this.postMessage = () => {};
  this.close = () => {};
};
global.document = { documentElement: { style: { setProperty: () => {} } } };

require('../common.js');
require('../books_i18n.js');

const MCCS = global.MCCS;
const R = global.BibleRef;
const results = {};

// 1. fitFont (recherche dichotomique) : exactitude & nombre de reflows
{
  let reads = 0;
  let currentSize = 64;
  const fakeEl = {
    style: {
      set fontSize(v) { currentSize = parseFloat(v); },
      get fontSize() { return currentSize + 'px'; }
    },
    get scrollHeight() {
      reads++;
      return Math.round(currentSize * 11.5); // dépasse maxH=420 dès 37px
    }
  };
  const fitted = MCCS.fitFont(fakeEl, 64, 24, 420);
  const singleReflows = reads;
  if (fitted !== 36) throw new Error('fitFont attendu=36, obtenu=' + fitted);
  if (singleReflows > 8) throw new Error('fitFont trop de reflows: ' + singleReflows);

  const t0 = performance.now();
  for (let i = 0; i < 500; i++) MCCS.fitFont(fakeEl, 64, 24, 420);
  const dt = performance.now() - t0;
  results.fitFont = { fitted, reflows: singleReflows, calls500Ms: +dt.toFixed(2) };
}

// 2. MCCS.send (10 000 messages -> seenSet borné à 500, O(1))
{
  const t0 = performance.now();
  for (let i = 0; i < 10000; i++) {
    MCCS.send({ t: 'ping', i });
  }
  const dt = performance.now() - t0;
  if (dt > 500) throw new Error('MCCS.send 10k trop lent: ' + dt.toFixed(1) + ' ms');
  results.msgSend10kMs = +dt.toFixed(2);
}

// 3. Correction orthographique FR (2 000 phrases)
{
  const sample = 'Culte de priere et benediction avec le pasteur pour la guerison et delivrance.';
  const t0 = performance.now();
  let fixed = 0;
  for (let i = 0; i < 2000; i++) {
    fixed += MCCS.spellcheckFr(sample).count;
  }
  const dt = performance.now() - t0;
  if (fixed < 2000 || dt > 500) throw new Error('spellcheckFr lent ou inactif: ' + dt.toFixed(1) + 'ms');
  results.spellcheck2kMs = +dt.toFixed(2);
}

// 4. Parser multilingue (5 000 références)
{
  const inputs = ['Jean 3:16', 'Romains 8:28-30', 'Masese 26:25', '1 Co 13:4-7', 'Ps 91:1', 'Yoane 3:16'];
  const t0 = performance.now();
  let ok = 0;
  for (let i = 0; i < 5000; i++) {
    if (R.parseReference(inputs[i % inputs.length])) ok++;
  }
  const dt = performance.now() - t0;
  if (ok !== 5000 || dt > 500) throw new Error('parseReference 5k trop lent: ' + dt.toFixed(1) + 'ms');
  results.parseRef5kMs = +dt.toFixed(2);
}

// 5. Bible complète LSG1910 (~31 102 versets) : parse JSON + normalisation FTS + 50 recherches
{
  const bibPath = path.join(__dirname, '..', 'bibles', 'LSG1910.json');
  const raw = fs.readFileSync(bibPath, 'utf-8');
  const tParse = performance.now();
  const bib = JSON.parse(raw);
  const parseMs = performance.now() - tParse;

  const tIdx = performance.now();
  const fts = [];
  for (const bk in bib.verses) {
    const bNum = +bk;
    const chs = bib.verses[bk];
    for (const c in chs) {
      const cNum = +c;
      const vs = chs[c];
      for (const v in vs) {
        const txt = vs[v];
        fts.push({ b: bNum, c: cNum, v: +v, t: txt, n: MCCS.norm(txt) });
      }
    }
  }
  const indexMs = performance.now() - tIdx;

  const queries = ['dieu aime monde', 'bon berger psaume', 'amour prochain', 'esprit saint feu', 'paix grace seigneur'];
  const tSearch = performance.now();
  let totalHits = 0;
  for (let i = 0; i < 50; i++) {
    const toks = MCCS.norm(queries[i % queries.length]).split(' ');
    const hits = fts.filter(r => toks.every(t => r.n.includes(t)));
    totalHits += hits.length;
  }
  const avgSearchMs = (performance.now() - tSearch) / 50;
  if (fts.length < 30000 || avgSearchMs > 40) {
    throw new Error('Bible FTS hors limite: verses=' + fts.length + ' avgSearch=' + avgSearchMs.toFixed(2) + 'ms');
  }
  results.bible = {
    verses: fts.length,
    parseMs: +parseMs.toFixed(2),
    ftsIndexMs: +indexMs.toFixed(2),
    avgSearchMs: +avgSearchMs.toFixed(2),
    sampleHits: totalHits
  };
}

console.log('BENCH_JSON:' + JSON.stringify(results));
