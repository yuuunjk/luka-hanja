#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r7 **라이브** 검증 — https://yuuunjk.github.io/luka-hanja/

- 라이브 index.html 이 저장소 파일과 같은지(md5)·서비스워커 캐시 `hanja-maltteut-v1.2.0-r7`
- 다른 기기(아이 탭)에서 오늘(12-15 · 3일차 溫) 말뜻 퀴즈를 끝낸 기록만 받은 기기에서
  · 배운 한자 `2 / 66자` · 오늘 `1 / 1자`
  · 말뜻 퀴즈 `3문제 완료` · `맞은 문제 3` · `3 / 3문제를 맞혔어요` · 오늘 푼 문제 3개
  · 학습 달력 12월 15일 칸에 `溫` + `✓` + `3/3`
- 412×915 에서도 같은 수리 · 가로 넘침 0 · 콘솔 오류 0

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_live_r7.py
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
LIVE = os.environ.get('HANJA_BASE') or 'https://yuuunjk.github.io/luka-hanja/'
KEY = 'hanja-maltteut-v1'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r7'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}

TODAY_KEY = '2026-12-15'
YDAY_KEY = '2026-12-14'
TODAY_WORDS = [w['w'] for w in HANJA['溫']['words'][:3]]
YDAY_WORDS = [w['w'] for w in HANJA['空']['words'][:3]]
TS_YDAY = 1765710000000
TS_PURGE = 1765732000000
TS_TODAY = 1765764000000

report = {'checks': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:400])
    return ok


def shot(pg, name):
    pg.screenshot(path=str(OUT / name))
    report['shots'].append(name)


STATE_JS = "() => { try { return JSON.parse(localStorage.getItem('%s') || '{}'); } catch (e) { return {}; } }" % KEY


def items_for(words):
    out = []
    for n, w in enumerate(words, 1):
        src = next(x for h in DATA['hanja'] for x in h['words'] if x['w'] == w)
        opts = [{'w': w, 'm': src['m']}]
        for o in [x for x in words if x != w] + ['보온', '상온', '온천']:
            if len(opts) >= 4:
                break
            if any(o2['w'] == o for o2 in opts):
                continue
            s2 = next(x for h in DATA['hanja'] for x in h['words'] if x['w'] == o)
            opts.append({'w': o, 'm': s2['m']})
        out.append({'n': n, 'id': w, 'w': w, 'h': src['h'], 's': src['s'], 'e': src['e'],
                    'build': src['build'], 'options': opts, 'answer': 0, 'picks': [0]})
    return out


def broken_synced_state():
    return {'v': 2, 'date': TODAY_KEY, 'seen': ['溫'], 'learned': {w: True for w in YDAY_WORDS},
            'learnedChars': ['空'], 'learnedDays': {
                YDAY_KEY: {'n': 2, 'chars': ['空'], 'words': list(YDAY_WORDS), 'at': TS_YDAY}},
            'quizHistory': {
                YDAY_KEY: {'answered': {w: 'correct' for w in YDAY_WORDS}, 'correct': 3, 'wrong': 0,
                           'total': 3, 'finished': True, 'at': TS_YDAY},
                TODAY_KEY: {'answered': {w: 'correct' for w in TODAY_WORDS}, 'correct': 3, 'wrong': 0,
                            'total': 3, 'finished': True, 'at': TS_TODAY, 'items': items_for(TODAY_WORDS)}},
            'tab': 'home', 'char': '溫', 'today': None, 'offset': 0, 'subject': '전체',
            'quiz': {'answered': {}, 'round': 0, 'finished': False, 'picks': {}, 'options': {}},
            'savedAt': TS_TODAY + 1000, 'fix': 2, 'resetAt': 0, 'purged': {'氣': TS_PURGE, '溫': TS_PURGE}}


def open_app(browser, w, h, payload=None, wait=1500):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    if payload is not None:
        ctx.add_init_script("localStorage.setItem('%s', %s);" % (KEY, json.dumps(json.dumps(payload, ensure_ascii=False))))
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(LIVE + ('&' if '?' in LIVE else '?') + 'r7=' + str(int(__import__('time').time())), wait_until='networkidle')
    pg.wait_for_timeout(wait)
    return ctx, pg, errs


def cell(pg, ds):
    return pg.evaluate("""(ds) => {
      const c = document.querySelector('.cday[data-ds="' + ds + '"]');
      if (!c) return null;
      const q = (s) => { const e = c.querySelector(s); return e ? e.textContent.trim() : ''; };
      return {cls: c.className, done: !!c.querySelector('.cd-ok'), ch: q('.cd-c'), score: q('.cd-s')};
    }""", ds)


def main():
    local_md5 = hashlib.md5((ROOT / 'index.html').read_bytes()).hexdigest()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── 1) 배포물이 저장소와 같은 판인지 ────────────────────────
        ctx, pg, errs = open_app(browser, 1368, 855)
        html = pg.evaluate("async () => await (await fetch('./index.html?x=' + Date.now(), {cache:'no-store'})).text()")
        sw = pg.evaluate("async () => await (await fetch('./sw.js?x=' + Date.now(), {cache:'no-store'})).text()")
        check('라이브 index.html = 저장소 파일', hashlib.md5(html.encode('utf-8')).hexdigest() == local_md5,
              live=hashlib.md5(html.encode('utf-8')).hexdigest(), local=local_md5)
        check('라이브 캐시 판 r7', CACHE_NAME in sw)
        check('라이브에 r7 함수가 있음', all(s in html for s in
              ('function repairTodayLearned', 'function reconcilePurged', 'function releasePurgedByDays')))
        check('새 기기 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 2) 엄마 탭 상황 재현 — 1368×855 ────────────────────────
        ctx, pg, errs = open_app(browser, 1368, 855, broken_synced_state())
        n = pg.inner_text('#learnedN').strip()
        pill = pg.inner_text('#pillN').strip()
        check('라이브 — 배운 한자 2/66 · 오늘 1/1', n == '2' and pill == '1', got=(n, pill))
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(450)
        qprog = pg.inner_text('#qprog').replace('\n', ' ')
        mprog = pg.inner_text('#qmprog').replace('\n', ' ')
        res = (pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else '')
        check('라이브 퀴즈 — 맞은 문제 3 · 3문제 완료', '맞은 문제 3' in qprog and '3문제 완료' in mprog, got=(qprog, mprog))
        check('라이브 퀴즈 — 3 / 3문제를 맞혔어요', '3 / 3문제를 맞혔어요' in res, got=res[:100])
        check('라이브 퀴즈 — 오늘 푼 문제 3개', len(pg.query_selector_all('.rv-item')) == 3,
              got=len(pg.query_selector_all('.rv-item')))
        check('라이브 퀴즈 — 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"))
        shot(pg, 'hanja_r7_quiz_synced.png')

        pg.click('.tab[data-tab="cal"]')
        pg.wait_for_timeout(500)
        t = cell(pg, TODAY_KEY)
        y = cell(pg, YDAY_KEY)
        check('라이브 달력 — 12-15 칸 溫 ✓ 3/3', bool(t) and t['done'] and t['ch'] == '溫' and t['score'] == '3/3', got=t)
        check('라이브 달력 — 12-14 칸 空 3/3', bool(y) and y['ch'] == '空' and y['score'] == '3/3', got=y)
        check('라이브 달력 — 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"))
        shot(pg, 'hanja_r7_cal_synced.png')

        pg.click('.cday[data-ds="%s"]' % TODAY_KEY)
        pg.wait_for_timeout(400)
        body = pg.inner_text('#mcard').replace('\n', ' ')
        check('라이브 달력 팝업 — 3일차 · 溫 · 3/3', all(k in body for k in ('12월 15일', '3일차', '따뜻할 온', '말뜻 퀴즈 3/3')),
              got=body[:160])
        pg.keyboard.press('Escape')
        st = pg.evaluate(STATE_JS)
        check('라이브 기록 — 溫 은 purged 에서 풀리고 氣 는 그대로',
              '溫' not in (st.get('purged') or {}) and '氣' in (st.get('purged') or {}), got=st.get('purged'))
        check('라이브 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 3) 폰 412×915 ─────────────────────────────────────────
        ctx, pg, errs = open_app(browser, 412, 915, broken_synced_state())
        check('라이브 폰 — 2/66 · 오늘 1/1',
              (pg.inner_text('#learnedN').strip(), pg.inner_text('#pillN').strip()) == ('2', '1'),
              got=(pg.inner_text('#learnedN').strip(), pg.inner_text('#pillN').strip()))
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(450)
        check('라이브 폰 — 3 / 3문제를 맞혔어요 · 복기 3문제',
              '3 / 3문제를 맞혔어요' in (pg.inner_text('.q-result').replace('\n', ' ') if pg.query_selector('.q-result') else '')
              and len(pg.query_selector_all('.rv-item')) == 3)
        check('라이브 폰 — 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"))
        shot(pg, 'hanja_r7_quiz_synced_412.png')
        pg.click('.tab[data-tab="cal"]')
        pg.wait_for_timeout(450)
        t4 = cell(pg, TODAY_KEY)
        check('라이브 폰 달력 — 12-15 칸 溫 3/3', bool(t4) and t4['ch'] == '溫' and t4['score'] == '3/3', got=t4)
        shot(pg, 'hanja_r7_cal_synced_412.png')
        check('라이브 폰 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    (ROOT / 'tools' / '_report_live_r7.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n{ok}/{len(report['checks'])} 통과 · 스크린샷 {len(report['shots'])}개")
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
