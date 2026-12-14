/* 하늘천 따지 — 오프라인 캐시 (v1.2.0 · r5) */
/* r5: '배운 한자'가 옛 3자 시절 기록 때문에 3/66 으로 보이던 문제 — 퀴즈 끝낸 날 기록에서 다시 세고, 초기화가 시트까지 지워지도록(resetAt·purged) */
const CACHE = 'hanja-maltteut-v1.2.0-r5';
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
