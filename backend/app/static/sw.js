const CACHE = 'dc-v4';
const SHELL = ['/', '/index.html', '/manifest.webmanifest', '/favicon.svg', '/assets/icon-droncentinela.jpg'];

self.addEventListener('install', (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).catch(()=>{}));
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  // API nunca se cachea: respuestas pueden contener consentimiento/estado por token.
  if (url.pathname.startsWith('/api/')) {
    e.respondWith(fetch(req).catch(() => new Response(
      JSON.stringify({ ok:false, detail:'offline' }),
      { status:503, headers:{ 'Content-Type':'application/json' } }
    )));
    return;
  }
  // page navigations: network-first, cache solo el shell
  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      try {
        const res = await fetch(req);
        if (res && res.ok) { const copy=res.clone(); caches.open(CACHE).then(c=>c.put(req, copy)).catch(()=>{}); }
        return res;
      } catch (err) {
        return (await caches.match(req)) || (await caches.match('/index.html'));
      }
    })());
    return;
  }
  e.respondWith((async () => {
    const cached = await caches.match(req);
    const net = fetch(req).then(res => {
      if (res && res.ok) { const copy=res.clone(); caches.open(CACHE).then(c=>c.put(req, copy)).catch(()=>{}); }
      return res;
    }).catch(()=>cached);
    return cached || net;
  })());
});

self.addEventListener('message', (e) => {
  if (e.data && (e.data.type === 'DC_REVOKE' || e.data.type === 'DC_CLEAR_CACHE')) {
    e.waitUntil(caches.delete(CACHE));
  }
});

self.addEventListener('push', (e) => {
  let data = {};
  try { data = e.data ? e.data.json() : {}; } catch(err) { data = { title:'DronCentinela', body: (e.data && e.data.text()) || 'Alerta de riesgo aéreo' }; }
  const level = data.level || 'rojo';
  const title = data.title || (level==='rojo' ? 'ALERTA DRONCENTINELA' : 'DronCentinela');
  const body = data.body || 'Posible riesgo aéreo detectado. Abre la app y busca cobertura.';
  const options = {
    body,
    icon: '/assets/icon-droncentinela.jpg',
    badge: '/favicon.svg',
    tag: 'droncentinela-alert',
    renotify: true,
    requireInteraction: level === 'rojo',
    vibrate: level === 'rojo' ? [400,150,400,150,600,200,400] : [120,80,120],
    data: { url: data.url || '/', level, target: data.target || null, ts: data.ts || null },
    actions: [
      { action: 'open', title: 'Ver alerta' },
      { action: 'dismiss', title: 'Cerrar' }
    ]
  };
  e.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  if (e.action === 'dismiss') return;
  const url = (e.notification.data && e.notification.data.url) || '/';
  e.waitUntil((async () => {
    const all = await clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of all) {
      if (c.url.includes(self.location.origin)) { await c.focus(); try { c.postMessage({type:'DC_ALERT', data:e.notification.data}); } catch(_){} return; }
    }
    await clients.openWindow(url);
  })());
});
