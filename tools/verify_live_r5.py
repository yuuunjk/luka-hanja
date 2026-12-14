#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r5 **라이브** 검증 — https://yuuunjk.github.io/luka-hanja/

- 라이브 index.html 이 저장소와 같은지(md5)·서비스워커 캐시 `v1.2.0-r5`
- 새 기기: 배운 한자 `0 / 66자` → 오늘 말뜻 퀴즈 3문제 완료 → `1 / 66자` (한 글자만)
- 옛 3자 잔재 상태로 열면 라이브 코드가 `1 / 66자` 로 바로잡음
- 라이브에서 초기화 → 예전 합집합 서버가 3자를 들고 있어도 재동기화 후에도 0 → 오늘 퀴즈 → 1 유지
- 1368×855 · 412×915 화면 잘림 없음, 콘솔 오류 0, 스크린샷 저장

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_live_r5.py
"""
import hashlib
import json
import sys
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
LIVE = 'https://yuuunjk.github.io/luka-hanja/'
KEY = 'hanja-maltteut-v1'
CFG_KEY = 'hanja-maltteut-sync'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
TODAY_KEY = '2026-12-14'
TODAY_CHAR = HANJA['空']
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words'][:3]]
LEGACY_CHARS = ['氣', '空', '溫']
LEGACY_WORDS = {w: True for c in LEGACY_CHARS for w in [x['w'] for x in HANJA[c]['words'][:3]]}

report = {'checks': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))


def shot(pg, name):
    pg.screenshot(path=str(OUT / name))
    report['shots'].append(name)


STATE_JS = "() => { try { return JSON.parse(localStorage.getItem('%s') || '{}'); } catch (e) { return {}; } }" % KEY


def seed_script(payload):
    return "localStorage.setItem('%s', %s);" % (KEY, json.dumps(json.dumps(payload, ensure_ascii=False)))


def base_state(**over):
    st = {'v': 2, 'date': TODAY_KEY, 'seen': [], 'learned': {}, 'learnedChars': [],
          'learnedDays': {}, 'quizHistory': {}, 'tab': 'home', 'char': None, 'today': None,
          'offset': 0, 'subject': '전체', 'quiz': {'answered': {}, 'round': 0, 'finished': False},
          'savedAt': 1765700000000}
    st.update(over)
    return st


def legacy_state(**over):
    st = base_state(learned=dict(LEGACY_WORDS), learnedChars=list(LEGACY_CHARS), char='空')
    st['learnedDays'] = {TODAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(TODAY_WORDS), 'at': 1765700000000}}
    st['quizHistory'] = {TODAY_KEY: {'answered': {w: 'correct' for w in TODAY_WORDS}, 'correct': 3,
                                    'wrong': 0, 'total': 3, 'finished': True, 'at': 1765700000000}}
    st.update(over)
    return st


def open_app(browser, w, h, init=None, wait=1200):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(LIVE + '?cachebust=live-r5', wait_until='networkidle')
    pg.wait_for_timeout(wait)
    return ctx, pg, errs


def header_n(pg):
    return pg.inner_text('#learnedN').strip()


def answer_quiz(pg):
    for _ in range(8):
        if pg.query_selector('.q-result'):
            break
        if not pg.query_selector('.options .opt'):
            break
        done = False
        for i in range(4):
            pg.click(f'.options .opt[data-opt="{i}"]')
            pg.wait_for_timeout(160)
            fb = pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback') else ''
            if '맞았어요' in fb:
                done = True
                pg.click('.q-actions [data-act="next"]')
                pg.wait_for_timeout(280)
                break
            pg.click('.q-actions [data-act="retry-pick"]')
            pg.wait_for_timeout(140)
        if not done:
            break


def keypad(pg, digits):
    for d in str(digits):
        pg.click(f'#lkPad [data-k="{d}"]')
        pg.wait_for_timeout(70)


def open_settings(pg, pin='1004'):
    pg.click('#gearBtn')
    pg.wait_for_timeout(300)
    if pg.query_selector('#lkPad [data-k="1"]'):
        keypad(pg, pin)
        pg.wait_for_timeout(400)


class OldServer:
    """예전 Apps Script(합집합만) 흉내 — resetAt·purged 같은 표시는 저장하지 않는다."""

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
            days[d] = cur
        st['learnedDays'] = days
        st['at'] = int(inc.get('at') or 0) or st.get('at', 0)
        for k in ('resetAt', 'purged', 'fix'):
            st.pop(k, None)


def main():
    local_md5 = hashlib.md5((ROOT / 'index.html').read_bytes()).hexdigest()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── 1) 저장소와 라이브가 같은 판인지 ──────────────────────────
        ctx, pg, errs = open_app(browser, 1368, 855)
        live_html = pg.evaluate("async () => await (await fetch('./index.html?x=1', {cache:'no-store'})).text()")
        check('라이브 index.html = 저장소 파일', hashlib.md5(live_html.encode('utf-8')).hexdigest() == local_md5,
              live=hashlib.md5(live_html.encode('utf-8')).hexdigest(), local=local_md5)
        check('라이브 버전 1.2.0', "APP_VERSION = '1.2.0'" in live_html)
        sw = pg.evaluate("async () => await (await fetch('./sw.js?x=1', {cache:'no-store'})).text()")
        check('라이브 캐시 v1.2.0-r5', "hanja-maltteut-v1.2.0-r5" in sw)
        check('새 기기 — 콘솔 오류 0', not errs, errs=errs[:3])
        check('새 기기 — 배운 한자 0/66', header_n(pg) == '0', got=header_n(pg))
        shot(pg, 'hanja_r5_live_home_1368.png')

        # ── 2) 라이브에서 오늘 퀴즈 3문제 → 1/66 ─────────────────────
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(500)
        total = pg.inner_text('.qprog .big span').strip()
        check('라이브 퀴즈 — 오늘 3문제', total == '/ 3', got=total)
        shot(pg, 'hanja_r5_live_quiz_1368.png')
        answer_quiz(pg)
        pg.wait_for_timeout(600)
        st = pg.evaluate(STATE_JS)
        check('라이브 퀴즈 완료 — learnedChars = [空]', st.get('learnedChars') == ['空'], got=st.get('learnedChars'))
        check('라이브 퀴즈 완료 — 헤더 1/66', header_n(pg) == '1', got=header_n(pg))
        check('라이브 퀴즈 완료 — 어휘 3개', sorted(st.get('learned') or {}) == sorted(TODAY_WORDS),
              got=sorted(st.get('learned') or {}))
        shot(pg, 'hanja_r5_live_quiz_done_1368.png')
        ctx.close()

        # ── 3) 옛 3자 잔재 — 라이브 코드가 1/66 으로 바로잡는지 ──────────
        ctx, pg, errs = open_app(browser, 1368, 855, seed_script(legacy_state()))
        st = pg.evaluate(STATE_JS)
        check('옛 3자 — 라이브에서 1/66', header_n(pg) == '1' and st.get('learnedChars') == ['空'],
              header=header_n(pg), chars=st.get('learnedChars'))
        check('옛 3자 — purged 표시', set((st.get('purged') or {}).keys()) == {'氣', '溫'}, got=st.get('purged'))
        check('옛 3자 — 콘솔 오류 0', not errs, errs=errs[:3])
        shot(pg, 'hanja_r5_live_fixed_1368.png')
        ctx.close()

        # ── 4) 라이브에서 초기화 → 옛 서버가 3자를 들고 있어도 부활 없음 ──
        remote = {'v': 2, 'at': 1765000000000, 'date': TODAY_KEY, 'seen': list(LEGACY_CHARS),
                  'learnedChars': list(LEGACY_CHARS), 'learned': dict(LEGACY_WORDS),
                  'learnedDays': {TODAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(TODAY_WORDS), 'at': 1765000000000}},
                  'quizHistory': {TODAY_KEY: {'answered': {}, 'correct': 3, 'wrong': 0, 'total': 3,
                                              'finished': True, 'at': 1765000000000}}}
        srv = OldServer(remote)
        ctx = browser.new_context(viewport={'width': 412, 'height': 915})
        ctx.add_init_script(seed_script(legacy_state()))
        ctx.add_init_script("localStorage.setItem('%s', JSON.stringify({url:'https://script.google.com/macros/s/FAKE_TOKEN/exec', key:'1004'}));" % CFG_KEY)
        ctx.route('https://script.google.com/**', srv.handle)
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(LIVE + '?cachebust=live-r5-sync', wait_until='networkidle')
        pg.wait_for_timeout(3000)
        st = pg.evaluate(STATE_JS)
        check('동기화 — 라이브에서도 옛 3자(氣·溫) 부활 없음',
              st.get('learnedChars') == ['空'] and not ({'氣', '溫'} & set(st.get('learnedChars') or [])),
              got=st.get('learnedChars'))
        open_settings(pg)
        pg.click('#resetProgress')
        pg.wait_for_timeout(250)
        pg.click('#resetYes')
        pg.wait_for_timeout(1600)
        st = pg.evaluate(STATE_JS)
        check('초기화 — 0자', (st.get('learnedChars') or []) == [] and int(st.get('resetAt') or 0) > 0,
              chars=st.get('learnedChars'), resetAt=st.get('resetAt'))
        pg.click('#sheetSync')
        pg.wait_for_timeout(2000)
        st = pg.evaluate(STATE_JS)
        check('초기화 뒤 재동기화 — 여전히 0자', (st.get('learnedChars') or []) == [], got=st.get('learnedChars'))
        pg.click('#mDone')
        pg.wait_for_timeout(300)
        shot(pg, 'hanja_r5_live_after_reset_412.png')
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(400)
        answer_quiz(pg)
        pg.wait_for_timeout(700)
        st = pg.evaluate(STATE_JS)
        check('초기화 뒤 퀴즈 — 1/66', st.get('learnedChars') == ['空'] and header_n(pg) == '1',
              chars=st.get('learnedChars'), header=header_n(pg))
        open_settings(pg)
        pg.click('#sheetSync')
        pg.wait_for_timeout(2000)
        st = pg.evaluate(STATE_JS)
        check('다시 동기화 — 1/66 유지', st.get('learnedChars') == ['空'], got=st.get('learnedChars'))
        check('412 — 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"),
              sw=pg.evaluate("() => document.documentElement.scrollWidth"), iw=412)
        check('콘솔 오류 0', not errs, errs=errs[:3])
        pg.click('#mDone')
        pg.wait_for_timeout(250)
        shot(pg, 'hanja_r5_live_home_412.png')
        ctx.close()
        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    (ROOT / 'tools' / '_report_live_r5.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n{ok}/{len(report['checks'])} 통과 · 스크린샷 {len(report['shots'])}개")
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
