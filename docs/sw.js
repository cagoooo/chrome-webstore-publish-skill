// Chrome 商店上架避雷 Skill 官網 Service Worker
// BUILD_VERSION 由 CI 部署腳本（scripts/stamp_version.py）依 git 提交時間＋短雜湊注入
const BUILD_VERSION = '__BUILD_VERSION__';
const CACHE_PREFIX = 'cws-publish-skill-';
const CACHE_NAME = CACHE_PREFIX + BUILD_VERSION;

const PRECACHE_URLS = [
  './',
  './index.html',
  './sw-register.js?v=' + BUILD_VERSION,
  './manifest.webmanifest',
  './favicon.ico',
  './favicon.svg',
  './favicon-32.png',
  './apple-touch-icon.png',
  './assets/icon-192.png',
  './assets/icon-512.png',
];

self.addEventListener('install', (event) => {
  // 採 prompt-to-refresh：不主動 skipWaiting，等使用者點選通知列按鈕才換版
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.allSettled(
        PRECACHE_URLS.map((u) =>
          cache.add(new Request(u, { cache: 'reload' })).catch(() => {})
        )
      )
    )
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      // 共用網域鐵則（github.io）：只清除自己專屬前綴的舊快取，絕不動到其他專案快取
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME)
          .map((k) => caches.delete(k))
      );
      await self.clients.claim();
      const clients = await self.clients.matchAll({ type: 'window' });
      clients.forEach((client) => {
        client.postMessage({ type: 'SW_ACTIVATED', version: BUILD_VERSION });
      });
    })()
  );
});

self.addEventListener('message', (event) => {
  const data = event.data;
  if (!data || typeof data !== 'object') return;
  if (data.type === 'GET_VERSION') {
    if (event.ports && event.ports[0]) {
      event.ports[0].postMessage({ version: BUILD_VERSION });
    }
    return;
  }
  if (data.type === 'SKIP_WAITING') {
    event.waitUntil(self.skipWaiting());
  }
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  let url;
  try {
    url = new URL(req.url);
  } catch {
    return;
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;
  if (url.origin !== self.location.origin) return;

  // version.json 永遠向伺服器取最新，不吃快取
  if (url.pathname.endsWith('/version.json') || url.pathname.endsWith('version.json')) {
    event.respondWith(
      fetch(new Request(req.url, { method: 'GET', cache: 'no-store', credentials: 'same-origin' }))
        .catch(() => caches.match(req))
    );
    return;
  }

  // HTML 導覽：network-first + cache: no-cache（繞過 GitHub Pages 10 分鐘 HTTP 快取）
  if (req.mode === 'navigate' || (req.headers.get('accept') || '').includes('text/html')) {
    const freshReq = new Request(req.url, {
      method: 'GET',
      cache: 'no-cache',
      credentials: 'same-origin',
      redirect: 'manual',
    });
    event.respondWith(
      fetch(freshReq)
        .then((res) => {
          if (res && res.status === 200 && res.type === 'basic') {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() =>
          caches.match(req, { ignoreSearch: true }).then((r) => r || caches.match('./index.html'))
        )
    );
    return;
  }

  // 其他同源靜態資源：cache-first + 背景更新（離線相容 ignoreSearch）
  event.respondWith(
    caches.match(req).then((cached) => {
      const net = fetch(req, { cache: 'no-cache' })
        .then((res) => {
          if (res && res.status === 200 && res.type === 'basic') {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => cached || caches.match(req, { ignoreSearch: true }));
      return cached || net;
    })
  );
});
