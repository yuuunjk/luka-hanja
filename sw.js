/* 하늘천 따지 — 오프라인 캐시 (v1.2.0 · r3) */
/* r3: 2022 개정 초3 교과서 추가 어휘(328개) + 2바퀴 순환 —
   1바퀴(1~66일차)는 그 글자의 앞 3개, 2바퀴부터는 안 배운 어휘만 · 남은 어휘 없는 글자는 건너뜀 */
const CACHE = 'hanja-maltteut-v1.2.0-r3';
const ASSETS = [
  './',
  './index.html',
  './manifest.webmanifest',
  './data/hanja-vocab.json',
  './assets/BusanDandiL.woff2',
  './assets/BusanDandiM.woff2',
  './assets/BusanDandiB.woff2',
  './assets/HanSerifKR-400.woff2',
  './assets/HanSerifKR-700.woff2',
  './assets/HanjaNotoSerif-400.woff2',
  './assets/HanjaNotoSerif-700.woff2',
  './assets/fonts/YujiBrush.woff2',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // 문서는 네트워크를 먼저 보고, 실패하면 캐시로 (새 버전이 빨리 보이도록)
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((cache) => cache.put('./index.html', copy));
          return res;
        })
        .catch(() => caches.match('./index.html'))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((hit) => {
      if (hit) return hit;
      return fetch(req).then((res) => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((cache) => cache.put(req, copy));
        }
        return res;
      });
    })
  );
});
