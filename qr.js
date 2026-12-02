/* ==========================================================================
   qr.js — Encodeur QR Code pur JS (Byte mode, ECC-L, versions 1 à 10, hors ligne)
   ========================================================================== */
(function (global) {
  'use strict';

  const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
  for (let i = 0, v = 1; i < 255; i++) {
    EXP[i] = EXP[i + 255] = v; LOG[v] = i;
    v = (v << 1) ^ (v & 128 ? 0x11d : 0);
  }
  const gfMul = (a, b) => (a && b) ? EXP[LOG[a] + LOG[b]] : 0;

  // Capacités Byte mode ECC-L pour versions 1..10: [totalCodewords, dataCodewords, ecPerBlock, blocks]
  const VERSIONS = [
    null,
    [26, 19, 7, 1],
    [44, 34, 10, 1],
    [70, 55, 15, 1],
    [100, 80, 20, 1],
    [134, 108, 26, 1],
    [172, 136, 18, 2],
    [196, 156, 20, 2],
    [242, 194, 24, 2],
    [292, 232, 30, 2],
    [346, 274, 18, 4]
  ];
  const ALIGN = [null, [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];

  function rsGen(deg) {
    let p = [1];
    for (let i = 0; i < deg; i++) {
      const n = new Array(p.length + 1).fill(0);
      for (let j = 0; j < p.length; j++) { n[j] ^= p[j]; n[j + 1] ^= gfMul(p[j], EXP[i]); }
      p = n;
    }
    return p;
  }
  function rsEncode(data, ecLen) {
    const gen = rsGen(ecLen), res = new Array(data.length + ecLen).fill(0);
    for (let i = 0; i < data.length; i++) res[i] = data[i];
    for (let i = 0; i < data.length; i++) {
      const f = res[i]; if (!f) continue;
      for (let j = 0; j < gen.length; j++) res[i + j] ^= gfMul(gen[j], f);
    }
    return res.slice(data.length);
  }

  function encodeMatrix(text) {
    const bytes = Array.from(new TextEncoder().encode(String(text || '')));
    let ver = 1;
    while (ver < VERSIONS.length && bytes.length + (ver < 10 ? 2 : 3) > VERSIONS[ver][1]) ver++;
    if (ver >= VERSIONS.length) ver = VERSIONS.length - 1;
    const [, dataCap, ecLen, blocks] = VERSIONS[ver];
    const maxBytes = Math.min(bytes.length, dataCap - (ver < 10 ? 2 : 3));

    const bits = [];
    const pushBits = (val, n) => { for (let i = n - 1; i >= 0; i--) bits.push((val >> i) & 1); };
    pushBits(4, 4); // Byte mode
    pushBits(maxBytes, ver < 10 ? 8 : 16);
    for (let i = 0; i < maxBytes; i++) pushBits(bytes[i], 8);
    pushBits(0, Math.min(4, dataCap * 8 - bits.length));
    while (bits.length % 8) bits.push(0);
    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) {
      let b = 0; for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j]; codewords.push(b);
    }
    let pad = 0;
    while (codewords.length < dataCap) codewords.push((pad++ & 1) ? 0x11 : 0xec);

    const bSize = Math.floor(dataCap / blocks), rem = dataCap % blocks;
    const dBlocks = [], eBlocks = [];
    let off = 0;
    for (let b = 0; b < blocks; b++) {
      const sz = bSize + (b >= blocks - rem ? 1 : 0);
      const sl = codewords.slice(off, off + sz); off += sz;
      dBlocks.push(sl); eBlocks.push(rsEncode(sl, ecLen));
    }
    const finalBytes = [];
    for (let i = 0; i < bSize + 1; i++) for (const b of dBlocks) if (i < b.length) finalBytes.push(b[i]);
    for (let i = 0; i < ecLen; i++) for (const e of eBlocks) finalBytes.push(e[i]);

    const N = ver * 4 + 17;
    const mat = Array.from({ length: N }, () => new Int8Array(N).fill(-1));
    const res = Array.from({ length: N }, () => new Uint8Array(N));
    const put = (r, c, v, lock) => { if (r >= 0 && c >= 0 && r < N && c < N) { mat[r][c] = v; if (lock) res[r][c] = 1; } };
    const finder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) for (let c = -1; c <= 7; c++) {
        const inside = r >= 0 && r <= 6 && c >= 0 && c <= 6;
        const dark = inside && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
        put(r0 + r, c0 + c, dark ? 1 : 0, true);
      }
    };
    finder(0, 0); finder(0, N - 7); finder(N - 7, 0);
    for (let i = 8; i < N - 8; i++) { put(6, i, i % 2 === 0 ? 1 : 0, true); put(i, 6, i % 2 === 0 ? 1 : 0, true); }
    put(N - 8, 8, 1, true);
    const ap = ALIGN[ver];
    for (const r of ap) for (const c of ap) {
      if ((r < 9 && c < 9) || (r < 9 && c > N - 10) || (r > N - 10 && c < 9)) continue;
      for (let dr = -2; dr <= 2; dr++) for (let dc = -2; dc <= 2; dc++)
        put(r + dr, c + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1 ? 1 : 0, true);
    }
    for (let i = 0; i < 9; i++) { if (!res[8][i]) put(8, i, 0, true); if (!res[i][8]) put(i, 8, 0, true); }
    for (let i = 0; i < 8; i++) { put(8, N - 1 - i, 0, true); if (i < 7) put(N - 1 - i, 8, 0, true); }
    if (ver >= 7) {
      let vInfo = ver;
      for (let i = 0; i < 12; i++) vInfo = (vInfo << 1) ^ ((vInfo >> 11) * 0x1f25);
      const vBits = (ver << 12) | vInfo;
      for (let i = 0; i < 18; i++) { const b = (vBits >> i) & 1; put(Math.floor(i / 3), N - 11 + (i % 3), b, true); put(N - 11 + (i % 3), Math.floor(i / 3), b, true); }
    }

    // Place data bits (mask 0: (r + c) % 2 === 0)
    const allBits = [];
    for (const byte of finalBytes) for (let i = 7; i >= 0; i--) allBits.push((byte >> i) & 1);
    let bi = 0, up = true;
    for (let c = N - 1; c > 0; c -= 2) {
      if (c === 6) c--;
      for (let k = 0; k < N; k++) {
        const r = up ? N - 1 - k : k;
        for (const dc of [0, -1]) {
          if (!res[r][c + dc]) {
            const bit = bi < allBits.length ? allBits[bi++] : 0;
            mat[r][c + dc] = bit ^ (((r + c + dc) % 2 === 0) ? 1 : 0);
          }
        }
      }
      up = !up;
    }

    // Format info: ECC-L (01) + mask 0 (000) -> BCH + XOR 0x5412 = 0x77c4 (MSB=14 .. LSB=0)
    const fmt = 0x77c4;
    for (let k = 0; k < 15; k++) {
      const b = (fmt >> k) & 1;
      if (k >= 9) mat[8][14 - k] = b;
      else if (k === 8) mat[8][7] = b;
      else if (k === 7) mat[8][8] = b;
      else if (k === 6) mat[7][8] = b;
      else mat[k][8] = b;
      if (k >= 8) mat[N - 15 + k][8] = b;
      else mat[8][N - 1 - k] = b;
    }
    return mat;
  }

  function toSVG(text, fg, bg) {
    const m = encodeMatrix(text), n = m.length, pad = 4;
    let d = '';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (m[r][c] === 1) d += 'M' + (c + pad) + ',' + (r + pad) + 'h1v1h-1z';
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + (n + pad * 2) + ' ' + (n + pad * 2) + '" shape-rendering="crispEdges">' +
      '<rect width="100%" height="100%" fill="' + (bg || '#FFFFFF') + '"/><path d="' + d + '" fill="' + (fg || '#141A5E') + '"/></svg>';
  }

  function toDataURL(text, fg, bg) {
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(toSVG(text, fg, bg));
  }

  global.MCCS_QR = { encodeMatrix, toSVG, toDataURL };
})(window);
