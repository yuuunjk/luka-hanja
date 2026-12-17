#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r8 로컬 검증 — 학습 달력 지난 날 문제복기 · 시도 횟수 구분.

무엇을 확인하나
 A) 지난 날짜 팝업 — quizHistory[그날].items(질문·보기·고른 답)가 '그날 푼 문제'로 함께 뜨고
    '한 번에 정답'(초록) / '3번 만에 정답'(황토) / '오답'(인주)이 배지로 갈리며
    여러 번 누른 문제에는 '고른 답 ① → ③ → ②' 순서가 보인다 (1368×855 · 800×1280 · 412×915)
 B) 팝업 가로 넘침 없음 · 콘솔 오류 0
 C) 문제를 남기기 전 기록(옛 날) — '점수만 볼 수 있어요' 안내
 D) 끝내지 못한 날 — '안 풀었어요'로 남고, 푼 문제는 그대로 보인다
 E) 실제 클릭으로 푼 오늘 퀴즈 — 한 번에 맞힌 문제 / 3번 눌러 맞힌 문제 / 오답이
    결과 화면과 달력 팝업에서 같은 문구로 보이고, 기록(picks)도 그대로 남는다
 F) 화면 버전 v1.2.0 유지 · sw.js 캐시 r8

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r8.py
     LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r8.py --live   (라이브 확인)
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
KEY = 'hanja-maltteut-v1'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r8'
LIVE = 'https://yuuunjk.github.io/luka-hanja/'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
WORDS = {}
for h in DATA['hanja']:
    for w in h['words']:
        WORDS[w['w']] = w

TODAY = date.today().isoformat()                      # 2026-12-18
D_DONE = (date.today() - timedelta(days=2)).isoformat()    # 2026-12-16 — 퀴즈 끝낸 날
D_PART = (date.today() - timedelta(days=1)).isoformat()    # 2026-12-17 — 끝내지 못한 날
D_OLD = (date.today() - timedelta(days=3)).isoformat()     # 2026-12-15 — 문제를 남기기 전 기록

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:700])
    return ok


def shot(pg, name):
    pg.screenshot(path=str(OUT / name))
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


# ── 시드 자료 만들기 ──────────────────────────────────────────────
def decoys_for(word, n=3):
    out = []
    for h in DATA['hanja']:
        for x in h['words']:
            if x['w'] != word and x['w'] not in out:
                out.append(x['w'])
            if len(out) >= n:
                return out
    return out


def mk_item(n, word, answer_idx, picks):
    src = WORDS[word]
    others = decoys_for(word)
    words = list(others)
    words.insert(answer_idx, word)
    return {'n': n, 'id': word, 'w': word, 'h': src['h'], 's': src['s'], 'e': src['e'],
            'build': src['build'],
            'options': [{'w': w, 'm': WORDS[w]['m']} for w in words],
            'answer': answer_idx, 'picks': picks}


def day_seed(char_c, n):
    h = HANJA[char_c]
    return {'n': n, 'chars': [char_c], 'words': [w['w'] for w in h['words'][:3]],
            'at': 1765800000000}


def demo_state():
    """지난 이틀 + 옛 기록 — 달력 팝업 검증용."""
    h = HANJA['水']
    w1, w2, w3 = [x['w'] for x in h['words'][:3]]
    g = HANJA['生']
    g1, g2, g3 = [x['w'] for x in g['words'][:3]]
    items_done = [
        mk_item(1, w1, 1, [1]),            # ② 한 번에
        mk_item(2, w2, 1, [0, 2, 1]),      # ① → ③ → ② 3번 만에
        mk_item(3, w3, 1, [3, 0]),         # ④ → ① 끝내 오답
    ]
    items_part = [
        mk_item(1, g1, 1, [1]),            # 한 번에 맞힘
        mk_item(2, g2, 1, []),             # 안 풀었어요
        mk_item(3, g3, 1, []),             # 안 풀었어요
    ]
    return {
        'v': 2, 'date': TODAY, 'seen': ['水', '生'], 'learned': {},
        'learnedChars': ['水', '生'],
        'learnedDays': {D_DONE: day_seed('水', 4), D_PART: day_seed('生', 5), D_OLD: day_seed('化', 6)},
        'quizHistory': {
            D_DONE: {'answered': {w1: 'correct', w2: 'correct', w3: 'wrong'},
                     'correct': 2, 'wrong': 1, 'total': 3, 'finished': True,
                     'at': 1765800000000, 'items': items_done},
            D_PART: {'answered': {g1: 'correct'}, 'correct': 1, 'wrong': 0, 'total': 3,
                     'finished': False, 'at': 1765880000000, 'items': items_part},
            D_OLD: {'answered': {}, 'correct': 3, 'wrong': 0, 'total': 3, 'finished': True,
                    'at': 1765710000000},      # items 없음 = 문제를 남기기 전 기록
        },
        'tab': 'cal', 'offset': 0, 'subject': '전체', 'resetAt': 0, 'purged': {}, 'fix': 9,
    }


def empty_state():
    return {'v': 2, 'date': TODAY, 'seen': [], 'learned': {}, 'learnedChars': [],
            'learnedDays': {}, 'quizHistory': {}, 'tab': 'home', 'offset': 0,
            'subject': '전체', 'resetAt': 0, 'purged': {}, 'fix': 9}


# ── 화면 읽기 ────────────────────────────────────────────────────
def open_day(pg, ds):
    pg.click('.tab[data-tab="cal"]')
    pg.wait_for_timeout(260)
    cell = pg.query_selector('.cday[data-ds="%s"]' % ds)
    if not cell:
        return False
    cell.click()
    pg.wait_for_timeout(320)
    return True


def modal_info(pg):
    return pg.evaluate("""() => {
      const card = document.getElementById('mcard');
      if (!card || document.getElementById('modal').hidden) return null;
      const rev = card.querySelector('.q-review');
      const items = [...card.querySelectorAll('.rv-item')].map((it) => {
        const b = it.querySelector('.rv-badge');
        const seq = it.querySelector('.rv-seq');
        return {
          word: (it.querySelector('.rv-word') || {}).textContent || '',
          badge: b ? b.textContent.trim() : '',
          cls: b ? b.className.replace('rv-badge', '').trim() : '',
          seq: seq ? seq.textContent.replace(/\\s+/g, ' ').trim() : '',
          rows: [...it.querySelectorAll('.rv-row')].map((r) => r.textContent.replace(/\\s+/g, ' ').trim()),
        };
      });
      const review = rev ? {
        label: (rev.querySelector('.lbl') || {}).textContent || '',
        legacy: (rev.querySelector('.rv-legacy') || {}).textContent || '',
        items: items,
      } : null;
      return {
        label: card.getAttribute('aria-label'),
        head: (card.querySelector('.dayhead h2') || {}).textContent || '',
        text: card.textContent.replace(/\\s+/g, ' ').trim(),
        review: review,
        overflowX: card.scrollWidth - card.clientWidth,
        width: card.clientWidth,
        scrollH: card.scrollHeight, clientH: card.clientHeight,
      };
    }""")


def item_by_badge(review, cls):
    return [i for i in (review or {}).get('items', []) if cls in i['cls'].split()]


def run_popup_case(browser, base, w, h, tag):
    ctx, pg, errs = open_app(browser, base, w, h, demo_state())
    check('%s 달력 탭 · 지난 날 칸이 버튼' % tag,
          bool(pg.query_selector('.cday[data-ds="%s"] button, button.cday[data-ds="%s"]' % (D_DONE, D_DONE))),
          got=pg.evaluate("() => { const c = document.querySelector('.cday[data-ds=\"%s\"]'); return c ? c.tagName : null; }" % D_DONE))
    ok_open = open_day(pg, D_DONE)
    check('%s 지난 날짜 눌러 팝업 열림' % tag, ok_open)
    info = modal_info(pg)
    rev = (info or {}).get('review')
    check('%s 팝업에 "그날 푼 문제" 구역' % tag, bool(rev) and rev.get('label', '').find('그날 푼 문제') >= 0,
          got=(rev or {}).get('label'))
    check('%s 문제 3개가 그대로' % tag, len((rev or {}).get('items', [])) == 3,
          got=len((rev or {}).get('items', [])))
    once = item_by_badge(rev, 'once')
    again = item_by_badge(rev, 'again')
    miss = item_by_badge(rev, 'no')
    check('%s "한 번에 정답" 1개' % tag, len(once) == 1 and '한 번에 정답' in once[0]['badge'],
          got=[i['badge'] for i in (rev or {}).get('items', [])])
    check('%s "3번 만에 정답" 1개' % tag, len(again) == 1 and '3번 만에 정답' in again[0]['badge'],
          got=again[:1])
    check('%s 여러 번 누른 문제에 고른 답 순서(→)' % tag,
          bool(again) and '→' in again[0]['seq'] and '고른 답' in again[0]['seq'], got=again[:1])
    check('%s 순서에 고른 보기 번호와 어휘가 함께' % tag,
          bool(again) and '①' in again[0]['seq'] and '③' in again[0]['seq']
          and again[0]['seq'].count('→') == 2, got=again[:1])
    check('%s "오답" 배지 + 고른 답·정답 비교' % tag,
          len(miss) == 1 and '오답' in miss[0]['badge'] and len(miss[0]['rows']) == 2, got=miss[:1])
    check('%s 한 번에 맞힌 문제는 순서줄 없음' % tag, bool(once) and once[0]['seq'] == '', got=once[:1])
    check('%s 팝업 가로 넘침 없음' % tag, (info or {}).get('overflowX', 1) <= 1, got=(info or {}).get('overflowX'))
    shot(pg, 'hanja_r8_%s_day.png' % tag)
    pg.evaluate("() => document.querySelector('#mcard [data-act=\"day-close\"]').click()")
    pg.wait_for_timeout(160)

    # 끝내지 못한 날 — 안 풀었어요
    open_day(pg, D_PART)
    info2 = modal_info(pg)
    rev2 = (info2 or {}).get('review')
    none = item_by_badge(rev2, 'ok')
    check('%s 끝내지 못한 날 — 남은 문제는 "안 풀었어요"' % tag,
          len(none) == 2 and all('안 풀었어요' in i['badge'] for i in none), got=none)
    check('%s 끝내지 못한 날 — 남은 문제에는 정답을 미리 보여 주지 않는다' % tag,
          all(i['rows'] == [] for i in none), got=[i['rows'] for i in none])
    check('%s 끝내지 못한 날 — 푼 문제는 "한 번에 정답"' % tag,
          len(item_by_badge(rev2, 'once')) == 1, got=[i['badge'] for i in (rev2 or {}).get('items', [])])
    pg.evaluate("() => document.querySelector('#mcard [data-act=\"day-close\"]').click()")
    pg.wait_for_timeout(160)

    # 옛 기록 — 문제를 남기기 전
    open_day(pg, D_OLD)
    info3 = modal_info(pg)
    rev3 = (info3 or {}).get('review')
    check('%s 문제를 남기기 전 기록 — 점수만 볼 수 있다는 안내' % tag,
          bool(rev3) and '문제와 고른 답을 남기기 전' in (rev3.get('legacy') or ''), got=(rev3 or {}).get('legacy'))
    shot(pg, 'hanja_r8_%s_old.png' % tag)
    check('%s 콘솔 오류 0' % tag, not errs, errs=errs[:3])
    ctx.close()


def quiz_click(pg, idx):
    pg.evaluate("""(i) => { const b = document.querySelectorAll('#qmain .opt')[i]; if (b) b.click(); }""", idx)
    pg.wait_for_timeout(180)


def reveal_idx(pg):
    return pg.evaluate("""() => {
      const o = [...document.querySelectorAll('#qmain .opt')];
      return o.findIndex((b) => b.classList.contains('reveal'));
    }""")


def probe_correct(pg):
    """세 문제의 정답 보기 번호를 알아낸다(한 번 틀려 보고 '정답 정하기'로 확인)."""
    out = []
    for i in range(3):
        quiz_click(pg, 0)
        rv = reveal_idx(pg)
        correct = rv if rv >= 0 else 0            # 0번이 정답이면 reveal 이 없다
        out.append(correct)
        if pg.query_selector('.q-actions [data-act="retry-pick"]'):
            pg.click('.q-actions [data-act="retry-pick"]')
            pg.wait_for_timeout(140)
        quiz_click(pg, correct)                    # 정답으로 넘긴다
        pg.click('#qmain [data-act="next"]')
        pg.wait_for_timeout(220)
    return out


def run_click_case(browser, base, tag='1368'):
    ctx, pg, errs = open_app(browser, base, 1368, 855, empty_state())
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(300)
    correct = probe_correct(pg)
    check('%s 정답 보기 번호 확인' % tag, len(correct) == 3 and all(0 <= c < 4 for c in correct), got=correct)
    ctx.close()

    # 같은 판(round 0)로 되돌리고, 아는 정답으로 다시 푼다
    ctx, pg, errs = open_app(browser, base, 1368, 855, empty_state())
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(300)
    c1, c2, c3 = correct

    quiz_click(pg, c1)                                   # 1번 — 한 번에 정답
    pg.click('#qmain [data-act="next"]')
    pg.wait_for_timeout(220)
    w2a = 0 if c2 != 0 else 1                            # 2번 — 같은 오답을 두 번 누르고 정답 (3번)
    quiz_click(pg, w2a)
    pg.click('.q-actions [data-act="retry-pick"]')
    pg.wait_for_timeout(140)
    quiz_click(pg, w2a)
    pg.click('.q-actions [data-act="retry-pick"]')
    pg.wait_for_timeout(140)
    quiz_click(pg, c2)
    pg.click('#qmain [data-act="next"]')
    pg.wait_for_timeout(220)
    w3 = 0 if c3 != 0 else 1                              # 3번 — 끝내 오답
    quiz_click(pg, w3)
    pg.click('#qmain [data-act="next"]')                 # 결과 보기
    pg.wait_for_timeout(420)

    badges = pg.evaluate("""() => [...document.querySelectorAll('#qmain .rv-item')].map((it) => ({
      badge: (it.querySelector('.rv-badge') || {}).textContent.trim(),
      cls: it.querySelector('.rv-badge') ? it.querySelector('.rv-badge').className : '',
      seq: it.querySelector('.rv-seq') ? it.querySelector('.rv-seq').textContent.replace(/\\s+/g,' ').trim() : ''
    }))""")
    check('%s 결과 화면 — 3문제 복기' % tag, len(badges) == 3, got=badges)
    check('%s 결과 화면 — 한 번에 정답' % tag, any('한 번에 정답' in b['badge'] for b in badges), got=badges)
    check('%s 결과 화면 — 3번 만에 정답 + 순서' % tag,
          any('3번 만에 정답' in b['badge'] and '→' in b['seq'] for b in badges), got=badges)
    check('%s 결과 화면 — 오답' % tag, any('오답' in b['badge'] for b in badges), got=badges)
    st = pg.evaluate(STATE_JS)
    items = ((st.get('quizHistory') or {}).get(TODAY) or {}).get('items') or []
    picks = [len(i.get('picks') or []) for i in items]
    check('%s 기록에 고른 답 순서가 남음 (1·3·1)' % tag, picks == [1, 3, 1], got=picks)
    shot(pg, 'hanja_r8_%s_result.png' % tag)

    # 같은 기록을 달력 팝업에서 — 문구가 같아야 한다
    pg.click('.tab[data-tab="cal"]')
    pg.wait_for_timeout(260)
    pg.click('.cday[data-ds="%s"]' % TODAY)
    pg.wait_for_timeout(340)
    info = modal_info(pg)
    rev = (info or {}).get('review')
    check('%s 달력 오늘 팝업 — "그날 푼 문제"' % tag, bool(rev) and '그날 푼 문제' in rev.get('label', ''),
          got=(rev or {}).get('label'))
    check('%s 달력 오늘 팝업 — 한 번에 정답' % tag, len(item_by_badge(rev, 'once')) == 1,
          got=[i['badge'] for i in (rev or {}).get('items', [])])
    check('%s 달력 오늘 팝업 — 3번 만에 정답 + 순서' % tag,
          len(item_by_badge(rev, 'again')) == 1 and '→' in item_by_badge(rev, 'again')[0]['seq'],
          got=item_by_badge(rev, 'again')[:1])
    check('%s 달력 오늘 팝업 — 오답' % tag, len(item_by_badge(rev, 'no')) == 1,
          got=[i['badge'] for i in (rev or {}).get('items', [])])
    shot(pg, 'hanja_r8_%s_today_popup.png' % tag)
    check('%s 콘솔 오류 0' % tag, not errs, errs=errs[:3])
    ctx.close()


def run_live(browser):
    """라이브 — 실제 배포본에서 지난 날 팝업 확인."""
    ctx, pg, errs = open_app(browser, LIVE, 1368, 855, demo_state(), wait=2600)
    version = pg.evaluate("() => document.querySelector('meta[name=\"application-version\"]').content")
    check('LIVE 화면 버전 v1.2.0', version == '1.2.0', got=version)
    sw = pg.evaluate("""async () => { const r = await fetch('./sw.js', {cache:'no-store'}); const t = await r.text();
      const m = t.match(/hanja-maltteut-v[0-9.]+-r[0-9a-z]+/); return m ? m[0] : ''; }""")
    check('LIVE sw.js 캐시 r8', equal_ignore_space(sw, CACHE_NAME), got=sw)
    ok_open = open_day(pg, D_DONE)
    check('LIVE 지난 날짜 눌러 팝업 열림', ok_open)
    info = modal_info(pg)
    rev = (info or {}).get('review')
    check('LIVE 팝업 — "그날 푼 문제"' , bool(rev) and '그날 푼 문제' in (rev.get('label') or ''),
          got=(rev or {}).get('label'))
    check('LIVE 한 번에 정답', len(item_by_badge(rev, 'once')) == 1,
          got=[i['badge'] for i in (rev or {}).get('items', [])])
    check('LIVE 3번 만에 정답 + 순서', len(item_by_badge(rev, 'again')) == 1
          and '→' in item_by_badge(rev, 'again')[0]['seq'], got=item_by_badge(rev, 'again')[:1])
    check('LIVE 오답 + 고른 답·정답', len(item_by_badge(rev, 'no')) == 1
          and len(item_by_badge(rev, 'no')[0]['rows']) == 2, got=item_by_badge(rev, 'no')[:1])
    shot(pg, 'hanja_r8_live_day.png')
    check('LIVE 콘솔 오류 0', not errs, errs=errs[:3])
    ctx.close()


def run_synced_case(browser, base, tag='오늘·다른기기'):
    """다른 기기에서 끝낸 오늘 퀴즈 — 이 기기 state.quiz 가 비어 있어도 복기가 배지와 함께 보인다."""
    ctx, pg, errs = open_app(browser, base, 412, 915, empty_state())
    today = pg.evaluate("""() => ({
      char: (document.getElementById('focusGlyph') || {}).textContent || '',
      words: [...document.querySelectorAll('#vocabGrid .vword .w')].map((e) => e.textContent.trim())
    })""")
    ctx.close()
    words = today.get('words') or []
    check('%s 오늘의 어휘 3개 확인' % tag, len(words) == 3, got=today)
    if len(words) != 3:
        return
    st = empty_state()
    st['learnedChars'] = [today['char']]
    st['learnedDays'] = {TODAY: {'n': 0, 'chars': [today['char']], 'words': words, 'at': 1766000000000}}
    st['quizHistory'] = {TODAY: {
        'answered': {words[0]: 'correct', words[1]: 'correct', words[2]: 'wrong'},
        'correct': 2, 'wrong': 1, 'total': 3, 'finished': True, 'at': 1766000000000,
        'items': [mk_item(1, words[0], 1, [1]), mk_item(2, words[1], 1, [0, 2, 1]), mk_item(3, words[2], 1, [3, 0])],
    }}
    ctx, pg, errs = open_app(browser, base, 412, 915, st)
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(320)
    badges = pg.evaluate("""() => [...document.querySelectorAll('#qmain .rv-item')].map((it) => ({
      badge: (it.querySelector('.rv-badge') || {}).textContent.trim(),
      seq: it.querySelector('.rv-seq') ? it.querySelector('.rv-seq').textContent.replace(/\\s+/g,' ').trim() : ''
    }))""")
    score = pg.inner_text('#qmain .q-result .score')
    check('%s 다른 기기 기록으로 2/3 표시' % tag, '2' in score and '3문제' in score, got=score)
    check('%s 다른 기기 기록도 복기 3문제' % tag, len(badges) == 3, got=badges)
    check('%s 다른 기기 기록 — 한 번에 / 3번 만에 / 오답' % tag,
          any('한 번에 정답' in b['badge'] for b in badges)
          and any('3번 만에 정답' in b['badge'] and '→' in b['seq'] for b in badges)
          and any('오답' in b['badge'] for b in badges), got=badges)
    pg.click('.tab[data-tab="cal"]')
    pg.wait_for_timeout(260)
    pg.click('.cday[data-ds="%s"]' % TODAY)
    pg.wait_for_timeout(320)
    rev = ((modal_info(pg) or {}).get('review'))
    check('%s 달력 팝업도 같은 복기' % tag, len(item_by_badge(rev, 'again')) == 1
          and len(item_by_badge(rev, 'once')) == 1 and len(item_by_badge(rev, 'no')) == 1,
          got=[i['badge'] for i in (rev or {}).get('items', [])])
    shot(pg, 'hanja_r8_%s.png' % tag)
    check('%s 콘솔 오류 0' % tag, not errs, errs=errs[:3])
    ctx.close()


def equal_ignore_space(a, b):
    return (a or '').strip() == (b or '').strip()


def main():
    only_live = '--live' in sys.argv
    httpd, port = serve()
    base = 'http://127.0.0.1:%d/' % port
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                if only_live:
                    run_live(browser)
                else:
                    run_popup_case(browser, base, 1368, 855, '1368')
                    run_popup_case(browser, base, 800, 1280, '800')
                    run_popup_case(browser, base, 412, 915, '412')
                    run_click_case(browser, base)
                    run_synced_case(browser, base)
                    sw = (ROOT / 'sw.js').read_text(encoding='utf-8')
                    check('sw.js 캐시 판 r8', CACHE_NAME in sw and 'hanja-maltteut-v1.2.0-r7' not in sw)
                    idx = (ROOT / 'index.html').read_text(encoding='utf-8')
                    check('화면 버전은 v1.2.0 그대로', 'content="1.2.0"' in idx and "APP_VERSION = '1.2.0'" in idx)
                    check('reviewSection 이 시도 횟수 배지를 쓴다',
                          '한 번에 정답' in idx and '번 만에 정답' in idx)
            finally:
                browser.close()
    finally:
        httpd.shutdown()

    ok = sum(1 for c in report['checks'] if c['ok'])
    name = '_report_live_r8.json' if only_live else '_report_r8.json'
    (ROOT / 'tools' / name).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n%d/%d 통과 · 스크린샷 %d개' % (ok, len(report['checks']), len(report['shots'])))
    for s in report['shots']:
        print('  downloads/' + s)
    return 0 if ok == len(report['checks']) else 1


if __name__ == '__main__':
    sys.exit(main())
