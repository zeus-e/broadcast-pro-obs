/* sw.js — Service worker : met en cache (une seule fois) la bibliothèque de reconnaissance vocale
   (@huggingface/transformers + moteur WASM) servie par jsDelivr, pour qu'elle fonctionne ensuite 100 % hors ligne.
   Le modèle Whisper, lui, est mis en cache par transformers.js (Cache API « transformers-cache »). */
const CACHE = 'mccs-vocal-v1';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.hostname !== 'cdn.jsdelivr.net') return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(event.request);
    if (hit) return hit;
    const res = await fetch(event.request);
    if (res && (res.ok || res.type === 'opaque')) cache.put(event.request, res.clone());
    return res;
  })());
});
