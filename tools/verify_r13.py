#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r13 로컬 검증 — 말뜻 퀴즈 보기 균형 개선 + 조사 오타 수정.

무엇을 확인하나
 A) 여러 일차(1·5·15·30일차 · 2바퀴)의 말뜻 퀴즈 3문제를 실제로 풀어 보며:
    · 같은 한자(정답과 한자 1자 이상 겹침) 오답이 최대 1개
    · 나머지 2개 이상은 정답의 한자와 하나도 겹치지 않는 다른 한자 어휘 + 뜻이 확연히 다른 말
    · 4개 보기의 어휘(w)·뜻(m)이 서로 겹치지 않음
    · 오늘 세션 어휘 → 이미 배운 어휘 → 이전 일차 1바퀴 어휘 순으로 고르고, 아직 안 배운
      2바퀴 어휘(15일차 住의 주택·주거 등)는 1바퀴 오답에 끼지 않음
 B) 15일차 住(살 주) 3문제(주소·주민·거주)의 실제 보기 구성(같은 한자 1 + 다른 한자 2)
 C) 문제 카드 문구 '두 한자가 만나 만들어진 말의 뜻은 무엇일까요?' — '두 한자이' 없음
 D) 화면 버전 v1.2.0 유지 · sw.js 캐시 hanja-maltteut-v1.2.0-r13 · 가로 넘침 0 · 콘솔/페이지 오류 0
 E) 같은 상태에서 새로고침해도 같은 문제·보기 순서(결정론 시드)

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r13.py
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
CACHE_NAME = 'hanja-maltteut-v1.2.0-r13'
LS_KEY = 'hanja-maltteut-v1'
KST = timezone(timedelta(hours=9))
EPOCH = datetime(2026, 12, 13, tzinfo=KST)   # 1일차

DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
DAYS = DATA['days']
WORDS = []
BY_W = {}
BY_M = {}
for h in DATA['hanja']:
    for i, w in enumerate(h['words']):
        row = dict(w, g=h['c'], day=h['day'], idx=i)
        WORDS.append(row)
        BY_W[w['w']] = row
        BY_M[w['m']] = row
FIRST_ROUND = set()
for h in DATA['hanja']:
    for w in h['words'][:3]:
        FIRST_ROUND.add(w['w'])

report = {'checks': [], 'errors': [], 'shots': [], 'scenarios': {}}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:800])
    return ok


def bigrams(s):
    t = ''.join(ch if ch.isalnum() else ' ' for ch in str(s))
    return {t[i:i + 2] for i in range(len(t) - 1) if ' ' not in t[i:i + 2]}


def overlap_ratio(a, b):
    return (len(a & b) / len(a)) if a else 0.0


def meaning_too_close(a, b):
    a = str(a or '')
    b = str(b or '')
    if not a or not b:
        return False
    if a == b or b in a or a in b:
        return True
    ab, bb = bigrams(a), bigrams(b)
    return overlap_ratio(ab, bb) > 0.25 or overlap_ratio(bb, ab) > 0.25


def shares_hanja(x, ans):
    if x['g'] == ans['g']:
        return True
    return bool(set(x['h']) & set(ans['h']))


def day_for(n):
    """n일차 = EPOCH + (n-1)일."""
    return (EPOCH + timedelta(days=n - 1)).date().isoformat()


def session_words_for(n):
    """1바퀴 n일차(1~66) 또는 lim>=67 2바퀴(한 바퀴 모두 배운 상태)의 오늘 세션 어휘."""
    slot = (n - 1) % len(DAYS)
    ch = HANJA[DAYS[slot]['hanja'][0]]
    if n <= len(DAYS):
        return ch, ch['words'][:3]
    return ch, ch['words'][3:]


def learned_through(days_done):
    """1일차~days_done일차 말뜻 퀴즈를 마친 상태의 learned·learnedChars."""
    words, chars = [], []
    for i in range(days_done):
        ch = HANJA[DAYS[i]['hanja'][0]]
        chars.append(ch['c'])
        words.extend(w['w'] for w in ch['words'][:3])
    return words, chars


def make_state(today, learned_words=None, learned_chars=None):
    return {
        'v': 2, 'date': today, 'seen': [],
        'learned': {w: True for w in (learned_words or [])},
        'learnedChars': list(learned_chars or []),
        'learnedDays': {}, 'quizHistory': {},
        'tab': 'home', 'char': None, 'today': None, 'offset': 0, 'subject': '전체',
        'quiz': {'answered': {}, 'round': 0, 'finished': False, 'picks': {}, 'options': {}},
        'savedAt': 0, 'resetAt': 0, 'purged': {}, 'fix': 2,
    }


def serve():
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def open_app(browser, base, w, h, today_iso, state, seed_state=True):
    """today_iso 날짜로 고정한 컨텍스트를 연다. state 가 있으면 (처음 한 번만) 심는다."""
    ts = int(datetime.strptime(today_iso, '%Y-%m-%d').replace(hour=12, tzinfo=KST).timestamp() * 1000)
    init = """
    (() => {
      const FIX = %d;
      const RealDate = Date;
      function FakeDate(...a) {
        if (!(this instanceof FakeDate)) return new RealDate(FIX).toString();
        if (a.length === 0) return new RealDate(FIX);
        return new RealDate(...a);
      }
      FakeDate.prototype = RealDate.prototype;
      FakeDate.now = () => FIX;
      FakeDate.parse = RealDate.parse;
      FakeDate.UTC = RealDate.UTC;
      window.Date = FakeDate;
    })();
    """ % ts
    if state is not None and seed_state:
        init += "\nif (!localStorage.getItem('%s')) localStorage.setItem('%s', %s);" % (
            LS_KEY, LS_KEY, json.dumps(json.dumps(state, ensure_ascii=False)))
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1,
                              timezone_id='Asia/Seoul')
    ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs


def read_question(pg):
    return pg.evaluate("""() => ({
      tiles: [...document.querySelectorAll('.qcard .qt b')].map(e => e.textContent.trim()),
      hint: (document.querySelector('.hintline') || {}).innerText || '',
      cap: (document.querySelector('.qcard .cap') || {}).innerText || '',
      label: (document.querySelector('.qcard') || {}).getAttribute ? document.querySelector('.qcard').getAttribute('aria-label') : '',
      step: (document.querySelector('.q-head .step') || {}).innerText || '',
      opts: [...document.querySelectorAll('.options .opt .om')].map(e => e.textContent.trim()),
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    })""")


def answer_current(pg):
    """현재 문제를 실제 클릭으로 맞힐 때까지(오답이면 다시 고르기) 진행하고 정답 번호를 돌려준다."""
    for i in range(4):
        pg.click('.options .opt[data-opt="%d"]' % i)
        pg.wait_for_timeout(160)
        fb = pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback .fb-top') else ''
        if '맞았어요' in fb:
            return i
        if pg.query_selector('.q-actions [data-act="retry-pick"]'):
            pg.click('.q-actions [data-act="retry-pick"]')
            pg.wait_for_timeout(140)
    return -1


def walk_quiz(pg, n_day, scenario):
    """3문제를 차례로 읽고·풀어 보며 보기 구성을 모은다."""
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(450)
    ch, session = session_words_for(n_day)
    session_names = {w['w'] for w in session}
    captured = []
    ok_all = True
    for qi in range(3):
        q = read_question(pg)
        rows = [BY_M.get(m) for m in q['opts']]
        step_ok = check('[%s] %d번째 문제 보기 4개' % (scenario, qi + 1), len(q['opts']) == 4 and all(rows), opts=q['opts'])
        ok_all = ok_all and step_ok
        if not all(rows):
            break
        # 문제(한자 조합) → 오늘 세션의 어휘
        ans = None
        for w in session:
            if [b['c'] for b in w['build']] == q['tiles']:
                ans = BY_W[w['w']]
                break
        check('[%s] %d번째 문제 — 오늘 세션 어휘' % (scenario, qi + 1), ans is not None, tiles=q['tiles'],
              session=list(session_names))
        if not ans:
            break
        names = [r['w'] for r in rows]
        check('[%s] %d번째 문제 — 정답 보기 포함' % (scenario, qi + 1), ans['w'] in names, opts=names)
        check('[%s] %d번째 문제 — 어휘 4개 모두 다름' % (scenario, qi + 1), len(set(names)) == 4, opts=names)
        check('[%s] %d번째 문제 — 뜻 4개 모두 다름' % (scenario, qi + 1), len(set(q['opts'])) == 4, opts=q['opts'])
        wrong = [r for r in rows if r['w'] != ans['w']]
        same = [r for r in wrong if shares_hanja(r, ans)]
        other = [r for r in wrong if not shares_hanja(r, ans)]
        check('[%s] %d번째 문제 — 같은 한자 오답 최대 1개' % (scenario, qi + 1), len(same) <= 1,
              ans=ans['w'], same=[r['w'] for r in same])
        check('[%s] %d번째 문제 — 다른 한자 오답 2개' % (scenario, qi + 1), len(other) == 2,
              ans=ans['w'], other=[r['w'] for r in other])
        check('[%s] %d번째 문제 — 다른 한자 오답은 뜻이 확연히 다름' % (scenario, qi + 1),
              all(not meaning_too_close(ans['m'], r['m']) for r in other),
              ans=ans['m'], other=[(r['w'], r['m']) for r in other])
        if same:
            check('[%s] %d번째 문제 — 같은 한자 오답은 오늘 세션 어휘에서' % (scenario, qi + 1),
                  same[0]['w'] in session_names, ans=ans['w'], same=same[0]['w'], session=list(session_names))
        # 문구 확인
        want_hint = ('두 한자가' if len(q['tiles']) == 2 else '이 한자들이') + ' 만나 만들어진 말의 뜻은 무엇일까요?'
        check('[%s] %d번째 문제 — 문구 정상' % (scenario, qi + 1),
              q['hint'].strip() == want_hint and '한자이' not in q['hint'], hint=q['hint'])
        check('[%s] %d번째 문제 — 가로 넘침 0' % (scenario, qi + 1), q['overflow'] <= 0, overflow=q['overflow'])
        captured.append({
            'n': qi + 1, 'step': q['step'], 'answer': ans['w'], 'answer_h': ans['h'], 'answer_m': ans['m'],
            'options': [{'w': r['w'], 'h': r['h'], 'm': r['m'], 'g': r['g'], 'day': r['day'],
                         'same_hanja': shares_hanja(r, ans)} for r in rows],
            'same_hanja_wrong': [r['w'] for r in same], 'other_hanja_wrong': [r['w'] for r in other],
            'hint': q['hint'].strip(),
        })
        # 실제로 풀어서 다음 문제로
        got = answer_current(pg)
        check('[%s] %d번째 문제 — 실제 클릭으로 정답' % (scenario, qi + 1), got >= 0, got=got)
        nxt = pg.query_selector('.q-actions [data-act="next"]')
        if nxt:
            nxt.click()
            pg.wait_for_timeout(260)
    check('[%s] 3문제 완료 후 결과 화면' % scenario, pg.query_selector('.q-result') is not None)
    report['scenarios'][scenario] = {'day_n': n_day, 'char': ch['c'], 'session': list(session_names), 'questions': captured}
    return ok_all, captured


def scenario_local(browser, base):
    # ── 1) 15일차 住, 앞 일차(1~14일차) 배운 상태 — 실제 아이 상황 ──
    today = day_for(15)
    lw, lc = learned_through(14)
    ctx, pg, errs = open_app(browser, base, 1368, 855, today, make_state(today, lw, lc))
    ok, cap = walk_quiz(pg, 15, '15일차 住 · 14일차까지 배운 상태')
    for q in cap:
        check('[15일차배움] %s — 다른 한자 오답은 이미 배운 어휘' % q['answer'],
              all(r['w'] in set(lw) or r['w'] in session_words_for(15)[1] for r in q['options'] if r['w'] in q['other_hanja_wrong']),
              wrong=q['other_hanja_wrong'])
        check('[15일차배움] %s — 2바퀴 미학습 어휘(주택·주거) 없음' % q['answer'],
              not ({'주택', '주거'} & {r['w'] for r in q['options']}), opts=[r['w'] for r in q['options']])
    check('[15일차배움] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 2) 15일차 住, 학습 기록 없는 새 상태 — 이전 일차 1바퀴 어휘로만 ──
    ctx, pg, errs = open_app(browser, base, 1368, 855, today, make_state(today))
    ok, cap = walk_quiz(pg, 15, '15일차 住 · 배운 기록 없는 상태')
    prior_first = set()
    for i in range(14):
        ch = HANJA[DAYS[i]['hanja'][0]]
        prior_first.update(w['w'] for w in ch['words'][:3])
    for q in cap:
        other = [r for r in q['options'] if r['w'] in q['other_hanja_wrong']]
        check('[15일차새상태] %s — 다른 한자 오답은 이전 일차 1바퀴 어휘' % q['answer'],
              all(r['w'] in prior_first for r in other), wrong=[r['w'] for r in other])
        check('[15일차새상태] %s — 2바퀴 미학습 어휘 없음' % q['answer'],
              not ({'주택', '주거'} & {r['w'] for r in q['options']}), opts=[r['w'] for r in q['options']])
    check('[15일차새상태] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 3) 1일차 (풀이 가장 적은 날) 412×915 ──
    d1 = day_for(1)
    ctx, pg, errs = open_app(browser, base, 412, 915, d1, make_state(d1))
    ok, cap = walk_quiz(pg, 1, '1일차 · 412×915')
    for q in cap:
        other = [r for r in q['options'] if r['w'] in q['other_hanja_wrong']]
        check('[1일차] %s — 다른 한자 오답은 1바퀴 어휘' % q['answer'],
              all(r['w'] in FIRST_ROUND for r in other), wrong=[r['w'] for r in other])
    check('[1일차] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 4) 5일차, 1~4일차 배운 상태 ──
    d5 = day_for(5)
    lw5, lc5 = learned_through(4)
    ctx, pg, errs = open_app(browser, base, 1368, 855, d5, make_state(d5, lw5, lc5))
    ok, cap = walk_quiz(pg, 5, '5일차 · 4일차까지 배운 상태')
    for q in cap:
        other = [r for r in q['options'] if r['w'] in q['other_hanja_wrong']]
        check('[5일차] %s — 다른 한자 오답은 이미 배운 어휘' % q['answer'],
              all(r['w'] in set(lw5) for r in other), wrong=[r['w'] for r in other])
    check('[5일차] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 5) 30일차, 1~29일차 배운 상태 · 412×915 ──
    d30 = day_for(30)
    lw30, lc30 = learned_through(29)
    ctx, pg, errs = open_app(browser, base, 412, 915, d30, make_state(d30, lw30, lc30))
    ok, cap = walk_quiz(pg, 30, '30일차 · 29일차까지 배운 상태 · 412×915')
    for q in cap:
        other = [r for r in q['options'] if r['w'] in q['other_hanja_wrong']]
        check('[30일차] %s — 다른 한자 오답은 이미 배운 어휘' % q['answer'],
              all(r['w'] in set(lw30) for r in other), wrong=[r['w'] for r in other])
    check('[30일차] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 6) 2바퀴(67일차 = 氣 남은 어휘 기체·기후·용기), 1바퀴 모두 배운 상태 ──
    d67 = day_for(67)
    lwall, lcall = learned_through(66)
    ctx, pg, errs = open_app(browser, base, 1368, 855, d67, make_state(d67, lwall, lcall))
    ok, cap = walk_quiz(pg, 67, '2바퀴 67일차 氣 · 1바퀴 모두 배운 상태')
    for q in cap:
        other = [r for r in q['options'] if r['w'] in q['other_hanja_wrong']]
        check('[2바퀴67] %s — 다른 한자 오답은 이미 배운 어휘' % q['answer'],
              all(r['w'] in set(lwall) for r in other), wrong=[r['w'] for r in other])
    check('[2바퀴67] 세션 어휘가 남은 2바퀴 어휘',
          sorted(report['scenarios']['2바퀴 67일차 氣 · 1바퀴 모두 배운 상태']['session']) == sorted(['기체', '기후', '용기']),
          got=report['scenarios']['2바퀴 67일차 氣 · 1바퀴 모두 배운 상태']['session'])
    check('[2바퀴67] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 7) 결정론 — 같은 상태에서 새로고침해도 같은 문제·보기 순서 ──
    ctx, pg, errs = open_app(browser, base, 1368, 855, today, make_state(today, lw, lc))
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(450)
    first = read_question(pg)
    pg.reload(wait_until='networkidle')
    pg.wait_for_timeout(1000)
    second = read_question(pg)
    check('[결정론] 새로고침 후 같은 문제·같은 보기 순서',
          first['tiles'] == second['tiles'] and first['opts'] == second['opts'],
          before=first['opts'], after=second['opts'])
    check('[결정론] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # ── 8) 화면 버전 · 서비스워커 캐시 ──
    ctx, pg, errs = open_app(browser, base, 1368, 855, today, make_state(today, lw, lc))
    meta_v = pg.evaluate("() => document.querySelector('meta[name=\"application-version\"]')?.content || ''")
    check('화면 버전 메타 v1.2.0', meta_v == '1.2.0', got=meta_v)
    pg.wait_for_timeout(1200)
    caches = pg.evaluate("async () => (await caches.keys())")
    check('서비스워커 캐시 r13', CACHE_NAME in caches, caches=caches)
    check('옛 캐시 r12 없음', all('r12' not in c for c in caches), caches=caches)
    check('[버전] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()


def scenario_live(browser, url):
    """라이브(https://yuuunjk.github.io/luka-hanja/) — 오늘(15일차 住), 1368×855 · 412×915."""
    today = datetime.now(KST).date().isoformat()
    day_n = (datetime.now(KST).date() - EPOCH.date()).days + 1
    for (w, h, shot) in [(1368, 855, 'hanja_quiz_r13_1368.png'), (412, 915, None)]:
        tag = '라이브 %dx%d' % (w, h)
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1,
                                  timezone_id='Asia/Seoul')
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url, wait_until='networkidle')
        pg.wait_for_timeout(1500)
        text = pg.evaluate("() => document.body.innerText || ''")
        check('[%s] 라이브 열림' % tag, '하늘천 따지' in text)
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(500)
        q = read_question(pg)
        rows = [BY_M.get(m) for m in q['opts']]
        check('[%s] 라이브 보기 4개' % tag, len(q['opts']) == 4 and all(rows), opts=q['opts'])
        if all(rows):
            ch, session = session_words_for(day_n)
            session_names = {x['w'] for x in session}
            ans = None
            for x in session:
                if [b['c'] for b in x['build']] == q['tiles']:
                    ans = BY_W[x['w']]
                    break
            check('[%s] 라이브 오늘 문제 확인(%d일차 %s)' % (tag, day_n, ch['c']), ans is not None,
                  tiles=q['tiles'], session=list(session_names))
            if ans:
                names = [r['w'] for r in rows]
                wrong = [r for r in rows if r['w'] != ans['w']]
                same = [r for r in wrong if shares_hanja(r, ans)]
                other = [r for r in wrong if not shares_hanja(r, ans)]
                check('[%s] 라이브 같은 한자 오답 최대 1개' % tag, len(same) <= 1, same=[r['w'] for r in same])
                check('[%s] 라이브 다른 한자 오답 2개' % tag, len(other) == 2, other=[r['w'] for r in other])
                check('[%s] 라이브 다른 한자 오답 뜻 확연히 다름' % tag,
                      all(not meaning_too_close(ans['m'], r['m']) for r in other),
                      other=[(r['w'], r['m']) for r in other])
                check('[%s] 라이브 어휘·뜻 중복 없음' % tag,
                      len(set(names)) == 4 and len(set(q['opts'])) == 4, opts=names)
            want_hint = ('두 한자가' if len(q['tiles']) == 2 else '이 한자들이') + ' 만나 만들어진 말의 뜻은 무엇일까요?'
            check('[%s] 라이브 문구 두 한자가' % tag, q['hint'].strip() == want_hint and '한자이' not in q['hint'], hint=q['hint'])
        check('[%s] 라이브 가로 넘침 0' % tag, q['overflow'] <= 0, overflow=q['overflow'])
        check('[%s] 라이브 콘솔/페이지 오류 0' % tag, not errs, errs=errs[:3])
        if shot:
            pg.screenshot(path=str(OUT / shot))
            report['shots'].append(shot)
        # 모든 문제도 실제 클릭으로 확인
        walk_quiz(pg, day_n, tag)
        caches = pg.evaluate("async () => (await caches.keys())")
        check('[%s] 라이브 캐시 r13' % tag, CACHE_NAME in caches, caches=caches)
        ctx.close()


def static_checks():
    sw = (ROOT / 'sw.js').read_text(encoding='utf-8')
    check('sw.js 캐시 상수 r13', "const CACHE = '%s'" % CACHE_NAME in sw)
    check('sw.js r12 상수 없음', "v1.2.0-r12'" not in sw)
    src = (ROOT / 'index.html').read_text(encoding='utf-8')
    check('index.html 화면 버전 v1.2.0 유지', "const APP_VERSION = '1.2.0';" in src and 'content="1.2.0"' in src)
    check("index.html '두 한자이' 없음", '두 한자이' not in src and "'두 한자'" not in src)
    check("index.html '두 한자가' 있음", '두 한자가' in src)
    check('index.html 결정론 시드 그대로', "rng(hash(q.id + '|opt|' + state.quiz.round))" in src)


def main():
    live = '--live' in sys.argv
    static_checks()
    if live:
        url = 'https://yuuunjk.github.io/luka-hanja/'
        with sync_playwright() as p:
            browser = p.chromium.launch()
            scenario_live(browser, url)
            browser.close()
        out = OUT / 'hanja_r13_live_report.json'
    else:
        httpd, port = serve()
        base = 'http://127.0.0.1:%d/index.html' % port
        with sync_playwright() as p:
            browser = p.chromium.launch()
            scenario_local(browser, base)
            browser.close()
        httpd.shutdown()
        out = OUT / 'hanja_r13_local_report.json'

    failed = [c for c in report['checks'] if not c['ok']]
    summary = {'total': len(report['checks']), 'passed': len(report['checks']) - len(failed), 'failed': len(failed)}
    report['summary'] = summary
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('SUMMARY', json.dumps(summary, ensure_ascii=False))
    if failed:
        for c in failed[:20]:
            print('FAILED:', c['name'])
    # 15일차 住 3문제 실제 보기 요약
    for k, v in report['scenarios'].items():
        if '15일차 住 · 14일차까지 배운 상태' == k:
            print('\n[15일차 住 · 14일차까지 배운 상태]')
            for q in v['questions']:
                print(' -', q['answer'], q['answer_h'], ':', ' / '.join(
                    ('%s(%s)%s' % (o['w'], o['m'], '*' if o['same_hanja'] else '')) for o in q['options']))
    print('report:', out)
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
