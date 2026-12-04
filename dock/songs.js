// dock/songs.js — Louange, import de chants et éditeur intégré
'use strict';

/* =====================================================================
   2. LOUANGE (+ ÉDITEUR INTÉGRÉ)
   ===================================================================== */
const Sg = { songs: [], cur: null, units: [], idx: 0, editingId: null };
async function syncSongsServer() {
  MCCS.ls.set('mccs.chants', Sg.songs);
  MCCS.send({ t: 'chants' }, { chants: Sg.songs });
}
async function loadSongs(fromSrv) {
  let list = (await MCCS.idb.all('chants')).map(x => x.value);
  const srv = MCCS.ls.get('mccs.chants', null);
  if ((fromSrv || !list.length) && Array.isArray(srv)) {
    if (fromSrv) await MCCS.idb.clear('chants');
    for (const c of srv) await MCCS.idb.put('chants', c.id, c);
    list = srv;
  }
  Sg.songs = list.sort((a, b) => a.title.localeCompare(b.title, 'fr'));
  renderSongs();
}
const parseStanzas = txt => txt.replace(/\r/g, '').split(/\n\s*\n/).map(s => s.split('\n').map(l => l.trim()).filter(Boolean)).filter(s => s.length);
async function readText(file) {
  const buf = await file.arrayBuffer();
  try { return new TextDecoder('utf-8', { fatal: true }).decode(buf).replace(/^\uFEFF/, ''); }
  catch (e) { return new TextDecoder('windows-1252').decode(buf); }
}
$('btnImportSongs').onclick = () => $('fileSongs').click();
$('fileSongs').onchange = async e => {
  for (const f of e.target.files) {
    const text = await readText(f), title = f.name.replace(/\.txt$/i, '').trim();
    await MCCS.idb.put('chants', norm(title), { id: norm(title), title, text, stanzas: parseStanzas(text), key: norm(title + ' ' + text) });
  }
  e.target.value = ''; await loadSongs(); await syncSongsServer();
};
$('btnNewSong').onclick = () => {
  Sg.editingId = null; $('songEditTitleH').textContent = 'Nouveau chant';
  $('seTitle').value = ''; $('seText').value = ''; $('songEditBox').style.display = ''; $('seTitle').focus();
};
$('btnEditSong').onclick = () => {
  if (!Sg.cur) return;
  Sg.editingId = Sg.cur.id; $('songEditTitleH').textContent = 'Modifier « ' + Sg.cur.title + ' »';
  $('seTitle').value = Sg.cur.title; $('seText').value = Sg.cur.text || ''; $('songEditBox').style.display = ''; $('seText').focus();
};
$('btnCancelSong').onclick = () => { $('songEditBox').style.display = 'none'; };
$('btnSaveSong').onclick = async () => {
  const title = $('seTitle').value.trim(), text = $('seText').value.trim();
  if (!title || !text) return;
  const id = norm(title);
  if (Sg.editingId && Sg.editingId !== id) await MCCS.idb.del('chants', Sg.editingId);
  await MCCS.idb.put('chants', id, { id, title, text, stanzas: parseStanzas(text), key: norm(title + ' ' + text) });
  $('songEditBox').style.display = 'none';
  await loadSongs(); await syncSongsServer(); selectSong(id, 0);
};
function renderSongs() {
  const q = norm($('songSearch').value), box = $('songList'); box.innerHTML = '';
  const list = Sg.songs.filter(s => !q || (s.key || norm(s.title + ' ' + s.text)).includes(q));
  if (!list.length) box.innerHTML = '<div class="it mut">' + (Sg.songs.length ? 'Aucun résultat' : 'Aucun chant : importez des fichiers .txt (strophes séparées par une ligne vide).') + '</div>';
  list.forEach(s => {
    const d = document.createElement('div'); d.className = 'it' + (Sg.cur && Sg.cur.id === s.id ? ' sel' : ''); d.textContent = s.title; d.tabIndex = 0; d.setAttribute('role', 'button');
    d.onclick = () => selectSong(s.id); box.appendChild(d);
  });
}
$('songSearch').addEventListener('input', debounce(renderSongs, 150));
$('songSearch').addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.ctrlKey) return; e.preventDefault();
  const first = $('songList').querySelector('.it:not(.mut)');
  if (Sg.cur && preview && preview.kind === 'song' && $('songSearch').dataset.done === $('songSearch').value) goLive();
  else if (first) { first.click(); $('songSearch').dataset.done = $('songSearch').value; }
});
function buildUnits() {
  Sg.units = []; if (!Sg.cur) return;
  const n = +S.songMode;
  Sg.cur.stanzas.forEach((lines, si) => {
    if (!n) Sg.units.push({ lines, si });
    else for (let i = 0; i < lines.length; i += n) Sg.units.push({ lines: lines.slice(i, i + n), si });
  });
}
function selectSong(id, idx, opts) {
  Sg.cur = Sg.songs.find(s => s.id === id) || null;
  buildUnits(); Sg.idx = idx || 0; renderSongs(); renderUnits(); pushUnit(opts);
}
function renderUnits() {
  const box = $('unitList'); box.innerHTML = '';
  $('songTitle').textContent = Sg.cur ? Sg.cur.title : 'Aucun chant sélectionné';
  let last = -1;
  Sg.units.forEach((u, i) => {
    const d = document.createElement('div'); d.className = 'it' + (i === Sg.idx ? ' sel' : ''); d.dataset.i = i; d.tabIndex = 0; d.setAttribute('role', 'button');
    d.innerHTML = '<span class="n">' + (u.si !== last ? 'S' + (u.si + 1) : '') + '</span><span class="t"></span>';
    d.lastChild.textContent = u.lines.join(' / '); last = u.si;
    d.onclick = () => { Sg.idx = i; markUnits(); pushUnit(); };
    box.appendChild(d);
  });
}
function markUnits() {
  $('unitList').childNodes.forEach(d => d.classList.toggle('sel', +d.dataset.i === Sg.idx));
  const cur = $('unitList').querySelector('.sel'); if (cur) cur.scrollIntoView({ block: 'nearest' });
}
function pushUnit(opts) {
  const u = Sg.units[Sg.idx];
  setPreview(u ? { kind: 'song', title: Sg.cur.title, lines: u.lines } : null, opts);
  updateHint();
}
function stepUnit(dir) {
  if (!Sg.units.length) return;
  const n = Sg.idx + dir; if (n < 0 || n >= Sg.units.length) return;
  Sg.idx = n; markUnits(); pushUnit();
}
$('songMode').onchange = () => { S.songMode = $('songMode').value; saveS(); const id = Sg.cur && Sg.cur.id; if (id) selectSong(id); };
$('songAlign').onchange = () => { ST.songAlign = $('songAlign').value; saveStyle(); };
$('songFont').oninput = () => { ST.songFont = +$('songFont').value; $('songFontV').textContent = ST.songFont; saveStyle(); };
$('songGrad').onchange = () => { ST.songGradient = $('songGrad').checked; saveStyle(); };
$('btnSongToCd').onclick = () => {
  if (!Sg.cur || !Sg.units.length) { toast('Sélectionnez d\'abord un chant.', true); return; }
  Sg.units.forEach((u, idx) => {
    CD.items.push({
      id: MCCS.uid(),
      type: 'song',
      label: Sg.cur.title + ' (' + (idx + 1) + '/' + Sg.units.length + ') — ' + u.lines[0].slice(0, 32),
      payload: { kind: 'song', title: Sg.cur.title, lines: u.lines }
    });
  });
  saveCd(); renderCd(); toast(Sg.units.length + ' blocs de « ' + Sg.cur.title + ' » ajoutés au conducteur.');
};
$('btnDelSong').onclick = async () => { if (Sg.cur && await askConfirm('Supprimer le chant', 'Supprimer le chant « ' + Sg.cur.title + ' » ?')) { await MCCS.idb.del('chants', Sg.cur.id); Sg.cur = null; Sg.units = []; renderUnits(); await loadSongs(); await syncSongsServer(); } };
$('btnDelAllSongs').onclick = async () => { if (Sg.songs.length && await askConfirm('Vider le recueil', 'Supprimer TOUS les chants (' + Sg.songs.length + ') ?')) { await MCCS.idb.clear('chants'); Sg.cur = null; Sg.units = []; renderUnits(); await loadSongs(); await syncSongsServer(); } };
if ($('btnSpellSong')) $('btnSpellSong').onclick = () => {
  const r1 = MCCS.spellcheckFr($('seTitle').value);
  const r2 = MCCS.spellcheckFr($('seText').value);
  const n = r1.count + r2.count;
  $('seTitle').value = r1.text;
  $('seText').value = r2.text;
  toast(n ? (n + ' correction(s) orthographique(s) appliquée(s).') : 'Orthographe déjà propre.');
};

/* --- Extraction / Transcription YouTube & Fichier Audio --- */
function openTranscribedInEditor(title, lyrics, sourceLabel) {
  Sg.editingId = null;
  $('songEditTitleH').textContent = 'Chant extrait (' + (sourceLabel || 'YouTube / Audio') + ')';
  $('seTitle').value = title || 'Nouveau chant';
  $('seText').value = lyrics || '';
  $('songEditBox').style.display = '';
  $('seText').focus();
}
function setYtBusy(on, pct) {
  $('btnYtGo').disabled = on;
  $('btnYtAudio').disabled = on;
  if ($('btnYtCancel')) $('btnYtCancel').style.display = on ? '' : 'none';
  $('ytProg').style.display = on ? '' : 'none';
  if (pct != null) $('ytProg').value = pct;
}
let ytCancelled = false;
if ($('btnYtCancel')) $('btnYtCancel').onclick = () => {
  ytCancelled = true;
  if (typeof cancelAudioTranscription === 'function') cancelAudioTranscription();
  setYtBusy(false);
  $('ytStatus').textContent = 'Transcription arrêtée (le texte déjà capturé reste dans l\'éditeur).';
};
if ($('btnSongYt')) $('btnSongYt').onclick = () => {
  const b = $('songYtBox');
  b.style.display = b.style.display === 'none' ? '' : 'none';
  if (b.style.display !== 'none') $('ytUrl').focus();
};
if ($('btnYtClose')) $('btnYtClose').onclick = () => { $('songYtBox').style.display = 'none'; };
if ($('btnYtGo')) $('btnYtGo').onclick = async () => {
  const url = ($('ytUrl').value || '').trim();
  if (!url) { toast('Collez d\'abord un lien YouTube.', true); return; }
  ytCancelled = false;
  setYtBusy(true, 10);
  $('ytStatus').textContent = 'Analyse du lien YouTube (sous-titres / paroles / audio)…';
  try {
    const r = await fetch('/api/yt-lyrics', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, mode: $('ytMode').value, lang: $('ytLang').value })
    });
    const d = await r.json();
    if (ytCancelled) return;
    if (!r.ok || !d.ok) throw new Error(d.error || 'Extraction impossible.');
    if (!d.needsWhisper && d.lyrics) {
      $('ytStatus').textContent = '✔ Paroles récupérées (' + (d.sourceLabel || 'YouTube') + '). Vérifiez puis cliquez Enregistrer.';
      openTranscribedInEditor(d.title, d.lyrics, d.sourceLabel);
      toast('Paroles extraites !');
      setYtBusy(false);
      return;
    }
    if (d.needsWhisper && d.audioUrl) {
      $('ytStatus').textContent = 'Téléchargement de la piste audio…';
      setYtBusy(true, 18);
      const ar = await fetch(d.audioUrl, { cache: 'no-store' });
      if (ytCancelled) return;
      if (!ar.ok) throw new Error('Lecture audio impossible sur le serveur local.');
      const buf = await ar.arrayBuffer();
      if (ytCancelled) return;
      openTranscribedInEditor(d.title, '', 'IA Audio Whisper — en cours…');
      const lyrics = await transcribeAudioArrayBuffer(buf, {
        lang: $('ytLang').value,
        model: $('ytModel').value,
        onStatus: s => { if (!ytCancelled) $('ytStatus').textContent = s; },
        onProgress: p => { if (!ytCancelled) setYtBusy(true, p); },
        onPartial: txt => { if (!ytCancelled && txt) { $('seText').value = txt; $('seText').scrollTop = $('seText').scrollHeight; } }
      });
      if (ytCancelled) return;
      if (!lyrics) throw new Error('Aucune parole audible détectée dans cette piste audio.');
      $('ytStatus').textContent = '✔ Transcription IA terminée. Relisez/ajustez puis cliquez Enregistrer.';
      openTranscribedInEditor(d.title, lyrics, 'IA Audio Whisper');
      toast('Chant transcrit par IA !');
    }
  } catch (e) {
    if (!ytCancelled) {
      $('ytStatus').textContent = '⚠ ' + e.message;
      toast(e.message, true);
    }
  }
  setYtBusy(false);
};
if ($('ytUrl')) $('ytUrl').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); $('btnYtGo').click(); }
});
if ($('btnYtAudio')) $('btnYtAudio').onclick = () => $('fileYtAudio').click();
if ($('fileYtAudio')) $('fileYtAudio').onchange = async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  ytCancelled = false;
  setYtBusy(true, 10);
  $('ytStatus').textContent = 'Lecture de « ' + f.name + ' »…';
  try {
    const buf = await f.arrayBuffer();
    if (ytCancelled) return;
    const title = f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
    openTranscribedInEditor(title, '', 'Audio local IA — en cours…');
    const lyrics = await transcribeAudioArrayBuffer(buf, {
      lang: $('ytLang').value,
      model: $('ytModel').value,
      onStatus: s => { if (!ytCancelled) $('ytStatus').textContent = s; },
      onProgress: p => { if (!ytCancelled) setYtBusy(true, p); },
      onPartial: txt => { if (!ytCancelled && txt) { $('seText').value = txt; $('seText').scrollTop = $('seText').scrollHeight; } }
    });
    if (ytCancelled) return;
    if (!lyrics) throw new Error('Aucune parole détectée dans ce fichier audio.');
    $('ytStatus').textContent = '✔ Audio local transcrit. Relisez/ajustez puis cliquez Enregistrer.';
    openTranscribedInEditor(title, lyrics, 'Audio local IA');
    toast('Fichier audio transcrit !');
  } catch (err) {
    if (!ytCancelled) {
      $('ytStatus').textContent = '⚠ ' + err.message;
      toast(err.message, true);
    }
  }
  setYtBusy(false);
};

