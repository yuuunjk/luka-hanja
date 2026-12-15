/* 하늘천 따지 — 오프라인 캐시 (v1.2.0 · r7) */
/* r7: 다기기 동기화 수리 — 다른 기기에서 끝낸 오늘 퀴즈가 이 기기에서 '배운 한자 1/66 · 오늘 0/1자'와
   말뜻 퀴즈 '0 / 3문제를 맞혔어요'로 보이던 것을 바로잡는다.
   · 뺀 표시(purged)보다 나중에 그 한자를 다시 배운 기록이 있으면 뺀 표시를 푼다
   · 오늘 퀴즈 기록(quizHistory[오늘])이 끝났는데 그 한자가 learnedChars·learnedDays·learned 에 없으면 되살린다
   · 말뜻 퀴즈 화면이 이 기기 state.quiz 뿐 아니라 오늘 퀴즈 기록(다른 기기에서 푼 것)도 함께 읽어 점수·복기를 보여 준다
   · 시트(Apps Script)도 같은 규칙으로 purged 를 풀고 quizHistory[d].items(푼 문제·고른 답)를 버리지 않는다 */
const CACHE = 'hanja-maltteut-v1.2.0-r7';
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
