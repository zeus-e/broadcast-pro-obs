// dock/live-chat.js — Moniteur YouTube Live & Live Chat en direct à l'écran
'use strict';

let YT_LIVE_ST = null;
let ytPinnedMsg = null;
let ytLastChatSig = '';

function ytFormatViewers(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '—';
  return Number(n).toLocaleString('fr-FR');
}

function ytCommentToLowerPayload(msg) {
  if (!msg) return null;
  const pill = msg.amount
    ? ('SUPER CHAT • ' + msg.amount)
    : 'YOUTUBE LIVE • COMMENTAIRE';
  const title = msg.author || 'Spectateur';
  const sub = msg.text || '';
  return {
    kind: 'lower',
    pill,
    title,
    sub,
    logo: (window.ST && ST.logoMode) || 'both',
    autoHide: (window.ST && ST.autoHide != null) ? ST.autoHide : 12
  };
}

function updateObsLiveHealth(d) {
  const obsEl = $('ytStatObs'), kbpsEl = $('ytStatKbps');
  if (!obsEl || !kbpsEl || !d) return;
  if (!d.connected) {
    obsEl.textContent = 'OBS non connecté';
    obsEl.style.color = 'var(--mut)';
    kbpsEl.textContent = '—';
    return;
  }
  if (d.streamReconnecting) {
    obsEl.textContent = 'RECONNEXION…';
    obsEl.style.color = 'var(--err)';
  } else if (d.streaming) {
    obsEl.textContent = '● DIRECT ' + (d.streamTimecode || '00:00:00');
    obsEl.style.color = 'var(--ok)';
  } else {
    obsEl.textContent = 'Connecté (Arrêté)';
    obsEl.style.color = 'var(--or)';
  }
  if (d.streaming) {
    const kbps = Number(d.streamKbps || 0);
    const total = Number(d.streamTotalFrames || 0);
    const skip = Number(d.streamSkippedFrames || 0);
    const pct = total > 0 ? ((skip / total) * 100).toFixed(1) : '0.0';
    kbpsEl.textContent = kbps.toLocaleString('fr-FR') + ' kb/s · ' + pct + '% perte';
    kbpsEl.style.color = (skip > 0 && Number(pct) >= 2) || Number(d.streamCongestion || 0) >= 0.5 ? 'var(--err)' : '';
  } else {
    kbpsEl.textContent = '0 kb/s';
    kbpsEl.style.color = '';
  }
}

function ytMakeMsgNode(msg, opts) {
  const isPinned = !!(opts && opts.pinned);
  const card = document.createElement('div');
  card.className = 'yt-msg' + (msg.kind === 'superchat' ? ' superchat' : '') + (isPinned ? ' pinned' : '');

  const head = document.createElement('div');
  head.className = 'yt-msg-head';

  const auth = document.createElement('b');
  auth.className = 'yt-msg-author';
  auth.textContent = msg.author || 'Anonyme';
  head.appendChild(auth);

  if (msg.role === 'owner' || msg.role === 'mod' || msg.role === 'verified' || msg.kind === 'member') {
    const tag = document.createElement('span');
    tag.className = 'yt-msg-role ' + (msg.role || msg.kind);
    tag.textContent = msg.role === 'owner' ? 'CHAÎNE'
      : msg.role === 'mod' ? 'MOD'
      : msg.role === 'verified' ? 'VÉRIFIÉ' : 'MEMBRE';
    head.appendChild(tag);
  }
  if (msg.amount) {
    const amt = document.createElement('span');
    amt.className = 'yt-msg-amt';
    amt.textContent = msg.amount;
    head.appendChild(amt);
  }
  if (msg.ts) {
    const ts = document.createElement('span');
    ts.className = 'yt-msg-ts mut';
    ts.textContent = msg.ts;
    head.appendChild(ts);
  }

  const body = document.createElement('div');
  body.className = 'yt-msg-txt';
  body.textContent = msg.text || '';

  const acts = document.createElement('div');
  acts.className = 'yt-msg-acts';

  const bPrev = document.createElement('button');
  bPrev.type = 'button';
  bPrev.className = 'sm';
  bPrev.textContent = '👁 Aperçu';
  bPrev.title = 'Charger ce commentaire en Aperçu';
  bPrev.onclick = () => {
    const p = ytCommentToLowerPayload(msg);
    if (p) setPreview(p);
  };

  const bLive = document.createElement('button');
  bLive.type = 'button';
  bLive.className = 'sm go';
  bLive.textContent = '▶ Diffuser';
  bLive.title = 'Afficher ce commentaire immédiatement à l’antenne';
  bLive.onclick = () => {
    const p = ytCommentToLowerPayload(msg);
    if (p) { setPreview(p); goLive(); }
  };

  const bPin = document.createElement('button');
  bPin.type = 'button';
  bPin.className = 'sm' + (ytPinnedMsg && ytPinnedMsg.id === msg.id ? ' pri' : '');
  bPin.textContent = isPinned ? '✕ Retirer' : '★';
  bPin.title = isPinned ? 'Retirer l’épingle' : 'Épingler ce commentaire en haut';
  bPin.onclick = () => {
    ytPinnedMsg = (ytPinnedMsg && ytPinnedMsg.id === msg.id) ? null : msg;
    renderYtChat();
  };

  acts.appendChild(bPrev);
  acts.appendChild(bLive);
  acts.appendChild(bPin);

  card.appendChild(head);
  card.appendChild(body);
  card.appendChild(acts);
  return card;
}

function renderYtChat() {
  const pinBox = $('ytPinnedBox'), list = $('ytChatList');
  if (!list || !pinBox) return;

  const msgs = (YT_LIVE_ST && Array.isArray(YT_LIVE_ST.messages)) ? YT_LIVE_ST.messages : [];
  const q = ($('ytChatFilter') ? $('ytChatFilter').value : '').trim().toLowerCase();
  const roleF = $('ytChatRole') ? $('ytChatRole').value : '';
  const filtered = msgs.filter(m => {
    if (roleF === 'superchat' && m.kind !== 'superchat') return false;
    if (roleF === 'mod' && m.role !== 'mod' && m.role !== 'owner') return false;
    if (!q) return true;
    return ((m.author || '') + ' ' + (m.text || '')).toLowerCase().includes(q);
  });

  const conn = !!(YT_LIVE_ST && YT_LIVE_ST.connected);
  const avail = !!(YT_LIVE_ST && YT_LIVE_ST.chatAvailable);
  const pinId = ytPinnedMsg ? (ytPinnedMsg.id || '') : '';
  const firstId = filtered.length ? (filtered[0].id || '') : '';
  const lastId = filtered.length ? (filtered[filtered.length - 1].id || '') : '';
  const sig = [conn, avail, pinId, q, roleF, filtered.length, firstId, lastId].join('|');
  if (sig === ytLastChatSig) return;
  ytLastChatSig = sig;

  pinBox.innerHTML = '';
  if (ytPinnedMsg) {
    const lbl = document.createElement('div');
    lbl.className = 'mut';
    lbl.style.marginBottom = '4px';
    lbl.textContent = '★ Commentaire épinglé';
    pinBox.appendChild(lbl);
    pinBox.appendChild(ytMakeMsgNode(ytPinnedMsg, { pinned: true }));
    pinBox.style.display = 'block';
  } else {
    pinBox.style.display = 'none';
  }

  list.innerHTML = '';
  if (!filtered.length) {
    const empty = document.createElement('div');
    empty.className = 'mut';
    empty.style.padding = '14px';
    empty.style.textAlign = 'center';
    if (conn) {
      empty.textContent = avail
        ? 'En attente de nouveaux messages dans le chat YouTube…'
        : 'Chat en direct indisponible ou désactivé sur ce flux YouTube.';
    } else {
      empty.textContent = 'Collez le lien de votre direct ou votre @chaîne ci-dessus puis cliquez sur ▶ Connecter.';
    }
    list.appendChild(empty);
    return;
  }

  for (let i = filtered.length - 1; i >= 0; i--) {
    list.appendChild(ytMakeMsgNode(filtered[i]));
  }
}

function applyYtLiveStatus(st) {
  if (!st || typeof st !== 'object') return;
  YT_LIVE_ST = st;

  if ($('ytLiveSrc') && st.source && !$('ytLiveSrc').value.trim()) {
    $('ytLiveSrc').value = st.source;
  }

  const pill = $('ytViewPill');
  if (pill) {
    if (st.connected && st.viewers !== null && st.viewers !== undefined) {
      pill.textContent = ytFormatViewers(st.viewers) + ' spect.';
      pill.className = 'badge' + (st.live ? ' ok' : '');
    } else if (st.connected && st.live) {
      pill.textContent = 'LIVE YT';
      pill.className = 'badge ok';
    } else {
      pill.textContent = '— spect.';
      pill.className = 'badge';
    }
  }

  const stEl = $('ytStatState');
  if (stEl) {
    if (!st.connected) {
      stEl.textContent = 'HORS LIGNE';
      stEl.className = 'badge';
    } else if (st.live) {
      stEl.textContent = '● EN DIRECT';
      stEl.className = 'badge ok';
    } else if (st.isReplay) {
      stEl.textContent = 'REPLAY / TERMINÉ';
      stEl.className = 'badge';
    } else {
      stEl.textContent = 'PROGRAMMÉ / PRÊT';
      stEl.className = 'badge';
    }
  }

  if ($('ytStatViewers')) {
    const vTxt = ytFormatViewers(st.viewers);
    $('ytStatViewers').textContent = st.likes ? (vTxt + ' · ♥ ' + st.likes) : vTxt;
  }

  const meta = $('ytLiveMeta');
  if (meta) {
    meta.style.display = st.connected ? 'flex' : 'none';
    if ($('ytLiveTitle')) $('ytLiveTitle').textContent = st.title || st.videoId || '—';
    if ($('ytLiveChan')) $('ytLiveChan').textContent = st.channelName ? ('· ' + st.channelName) : '';
    if ($('ytLiveLink')) $('ytLiveLink').href = st.watchUrl || '#';
  }

  if ($('btnYtLiveRef')) $('btnYtLiveRef').style.display = st.connected ? '' : 'none';
  if ($('btnYtLiveDisc')) $('btnYtLiveDisc').style.display = st.connected ? '' : 'none';

  const errEl = $('ytLiveErr');
  if (errEl) {
    errEl.textContent = st.error || '';
    errEl.style.display = st.error ? 'block' : 'none';
  }

  renderYtChat();
}

async function ytLiveAction(action, extra) {
  const payload = Object.assign({ action }, extra || {});
  try {
    const r = await fetch('/api/yt-live', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const d = await r.json();
    if (!r.ok || !d.ok) {
      toast(d.error || 'Impossible de joindre YouTube Live.', true);
      return null;
    }
    applyYtLiveStatus(d);
    return d;
  } catch (e) {
    toast('Erreur réseau vers le serveur local.', true);
    return null;
  }
}

async function loadYtLive() {
  if (!location.protocol.startsWith('http')) return;
  try {
    const r = await fetch('/api/yt-live', { cache: 'no-store' });
    if (!r.ok) return;
    const d = await r.json();
    if (d && d.ok) applyYtLiveStatus(d);
  } catch (e) {}
}

(function wireYtLiveUI() {
  const inp = $('ytLiveSrc');
  if (inp && !inp.value) {
    const saved = MCCS.ls.get('mccs.ytLiveSrc', '');
    if (saved) inp.value = saved;
  }
  const doConn = async () => {
    const src = (inp ? inp.value : '').trim();
    if (!src) { toast('Entrez un lien YouTube, @chaîne ou ID vidéo.', true); return; }
    MCCS.ls.set('mccs.ytLiveSrc', src);
    const btn = $('btnYtLiveConn');
    if (btn) { btn.disabled = true; btn.textContent = 'Connexion…'; }
    try {
      const res = await ytLiveAction('connect', { source: src });
      if (res) toast(res.live ? 'YouTube Live connecté !' : 'Page YouTube chargée.');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '▶ Connecter'; }
    }
  };
  if ($('btnYtLiveConn')) $('btnYtLiveConn').onclick = doConn;
  if (inp) inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); doConn(); } });
  if ($('btnYtLiveRef')) $('btnYtLiveRef').onclick = () => ytLiveAction('refresh');
  if ($('btnYtLiveDisc')) $('btnYtLiveDisc').onclick = () => ytLiveAction('disconnect');
  if ($('btnYtChatClear')) $('btnYtChatClear').onclick = () => { ytPinnedMsg = null; ytLiveAction('clear'); };
  if ($('ytChatFilter')) $('ytChatFilter').oninput = renderYtChat;
  if ($('ytChatRole')) $('ytChatRole').onchange = renderYtChat;
})();
