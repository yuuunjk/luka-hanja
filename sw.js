/* 하늘천 따지 — 오프라인 캐시 (v1.2.0 · r14) */
/* r14: 🔒 설정 잠금 화면을 두뇌팡팡 2안 '우드·크림 2단 스튜디오' 톤으로 통일 — 검은 한옥 창살 프레임을
   부드러운 우드 프레임 + 크림 카드 + 앰버 강조색으로 바꾸고, 화선지 책상 일러스트·漢 낙관 로고·먹빛 명조는 유지.
   비밀번호·패턴·시트 동기화 비번·비상 번호 통과 로직은 그대로, 화면 버전은 v1.2.0 그대로. */
/* r13: 🀄 말뜻 퀴즈 보기 균형 — 같은 한자 오답은 최대 1개(오늘 세션·배운 어휘 우선), 나머지 2개는 한자가 겹치지 않는
   다른 한자 어휘 중 뜻이 확연히 다른 말로(배운 어휘·이전 일차 1바퀴 어휘 우선, 2바퀴 미학습 어휘 제외).
   문제 카드 문구 '두 한자이' → '두 한자가' 조사 수정. 화면 버전은 v1.2.0 그대로. */
/* r12: 🎨 설정 잠금 화면을 승인 시안 2단 스튜디오(화선지 안내 + 한옥 창살 프레임 스텔스 키패드 · 3×3 패턴)로
   새로 이식했다. 비밀번호·패턴·시트 동기화 비번·비상 번호 통과 로직은 그대로, 화면 버전은 v1.2.0 그대로. */
/* r11: 🔒 잠금 화면·설정 모달에 화면으로 보이던 비상 번호 문구와 입력 placeholder를 모두 걷었다.
   비상 번호로 잠금을 통과하는 내부 동작(EMERGENCY_PIN)은 그대로 둔다. 화면 버전은 v1.2.0 그대로. */
/* r10: 🏠 앱을 끝까지 닫았다 새로 열면 '내일의 한자' 미리보기에서도 오늘로 돌아온다 (같은 창 새로고침은 그대로) */
/* r9: 🏠 2026-12-18 — 보던 탭 기억을 localStorage → sessionStorage 로 옮겼다(사용자: "모든 앱은 종료했다가
   새로 열면 가장 기본적인 홈화면을 열도록 해"). 같은 창에서 새로고침하면 보던 탭 그대로,
   앱을 끝까지 닫았다 새로 열면 늘 '오늘의 한자'부터. 학습 기록(hanja-maltteut-v1)은 그대로 localStorage.
   화면 버전은 v1.2.0 그대로. */
/* r8: 학습 달력 지난 날 문제복기 — 지나간 날짜 팝업에도 그날 푼 문제와 고른 답(quizHistory[d].items)이
   함께 뜨고, '한 번에 정답'·'N번 만에 정답'(고른 답 ② 기온 → ③ 온도)·오답을 배지로 가른다.
   오늘 푼 문제 복기(reviewSection)도 같은 규칙을 쓴다. 화면 버전은 v1.2.0 그대로. */
const CACHE = 'hanja-maltteut-v1.2.0-r14';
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
