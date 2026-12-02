// Test d'intégration via Chrome DevTools Protocol (Node 22+, Chrome installé) : node tests/cdp_test.js <dossier_captures>
const { spawn } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');
const OUT = process.argv[2] || os.tmpdir();
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const PORT = 9333, BASE = 'http://localhost:8800';
const sleep = ms => new Promise(r => setTimeout(r, ms));
let failures = 0;
const check = (label, cond, extra) => { if (!cond) failures++; console.log((cond ? 'OK   ' : 'FAIL ') + label + (extra !== undefined ? '  → ' + JSON.stringify(extra) : '')); };

async function openPage(url, w, h) {
  const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(url)}`, { method: 'PUT' });
  const t = await r.json();
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(res => ws.onopen = res);
  let id = 0; const pend = new Map(), errors = [];
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
    else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception ? m.params.exceptionDetails.exception.description : m.params.exceptionDetails.text);
    else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push('console.error: ' + m.params.args.map(a => a.value || a.description).join(' '));
  };
  const send = (method, params = {}) => new Promise(res => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  await send('Runtime.enable'); await send('Page.enable'); await send('DOM.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  const ev = async expr => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails.exception && r.result.exceptionDetails.exception.description)); return r.result.result.value; };
  const shot = async name => { const r = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(path.join(OUT, name + '.png'), Buffer.from(r.result.data, 'base64')); };
  const key = async (k, code, vk) => { for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code: code || k, windowsVirtualKeyCode: vk, text: k.length === 1 ? k : undefined }); };
  const upload = async (sel, file) => { const doc = await send('DOM.getDocument'); const n = await send('DOM.querySelector', { nodeId: doc.result.root.nodeId, selector: sel }); await send('DOM.setFileInputFiles', { files: [file], nodeId: n.result.nodeId }); };
  return { send, ev, shot, key, upload, errors, ws };
}

(async () => {
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'cdp-'));
  const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--disable-gpu', 'about:blank'], { stdio: 'ignore' });
  for (let i = 0; i < 40; i++) { try { await fetch(`http://127.0.0.1:${PORT}/json/version`); break; } catch (e) { await sleep(250); } }
  try {
    const dock = await openPage(BASE + '/dock.html', 560, 1100);
    await sleep(2000);
    check('dock : aucune erreur JS au chargement', dock.errors.length === 0, dock.errors);
    check('dock : Bibles listées', (await dock.ev("document.getElementById('selV1').options.length")) === 2);

    // --- Parole ---
    await dock.ev("(()=>{const i=document.getElementById('refInput');i.value='Jean 3:16';i.dispatchEvent(new Event('input'))})()");
    await sleep(1200);
    check('Parole : aperçu = Jean 3:16', (await dock.ev("document.getElementById('prevInfo').textContent")).startsWith('Jean 3:16'));
    await dock.ev("(()=>{const c=document.getElementById('chkDual');c.click();})()");
    await sleep(700);
    const info = await dock.ev("document.getElementById('prevInfo').textContent");
    check('Double Bible : en-tête bilingue « Jean • Yoane »', info.includes('Jean • Yoane 3:16'), info);
    await dock.ev("(()=>{const i=document.getElementById('refInput');i.value='Masese 26:25';i.dispatchEvent(new Event('input'))})()");
    await sleep(1000);
    check('Référence lingala « Masese 26:25 »', (await dock.ev("document.getElementById('prevInfo').textContent")).includes('Proverbes • Masese 26:25'));
    await dock.shot('01_dock_parole_apercu');
    check('Rien à l\'antenne avant confirmation', (await dock.ev("document.getElementById('liveInfo').textContent")) === '');
    await dock.ev("document.activeElement.blur(); document.body.focus()");
    await dock.key('ArrowDown', 'ArrowDown', 40); await sleep(900);
    check('↓ : verset suivant en aperçu', (await dock.ev("document.getElementById('prevInfo').textContent")).includes('26:26'));
    await dock.key('Enter', 'Enter', 13); await sleep(900);
    check('Entrée : envoi à l\'antenne', (await dock.ev("document.getElementById('liveInfo').textContent")).includes('26:26'));
    await dock.shot('02_dock_parole_direct');
    await dock.key('Escape', 'Escape', 27); await sleep(500);
    check('Échap : écran effacé', (await dock.ev("document.getElementById('liveInfo').textContent")) === '');
    await dock.ev("(()=>{const i=document.getElementById('refInput');i.value='Romains 8:28-30';i.dispatchEvent(new Event('input'))})()");
    await sleep(900);
    await dock.ev("(()=>{const i=document.getElementById('refInput');i.value='serpent désert';i.dispatchEvent(new Event('input'))})()");
    await sleep(1000);
    check('Recherche plein texte « serpent désert »', (await dock.ev("document.querySelectorAll('#results .it').length")) === 1);

    // --- Louange ---
    await dock.ev("document.querySelector('[data-tab=\"1\"]').click()");
    await dock.upload('#fileSongs', 'C:/Users/Adonai/.gemini/antigravity/brain/db67abd6-0038-46f8-8bce-369a88c1e22f/browser_sandbox/uploads/Gloire a Dieu.txt');
    await sleep(900);
    check('Louange : chant importé', (await dock.ev("document.querySelectorAll('#songList .it').length")) === 1);
    await dock.ev("document.querySelector('#songList .it').click()"); await sleep(500);
    check('Louange : 4 unités (2 lignes)', (await dock.ev("document.querySelectorAll('#unitList .it').length")) === 4, await dock.ev("document.querySelectorAll('#unitList .it').length"));
    await dock.ev("document.getElementById('songMode').value='1';document.getElementById('songMode').dispatchEvent(new Event('change'))"); await sleep(400);
    check('Louange : 1 ligne → 7 unités', (await dock.ev("document.querySelectorAll('#unitList .it').length")) === 7);
    await dock.key('ArrowDown', 'ArrowDown', 40); await sleep(500);
    check('Louange : ↓ avance (aperçu)', (await dock.ev("document.getElementById('prevInfo').textContent")).includes('Paix sur la terre'));
    await dock.shot('03_dock_louange');

    // --- Orateur & bandeaux ---
    await dock.ev("document.querySelector('[data-tab=\"2\"]').click()");
    await dock.ev("(()=>{document.getElementById('spName').value='Jean Dupont';document.getElementById('btnAddSpeaker').click()})()"); await sleep(600);
    await dock.ev("document.querySelector('#speakers .chip').click()"); await sleep(500);
    check('Orateur : bandeau en aperçu', (await dock.ev("document.getElementById('prevInfo').textContent")).includes('Pasteur Jean Dupont'));
    await dock.ev("document.querySelectorAll('#presets .card')[0].querySelector('[data-a=live]').click()"); await sleep(1200);
    check('Bandeau Bienvenue à l\'antenne', (await dock.ev("document.getElementById('liveInfo').textContent")).includes('BIENVENUE'));
    await dock.shot('04_dock_bandeaux');
    check('Bandeau Annonces : prochain créneau', (await dock.ev("document.querySelectorAll('#presets .card')[5].querySelectorAll('input')[2].value")).length > 5);

    // --- Programme ---
    await dock.ev("document.querySelector('[data-tab=\"3\"]').click()"); await sleep(500);
    await dock.ev("(()=>{const i=document.querySelector('#pgDays .dayrow input[data-f=time]');i.value='20h-22h';i.dispatchEvent(new Event('input'))})()"); await sleep(500);
    await dock.ev("document.getElementById('pgAdd').click()"); await sleep(400);
    const png = await dock.ev("document.querySelector('#progFrame iframe').contentWindow.exportProgrammeBlob().then(b=>b.size+':'+b.type)");
    check('Export PNG du programme', /^\d{5,}:image\/png$/.test(png), png);
    await dock.shot('05_dock_programme');

    // --- Style & micro ---
    await dock.ev("document.querySelector('[data-tab=\"4\"]').click()"); await sleep(400);
    await dock.shot('06_dock_style_micro');

    // --- overlay plein écran (source OBS) ---
    const ov = await openPage(BASE + '/overlay.html', 1920, 1080);
    await ov.send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 235, g: 235, b: 225, a: 255 } });
    await sleep(1200);
    await dock.ev("document.querySelector('[data-tab=\"0\"]').click(); (()=>{const i=document.getElementById('refInput');i.value='Romains 8:28-30';i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))})()"); await sleep(800);
    await dock.ev("document.getElementById('btnLive').click()"); await sleep(1200);
    check('overlay.html : aucune erreur', ov.errors.length === 0, ov.errors);
    check('overlay.html : verset affiché', (await ov.ev("document.getElementById('verse').classList.contains('on') && document.querySelectorAll('#verse .v').length")) === 2);
    await ov.shot('10_overlay_versets_fond_clair');
    await dock.ev("document.querySelector('[data-tab=\"1\"]').click(); document.querySelector('#unitList .it:nth-child(3)').click(); document.getElementById('btnLive').click()"); await sleep(1200);
    await ov.shot('11_overlay_chant');
    await dock.ev("document.querySelector('[data-tab=\"2\"]').click(); document.querySelectorAll('#presets .card')[1].querySelector('[data-a=live]').click()"); await sleep(1500);
    await ov.shot('12_overlay_bandeau_orateur');
    check('overlay.html : bandeau visible (transform nul)', (await ov.ev("(()=>{const e=document.getElementById('lower');return e.classList.contains('on')&&getComputedStyle(e).transform==='none'&&e.getBoundingClientRect().left>=0})()")) === true);
    await dock.ev("(()=>{const i=document.querySelectorAll('#presets .card')[1].querySelector('input[data-f=sub]');i.value='Thème du jour en direct';i.dispatchEvent(new Event('input'))})()"); await sleep(500);
    check('overlay.html : bandeau modifiable pendant affichage', (await ov.ev("document.querySelector('#lower .sub').textContent")) === 'Thème du jour en direct');

    const pg = await openPage(BASE + '/programme.html', 1920, 1080);
    await sleep(1500);
    check('programme.html : aucune erreur', pg.errors.length === 0, pg.errors);
    check('programme.html : 6 cartes (5 + ajoutée)', (await pg.ev("document.querySelectorAll('.card').length")) === 6);
    await pg.shot('13_programme');
    await dock.ev("document.querySelector('[data-tab=\"3\"]').click(); (()=>{const i=document.getElementById('pgTheme');i.value='THÈME MODIFIÉ EN DIRECT';i.dispatchEvent(new Event('input'))})()"); await sleep(700);
    check('programme.html : mise à jour live du thème', (await pg.ev("document.getElementById('theme').textContent")) === 'THÈME MODIFIÉ EN DIRECT');
    check('dock : aucune erreur JS finale', dock.errors.length === 0, dock.errors);
  } catch (e) { failures++; console.log('EXCEPTION', e.message); }
  chrome.kill(); console.log(failures ? `\n${failures} ÉCHEC(S)` : '\nTOUS LES TESTS PASSENT');
  process.exit(failures ? 1 : 0);
})();
