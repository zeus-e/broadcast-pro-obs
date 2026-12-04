// dock/intercom.js — Messagerie Wi-Fi Équipe & Chaire (côté Régie)
'use strict';

let IC_ST = null;
let icEs = null;
let icRoom = { type: 'group', id: 'grp_general' };
const icUnread = {};

function icRoomKey(type, targetId) {
  if (type === 'group') return targetId;
  const ids = ['regie', targetId].sort();
  return 'dm:' + ids[0] + ':' + ids[1];
}

function icUpdateTabBadge() {
  const badge = $('icUnreadBadge');
  if (!badge) return;
  const total = Object.values(icUnread).reduce((a, b) => a + (b || 0), 0);
  badge.textContent = total > 99 ? '99+' : String(total);
  badge.style.display = total > 0 ? 'inline-flex' : 'none';
}

async function icAdmin(action, payload) {
  const r = await fetch('/api/intercom/admin', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(Object.assign({ action }, payload || {}))
  });
  const d = await r.json();
  if (!r.ok || !d.ok) {
    toast(d.error || 'Action Intercom impossible.', true);
    return null;
  }
  if (d.state) {
    IC_ST = d.state;
    renderIntercomDock();
  }
  return d;
}

function icRenderCredNotice(name, roleLabel, pin) {
  const box = $('icCredBox');
  if (!box) return;
  box.innerHTML = '';
  const txt = document.createElement('span');
  txt.textContent = 'Compte prêt : ' + name + ' (' + roleLabel + ') — Code PIN : ';
  const code = document.createElement('b');
  code.style.color = 'var(--or)';
  code.textContent = pin;
  const cp = document.createElement('button');
  cp.type = 'button';
  cp.className = 'sm fix';
  cp.textContent = '📋 Copier';
  cp.onclick = async () => {
    try {
      await navigator.clipboard.writeText(name + ' — Code PIN : ' + pin);
      toast('Accès copié.');
    } catch (e) {}
  };
  box.appendChild(txt);
  box.appendChild(code);
  box.appendChild(cp);
  box.style.display = 'flex';
}

function renderIntercomAdmin() {
  if (!IC_ST) return;
  const mList = $('icMembersList');
  if (mList) {
    mList.innerHTML = '';
    const customMembers = (IC_ST.members || []).filter(m => !m.builtin);
    if (!customMembers.length) {
      const em = document.createElement('div');
      em.className = 'mut';
      em.textContent = 'Aucun membre ajouté (ajoutez modérateur, musiciens, chantres, sono…).';
      mList.appendChild(em);
    } else {
      customMembers.forEach(m => {
        const row = document.createElement('div');
        row.className = 'ic-adm-row';
        const dot = document.createElement('span');
        dot.className = 'ic-dot' + (m.online ? ' on' : '');
        const lbl = document.createElement('b');
        lbl.textContent = m.name;
        const rl = document.createElement('span');
        rl.className = 'mut';
        rl.textContent = m.roleLabel || m.role;
        const sp = document.createElement('span');
        sp.style.flex = '1';
        const bPin = document.createElement('button');
        bPin.type = 'button';
        bPin.className = 'sm fix';
        bPin.textContent = '🔑 PIN';
        bPin.title = 'Générer un nouveau code PIN';
        bPin.onclick = async () => {
          const res = await icAdmin('reset_pin', { memberId: m.id });
          if (res && res.pin) icRenderCredNotice(m.name, m.roleLabel || m.role, res.pin);
        };
        const bDel = document.createElement('button');
        bDel.type = 'button';
        bDel.className = 'sm stop fix';
        bDel.textContent = '✕';
        bDel.onclick = () => icAdmin('delete_member', { memberId: m.id });
        row.appendChild(dot); row.appendChild(lbl); row.appendChild(rl); row.appendChild(sp);
        row.appendChild(bPin); row.appendChild(bDel);
        mList.appendChild(row);
      });
    }
  }

  const pick = $('icGrpMembersPick');
  if (pick) {
    const prevChecked = new Set([...pick.querySelectorAll('input:checked')].map(i => i.value));
    pick.innerHTML = '';
    (IC_ST.members || []).filter(m => !m.builtin).forEach(m => {
      const lb = document.createElement('label');
      lb.className = 'fix';
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.value = m.id;
      cb.checked = prevChecked.has(m.id);
      lb.appendChild(cb);
      lb.appendChild(document.createTextNode(' ' + m.name));
      pick.appendChild(lb);
    });
  }

  const gList = $('icGroupsList');
  if (gList) {
    gList.innerHTML = '';
    (IC_ST.groups || []).forEach(g => {
      const row = document.createElement('div');
      row.className = 'ic-adm-row';
      const nm = document.createElement('b');
      nm.textContent = (g.icon || '💬') + ' ' + g.name;
      const scope = document.createElement('span');
      scope.className = 'mut';
      scope.textContent = (g.memberIds && g.memberIds.includes('*'))
        ? 'Tous les membres'
        : ((g.memberIds || []).length + ' membre(s)');
      const sp = document.createElement('span');
      sp.style.flex = '1';
      row.appendChild(nm); row.appendChild(scope); row.appendChild(sp);
      if (!g.builtin) {
        const bDel = document.createElement('button');
        bDel.type = 'button';
        bDel.className = 'sm stop fix';
        bDel.textContent = '✕';
        bDel.onclick = async () => {
          await icAdmin('delete_group', { groupId: g.id });
          if (icRoom.type === 'group' && icRoom.id === g.id) icRoom = { type: 'group', id: 'grp_general' };
        };
        row.appendChild(bDel);
      }
      gList.appendChild(row);
    });
  }
}

function renderIntercomDock() {
  if (!IC_ST) return;
  const onlineMembers = (IC_ST.members || []).filter(m => m.online && !m.builtin);
  if ($('icOnlineSummary')) {
    $('icOnlineSummary').textContent = onlineMembers.length + ' membre(s) en ligne · Messages effacés au redémarrage';
  }

  const side = $('icDockSide');
  if (side) {
    side.innerHTML = '';
    const hg = document.createElement('div');
    hg.className = 'ic-side-h';
    hg.textContent = 'Groupes';
    side.appendChild(hg);
    (IC_ST.groups || []).forEach(g => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'ic-room-btn' + (icRoom.type === 'group' && icRoom.id === g.id ? ' on' : '');
      const txt = document.createElement('span');
      txt.textContent = (g.icon || '💬') + ' ' + g.name;
      b.appendChild(txt);
      if (icUnread[g.id] > 0) {
        const u = document.createElement('span');
        u.className = 'ic-unread';
        u.textContent = String(icUnread[g.id]);
        b.appendChild(u);
      }
      b.onclick = () => { icRoom = { type: 'group', id: g.id }; icUnread[g.id] = 0; icUpdateTabBadge(); renderIntercomDock(); };
      side.appendChild(b);
    });

    const hm = document.createElement('div');
    hm.className = 'ic-side-h';
    hm.textContent = 'Privé (1-à-1)';
    side.appendChild(hm);
    (IC_ST.members || []).filter(m => !m.builtin).forEach(m => {
      const rk = icRoomKey('dm', m.id);
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'ic-room-btn' + (icRoom.type === 'dm' && icRoom.id === m.id ? ' on' : '');
      const dot = document.createElement('span');
      dot.className = 'ic-dot' + (m.online ? ' on' : '');
      const col = document.createElement('span');
      col.style.cssText = 'display:flex;flex-direction:column;text-align:left;min-width:0;flex:1';
      const nm = document.createElement('b');
      nm.textContent = m.name;
      const rl = document.createElement('span');
      rl.className = 'mut';
      rl.style.fontSize = '10.5px';
      rl.textContent = m.roleLabel || m.role;
      col.appendChild(nm); col.appendChild(rl);
      b.appendChild(dot); b.appendChild(col);
      if (icUnread[rk] > 0) {
        const u = document.createElement('span');
        u.className = 'ic-unread';
        u.textContent = String(icUnread[rk]);
        b.appendChild(u);
      }
      b.onclick = () => { icRoom = { type: 'dm', id: m.id }; icUnread[rk] = 0; icUpdateTabBadge(); renderIntercomDock(); };
      side.appendChild(b);
    });
  }

  const titleEl = $('icRoomTitle'), subEl = $('icRoomSub'), feed = $('icDockFeed');
  const rk = icRoomKey(icRoom.type, icRoom.id);
  if (icRoom.type === 'group') {
    const g = (IC_ST.groups || []).find(x => x.id === icRoom.id);
    if (titleEl) titleEl.textContent = g ? ((g.icon || '💬') + ' ' + g.name) : icRoom.id;
    if (subEl) subEl.textContent = 'Groupe permanent';
  } else {
    const m = (IC_ST.members || []).find(x => x.id === icRoom.id);
    if (titleEl) titleEl.textContent = m ? m.name : icRoom.id;
    if (subEl) subEl.textContent = m ? ((m.online ? '● En ligne · ' : '○ Hors ligne · ') + (m.roleLabel || m.role)) : '';
  }

  if (feed) {
    feed.innerHTML = '';
    const msgs = (IC_ST.rooms && IC_ST.rooms[rk]) || [];
    if (!msgs.length) {
      const em = document.createElement('div');
      em.className = 'mut';
      em.style.cssText = 'text-align:center;padding:18px';
      em.textContent = 'Aucun message dans ce salon.';
      feed.appendChild(em);
    } else {
      msgs.forEach(m => {
        const card = document.createElement('div');
        card.className = 'ic-msg' + (m.fromId === 'regie' ? ' self' : '') + (m.urgent ? ' urgent' : '');
        const head = document.createElement('div');
        head.className = 'ic-msg-h';
        const auth = document.createElement('b');
        auth.textContent = m.fromName || '';
        const rl = document.createElement('span');
        rl.className = 'badge';
        rl.textContent = m.fromRoleLabel || m.fromRole || '';
        const ts = document.createElement('span');
        ts.className = 'mut';
        ts.textContent = m.timeStr || '';
        head.appendChild(auth); head.appendChild(rl);
        if (m.urgent) {
          const u = document.createElement('span');
          u.className = 'badge err';
          u.textContent = '⚡ URGENT';
          head.appendChild(u);
        }
        head.appendChild(ts);
        const body = document.createElement('div');
        body.className = 'ic-msg-t';
        body.textContent = m.text || '';
        card.appendChild(head); card.appendChild(body);
        feed.appendChild(card);
      });
      feed.scrollTop = feed.scrollHeight;
    }
  }

  renderIntercomAdmin();
  icUpdateTabBadge();
}

async function icSendFromDock(txt, urgent) {
  if (!txt) return;
  const r = await fetch('/api/intercom/send', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ roomType: icRoom.type, targetId: icRoom.id, text: txt, urgent: !!urgent })
  });
  if (!r.ok) toast('Envoi impossible.', true);
}

function connectIntercomSSE() {
  if (!location.protocol.startsWith('http') || !('EventSource' in window)) return;
  if (icEs) { icEs.close(); icEs = null; }
  icEs = new EventSource('/api/intercom/events');
  icEs.onmessage = ev => {
    try {
      const m = JSON.parse(ev.data);
      if (m.t === 'hello' && m.state) {
        IC_ST = m.state;
        renderIntercomDock();
      } else if (m.t === 'directory' && IC_ST) {
        if (Array.isArray(m.members)) IC_ST.members = m.members;
        if (Array.isArray(m.groups)) IC_ST.groups = m.groups;
        renderIntercomDock();
      } else if (m.t === 'msg' && m.message) {
        if (!IC_ST) IC_ST = { members: [], groups: [], rooms: {} };
        if (!IC_ST.rooms) IC_ST.rooms = {};
        const arr = (IC_ST.rooms[m.roomId] = IC_ST.rooms[m.roomId] || []);
        if (!arr.some(x => x.id === m.message.id)) arr.push(m.message);
        if (arr.length > 120) arr.shift();
        const curRk = icRoomKey(icRoom.type, icRoom.id);
        const onIntercomTab = typeof activeTab !== 'undefined' && activeTab === 8;
        if (m.message.fromId !== 'regie' && (!onIntercomTab || m.roomId !== curRk)) {
          icUnread[m.roomId] = (icUnread[m.roomId] || 0) + 1;
          if (!onIntercomTab) toast('💬 ' + m.message.fromName + ' : ' + m.message.text.slice(0, 60));
        }
        renderIntercomDock();
      } else if (m.t === 'cleared' && IC_ST) {
        IC_ST.rooms = {};
        Object.keys(icUnread).forEach(k => delete icUnread[k]);
        renderIntercomDock();
      }
    } catch (e) {}
  };
  icEs.onerror = () => {
    if (icEs) { icEs.close(); icEs = null; }
    setTimeout(() => { if (SESSION.role === 'operator') connectIntercomSSE(); }, 3000);
  };
}

async function initIntercomDock() {
  if (!location.protocol.startsWith('http')) return;
  try {
    const r = await fetch('/api/intercom/state', { cache: 'no-store' });
    if (r.ok) {
      const d = await r.json();
      if (d && d.ok) { IC_ST = d; renderIntercomDock(); }
    }
  } catch (e) {}
  connectIntercomSSE();
}

(function wireIntercomDock() {
  const sendNow = async () => {
    const inp = $('icDockTxt');
    if (!inp) return;
    const val = inp.value.trim();
    if (!val) return;
    inp.value = '';
    const urg = $('icDockUrgent') ? $('icDockUrgent').checked : false;
    if ($('icDockUrgent')) $('icDockUrgent').checked = false;
    await icSendFromDock(val, urg);
  };
  if ($('btnIcSend')) $('btnIcSend').onclick = sendNow;
  if ($('icDockTxt')) $('icDockTxt').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); sendNow(); } });

  if ($('btnIcClear')) $('btnIcClear').onclick = () => icAdmin('clear_messages');
  if ($('btnIcWifi')) $('btnIcWifi').onclick = () => {
    if (typeof WIFI_UI !== 'undefined') WIFI_UI.tab = 'intercom';
    if ($('btnWifiQuick')) $('btnWifiQuick').click();
  };

  if ($('btnIcAddMember')) $('btnIcAddMember').onclick = async () => {
    const name = ($('icNewName') ? $('icNewName').value : '').trim();
    const role = $('icNewRole') ? $('icNewRole').value : 'musicien';
    const pin = ($('icNewPin') ? $('icNewPin').value : '').trim();
    const res = await icAdmin('add_member', { name, role, pin });
    if (res && res.member) {
      if ($('icNewName')) $('icNewName').value = '';
      if ($('icNewPin')) $('icNewPin').value = '';
      icRenderCredNotice(res.member.name, res.member.roleLabel || res.member.role, res.pin);
    }
  };

  if ($('icGrpAll') && $('icGrpMembersPick')) {
    $('icGrpAll').onchange = () => {
      $('icGrpMembersPick').style.display = $('icGrpAll').checked ? 'none' : 'flex';
    };
  }
  if ($('btnIcAddGroup')) $('btnIcAddGroup').onclick = async () => {
    const name = ($('icGrpName') ? $('icGrpName').value : '').trim();
    const icon = ($('icGrpIcon') ? $('icGrpIcon').value : '💬').trim();
    const all = $('icGrpAll') ? $('icGrpAll').checked : true;
    const mids = all ? ['*'] : [...document.querySelectorAll('#icGrpMembersPick input:checked')].map(i => i.value);
    const res = await icAdmin('add_group', { name, icon, memberIds: mids });
    if (res && res.group) {
      if ($('icGrpName')) $('icGrpName').value = '';
      toast('Groupe créé : ' + res.group.name);
    }
  };

  const tab8Btn = document.querySelector('#tabs button[data-tab="8"]');
  if (tab8Btn) {
    tab8Btn.addEventListener('click', () => {
      const curRk = icRoomKey(icRoom.type, icRoom.id);
      icUnread[curRk] = 0;
      icUpdateTabBadge();
      if ($('icDockSide')) renderIntercomDock();
    });
  }
})();
