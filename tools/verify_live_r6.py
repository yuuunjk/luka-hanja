#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r6 **라이브** 검증 — https://yuuunjk.github.io/luka-hanja/

- 라이브 index.html 이 저장소와 같은지(md5)·서비스워커 캐시 `hanja-maltteut-v1.2.0-r6`
- 말뜻 퀴즈 3문제를 끝내면 완료 화면 아래에 **오늘 푼 문제 3개**(질문·보기·내가 고른 답·정답·예문)가 남는지
- 새로고침해도 그대로인지 / `다시 풀기`로 새 판이 시작되는지
- 예전 기록(items 없음)은 점수만 보이고 안내 문구로 조용히 넘어가는지
- 학습 달력에서 **한자가 칸 한가운데**(가로·세로 오차 1px 이내)에 오는지
- 기록이 있는 날짜를 누르면 **그날 배운 한자·어휘 팝업**이 열리고 ✕·배경·Esc 로 닫히는지
- 1368×855 · 1280×740 · 800×1280 · 412×915 에서 가로 넘침 0, 콘솔 오류 0, 스크린샷 저장

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_live_r6.py
     (로컬 미리보기)  HANJA_BASE=http://127.0.0.1:8099/index.html python3 tools/verify_live_r6.py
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
TAG = 'live-r6' if not os.environ.get('HANJA_BASE') else 'local-r6'
KEY = 'hanja-maltteut-v1'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
TODAY_KEY = '2026-12-14'

report = {'checks': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))
    return ok


def shot(pg, name):
    pg.screenshot(path=str(OUT / name))
    report['shots'].append(name)


STATE_JS = "() => { try { return JSON.parse(localStorage.getItem('%s') || '{}'); } catch (e) { return {}; } }" % KEY


def seed_script(payload):
    return "localStorage.setItem('%s', %s);" % (KEY, json.dumps(json.dumps(payload, ensure_ascii=False)))


def base_state(**over):
    st = {'v': 2, 'date': TODAY_KEY, 'seen': [], 'learned': {}, 'learnedChars': [], 'learnedDays': {},
          'quizHistory': {}, 'tab': 'home', 'char': None, 'today': None, 'offset': 0, 'subject': '전체',
          'quiz': {'answered': {}, 'round': 0, 'finished': False, 'picks': {}, 'options': {}},
          'savedAt': 1765700000000}
    st.update(over)
    return st


def history_state():
    """지난 며칠 기록이 있는 상태 — 학습 달력·팝업 확인용"""
    st = base_state()
    for d, dayn, done in [('2026-12-03', 1, True), ('2026-12-05', 2, True), ('2026-12-10', 3, True), ('2026-12-11', 4, False)]:
        h = HANJA[DATA['days'][dayn - 1]['hanja'][0]]
        st['learnedDays'][d] = {'n': dayn, 'chars': [h['c']], 'words': [w['w'] for w in h['words'][:3]],
                                'at': 1765700000000}
        if h['c'] not in st['learnedChars']:
            st['learnedChars'].append(h['c'])
        for w in h['words'][:3]:
            st['learned'][w['w']] = True
        if done:
            st['quizHistory'][d] = {'answered': {w['w']: 'correct' for w in h['words'][:3]},
                                    'correct': 2, 'wrong': 1, 'total': 3, 'finished': True,
                                    'at': 1765700000000}
    return st


def open_app(browser, w, h, init=None, wait=1100):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(LIVE + ('&' if '?' in LIVE else '?') + 'cachebust=' + TAG, wait_until='networkidle')
    pg.wait_for_timeout(wait)
    return ctx, pg, errs


def answer_round(pg, wrong_on=()):
    """3문제를 푼다. wrong_on 에 든 번호의 문제는 한 번 이상 틀린 뒤 다시 골라 끝까지 맞히고,
    나머지는 일부러 틀리고 그대로 넘어간다."""
    for qn in range(3):
        for i in range(4):
            pg.click('.options .opt[data-opt="%d"]' % i)
            pg.wait_for_timeout(120)
            fb = pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback') else ''
            if '맞았어요' in fb:
                break
            if qn in wrong_on and pg.query_selector('.q-actions [data-act="retry-pick"]'):
                pg.click('.q-actions [data-act="retry-pick"]')
                pg.wait_for_timeout(110)
                continue
            break
        pg.click('.q-actions [data-act="next"]')
        pg.wait_for_timeout(200)


GEO = """() => {
  const out = [];
  document.querySelectorAll('.cday[data-ds]').forEach((c) => {
    const b = c.getBoundingClientRect(), g = c.querySelector('.cd-c');
    if (!g) return;
    const gb = g.getBoundingClientRect();
    out.push({ds: c.dataset.ds,
      dx: +(gb.x + gb.width / 2 - (b.x + b.width / 2)).toFixed(2),
      dy: +(gb.y + gb.height / 2 - (b.y + b.height / 2)).toFixed(2),
      overflow: c.scrollHeight > c.clientHeight + 1});
  });
  return out;
}"""

MODAL = """() => {
  const m = document.querySelector('#mcard'), b = m.getBoundingClientRect();
  return {w: Math.round(b.width), h: Math.round(b.height),
          scrollable: m.scrollHeight > m.clientHeight + 1,
          inside: b.y >= -0.5 && b.bottom <= innerHeight + 0.5,
          pageOverflow: document.documentElement.scrollWidth > innerWidth,
          open: !document.getElementById('modal').hidden,
          label: document.getElementById('modal').getAttribute('aria-label')};
}"""

OVER = """() => {
  const m = document.querySelector('.q-main');
  const v = document.querySelector('.view.quiz');
  return {mainOverflow: m.scrollHeight > m.clientHeight + 1,
          viewOverflow: v.scrollHeight > v.clientHeight + 1,
          pageOverflow: document.documentElement.scrollWidth > innerWidth};
}"""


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
        check('라이브 캐시 v1.2.0-r6', "hanja-maltteut-v1.2.0-r6" in sw)
        check('3기능 코드가 라이브에 있음',
              all(s in live_html for s in ('function reviewSection', 'function quizItems',
                                           'function openCalDay', 'function freshQuiz')))
        check('새 기기 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 2) 1368×855 — 퀴즈 완료 화면 복기 ────────────────────────
        ctx, pg, errs = open_app(browser, 1368, 855)
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(400)
        answer_round(pg, wrong_on=(1,))
        pg.wait_for_timeout(500)
        st = pg.evaluate(STATE_JS)
        rec = (st.get('quizHistory') or {}).get(TODAY_KEY) or {}
        items = rec.get('items') or []
        check('1368 — 완료 화면에 복기 3문제', len(pg.query_selector_all('.rv-item')) == 3,
              got=len(pg.query_selector_all('.rv-item')))
        check('1368 — 기록에 items 3개(보기·고른 답·정답)', len(items) == 3 and all(
            len(i.get('options') or []) == 4 and 'answer' in i and len(i.get('picks') or []) for i in items),
            got=[{k: i.get(k) for k in ('id', 'answer', 'picks')} for i in items])
        check('1368 — 틀린 문제는 내가 고른 답 + 정답 두 줄',
              all(len(pg.query_selector_all('.rv-item:nth-of-type(%d) .rv-row' % (n + 1))) == 2
                  for n in range(3) if rec.get('answered', {}).get(items[n]['id']) == 'wrong'),
              rows=[len(pg.query_selector_all('.rv-item:nth-of-type(%d) .rv-row' % (n + 1))) for n in range(3)],
              answered=rec.get('answered'))
        check('1368 — 맞힌 문제는 한 줄(내가 고른 답 = 정답)',
              all(len(pg.query_selector_all('.rv-item:nth-of-type(%d) .rv-row' % (n + 1))) == 1
                  for n in range(3) if rec.get('answered', {}).get(items[n]['id']) != 'wrong'))
        check('1368 — 다시 골라 맞힌 문제는 배지에 표시',
              '다시 골라' in (pg.inner_text('.q-review') if pg.query_selector('.q-review') else ''))
        check('1368 — 복기 리스트에 질문·예문', pg.evaluate("""() => {
                  const a = document.querySelectorAll('.rv-item');
                  return a.length === 3 && [...a].every((x) => x.querySelector('.rv-q') && x.querySelector('.rv-ex'));
              }"""))
        geo = pg.evaluate(OVER)
        check('1368 — 스크롤·가로 넘침 0', not geo['mainOverflow'] and not geo['viewOverflow'] and not geo['pageOverflow'],
              **geo)
        shot(pg, 'hanja_r6_quiz_review_1368.png')

        # 새로고침 뒤 유지
        before = [(i['id'], i['picks'], i['answer']) for i in items]
        pg.reload(wait_until='networkidle')
        pg.wait_for_timeout(800)
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(400)
        st2 = pg.evaluate(STATE_JS)
        rec2 = (st2.get('quizHistory') or {}).get(TODAY_KEY) or {}
        after = [(i['id'], i['picks'], i['answer']) for i in (rec2.get('items') or [])]
        check('1368 — 새로고침해도 복기 3문제 유지', len(pg.query_selector_all('.rv-item')) == 3,
              got=len(pg.query_selector_all('.rv-item')))
        check('1368 — 새로고침해도 고른 답 그대로', before == after, before=before, after=after)

        # 다시 풀기
        pg.click('.q-done [data-act="retry"]')
        pg.wait_for_timeout(500)
        st3 = pg.evaluate(STATE_JS)
        rec3 = (st3.get('quizHistory') or {}).get(TODAY_KEY) or {}
        check('1368 — 다시 풀기 → 새 문제', bool(pg.query_selector('.options .opt')) and
              not (rec3.get('finished')), finished=rec3.get('finished'))
        check('1368 — 다시 풀기 → 복기 비움·차례 올림', not (rec3.get('items') or []) and
              int((st3.get('quiz') or {}).get('round') or 0) == 1, items=len(rec3.get('items') or []))
        check('1368 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 3) 412×915 — 퀴즈 완료 화면 ──────────────────────────────
        ctx, pg, errs = open_app(browser, 412, 915)
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(400)
        answer_round(pg, wrong_on=(0,))
        pg.wait_for_timeout(500)
        check('412 — 복기 3문제', len(pg.query_selector_all('.rv-item')) == 3,
              got=len(pg.query_selector_all('.rv-item')))
        geo = pg.evaluate(OVER)
        check('412 — 가로 넘침 0', not geo['pageOverflow'], **geo)
        shot(pg, 'hanja_r6_quiz_review_412.png')
        check('412 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 4) 예전 기록(items 없음) — 점수만 + 안내 ────────────────
        legacy = base_state()
        h = HANJA['空']
        words = [w['w'] for w in h['words'][:3]]
        legacy['learnedDays'][TODAY_KEY] = {'n': 2, 'chars': ['空'], 'words': words, 'at': 1765700000000}
        legacy['learnedChars'] = ['空']
        legacy['learned'] = {w: True for w in words}
        legacy['quizHistory'][TODAY_KEY] = {'answered': {w: 'correct' for w in words}, 'correct': 2,
                                            'wrong': 1, 'total': 3, 'finished': True, 'at': 1765700000000}
        legacy['quiz'] = {'answered': {w: 'correct' for w in words}, 'round': 0, 'finished': True,
                          'picks': {}, 'options': {}}
        ctx, pg, errs = open_app(browser, 1368, 855, seed_script(legacy))
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(400)
        note = pg.inner_text('.q-review') if pg.query_selector('.q-review') else ''
        check('옛 기록 — 크래시 없이 점수 카드', bool(pg.query_selector('.q-result')))
        check('옛 기록 — 복기 대신 안내 문구', '다시 풀기' in note and not pg.query_selector('.rv-item'), note=note[:80])
        check('옛 기록 — 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 5) 학습 달력 — 한자 가운데 + 날짜 팝업 ───────────────────
        seed = history_state()
        for w, hh, tag in [(1368, 855, '1368'), (1280, 740, '1280x740'), (800, 1280, '800'), (412, 915, '412')]:
            ctx, pg, errs = open_app(browser, w, hh, seed_script(seed))
            pg.click('.tab[data-tab="cal"]')
            pg.wait_for_timeout(400)
            cells = pg.evaluate(GEO)
            check('%s 달력 — 기록 있는 칸 모두 한자 중심(오차 1px)' % tag,
                  bool(cells) and all(abs(c['dx']) <= 1 and abs(c['dy']) <= 1 for c in cells), cells=cells)
            check('%s 달력 — 칸 내용 넘침 0' % tag, all(not c['overflow'] for c in cells))
            check('%s 달력 — 가로 넘침 0' % tag,
                  pg.evaluate("() => document.documentElement.scrollWidth === innerWidth"))
            if tag == '1368':
                shot(pg, 'hanja_r6_cal_1368.png')
            if tag == '412':
                shot(pg, 'hanja_r6_cal_412.png')
            # 날짜를 눌러 팝업
            pg.click('.cday[data-ds="2026-12-05"]')
            pg.wait_for_timeout(400)
            info = pg.evaluate(MODAL)
            body = pg.inner_text('#mcard')
            check('%s 팝업 — 열림' % tag, info['open'] and info['inside'], **info)
            check('%s 팝업 — 내용(날짜·일차·한자·퀴즈·어휘)' % tag,
                  all(k in body for k in ('12월 5일', '2일차', '빌 공', '말뜻 퀴즈 2/3', '이 날 배운 어휘')),
                  got=body[:160].replace('\n', ' | '))
            check('%s 팝업 — 어휘 3개(한자·뜻·예문)' % tag,
                  len(pg.query_selector_all('#mcard .dw')) == 3 and
                  len(pg.query_selector_all('#mcard .dw-e')) == 3,
                  got=len(pg.query_selector_all('#mcard .dw')))
            check('%s 팝업 — 가로 넘침 0' % tag, not info['pageOverflow'])
            if tag == '1368':
                shot(pg, 'hanja_r6_cal_modal_1368.png')
            if tag == '412':
                shot(pg, 'hanja_r6_cal_modal_412.png')
            # ✕ / 배경 / Esc 로 닫기
            pg.click('#mcard .mclose')
            pg.wait_for_timeout(250)
            check('%s 팝업 — ✕ 닫힘' % tag, pg.evaluate("() => document.getElementById('modal').hidden"))
            pg.click('.cday[data-ds="2026-12-03"]')
            pg.wait_for_timeout(300)
            pg.mouse.click(6, hh - 6)
            pg.wait_for_timeout(250)
            check('%s 팝업 — 바깥 배경 닫힘' % tag, pg.evaluate("() => document.getElementById('modal').hidden"))
            pg.click('.cday[data-ds="2026-12-10"]')
            pg.wait_for_timeout(300)
            pg.keyboard.press('Escape')
            pg.wait_for_timeout(250)
            check('%s 팝업 — Esc 닫힘' % tag, pg.evaluate("() => document.getElementById('modal').hidden"))
            # 아직 기록 없는 날은 눌러도 안 열림
            check('%s 팝업 — 기록 없는 날은 버튼 아님' % tag,
                  pg.evaluate("() => document.querySelectorAll('#calgrid [data-ds]').length") == 4,
                  got=pg.evaluate("() => document.querySelectorAll('#calgrid [data-ds]').length"))
            # 키보드(Enter)로도 열린다
            pg.focus('.cday[data-ds="2026-12-03"]')
            pg.keyboard.press('Enter')
            pg.wait_for_timeout(300)
            check('%s 팝업 — Enter 키로도 열림' % tag,
                  pg.evaluate("() => !document.getElementById('modal').hidden"))
            pg.keyboard.press('Escape')
            pg.wait_for_timeout(200)
            check('%s — 콘솔 오류 0' % tag, not errs, errs=errs[:3])
            ctx.close()

        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    (ROOT / 'tools' / '_report_live_r6.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\n{ok}/{len(report['checks'])} 통과 · 스크린샷 {len(report['shots'])}개")
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
