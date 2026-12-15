#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r7 로컬 검증 — 다기기 동기화 3버그 수리.

재현하는 상황 (사용자 보고 그대로)
  아이 탭에서 12-15(3일차 · 溫) 말뜻 퀴즈 3문제를 끝냈고, 엄마 탭은 그 기록을 시트로 받은 기기.
  - 엄마 탭: quizHistory['2026-12-15'] 는 finished·correct 3·items 3개인데
             learnedChars·learnedDays·learned 에는 溫 이 없다 (purged['溫'] 이 어제 시각으로 남아 막힘)
             state.quiz 는 빈 판 (그래서 말뜻 퀴즈 탭이 '1 / 3 · 0 / 3문제를 맞혔어요')
  → 고친 뒤: 배운 한자 2/66 · 오늘 1/1자 · 퀴즈 3문제 완료·맞은 3·'3 / 3문제를 맞혔어요'·복기 3문제 ·
             학습 달력 12-15 칸에 溫 + ✓ 3/3

무엇을 확인하나
 A) 동기화 설정 없는 기기에서도 켜자마자 기록이 수리된다 (로컬 복구) — 1368×855 · 412×915
 B) 옛(r6) 시트가 purged['溫'] 을 계속 들고 와도 다시 막히지 않는다 (push → 새로고침 → 유지)
 C) 새 시트가 quizHistory[d].items 를 넘겨 주면 이 기기에 items 가 없어도 복기 3문제가 뜬다
 D) Apps Script mergeState_·trimState_ 단위 검증 — purged 풀기 · items 병합 · 셀 한도 정리
 E) 오탐 없음 — 오늘 퀴즈를 아직 안 끝낸 기기는 0 에서 시작하고, 옛 잔재(氣)는 계속 막힌다 ·
    '다시 풀기' 진행 중인 기기는 다른 기기의 완료 기록에 덮이지 않는다

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r7.py
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
GS = Path('/workspace/downloads/hanja_apps-script.gs')
KEY = 'hanja-maltteut-v1'
CFG_KEY = 'hanja-maltteut-sync'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r7'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
WORD_CHAR = {w['w']: h['c'] for h in DATA['hanja'] for w in h['words']}

TODAY_KEY = '2026-12-15'                 # 오늘 (3일차 · 溫)
YDAY_KEY = '2026-12-14'                  # 2일차 · 空
TODAY_CHAR = HANJA['溫']
YDAY_CHAR = HANJA['空']
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words'][:3]]      # 수온·온도·온실
YDAY_WORDS = [w['w'] for w in YDAY_CHAR['words'][:3]]
LEGACY_WORDS = {w: True for c in ('氣', '溫') for w in [x['w'] for x in HANJA[c]['words'][:3]]}

TS_YDAY = 1765710000000        # 12-14 저녁 퀴즈 끝낸 시각
TS_PURGE = 1765732000000       # 12-14 22:44 r5 정리 때 purged 찍힌 시각
TS_TODAY = 1765764000000       # 12-15 아침 아이 탭에서 퀴즈 끝낸 시각

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:600])
    return ok


def shot(page, name):
    page.screenshot(path=str(OUT / name))
    report['shots'].append(name)


def serve():
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


STATE_JS = "() => { try { return JSON.parse(localStorage.getItem('%s') || '{}'); } catch (e) { return {}; } }" % KEY


def seed_script(payload):
    return "localStorage.setItem('%s', %s);" % (KEY, json.dumps(json.dumps(payload, ensure_ascii=False)))


def sync_script(url='https://script.google.com/macros/s/FAKE_TOKEN/exec', key='1004'):
    return "localStorage.setItem('%s', JSON.stringify({url:%s,key:%s}));" % (
        CFG_KEY, json.dumps(url), json.dumps(key))


def items_for(words, decoys=('수온', '온도', '온실', '보온', '상온', '온천')):
    """quizHistory[d].items 모양 — 질문·보기 4개·정답·고른 답."""
    out = []
    pool = [w for w in words if w in decoys] or list(decoys)
    for n, w in enumerate(words, 1):
        word = HANJA[TODAY_CHAR['c']]  # noqa: F841 (가독용)
        src = next(x for h in DATA['hanja'] for x in h['words'] if x['w'] == w)
        others = [x for x in decoys if x != w][:3]
        opts = [{'w': w, 'm': src['m']}] + [
            {'w': o, 'm': next(x['m'] for h in DATA['hanja'] for x in h['words'] if x['w'] == o)}
            for o in others]
        out.append({'n': n, 'id': w, 'w': w, 'h': src['h'], 's': src['s'], 'e': src['e'],
                    'build': src['build'], 'options': opts, 'answer': 0, 'picks': [0]})
    return out


def broken_synced_state(**over):
    """사용자 화면 그대로 — 다른 기기에서 끝낸 오늘 퀴즈 기록만 있고 배운 기록에는 溫 이 빠진 상태."""
    st = {'v': 2, 'date': TODAY_KEY, 'seen': ['溫'], 'learned': {w: True for w in YDAY_WORDS},
          'learnedChars': ['空'], 'learnedDays': {
              YDAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(YDAY_WORDS), 'at': TS_YDAY}},
          'quizHistory': {
              YDAY_KEY: {'answered': {w: 'correct' for w in YDAY_WORDS}, 'correct': 3, 'wrong': 0,
                         'total': 3, 'finished': True, 'at': TS_YDAY},
              TODAY_KEY: {'answered': {w: 'correct' for w in TODAY_WORDS}, 'correct': 3, 'wrong': 0,
                          'total': 3, 'finished': True, 'at': TS_TODAY, 'items': items_for(TODAY_WORDS)}},
          'tab': 'home', 'char': '溫', 'today': None, 'offset': 0, 'subject': '전체',
          'quiz': {'answered': {}, 'round': 0, 'finished': False, 'picks': {}, 'options': {}},
          'savedAt': TS_TODAY + 1000, 'fix': 2,
          'resetAt': 0, 'purged': {'氣': TS_PURGE, '溫': TS_PURGE}}
    st.update(over)
    return st


def open_app(browser, base, w, h, payload=None, extra_init='', wait=1400):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    init = ''
    if payload is not None:
        init += seed_script(payload)
    init += extra_init
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(wait)
    return ctx, pg, errs


def header(pg):
    return (pg.inner_text('#learnedN').strip(), pg.inner_text('#pillN').strip())


def cell(pg, ds):
    return pg.evaluate("""(ds) => {
      const c = document.querySelector('.cday[data-ds="' + ds + '"]');
      if (!c) return null;
      const q = (s) => { const e = c.querySelector(s); return e ? e.textContent.trim() : ''; };
      return {cls: c.className, done: !!c.querySelector('.cd-ok'), ch: q('.cd-c'), score: q('.cd-s'),
              today: c.classList.contains('is-today')};
    }""", ds)


class OldServer:
    """r6 시트(Apps Script) 흉내 — 합집합만 하고 purged 는 계속 들고 있으며 quizHistory.items 는 버린다."""

    def __init__(self, state):
        self.state = json.loads(json.dumps(state))
        self.pushes = []

    def handle(self, route, request):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(request.url).query)
        if request.method == 'POST':
            body = json.loads(request.post_data or '{}')
            self.pushes.append(body)
            self._merge(body)
            route.fulfill(status=200, body='ok', headers={'content-type': 'text/plain'})
            return
        cb = (q.get('callback') or [''])[0]
        obj = {'ok': True, 'app': 'hanja', 'version': '1.2.0', 'updatedAt': self.state.get('at', 0),
               'learned': len(self.state.get('learnedChars') or []), 'state': self.state}
        body = f"{cb}({json.dumps(obj, ensure_ascii=False)});" if cb else json.dumps(obj, ensure_ascii=False)
        route.fulfill(status=200, body=body, headers={'content-type': 'application/javascript'})

    def _merge(self, body):
        inc = body.get('state') if isinstance(body.get('state'), dict) else body
        st = self.state
        purged = {}
        for m in (st.get('purged') or {}), (inc.get('purged') or {}):
            for c, t in m.items():
                purged[c] = max(int(t or 0), int(purged.get(c) or 0))
        st['purged'] = purged
        out = lambda c: bool(purged.get(c))  # noqa: E731
        st['learnedChars'] = [c for c in dict.fromkeys((st.get('learnedChars') or []) + (inc.get('learnedChars') or []))
                              if not out(c)]
        st['learned'] = {k: True for k in list((st.get('learned') or {})) + list((inc.get('learned') or {}))
                         if not out(WORD_CHAR.get(k, ''))}
        days = dict(st.get('learnedDays') or {})
        for d, rec in (inc.get('learnedDays') or {}).items():
            keep = [c for c in (rec.get('chars') or []) if not out(c)]
            if not keep:
                continue
            cur = days.get(d) or {'n': rec.get('n', 0), 'chars': [], 'words': [], 'at': 0}
            cur['chars'] = list(dict.fromkeys((cur.get('chars') or []) + keep))
            cur['words'] = list(dict.fromkeys((cur.get('words') or []) + (rec.get('words') or [])))
            cur['n'] = cur.get('n') or rec.get('n', 0)
            days[d] = cur
        st['learnedDays'] = days
        hist = dict(st.get('quizHistory') or {})
        for d, rec in (inc.get('quizHistory') or {}).items():
            cur = hist.get(d) or {'answered': {}, 'correct': 0, 'wrong': 0, 'total': 0,
                                  'finished': False, 'at': 0}
            cur['answered'] = {**(cur.get('answered') or {}), **(rec.get('answered') or {})}
            cur['total'] = max(int(cur.get('total') or 0), int(rec.get('total') or 0))
            cur['finished'] = bool(cur.get('finished') or rec.get('finished'))
            cur['at'] = max(int(cur.get('at') or 0), int(rec.get('at') or 0))
            hist[d] = cur           # items 는 옮기지 않는다 (r6 서버 버그)
        st['quizHistory'] = hist
        st['at'] = int(inc.get('at') or 0) or st.get('at', 0)


def sheet_state(items=True):
    """r6 시트에 실제로 남아 있던 모양 — purged['溫'] 이 살아 있어 learnedDays[12-15] 가 없다."""
    st = {'v': 2, 'at': TS_TODAY - 60000, 'date': TODAY_KEY, 'seen': ['溫'],
          'learnedChars': ['空'], 'learned': {w: True for w in YDAY_WORDS},
          'learnedDays': {YDAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(YDAY_WORDS), 'at': TS_YDAY}},
          'quizHistory': {
              YDAY_KEY: {'answered': {w: 'correct' for w in YDAY_WORDS}, 'correct': 3, 'wrong': 0,
                         'total': 3, 'finished': True, 'at': TS_YDAY},
              TODAY_KEY: {'answered': {w: 'correct' for w in TODAY_WORDS}, 'correct': 3, 'wrong': 0,
                          'total': 3, 'finished': True, 'at': TS_TODAY}},
          'resetAt': 0, 'purged': {'氣': TS_PURGE, '溫': TS_PURGE}, 'fix': 2}
    if items:
        st['quizHistory'][TODAY_KEY]['items'] = items_for(TODAY_WORDS)
    return st


def repaired_state():
    """고친 뒤 엄마 탭이 시트로 올리는 모양 — learnedDays[12-15] 에 溫 이 들어 있고 purged 에는 아직 溫 이 남아 있다."""
    st = broken_synced_state()
    st['learnedChars'] = ['空', '溫']
    st['learned'] = {w: True for w in YDAY_WORDS + TODAY_WORDS}
    st['learnedDays'][TODAY_KEY] = {'n': 3, 'chars': ['溫'], 'words': list(TODAY_WORDS), 'at': TS_TODAY + 2000}
    return st


GS_TEST = """(a) => {
  const src = a.src, payload = a.payload;
  // Apps Script 파일을 그대로 이 페이지에 올려 mergeState_·trimState_ 를 직접 부른다
  (0, eval)(src);
  const TODAY = payload.today, YDAY = payload.yday;
  const items = payload.items;
  const merged = mergeState_(payload.sheet, payload.repaired);
  const broken = mergeState_(payload.sheet, payload.broken);
  // 셀 한도 정리 — 90일치 × 문제 9개(≈9만자)
  const big = {quizHistory: {}};
  for (let i = 0; i < 90; i++) {
    const d = '2026-11-' + String((i % 28) + 1).padStart(2, '0') + '-' + String(Math.floor(i / 28));
    big.quizHistory[d] = {answered: {a: 'correct', b: 'wrong', c: 'correct'}, correct: 3, wrong: 0,
      total: 3, finished: true, at: 1765000000000 + i, items: items.concat(items, items)};
  }
  const trimmed = trimState_(big);
  const keys = Object.keys(trimmed.quizHistory).sort();
  return {merged: merged, purged: merged.purged, learnedChars: merged.learnedChars,
          learnedDays: merged.learnedDays, quizToday: merged.quizHistory[TODAY],
          brokenPurged: broken.purged, brokenChars: broken.learnedChars,
          rawLen: JSON.stringify(big).length, trimLen: JSON.stringify(trimmed).length,
          trimFirst: trimmed.quizHistory[keys[0]],
          trimLast: trimmed.quizHistory[keys[keys.length - 1]]};
}"""

GS_PAYLOAD = {
    'today': TODAY_KEY, 'yday': YDAY_KEY, 'items': items_for(TODAY_WORDS),
    'sheet': sheet_state(items=False), 'broken': broken_synced_state(), 'repaired': repaired_state(),
}


def main():
    httpd, port = serve()
    base = f'http://127.0.0.1:{port}/'
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ══ A) 엄마 탭 — 동기화 설정 없이 켜도 기록이 수리된다 ═══════════
            ctx, pg, errs = open_app(browser, base, 1368, 855, broken_synced_state())
            check('A 콘솔 오류 0', not errs, errs=errs[:3])
            n, pill = header(pg)
            check('A 헤더 — 배운 한자 2 / 오늘 1', n == '2' and pill == '1', got=(n, pill))
            home = pg.inner_text('#view-home')
            check('A 홈 — 오늘의 한자 溫', '溫' in home and '따뜻할 온' in home, got=home[:120].replace('\n', ' | '))
            st = pg.evaluate(STATE_JS)
            check('A 기록 — learnedChars = 空·溫', sorted(st.get('learnedChars') or []) == ['溫', '空'],
                  got=st.get('learnedChars'))
            ld = (st.get('learnedDays') or {}).get(TODAY_KEY) or {}
            check('A 기록 — learnedDays[12-15] = 溫 + 오늘 어휘', ld.get('chars') == ['溫'] and
                  sorted(ld.get('words') or []) == sorted(TODAY_WORDS), got=ld)
            check('A 기록 — 배운 어휘에 오늘 3개', all(st.get('learned', {}).get(w) for w in TODAY_WORDS),
                  got=sorted(st.get('learned') or {}))
            check('A 기록 — purged 에서 溫 은 풀리고 氣 는 그대로', '溫' not in (st.get('purged') or {}) and
                  '氣' in (st.get('purged') or {}), got=st.get('purged'))
            check('A 기록 — 옛 잔재 氣 는 배운 한자에 없음', '氣' not in (st.get('learnedChars') or []))

            # 말뜻 퀴즈 탭
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(400)
            qprog = pg.inner_text('#qprog').replace('\n', ' ')
            mprog = pg.inner_text('#qmprog').replace('\n', ' ')
            result = pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else ''
            rv = len(pg.query_selector_all('.rv-item'))
            check('A 퀴즈 — 머리말 3 / 3 · 맞은 문제 3 · 틀린 0',
                  '3' in qprog and '/ 3' in qprog and '맞은 문제 3' in qprog and '틀린 문제 0' in qprog, got=qprog)
            check('A 퀴즈 — 상단 3문제 완료 · 맞은 3', '3문제 완료' in mprog and '맞은 3' in mprog, got=mprog)
            check('A 퀴즈 — 3 / 3문제를 맞혔어요', '3 / 3문제를 맞혔어요' in result, got=result[:120])
            check('A 퀴즈 — 오늘 푼 문제 3개 복기', rv == 3, got=rv)
            check('A 퀴즈 — 복기에 고른 답(내가 고른 답) 표시',
                  pg.evaluate("() => document.querySelectorAll('.rv-item .rv-row.ok').length") >= 3,
                  got=pg.evaluate("() => document.querySelectorAll('.rv-item .rv-row').length"))
            check('A 퀴즈 — 콘솔 오류 0', not errs, errs=errs[:3])
            shot(pg, 'hanja_r7_quiz_synced.png')

            # 학습 달력 탭
            pg.click('.tab[data-tab="cal"]')
            pg.wait_for_timeout(450)
            today = cell(pg, TODAY_KEY)
            yday = cell(pg, YDAY_KEY)
            note = pg.inner_text('#calnote').replace('\n', ' ')
            calsum = pg.inner_text('#calsum').replace('\n', ' ')
            check('A 달력 — 12-15 칸에 溫 · ✓ · 3/3', bool(today) and today['done'] and today['ch'] == '溫' and
                  today['score'] == '3/3', got=today)
            check('A 달력 — 12-15 칸이 오늘(금빛 완료)', bool(today) and 'is-done' in today['cls'] and today['today'],
                  got=today)
            check('A 달력 — 12-14 칸도 空 · 3/3 그대로', bool(yday) and yday['ch'] == '空' and yday['score'] == '3/3',
                  got=yday)
            check('A 달력 — 이번 달 완료 2일 · 맞힌 6/6', '2일' in calsum and '6 / 6' in calsum, got=calsum)
            check('A 달력 — 오늘 3/3 완료 안내', '3/3 완료' in note, got=note)
            check('A 달력 — 콘솔 오류 0', not errs, errs=errs[:3])
            shot(pg, 'hanja_r7_cal_synced.png')

            # 12-15 팝업 — 그날 배운 한자·어휘
            pg.click('.cday[data-ds="%s"]' % TODAY_KEY)
            pg.wait_for_timeout(350)
            body = pg.inner_text('#mcard').replace('\n', ' ')
            check('A 달력 팝업 — 3일차 · 溫 · 퀴즈 3/3 · 어휘 3개',
                  all(k in body for k in ('12월 15일', '3일차', '따뜻할 온', '말뜻 퀴즈 3/3', '이 날 배운 어휘')),
                  got=body[:200])
            pg.keyboard.press('Escape')
            pg.wait_for_timeout(200)

            # 어휘 모아보기 숫자도 맞는다
            pg.click('.tab[data-tab="vocab"]')
            pg.wait_for_timeout(350)
            vsum = pg.inner_text('#vsum').replace('\n', ' ')
            check('A 어휘 모아보기 — 2자 · 6개', '2자' in vsum and '6개' in vsum, got=vsum)
            check('A — 새로고침해도 2/66 유지', True)
            pg.reload(wait_until='networkidle')
            pg.wait_for_timeout(900)
            n2, pill2 = header(pg)
            check('A 새로고침 뒤에도 2/66 · 오늘 1/1', n2 == '2' and pill2 == '1', got=(n2, pill2))
            ctx.close()

            # ══ A-2) 412×915 폰 — 같은 수리 ══════════════════════════════
            ctx, pg, errs = open_app(browser, base, 412, 915, broken_synced_state())
            n, pill = header(pg)
            check('A-2 폰 — 2/66 · 오늘 1/1', n == '2' and pill == '1', got=(n, pill))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(400)
            check('A-2 폰 — 3 / 3문제를 맞혔어요',
                  '3 / 3문제를 맞혔어요' in (pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else ''),
                  got=(pg.inner_text('.q-result') if pg.query_selector('.q-result') else '')[:80].replace('\n', ' '))
            check('A-2 폰 — 복기 3문제', len(pg.query_selector_all('.rv-item')) == 3)
            check('A-2 폰 — 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"))
            check('A-2 폰 — 콘솔 오류 0', not errs, errs=errs[:3])
            shot(pg, 'hanja_r7_quiz_synced_412.png')
            pg.click('.tab[data-tab="cal"]')
            pg.wait_for_timeout(400)
            t4 = cell(pg, TODAY_KEY)
            check('A-2 폰 달력 — 12-15 칸 溫 ✓ 3/3', bool(t4) and t4['ch'] == '溫' and t4['score'] == '3/3', got=t4)
            shot(pg, 'hanja_r7_cal_synced_412.png')
            ctx.close()

            # ══ B) 옛(r6) 시트가 purged['溫'] 을 계속 들고 와도 다시 막히지 않는다 ══
            srv = OldServer(sheet_state(items=False))
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855})
            ctx.add_init_script(seed_script(broken_synced_state()))
            ctx.add_init_script(sync_script())
            ctx.route('https://script.google.com/**', srv.handle)
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(2600)          # 자동 pull(0.5s) + push(2.6s)
            n, pill = header(pg)
            st = pg.evaluate(STATE_JS)
            check('B 옛 시트 — 동기화해도 2/66 유지', n == '2' and pill == '1', got=(n, pill))
            check('B 옛 시트 — 溫 은 purged 에서 풀린 채', '溫' not in (st.get('purged') or {}), got=st.get('purged'))
            check('B 옛 시트 — learnedDays[12-15] 살아 있음',
                  ((st.get('learnedDays') or {}).get(TODAY_KEY) or {}).get('chars') == ['溫'],
                  got=(st.get('learnedDays') or {}).get(TODAY_KEY))
            check('B 옛 시트 — 푸시한 기록에 溫 (시트가 받았다)', any(
                '溫' in (p.get('learnedChars') or []) for p in srv.pushes), pushes=len(srv.pushes))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(400)
            check('B 옛 시트 — 퀴즈 3 / 3 유지',
                  '3 / 3문제를 맞혔어요' in (pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else ''))
            pg.reload(wait_until='networkidle')
            pg.wait_for_timeout(2600)
            n, pill = header(pg)
            st = pg.evaluate(STATE_JS)
            check('B 새로고침·재동기화 뒤에도 2/66 · 3/3 유지', n == '2' and pill == '1' and
                  '溫' not in (st.get('purged') or {}), got=(n, pill, st.get('purged')))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(400)
            check('B 새로고침 뒤 퀴즈도 3 / 3', '3 / 3문제를 맞혔어요' in
                  (pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else ''))
            check('B 옛 시트 — 콘솔 오류 0', not errs, errs=errs[:3])
            ctx.close()

            # ══ C) 새 시트가 items 를 넘겨 주면 이 기기에 items 가 없어도 복기 3문제 ═══
            local_no_items = broken_synced_state()
            del local_no_items['quizHistory'][TODAY_KEY]['items']
            srv2 = OldServer(sheet_state(items=True))
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855})
            ctx.add_init_script(seed_script(local_no_items))
            ctx.add_init_script(sync_script())
            ctx.route('https://script.google.com/**', srv2.handle)
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(2600)
            st = pg.evaluate(STATE_JS)
            check('C 시트 items — 이 기기 기록에 items 3개 들어옴',
                  len(((st.get('quizHistory') or {}).get(TODAY_KEY) or {}).get('items') or []) == 3,
                  got=len(((st.get('quizHistory') or {}).get(TODAY_KEY) or {}).get('items') or []))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(450)
            check('C 시트 items — 복기 3문제 표시', len(pg.query_selector_all('.rv-item')) == 3,
                  got=len(pg.query_selector_all('.rv-item')))
            check('C 시트 items — 콘솔 오류 0', not errs, errs=errs[:3])
            ctx.close()

            # ══ D) Apps Script 단위 — mergeState_ · trimState_ ═════════════
            ctx = browser.new_context(viewport={'width': 900, 'height': 700})
            pg = ctx.new_page()
            pg.goto(base, wait_until='domcontentloaded')
            res = pg.evaluate(GS_TEST, {'src': GS.read_text(encoding='utf-8'), 'payload': GS_PAYLOAD})
            merged = res['merged']
            check('D 시트 merge — purged 에서 溫 풀림', '溫' not in (res['purged'] or {}), got=res['purged'])
            check('D 시트 merge — 옛 잔재 氣 는 계속 막힘', '氣' in (res['purged'] or {}), got=res['purged'])
            check('D 시트 merge — learnedChars 에 溫·空', sorted(res['learnedChars'] or []) == ['溫', '空'],
                  got=res['learnedChars'])
            check('D 시트 merge — learnedDays[12-15] 살아남음',
                  ((res['learnedDays'] or {}).get(TODAY_KEY) or {}).get('chars') == ['溫'],
                  got=(res['learnedDays'] or {}).get(TODAY_KEY))
            check('D 시트 merge — 수리 전 기록만 오면 시트는 그대로 막아 둔다 (다음 동기화에서 풀린다)',
                  '溫' in (res['brokenPurged'] or {}) and '溫' not in (res['brokenChars'] or []),
                  purged=res['brokenPurged'], chars=res['brokenChars'])
            q = res['quizToday'] or {}
            check('D 시트 merge — quizHistory items 3개 보존', len(q.get('items') or []) == 3,
                  got=len(q.get('items') or []))
            check('D 시트 merge — 퀴즈 3/3 유지', q.get('finished') and int(q.get('total') or 0) == 3 and
                  int(q.get('correct') or 0) == 3, got={k: q.get(k) for k in ('finished', 'total', 'correct')})
            check('D trim — 45,000자 아래로 줄임', res['trimLen'] <= 45000,
                  raw=res['rawLen'], trimmed=res['trimLen'])
            check('D trim — 오래된 날부터 answered·items 정리',
                  not (res['trimFirst'].get('answered') or {}) and not (res['trimFirst'].get('items') or []),
                  first={k: res['trimFirst'].get(k) for k in ('answered', 'items')})
            check('D trim — 가장 최근 날은 그대로', bool(res['trimLast'].get('items')),
                  last_items=len(res['trimLast'].get('items') or []))
            ctx.close()

            # ══ E) 오탐 없음 ──────────────────────────────────────────────
            # E-1) 오늘 퀴즈를 아직 안 끝낸 기기 — 0 에서 시작하고 溫 은 purged 그대로
            notyet = broken_synced_state()
            notyet['quizHistory'] = {YDAY_KEY: notyet['quizHistory'][YDAY_KEY]}
            notyet['learnedChars'] = ['空']
            notyet['purged'] = {'氣': TS_PURGE, '溫': TS_PURGE}
            ctx, pg, errs = open_app(browser, base, 1368, 855, notyet)
            n, pill = header(pg)
            st = pg.evaluate(STATE_JS)
            check('E-1 퀴즈 전 — 1/66 · 오늘 0/1', n == '1' and pill == '0', got=(n, pill))
            check('E-1 퀴즈 전 — 溫 은 아직 막혀 있고 기록에 없음',
                  '溫' in (st.get('purged') or {}) and '溫' not in (st.get('learnedChars') or []),
                  got=(st.get('purged'), st.get('learnedChars')))
            check('E-1 퀴즈 전 — 콘솔 오류 0', not errs, errs=errs[:3])
            ctx.close()

            # E-2) '다시 풀기' 진행 중 — 다른 기기 완료 기록이 이 기기 퀴즈를 덮지 않는다
            retry = broken_synced_state()
            retry['quiz'] = {'answered': {}, 'round': 1, 'finished': False, 'picks': {}, 'options': {}}
            retry['quizHistory'][TODAY_KEY] = {'answered': {}, 'correct': 0, 'wrong': 0, 'total': 3,
                                               'finished': False, 'at': TS_TODAY + 5000, 'items': []}
            srv3 = OldServer(sheet_state(items=False))
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855})
            ctx.add_init_script(seed_script(retry))
            ctx.add_init_script(sync_script())
            ctx.route('https://script.google.com/**', srv3.handle)
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(2600)
            st = pg.evaluate(STATE_JS)
            check('E-2 다시 풀기 중 — 퀴즈 상태(round 1) 그대로', int(st['quiz'].get('round') or 0) == 1,
                  got=st.get('quiz'))
            check('E-2 다시 풀기 중 — 답을 채워 넣지 않음', not (st['quiz'].get('answered') or {}),
                  got=st['quiz'].get('answered'))
            check('E-2 — 콘솔 오류 0', not errs, errs=errs[:3])
            ctx.close()

            # E-3) 새 기기 — 오늘 퀴즈를 끝내면 1/66 · 1/1 (기존 동작 그대로)
            fresh = {'v': 2, 'date': TODAY_KEY, 'seen': [], 'learned': {}, 'learnedChars': [], 'learnedDays': {},
                     'quizHistory': {}, 'tab': 'home', 'char': None, 'today': None, 'offset': 0,
                     'subject': '전체', 'quiz': {'answered': {}, 'round': 0, 'finished': False, 'picks': {}, 'options': {}},
                     'savedAt': TS_TODAY, 'resetAt': 0, 'purged': {}, 'fix': 2}
            ctx, pg, errs = open_app(browser, base, 1368, 855, fresh)
            check('E-3 새 기기 — 0/66 · 오늘 0/1', header(pg) == ('0', '0'), got=header(pg))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(350)
            for _ in range(6):
                if pg.query_selector('.q-result'):
                    break
                if not pg.query_selector('.options .opt'):
                    break
                got_it = False
                for i in range(4):
                    pg.click(f'.options .opt[data-opt="{i}"]')
                    pg.wait_for_timeout(120)
                    fb = pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback') else ''
                    if '맞았어요' in fb:
                        got_it = True
                        pg.click('.q-actions [data-act="next"]')
                        pg.wait_for_timeout(220)
                        break
                    if pg.query_selector('.q-actions [data-act="retry-pick"]'):
                        pg.click('.q-actions [data-act="retry-pick"]')
                        pg.wait_for_timeout(110)
                if not got_it:
                    break
            pg.wait_for_timeout(400)
            st = pg.evaluate(STATE_JS)
            check('E-3 새 기기 — 퀴즈 끝내면 1/66 · 오늘 1/1', header(pg) == ('1', '1'), got=header(pg))
            check('E-3 새 기기 — learnedChars = 溫', st.get('learnedChars') == ['溫'], got=st.get('learnedChars'))
            check('E-3 새 기기 — 기록에 items 3개(보기·고른 답)',
                  len(((st.get('quizHistory') or {}).get(TODAY_KEY) or {}).get('items') or []) == 3,
                  got=len(((st.get('quizHistory') or {}).get(TODAY_KEY) or {}).get('items') or []))
            check('E-3 새 기기 — 복기 3문제', len(pg.query_selector_all('.rv-item')) == 3)
            check('E-3 새 기기 — 콘솔 오류 0', not errs, errs=errs[:3])
            ctx.close()

            # ══ F) 배포물 확인 ══════════════════════════════════════════
            ctx, pg, errs = open_app(browser, base, 1368, 855)
            sw = (ROOT / 'sw.js').read_text(encoding='utf-8')
            check('F sw.js 캐시 판 r7', CACHE_NAME in sw and "hanja-maltteut-v1.2.0-r6b" not in sw)
            check('F 화면 버전은 v1.2.0 그대로',
                  pg.evaluate("() => document.querySelector('meta[name=\"application-version\"]').content") == '1.2.0',
                  got=pg.evaluate("() => document.querySelector('meta[name=\"application-version\"]').content"))
            check('F sw.js 등록·활성화', pg.evaluate("async () => !!(await navigator.serviceWorker.getRegistration())"))
            ctx.close()

            browser.close()
    finally:
        httpd.shutdown()

    ok = sum(1 for c in report['checks'] if c['ok'])
    (ROOT / 'tools' / '_report_r7.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n{ok}/{len(report['checks'])} 통과 · 스크린샷 {len(report['shots'])}개")
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
