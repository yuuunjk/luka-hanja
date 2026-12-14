#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r5 로컬 검증 — '배운 한자'가 3/66 으로 보이던 문제의 원인·수리 확인.

무엇을 확인하나
1) 새 기기: 0/66 → 오늘 말뜻 퀴즈 3문제 완료 → 정확히 1/66 (한 글자만 늘어난다)
2) 옛 하루 3자 시절 잔재(氣·空·溫)가 남은 기기: 켜면 '말뜻 퀴즈를 끝낸 날' 기록에서 다시 세어
   실제로 공부한 만큼(오늘 1자 = 空)만 남고, 뺀 글자는 purged 로 기록돼 다시 살아나지 않는다
3) 예전 Apps Script(합집합만 하는 서버)가 시트에 3자를 계속 들고 있어도, 초기화(resetAt) 뒤에는
   다시 동기화해도 0 → 오늘 퀴즈 → 1 로 유지된다 (예전에는 초기화해도 3자가 되살아났다)
4) 다른 기기에서 더 최근에 초기화했다면 이 기기도 그 빈 기록을 따른다
5) 화면(1368×855 · 412×915)에서 배운 한자 표시·어휘 모아보기 숫자가 서로 맞는다

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r5.py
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
KEY = 'hanja-maltteut-v1'
CFG_KEY = 'hanja-maltteut-sync'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r5'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
TODAY_KEY = '2026-12-14'                 # 오늘 (2일차 · 空)
YDAY_KEY = '2026-12-13'                  # 1일차 · 氣
TODAY_CHAR = HANJA['空']
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words'][:3]]                       # 공간·공중·공책
LEGACY_WORDS = {w: True for c in ('氣', '空', '溫') for w in [x['w'] for x in HANJA[c]['words'][:3]]}
LEGACY_CHARS = ['氣', '空', '溫']

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))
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


def base_state(**over):
    st = {'v': 2, 'date': TODAY_KEY, 'seen': [], 'learned': {}, 'learnedChars': [],
          'learnedDays': {}, 'quizHistory': {}, 'tab': 'home', 'char': None, 'today': None,
          'offset': 0, 'subject': '전체', 'quiz': {'answered': {}, 'round': 0, 'finished': False},
          'savedAt': 1765700000000}
    st.update(over)
    return st


def legacy_state(records=True, **over):
    """사용자 기기 상황 재현 — 12-13 처음 만든 하루 3자 버전 때 氣·空·溫 이 '배운 한자'로 남아 있다."""
    st = base_state(learned=dict(LEGACY_WORDS), learnedChars=list(LEGACY_CHARS), char='空', savedAt=1765700000000)
    if records:
        st['learnedDays'] = {TODAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(TODAY_WORDS), 'at': 1765700000000}}
        st['quizHistory'] = {TODAY_KEY: {'answered': {w: 'correct' for w in TODAY_WORDS}, 'correct': 3,
                                        'wrong': 0, 'total': 3, 'finished': True, 'at': 1765700000000}}
    st.update(over)
    return st


def open_app(browser, base, w, h, payload=None, extra_init='', wait=800):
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


def header_n(pg):
    return pg.inner_text('#learnedN').strip()


def answer_quiz(pg):
    """4지선다를 정답이 나올 때까지 눌러 끝까지 푼다."""
    for _ in range(8):
        if pg.query_selector('.q-result'):
            break
        if not pg.query_selector('.options .opt'):
            break
        done = False
        for i in range(4):
            pg.click(f'.options .opt[data-opt="{i}"]')
            pg.wait_for_timeout(120)
            fb = pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback') else ''
            if '맞았어요' in fb:
                done = True
                pg.click('.q-actions [data-act="next"]')
                pg.wait_for_timeout(220)
                break
            pg.click('.q-actions [data-act="retry-pick"]')
            pg.wait_for_timeout(120)
        if not done:
            break


def keypad(pg, digits):
    for d in str(digits):
        pg.click(f'#lkPad [data-k="{d}"]')
        pg.wait_for_timeout(60)


def open_settings(pg, pin='1004'):
    """설정 열기 — 이 세션에서 아직 잠금이 풀리지 않았으면 잠금 화면을 통과한다."""
    pg.click('#gearBtn')
    pg.wait_for_timeout(300)
    if pg.query_selector('#lkPad [data-k="1"]'):
        keypad(pg, pin)
        pg.wait_for_timeout(400)


class OldServer:
    """예전 Apps Script 흉내 — 합집합만 하고 resetAt·purged·fix 같은 표시는 저장하지 않는다."""

    def __init__(self, state):
        self.state = dict(state)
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
        action = (q.get('action') or ['ping'])[0]
        if action == 'ping':
            obj = {'ok': True, 'app': 'hanja', 'version': '1.2.0', 'keyed': True,
                   'learned': len(self.state.get('learnedChars') or []), 'updatedAt': self.state.get('at', 0)}
        else:
            obj = {'ok': True, 'app': 'hanja', 'version': '1.2.0', 'updatedAt': self.state.get('at', 0),
                   'state': self.state}
        body = f"{cb}({json.dumps(obj, ensure_ascii=False)});" if cb else json.dumps(obj, ensure_ascii=False)
        route.fulfill(status=200, body=body, headers={'content-type': 'application/javascript'})

    def _merge(self, body):
        inc = body.get('state') if isinstance(body.get('state'), dict) else body
        st = self.state
        st['learnedChars'] = list(dict.fromkeys((st.get('learnedChars') or []) + (inc.get('learnedChars') or [])))
        st['learned'] = {**{k: True for k in (st.get('learned') or {})}, **{k: True for k in (inc.get('learned') or {})}}
        days = dict(st.get('learnedDays') or {})
        for d, rec in (inc.get('learnedDays') or {}).items():
            cur = days.get(d) or {'n': rec.get('n', 0), 'chars': [], 'words': [], 'at': 0}
            cur['chars'] = list(dict.fromkeys((cur.get('chars') or []) + (rec.get('chars') or [])))
            cur['words'] = list(dict.fromkeys((cur.get('words') or []) + (rec.get('words') or [])))
            cur['n'] = cur.get('n') or rec.get('n', 0)
            days[d] = cur
        st['learnedDays'] = days
        hist = dict(st.get('quizHistory') or {})
        for d, rec in (inc.get('quizHistory') or {}).items():
            cur = hist.get(d) or {'answered': {}, 'correct': 0, 'wrong': 0, 'total': 0, 'finished': False}
            cur['answered'] = {**(rec.get('answered') or {}), **(cur.get('answered') or {})}
            cur['total'] = max(int(cur.get('total') or 0), int(rec.get('total') or 0))
            cur['finished'] = bool(cur.get('finished') or rec.get('finished'))
            hist[d] = cur
        st['quizHistory'] = hist
        st['at'] = int(inc.get('at') or 0) or st.get('at', 0)
        # 예전 스크립트는 resetAt·purged·fix 를 모른 채 버린다
        st.pop('resetAt', None)
        st.pop('purged', None)
        st.pop('fix', None)


def main():
    httpd, port = serve()
    base = f'http://127.0.0.1:{port}/'
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ══ A) 새 기기 — 퀴즈를 끝낸 한 글자만 센다 ═══════════════════
            ctx, pg, errs = open_app(browser, base, 1368, 855)
            check('A 새 기기 — 콘솔 오류 0', not errs, errs=errs[:3])
            check('A 새 기기 — 배운 한자 0/66', header_n(pg) == '0', got=header_n(pg))
            st = pg.evaluate(STATE_JS)
            check('A 새 기기 — learnedChars 비어 있음', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
            check('A 새 기기 — 정리 규칙 판(fix) 기록', int(st.get('fix') or 0) >= 2, got=st.get('fix'))

            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(300)
            total = pg.inner_text('.qprog .big span').strip()
            check('A 퀴즈 — 오늘 3문제', total == '/ 3', got=total)
            answer_quiz(pg)
            pg.wait_for_timeout(400)
            st = pg.evaluate(STATE_JS)
            check('A 퀴즈 완료 — 배운 한자 정확히 1자', st.get('learnedChars') == ['空'], got=st.get('learnedChars'))
            check('A 퀴즈 완료 — 헤더 1/66', header_n(pg) == '1', got=header_n(pg))
            check('A 퀴즈 완료 — 배운 어휘 = 오늘 3개', sorted(st.get('learned') or {}) == sorted(TODAY_WORDS),
                  got=sorted(st.get('learned') or {}))
            ld = (st.get('learnedDays') or {}).get(TODAY_KEY) or {}
            check('A 퀴즈 완료 — 날짜별 기록 1자·3어휘', ld.get('chars') == ['空'] and sorted(ld.get('words') or []) == sorted(TODAY_WORDS),
                  got=ld)
            pg.click('.tab[data-tab="vocab"]')
            pg.wait_for_timeout(300)
            vsum = pg.inner_text('#vsum').replace('\n', ' ')
            check('A 어휘 모아보기 — 1자·3개로 숫자 일치', '1자' in vsum and '3개' in vsum, sum=vsum)
            rows = pg.evaluate("() => [...document.querySelectorAll('.vrow .vw b')].map(e => e.textContent.trim())")
            check('A 어휘 모아보기 — 오늘 어휘 3줄', sorted(rows) == sorted(TODAY_WORDS), rows=rows)
            shot(pg, 'hanja_r5_vocab_1368.png')
            pg.reload(wait_until='networkidle')
            pg.wait_for_timeout(900)
            st = pg.evaluate(STATE_JS)
            check('A 새로고침 뒤에도 1자 유지', st.get('learnedChars') == ['空'] and header_n(pg) == '1',
                  chars=st.get('learnedChars'), header=header_n(pg))
            shot(pg, 'hanja_r5_home_1368.png')
            ctx.close()

            # ══ B) 옛 3자 잔재가 남은 기기 (사용자 상황) ═══════════════════════
            ctx, pg, errs = open_app(browser, base, 1368, 855, legacy_state())
            check('B 옛 기록 — 콘솔 오류 0', not errs, errs=errs[:3])
            st = pg.evaluate(STATE_JS)
            check('B 옛 기록 — 3/66 → 1/66 로 바로잡힘', header_n(pg) == '1', got=header_n(pg))
            check('B 옛 기록 — 남은 글자는 오늘 공부한 空 하나', st.get('learnedChars') == ['空'], got=st.get('learnedChars'))
            check('B 옛 기록 — 뺀 글자(氣·溫) purged 표시', set((st.get('purged') or {}).keys()) == {'氣', '溫'},
                  got=st.get('purged'))
            check('B 옛 기록 — 어휘도 오늘 3개로 정리', sorted(st.get('learned') or {}) == sorted(TODAY_WORDS),
                  got=sorted(st.get('learned') or {}))
            vsum = ''
            pg.click('.tab[data-tab="vocab"]')
            pg.wait_for_timeout(300)
            vsum = pg.inner_text('#vsum').replace('\n', ' ')
            check('B 옛 기록 — 어휘 모아보기 1자·3개', '1자' in vsum and '3개' in vsum, sum=vsum)
            pg.click('.tab[data-tab="home"]')
            pg.wait_for_timeout(250)
            shot(pg, 'hanja_r5_after_1368.png')
            ctx.close()

            # B-2) 오늘 퀴즈 기록이 없는 옛 기기 — 0 에서 시작해 퀴즈를 끝내면 1
            ctx, pg, errs = open_app(browser, base, 412, 915, legacy_state(records=False))
            check('B-2 기록 없음 — 콘솔 오류 0', not errs, errs=errs[:3])
            st = pg.evaluate(STATE_JS)
            check('B-2 기록 없음 — 0/66', header_n(pg) == '0' and (st.get('learnedChars') or []) == [],
                  header=header_n(pg), chars=st.get('learnedChars'))
            check('B-2 기록 없음 — 3자는 purged 로 뺌', set((st.get('purged') or {}).keys()) == {'氣', '空', '溫'},
                  got=st.get('purged'))
            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(300)
            answer_quiz(pg)
            pg.wait_for_timeout(400)
            st = pg.evaluate(STATE_JS)
            check('B-2 퀴즈 끝내면 1/66', st.get('learnedChars') == ['空'] and header_n(pg) == '1',
                  chars=st.get('learnedChars'), header=header_n(pg))
            check('B-2 다시 배우면 purged 에서 空 풀림', '空' not in (st.get('purged') or {}), got=st.get('purged'))
            shot(pg, 'hanja_r5_home_412.png')
            ctx.close()

            # B-3) 옛 '하루 3자' 날짜 기록 — 그날의 한자 1자만 인정
            st3 = base_state(learned=dict(LEGACY_WORDS), learnedChars=list(LEGACY_CHARS),
                             learnedDays={YDAY_KEY: {'n': 1, 'chars': ['氣', '空', '溫'], 'at': 1765600000000}},
                             quizHistory={YDAY_KEY: {'answered': {}, 'correct': 3, 'wrong': 0, 'total': 3,
                                                     'finished': True, 'at': 1765600000000}})
            ctx, pg, errs = open_app(browser, base, 1368, 855, st3)
            st = pg.evaluate(STATE_JS)
            check('B-3 옛 3자 하루 — 그날 한자 氣 하나만', st.get('learnedChars') == ['氣'], got=st.get('learnedChars'))
            check('B-3 옛 3자 하루 — 헤더 1/66', header_n(pg) == '1', got=header_n(pg))
            check('B-3 옛 3자 하루 — 날짜 기록도 1자로 정리',
                  (st.get('learnedDays') or {}).get(YDAY_KEY, {}).get('chars') == ['氣'],
                  got=(st.get('learnedDays') or {}).get(YDAY_KEY))
            ctx.close()

            # B-4) 퀴즈 기록이 없는 날짜 기록(화면만 연 흔적)은 세지 않는다
            st4 = base_state(learned={'공기': True}, learnedChars=['氣'],
                             learnedDays={YDAY_KEY: {'n': 1, 'chars': ['氣'], 'at': 1765600000000}}, quizHistory={})
            ctx, pg, errs = open_app(browser, base, 1368, 855, st4)
            st = pg.evaluate(STATE_JS)
            check('B-4 퀴즈 없는 날 — 세지 않음', (st.get('learnedChars') or []) == [] and header_n(pg) == '0',
                  chars=st.get('learnedChars'), header=header_n(pg))
            ctx.close()

            # ══ C) 초기화·동기화 — 예전 합집합 서버가 3자를 들고 있어도 되살아나지 않는다 ══
            remote = {'v': 2, 'at': 1765000000000, 'date': TODAY_KEY, 'seen': list(LEGACY_CHARS),
                      'learnedChars': list(LEGACY_CHARS), 'learned': dict(LEGACY_WORDS),
                      'learnedDays': {TODAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(TODAY_WORDS), 'at': 1765000000000}},
                      'quizHistory': {TODAY_KEY: {'answered': {}, 'correct': 3, 'wrong': 0, 'total': 3,
                                                  'finished': True, 'at': 1765000000000}}}
            srv = OldServer(remote)
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855})
            ctx.add_init_script(seed_script(legacy_state(records=False)))
            ctx.add_init_script(sync_script())
            ctx.route('https://script.google.com/**', srv.handle)
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(2600)     # 부팅 자동 동기화(pull→push)
            st = pg.evaluate(STATE_JS)
            check('C 자동 동기화 — 옛 3자가 되살아나지 않음', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
            check('C 자동 동기화 — push 에 purged 표시', bool(srv.pushes) and 'purged' in (srv.pushes[-1] or {}),
                  keys=list((srv.pushes[-1] or {}).keys()))

            open_settings(pg)
            pg.click('#resetProgress')
            pg.wait_for_timeout(200)
            pg.click('#resetYes')
            pg.wait_for_timeout(1400)
            st = pg.evaluate(STATE_JS)
            check('C 초기화 — 기기 0자', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
            check('C 초기화 — resetAt 기록', int(st.get('resetAt') or 0) > 0, got=st.get('resetAt'))
            check('C 초기화 — 빈 기록 push(resetAt 포함)',
                  bool(srv.pushes) and srv.pushes[-1].get('learnedChars') == [] and int(srv.pushes[-1].get('resetAt') or 0) > 0,
                  last=(srv.pushes[-1] if srv.pushes else None))
            # 예전 서버는 3자를 그대로 들고 있다 → [지금 동기화]로 다시 당겨도 되살아나면 안 된다
            pg.click('#sheetSync')
            pg.wait_for_timeout(1800)
            st = pg.evaluate(STATE_JS)
            check('C 초기화 뒤 재동기화 — 여전히 0자', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
            check('C 초기화 뒤 재동기화 — 헤더 0/66', header_n(pg) == '0', got=header_n(pg))
            pg.click('#mDone')
            pg.wait_for_timeout(250)

            pg.click('.tab[data-tab="quiz"]')
            pg.wait_for_timeout(300)
            answer_quiz(pg)
            pg.wait_for_timeout(500)
            st = pg.evaluate(STATE_JS)
            check('C 초기화 뒤 퀴즈 — 1/66', st.get('learnedChars') == ['空'] and header_n(pg) == '1',
                  chars=st.get('learnedChars'), header=header_n(pg))
            open_settings(pg)
            pg.click('#sheetSync')
            pg.wait_for_timeout(1800)
            st = pg.evaluate(STATE_JS)
            check('C 다시 동기화 — 1/66 유지(옛 3자 부활 없음)', st.get('learnedChars') == ['空'] and header_n(pg) == '1',
                  chars=st.get('learnedChars'), header=header_n(pg))
            check('C 콘솔 오류 0', not errs, errs=errs[:3])
            pg.click('#mDone')
            pg.wait_for_timeout(200)
            shot(pg, 'hanja_r5_reset_1368.png')
            ctx.close()

            # C-2) 다른 기기가 더 최근에 초기화했다 → 이 기기도 빈 기록을 따른다
            remote2 = {'v': 2, 'at': 1765800000000, 'date': TODAY_KEY, 'resetAt': 1765800000000,
                       'learnedChars': [], 'learned': {}, 'learnedDays': {}, 'quizHistory': {}, 'seen': []}
            srv2 = OldServer(dict(remote2))
            srv2.handle_orig = srv2.handle
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855})
            ctx.add_init_script(seed_script(legacy_state()))
            ctx.add_init_script(sync_script())
            ctx.route('https://script.google.com/**', srv2.handle)

            def handler2(route, request):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(request.url).query)
                if request.method == 'POST':
                    srv2.pushes.append(json.loads(request.post_data or '{}'))
                    route.fulfill(status=200, body='ok', headers={'content-type': 'text/plain'})
                    return
                cb = (q.get('callback') or [''])[0]
                obj = {'ok': True, 'app': 'hanja', 'version': '1.2.0', 'updatedAt': remote2['at'], 'state': remote2}
                body = f"{cb}({json.dumps(obj, ensure_ascii=False)});" if cb else json.dumps(obj, ensure_ascii=False)
                route.fulfill(status=200, body=body, headers={'content-type': 'application/javascript'})
            ctx.unroute('https://script.google.com/**')
            ctx.route('https://script.google.com/**', handler2)
            pg = ctx.new_page()
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(2600)
            st = pg.evaluate(STATE_JS)
            check('C-2 다른 기기 초기화 — 이 기기도 0자', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
            check('C-2 다른 기기 초기화 — resetAt 따라감', st.get('resetAt') == remote2['resetAt'], got=st.get('resetAt'))
            ctx.close()

            browser.close()
    finally:
        httpd.shutdown()

    ok = sum(1 for c in report['checks'] if c['ok'])
    (ROOT / 'tools' / '_report_r5.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n{ok}/{len(report['checks'])} 통과 · 스크린샷 {len(report['shots'])}개")
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
