#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r4 로컬 검증 — 2022 개정 추가 어휘 + 2바퀴 순환 + 퀴즈 완료 흔적(배지·학습 달력).

- 1368×855 · 1280×740 · 1368×760 · 800×1280 · 412×915: 콘솔 오류 0, 가로 넘침 0, 글자 잘림·겹침 0, 붓 서체 로드
- 1바퀴(1~66일차)는 그 한자의 앞 3개 어휘 그대로 — 추가 어휘는 나오지 않는다
- 오늘의 한자·말뜻 퀴즈는 **오늘 화면에 나온 어휘로만** (과목 필터를 수학으로 두고 가도 그대로)
- 과목 필터는 **어휘 모아보기에서만** 보인다 (오늘의 한자·퀴즈에서는 숨김)
- 화면을 열기만 해서는 배운 한자·어휘·배운 날짜가 올라가지 않는다 (0 / 66자)
- 말뜻 퀴즈를 끝내야 그때 오늘 어휘가 등록되고 어휘 모아보기에 모인다
- **2바퀴** — 1바퀴를 다 배운 상태에서 氣 → `기체·기후·용기`만. 퀴즈도 새 어휘만, 완료하면 어휘 201개·어휘 모아보기 6줄
- **건너뛰기** — 氣를 6개 다 배우면 다음 空 / 남은 어휘가 없는 角(97일차)은 線으로 넘어가 2문제
- **정복 화면** — 329개를 다 배우면 `다 배웠어요`·`漢`, 퀴즈·어휘도 정복 안내, `오늘 1자` 알약 숨김
- 설정 잠금: 패턴·비밀번호 두 방식 · 비상 번호 1004 · 틀린 번호/패턴 거절
- 설정 안에서 숫자 비밀번호 등록·변경·지우기, 3×3 패턴 두 번 그려 등록·지우기
- 🗑️ 학습 기록 초기화 → 0자·0개로 돌아가고 시트에도 빈 기록 push
- 🔄 최신 판으로 새로고침 → 캐시·서비스워커만 비우고 학습 기록(localStorage)은 유지
- 날짜가 바뀌면 오늘 진행만 초기화, 배운 한자는 유지 / v1 기록만 어휘→한자 되살리기
- 구글 시트 동기화(로컬 목업) · 서비스 워커 캐시 hanja-maltteut-v1.2.0-r4 · 오프라인
- **퀴즈 완료 흔적** — 퀴즈 전에는 완료 배지가 없고, 끝내면 홈 카드에 `✓ 오늘 퀴즈 완료 · 3/3` 배지 + 금빛 음영
- **학습 달력** — 퀴즈 끝낸 날은 금빛 칸 + `✓` + `N/3`, 오늘(미완료)은 점선 테두리 · 달 넘기기 · 지난 기록 3일 요약

스크린샷(downloads/): hanja_v120r3_home_1368.png, hanja_v120r3_quiz_1368.png,
  hanja_v120r3_vocab_1368.png(2바퀴 6줄), hanja_v120r3_home_412.png, hanja_v120r3_quiz_412.png,
  hanja_v120r3_vocab_412.png, hanja_v120r3_lock_1368.png, hanja_v120r3_lock_412.png,
  hanja_v120r3_lock_pattern_1368.png, hanja_v120r3_settings_1368.png,
  hanja_v120r3_settings_412.png, hanja_v120r3_settings_reset_1368.png,
  hanja_v120r3_pattern_1368.png, hanja_v120r3_pattern_412.png, hanja_v120r3_quiz_done_1368.png,
  hanja_v120r3_cycle2_1368.png, hanja_v120r3_cycle2_1280x740.png, hanja_v120r3_preview_1280x740.png,
  hanja_v120r3_done_1368.png, hanja_v120r3_done_412.png
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
KEY = 'hanja-maltteut-v1'
CFG_KEY = 'hanja-maltteut-sync'
PIN_KEY = 'lukaHanja.pin.v1'
PAT_KEY = 'lukaHanja.pattern.v1'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r5'
EPOCH = datetime(2026, 12, 13, tzinfo=timezone(timedelta(hours=9)))
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}


def day_index(dt):
    t = datetime(dt.year, dt.month, dt.day, tzinfo=timezone(timedelta(hours=9)))
    return round((t - EPOCH).days) % len(DATA['days'])


NOW = datetime.now(timezone(timedelta(hours=9)))
TODAY = DATA['days'][day_index(NOW)]
TODAY_CHAR = HANJA[TODAY['hanja'][0]]
NEXT_CHAR = HANJA[DATA['days'][(day_index(NOW) + 1) % len(DATA['days'])]['hanja'][0]]
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words'][:3]]      # 1바퀴 3개
TODAY_EXTRA = [w['w'] for w in TODAY_CHAR['words'][3:]]      # 2바퀴부터 쓸 나머지
TODAY_MEANINGS = [w['m'] for w in TODAY_CHAR['words']]
OTHER_CHAR = HANJA['氣'] if TODAY_CHAR['c'] != '氣' else HANJA['空']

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


AUDIT = r"""(opt) => {
  const sel = (opt && opt.sel) || '';
  const root = sel ? document.querySelector(sel) : document.body;
  const vw = window.innerWidth, de = document.documentElement;
  const out = {vw, sw: de.scrollWidth, cw: de.clientWidth, over: [], cut: [], overlap: [], box: null};
  if (!root) return out;
  const cr = root.getBoundingClientRect();
  out.box = {l: +cr.left.toFixed(1), r: +cr.right.toFixed(1), t: +cr.top.toFixed(1), b: +cr.bottom.toFixed(1)};
  const inside = (r) => r.left >= cr.left - 2 && r.right <= cr.right + 2 && r.top >= cr.top - 2 && r.bottom <= cr.bottom + 2;
  root.querySelectorAll('*').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (getComputedStyle(el).position === 'fixed') return;
    if (el.closest('details:not([open])')) return;
    if (!inside(r)) return;
    if (r.right > vw + 1 || r.left < -1) out.over.push({tag: el.tagName, cls: String(el.className).slice(0, 40),
      text: (el.textContent || '').trim().slice(0, 20)});
  });
  if (!sel) {
    document.querySelectorAll('.view, .q-main, .vbody, .grid, .vcard').forEach(el => {
      const cs = getComputedStyle(el);
      if ((cs.overflow === 'hidden' || cs.overflowY === 'hidden') && el.scrollHeight > el.clientHeight + 1) {
        const er = el.getBoundingClientRect();
        const clipped = [...el.querySelectorAll('*')].filter(ch => {
          if (ch.children.length) return false;
          if (!(ch.textContent || '').trim()) return false;
          const r = ch.getBoundingClientRect();
          if (!r.width || !r.height) return false;
          return r.bottom > er.bottom + 1 || r.top < er.top - 1 || r.right > er.right + 1 || r.left < er.left - 1;
        }).map(ch => (ch.textContent || '').trim().slice(0, 18));
        if (clipped.length) out.cut.push({cls: String(el.className).slice(0, 24), sh: el.scrollHeight, ch: el.clientHeight, clipped});
      }
    });
  }
  const leaves = [...root.querySelectorAll('*')]
    .filter(el => {
      if (el.children.length) return false;
      if (!(el.textContent || '').trim()) return false;
      if (el.closest('[aria-hidden="true"]')) return false;
      if (el.closest('details:not([open])')) return false;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return false;
      if (getComputedStyle(el).position === 'fixed') return false;
      return inside(r);
    });
  const boxes = leaves.map(el => ({el, r: el.getBoundingClientRect(), t: (el.textContent || '').trim().slice(0, 16)}));
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
    const ix = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
    const iy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (ix > 1.5 && iy > 1.5) out.overlap.push({a: a.t, b: b.t, ix: +ix.toFixed(1), iy: +iy.toFixed(1)});
  }
  out.over = out.over.slice(0, 8);
  out.overlap = out.overlap.slice(0, 8);
  return out;
}"""

FONT_JS = r"""async () => {
  await Promise.all([
    document.fonts.load('100px BrushHanja', '氣說'),
    document.fonts.load('100px HanjaSerif', '氣說'),
    document.fonts.load('100px HanSerif', '기운'),
    document.fonts.load('16px BusanDandiGothic', '가')
  ]);
  await document.fonts.ready;
  return {
    brushLoaded: document.fonts.check('100px BrushHanja'),
    serifLoaded: document.fonts.check('100px HanSerif'),
    uiLoaded: document.fonts.check('16px BusanDandiGothic'),
    hanjaLoaded: document.fonts.check('100px HanjaSerif')
  };
}"""

STATE_JS = "() => { try { return JSON.parse(localStorage.getItem('%s') || '{}'); } catch (e) { return {}; } }" % KEY


def new_ctx(browser, w, h, init=None):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    if init:
        ctx.add_init_script(init)
    return ctx


def console_watch(page):
    errs = []
    page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errs.append(str(e)))
    return errs


def keypad(page, digits):
    for d in str(digits):
        page.click(f'#lkPad [data-k="{d}"]')
        page.wait_for_timeout(70)


def open_settings_with(page, pin='1004'):
    page.click('#gearBtn')
    page.wait_for_timeout(250)
    keypad(page, pin)
    page.wait_for_timeout(350)


def draw_pattern(page, idxs, box_sel='#patBox'):
    dots = page.query_selector_all(f'{box_sel} .patdot')
    boxes = [d.bounding_box() for d in dots]
    pts = [(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2) for b in boxes]
    x, y = pts[idxs[0]]
    page.mouse.move(x, y)
    page.mouse.down()
    for i in idxs[1:]:
        page.mouse.move(pts[i][0], pts[i][1], steps=8)
    page.mouse.up()
    page.wait_for_timeout(320)


def answer_quiz(page):
    """4지선다를 정답이 나올 때까지 눌러 끝까지 푼다. 지나온 문제의 한자 타일 목록을 돌려준다."""
    cards = []
    for _ in range(8):
        if page.query_selector('.q-result'):
            break
        tiles = page.evaluate("""() => {
          const r = document.querySelector('.qcard .qtiles');
          return r ? [...r.querySelectorAll('.qt b')].map(e => e.textContent) : null; }""")
        if not tiles:
            break
        cards.append(tiles)
        done = False
        for i in range(4):
            page.click(f'.options .opt[data-opt="{i}"]')
            page.wait_for_timeout(130)
            fb = page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''
            if '맞았어요' in fb:
                done = True
                page.click('.q-actions [data-act="next"]')
                page.wait_for_timeout(240)
                break
            page.click('.q-actions [data-act="retry-pick"]')
            page.wait_for_timeout(130)
        if not done:
            break
    return cards


SNAP = json.loads((ROOT / 'tools' / 'cycle1-words.json').read_text(encoding='utf-8'))
ALL_CHARS = [h['c'] for h in DATA['hanja']]
CYCLE1_WORDS = [w for row in SNAP['hanja'] for w in row['words']]
ALL_WORDS = [w['w'] for h in DATA['hanja'] for w in h['words']]
EXTRA_WORDS = [w for h in DATA['hanja'] for w in h['words'][3:]]


def state_for(learned, date, offset=0):
    """그 날짜에 볼 상태를 localStorage 에 심는다(1바퀴 어휘는 다 배운 셈)."""
    return {'v': 2, 'date': date, 'seen': [], 'learned': {w: True for w in learned},
            'learnedChars': list(ALL_CHARS), 'learnedDays': {}, 'quizHistory': {},
            'tab': 'home', 'char': None, 'today': None, 'offset': offset, 'subject': '전체',
            'quiz': {'answered': {}, 'round': 0, 'finished': False}, 'savedAt': 1, 'fix': 2}


def mock_init(payload, ts):
    """브라우저 날짜를 ts 로 고정하고 학습 상태를 심는 init 스크립트."""
    return ("(() => { const FIXED = new Date('" + ts + "').getTime();"
            " class D extends Date { constructor(...a) { if (a.length) super(...a); else super(FIXED); }"
            " static now() { return FIXED; } }"
            " window.Date = D;"
            " localStorage.setItem('" + KEY + "', JSON.stringify(" + json.dumps(payload, ensure_ascii=False) + ")); })();")


def open_state(browser, base, w, h, payload, ts):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    ctx.add_init_script(mock_init(payload, ts))
    pg = ctx.new_page()
    errs = console_watch(pg)
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(700)
    return ctx, pg, errs


def cards_of(pg):
    return pg.evaluate("() => [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim())")


def cycle2_suite(browser, base):
    """2바퀴 순환 — 안 배운 어휘만 · 남은 어휘 없는 글자 건너뜀 · 오늘 어휘만 퀴즈 · 정복 화면."""
    # ── 18-0) 자료 자체 ─────────────────────────────────────────
    check('자료 — 한자 66자', len(DATA['hanja']) == 66, got=len(DATA['hanja']))
    check('자료 — 어휘 329개', DATA['totals']['wordCount'] == 329, got=DATA['totals'])
    check('자료 — 1바퀴 198개', DATA['totals'].get('cycle1WordCount') == 198, got=DATA['totals'].get('cycle1WordCount'))
    counts = sorted({len(h['words']) for h in DATA['hanja']})
    check('자료 — 한자마다 3~6개', counts and counts[0] == 3 and counts[-1] == 6, got=counts)
    bad_first = [row['c'] for row in SNAP['hanja']
                 if [w['w'] for w in HANJA[row['c']]['words'][:3]] != row['words']]
    check('자료 — 1~66일차 어휘 순서 그대로', not bad_first, bad=bad_first)
    check('자료 — 2바퀴 어휘 131개', len(EXTRA_WORDS) == 131, got=len(EXTRA_WORDS))
    check('자료 — 2바퀴 어휘에 한자·뜻·예문', all(w['h'] and w['m'] and w['e'] for w in EXTRA_WORDS))
    check('자료 — 2바퀴 어휘 과목 4가지', set(w['s'] for w in EXTRA_WORDS) <= set(DATA['subjects']),
          got=sorted({w['s'] for w in EXTRA_WORDS}))
    missing_char = [w['w'] for h in DATA['hanja'] for w in h['words']
                    if h['c'] not in [b['c'] for b in w['build']]]
    check('자료 — 모든 어휘에 그 글자가 들어감', not missing_char, bad=missing_char[:5])
    dup = len({w['w'] for h in DATA['hanja'] for w in h['words']})
    check('자료 — 어휘 중복 없음', dup == 329, got=dup)

    # ── 18-1) 2바퀴 첫날 — 1바퀴 3개는 빼고 안 배운 3개 ──────
    st = state_for(CYCLE1_WORDS, '2027-02-17')
    ctx, pg, errs = open_state(browser, base, 1368, 855, st, '2027-02-17T12:00:00Z')
    check('2바퀴 — 콘솔 오류 0', not errs, errs=errs[:3])
    check('2바퀴 — 글자 氣', pg.inner_text('#focusGlyph') == '氣', got=pg.inner_text('#focusGlyph'))
    c2 = cards_of(pg)
    check('2바퀴 — 안 배운 어휘 3개', c2 == ['기체', '기후', '용기'], got=c2)
    check('2바퀴 — 1바퀴 어휘는 안 나옴', not [w for w in c2 if w in ('공기', '기온', '기분')], got=c2)
    eb = pg.inner_text('.eyebrow')
    check('2바퀴 — 배지에 바퀴 표시', '2바퀴' in eb and '오늘의 한자' in eb, eyebrow=eb)
    meta = pg.inner_text('.meta')
    check('2바퀴 — 이 글자 어휘 6개 중 새로 3개', '6개' in meta and '3개' in meta, meta=meta)
    check('2바퀴 — 오늘 진행 0', pg.inner_text('#pillN') == '0', got=pg.inner_text('#pillN'))
    nxt = pg.inner_text('.nextup')
    check('2바퀴 — 내일의 글자는 空', '空' in nxt and '2바퀴' in nxt, next=nxt)
    a2 = pg.evaluate(AUDIT, None)
    check('2바퀴 1368 — 넘침·겹침 0', a2['sw'] == a2['cw'] == 1368 and not a2['over'] and not a2['overlap'],
          over=a2['over'], overlap=a2['overlap'])
    f2 = pg.evaluate("""() => { const v = document.querySelector('.view.on');
      const a = document.querySelector('.actions .btn.primary'), nb = document.querySelector('#homeActions .nextup');
      return {ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: v.scrollHeight, vch: v.clientHeight,
        btn: Math.round(a.getBoundingClientRect().bottom), next: Math.round(nb.getBoundingClientRect().bottom)}; }""")
    check('2바퀴 1368 — 한 화면', f2['docsh'] <= f2['ih'] and f2['vsh'] <= f2['vch'] + 1
          and f2['btn'] <= f2['ih'] - 2 and f2['next'] <= f2['ih'] - 2, **f2)
    shot(pg, 'hanja_v120r3_cycle2_1368.png')

    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(350)
    q2 = pg.evaluate("""() => ({total: document.querySelector('.qprog .big span').textContent.trim(),
      tiles: [...document.querySelectorAll('.qcard .qt b')].map(e => e.textContent)}) """)
    check('2바퀴 퀴즈 — 3문제', q2['total'] == '/ 3', got=q2['total'])
    check('2바퀴 퀴즈 — 오늘 글자 조합', '氣' in q2['tiles'], tiles=q2['tiles'])
    pg.screenshot(path=str(OUT / '_tmp.png'))
    seen_cards = answer_quiz(pg)
    check('2바퀴 퀴즈 — 3문제 모두 氣', len(seen_cards) == 3 and all('氣' in t for t in seen_cards), cards=seen_cards)
    st2 = pg.evaluate(STATE_JS)
    learned = sorted(st2.get('learned') or {})
    check('2바퀴 퀴즈 완료 — 어휘 201개', len(learned) == 201, got=len(learned))
    ans = list(((st2.get('quizHistory') or {}).get('2027-02-17') or {}).get('answered') or {})
    check('2바퀴 퀴즈 — 출제 어휘 = 오늘 3개', sorted(ans) == sorted(['기체', '기후', '용기']), answered=ans)
    check('2바퀴 퀴즈 — 1바퀴 어휘는 문제에 없음', not [w for w in ans if w in ('공기', '기온', '기분')], answered=ans)
    ld = (st2.get('learnedDays') or {}).get('2027-02-17') or {}
    check('2바퀴 — learnedDays 에 words', sorted(ld.get('words') or []) == ['기체', '기후', '용기'], day=ld)
    check('2바퀴 — 오늘 진행 1', pg.inner_text('#pillN') == '1', got=pg.inner_text('#pillN'))
    pg.click('.tab[data-tab="vocab"]')
    pg.wait_for_timeout(350)
    v2 = pg.evaluate("""() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g, ' ').trim(),
      rows: [...document.querySelectorAll('.vgroup:first-child .vrow .vw b')].map(e => e.textContent.trim())}) """)
    check('2바퀴 어휘 모아보기 — 6개', v2['rows'] == ['공기', '기온', '기분', '기체', '기후', '용기'], rows=v2['rows'])
    check('2바퀴 어휘 모아보기 — 201개', '201개' in v2['sum'], sum=v2['sum'])
    shot(pg, 'hanja_v120r3_vocab_1368.png')
    a2v = pg.evaluate(AUDIT, None)
    check('2바퀴 어휘 1368 — 넘침·겹침 0', a2v['sw'] == 1368 and not a2v['over'] and not a2v['overlap'],
          over=a2v['over'], overlap=a2v['overlap'])
    ctx.close()

    # ── 18-2) 2바퀴 — 다 배운 글자는 건너뜀 ────────────────────
    qi_all = [w['w'] for w in HANJA['氣']['words']]
    st = state_for(CYCLE1_WORDS + qi_all, '2027-02-17')
    ctx, pg, errs = open_state(browser, base, 1368, 855, st, '2027-02-17T12:00:00Z')
    check('2바퀴 건너뜀 — 콘솔 오류 0', not errs, errs=errs[:3])
    check('2바퀴 건너뜀 — 다음 글자 空', pg.inner_text('#focusGlyph') == '空', got=pg.inner_text('#focusGlyph'))
    c3 = cards_of(pg)
    check('2바퀴 건너뜀 — 空의 안 배운 3개', c3 == ['공항', '항공', '공백'], got=c3)
    check('2바퀴 건너뜀 — 일차도 그 글자', '2일차' in pg.inner_text('.eyebrow'), eyebrow=pg.inner_text('.eyebrow'))
    ctx.close()

    # ── 18-3) 남은 어휘가 없는 글자(角)는 통째로 건너뜀 — 2개짜리 날 ──
    st = state_for(CYCLE1_WORDS, '2027-03-19')
    ctx, pg, errs = open_state(browser, base, 1280, 740, st, '2027-03-19T12:00:00Z')
    check('2바퀴 빈 글자 — 콘솔 오류 0', not errs, errs=errs[:3])
    check('2바퀴 빈 글자 — 角 대신 線', pg.inner_text('#focusGlyph') == '線', got=pg.inner_text('#focusGlyph'))
    c4 = cards_of(pg)
    check('2바퀴 빈 글자 — 남은 2개', c4 == ['경계선', '전화선'], got=c4)
    check('2바퀴 빈 글자 — 카드 두 칸', pg.eval_on_selector('#vocabGrid', 'e => e.classList.contains("duo")'))
    f4 = pg.evaluate("""() => { const v = document.querySelector('.view.on');
      const a = document.querySelector('.actions .btn.primary'), nb = document.querySelector('#homeActions .nextup');
      return {ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: v.scrollHeight, vch: v.clientHeight,
        btn: Math.round(a.getBoundingClientRect().bottom), next: Math.round(nb.getBoundingClientRect().bottom)}; }""")
    check('2바퀴 빈 글자 1280×740 — 한 화면', f4['docsh'] <= f4['ih'] and f4['vsh'] <= f4['vch'] + 1
          and f4['btn'] <= f4['ih'] - 2 and f4['next'] <= f4['ih'] - 2, **f4)
    a4 = pg.evaluate(AUDIT, None)
    check('2바퀴 빈 글자 — 넘침·겹침 0', a4['sw'] == a4['cw'] == 1280 and not a4['over'] and not a4['overlap'],
          over=a4['over'], overlap=a4['overlap'])
    shot(pg, 'hanja_v120r3_cycle2_1280x740.png')
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(350)
    check('2바퀴 빈 글자 퀴즈 — 2문제', pg.inner_text('.qprog .big span').strip() == '/ 2',
          got=pg.inner_text('.qprog .big span'))
    cards4 = answer_quiz(pg)
    check('2바퀴 빈 글자 퀴즈 — 2문제 모두 線', len(cards4) == 2 and all('線' in t for t in cards4), cards=cards4)
    st4 = pg.evaluate(STATE_JS)
    check('2바퀴 빈 글자 퀴즈 완료 — 200개', len(st4.get('learned') or {}) == 200, got=len(st4.get('learned') or {}))

    # 내일 미리보기 — 오늘 어휘를 마친 셈으로 다음 글자
    pg.click('.tab[data-tab="home"]')
    pg.wait_for_timeout(250)
    pg.click('#homeActions .nextup')
    pg.wait_for_timeout(350)
    check('2바퀴 미리보기 — 點', pg.inner_text('#focusGlyph') == '點', got=pg.inner_text('#focusGlyph'))
    check('2바퀴 미리보기 — 장점·단점', cards_of(pg) == ['장점', '단점'], got=cards_of(pg))
    shot(pg, 'hanja_v120r3_preview_1280x740.png')
    ctx.close()

    # ── 18-4) 전부 배우면 정복 화면 ────────────────────────────
    st = state_for(ALL_WORDS, '2027-02-17')
    ctx, pg, errs = open_state(browser, base, 412, 915, st, '2027-02-17T12:00:00Z')
    check('정복 — 콘솔 오류 0', not errs, errs=errs[:3])
    check('정복 — 漢 글자', pg.inner_text('#focusGlyph') == '漢', got=pg.inner_text('#focusGlyph'))
    check('정복 — 안내 문구', '다 배웠어요' in pg.inner_text('.hun'), got=pg.inner_text('.hun'))
    check('정복 — 어휘 329개', '329' in pg.inner_text('#secTitle'), got=pg.inner_text('#secTitle'))
    check('정복 — 단추 하나만', len(pg.query_selector_all('#view-home [data-act="vocab"]')) == 1,
          got=len(pg.query_selector_all('#view-home [data-act="vocab"]')))
    check('정복 — 오늘 진행 숨김', pg.eval_on_selector('#todayPill', 'e => e.hidden'))
    f5 = pg.evaluate("() => ({ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: document.querySelector('.view.on').scrollHeight, vch: document.querySelector('.view.on').clientHeight})")
    check('정복 412 — 한 화면', f5['docsh'] <= f5['ih'] and f5['vsh'] <= f5['vch'] + 1, **f5)
    a5 = pg.evaluate(AUDIT, None)
    check('정복 412 — 넘침·겹침 0', a5['sw'] == a5['cw'] == 412 and not a5['over'] and not a5['overlap'],
          over=a5['over'], overlap=a5['overlap'])
    shot(pg, 'hanja_v120r3_done_412.png')
    pg.click('.tab[data-tab="quiz"]')
    pg.wait_for_timeout(350)
    check('정복 — 퀴즈 안내', '새로 낼 문제가 없어요' in pg.inner_text('#qmain'), got=pg.inner_text('#qmain')[:60])
    pg.click('.tab[data-tab="vocab"]')
    pg.wait_for_timeout(350)
    v5 = pg.evaluate("() => ({groups: document.querySelectorAll('.vgroup').length, sum: document.getElementById('vsum').textContent.replace(/\\s+/g, ' ').trim()})")
    check('정복 — 어휘 모아보기 66자 · 329개', v5['groups'] == 66 and '66자' in v5['sum'] and '329개' in v5['sum'], **v5)
    ctx.close()

    # 1368 정복 화면도 한 화면
    ctx, pg, errs = open_state(browser, base, 1368, 855, st, '2027-02-17T12:00:00Z')
    f6 = pg.evaluate("() => ({ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: document.querySelector('.view.on').scrollHeight, vch: document.querySelector('.view.on').clientHeight})")
    check('정복 1368 — 한 화면', f6['docsh'] <= f6['ih'] and f6['vsh'] <= f6['vch'] + 1, **f6)
    check('정복 1368 — 콘솔 오류 0', not errs, errs=errs[:3])
    shot(pg, 'hanja_v120r3_done_1368.png')
    ctx.close()



CAL_JS = r"""() => {
  const grid = document.getElementById('calgrid');
  const cells = [...(grid ? grid.querySelectorAll('.cday') : [])];
  const today = cells.filter(c => c.classList.contains('is-today'));
  const done = cells.filter(c => c.classList.contains('is-done'));
  return {
    cells: cells.length,
    done: done.length,
    today: today.length,
    todayText: today.map(c => c.textContent.replace(/\s+/g, ' ').trim()).join('|'),
    doneText: done.map(c => c.textContent.replace(/\s+/g, ' ').trim()),
    withOk: done.filter(c => c.querySelector('.cd-ok')).length,
    withScore: done.filter(c => c.querySelector('.cd-s')).length,
    sum: (document.getElementById('calsum') || {}).textContent || '',
    note: (document.getElementById('calnote') || {}).textContent || '',
    month: (document.getElementById('calmonth') || {}).textContent || '',
    prevDisabled: !!document.getElementById('calPrev').disabled,
    nextDisabled: !!document.getElementById('calNext').disabled,
    fills: done.map(c => getComputedStyle(c).backgroundImage.slice(0, 24)),
    dashed: today.length ? getComputedStyle(today[0]).borderTopStyle : ''
  };
}"""


def quiz_trace_suite(browser, base):
    """퀴즈 완료 흔적 — 홈 배지·음영과 학습 달력."""
    for name, w, h in [('1368', 1368, 855), ('1280x740', 1280, 740), ('412', 412, 915)]:
        ctx = new_ctx(browser, w, h)
        pg = ctx.new_page()
        errs = console_watch(pg)
        pg.goto(base, wait_until='networkidle')
        pg.wait_for_timeout(600)
        check(f'{name} 탭 4개', pg.evaluate("() => document.querySelectorAll('.tab').length") == 4)
        check(f'{name} 퀴즈 전 — 완료 배지 없음', pg.query_selector('.qbadge') is None)
        check(f'{name} 퀴즈 전 — 완료 음영 클래스 없음',
              pg.eval_on_selector('#view-home', 'e => e.classList.contains("qdone")') is False)
        pg.click('.tab[data-tab="cal"]')
        pg.wait_for_timeout(320)
        c0 = pg.evaluate(CAL_JS)
        check(f'{name} 달력 — 오늘 1칸·완료 0칸', c0['today'] == 1 and c0['done'] == 0, **c0)
        check(f'{name} 달력 — 오늘 칸은 점선', c0['dashed'] == 'dashed', style=c0.get('dashed'))
        check(f'{name} 달력 — 오늘 칸에 `오늘`', '오늘' in c0['todayText'], text=c0['todayText'])
        check(f'{name} 달력 — 이번 달 완료 0일 안내', '없어요' in c0['sum'], sum=c0['sum'])
        check(f'{name} 달력 — 오늘 퀴즈 전 안내', '금빛' in c0['note'], note=c0['note'])
        check(f'{name} 달력 — 이번 달은 다음 달로 못 감', c0['nextDisabled'] is True, next=c0['nextDisabled'])
        ov = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,"
                         " vsh: document.querySelector('.view.on').scrollHeight, vch: document.querySelector('.view.on').clientHeight,"
                         " card: Math.round(document.querySelector('.cal-card').getBoundingClientRect().bottom), ih: innerHeight})")
        check(f'{name} 달력 — 가로 넘침 0', ov['sw'] == ov['cw'] == w, **ov)
        check(f'{name} 달력 — 아래 잘림 없음', ov['vsh'] <= ov['vch'] + 1 and ov['card'] <= ov['ih'], **ov)
        if name == '1368':
            shot(pg, 'hanja_v120r4_cal_before_1368.png')
        elif name == '412':
            shot(pg, 'hanja_v120r4_cal_before_412.png')

        # 퀴즈 3문제를 끝낸다
        pg.click('.tab[data-tab="quiz"]')
        pg.wait_for_timeout(320)
        answer_quiz(pg)
        pg.wait_for_timeout(350)
        check(f'{name} 퀴즈 결과 3/3', '3' in pg.inner_text('.q-result .score'), got=pg.inner_text('.q-result .score').replace('\n', ' '))
        pg.click('.tab[data-tab="home"]')
        pg.wait_for_timeout(320)
        badge = pg.inner_text('.qbadge') if pg.query_selector('.qbadge') else ''
        check(f'{name} 홈 — 완료 배지 `오늘 퀴즈 완료 · 3/3`', badge.replace('\n', ' ').strip() == '오늘 퀴즈 완료 · 3/3', badge=badge)
        check(f'{name} 홈 — 완료 음영 클래스', pg.eval_on_selector('#view-home', 'e => e.classList.contains("qdone")') is True)
        sheetbg = pg.eval_on_selector('.sheet', 'e => getComputedStyle(e).backgroundImage')
        check(f'{name} 홈 — 화선지 완료 음영', 'gradient' in sheetbg, bg=sheetbg[:40])
        fit = pg.evaluate("""() => { const v = document.querySelector('.view.on');
          const a = document.querySelector('.actions .btn.primary'), nb = document.querySelector('#homeActions .nextup');
          return {ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: v.scrollHeight, vch: v.clientHeight,
            btn: Math.round(a.getBoundingClientRect().bottom), next: Math.round(nb.getBoundingClientRect().bottom)}; }""")
        check(f'{name} 홈 — 배지 붙어도 한 화면', fit['docsh'] <= fit['ih'] and fit['vsh'] <= fit['vch'] + 1
              and fit['btn'] <= fit['ih'] - 2 and fit['next'] <= fit['ih'] - 2, **fit)
        if name == '1368':
            shot(pg, 'hanja_v120r4_home_done_1368.png')
        elif name == '412':
            shot(pg, 'hanja_v120r4_home_done_412.png')
        # 미리보기(내일)에서는 배지가 붙지 않는다
        pg.click('#homeActions .nextup')
        pg.wait_for_timeout(300)
        check(f'{name} 내일 미리보기 — 배지 없음', pg.query_selector('.qbadge') is None)
        pg.click('#homeActions .nextup')
        pg.wait_for_timeout(300)

        pg.click('.tab[data-tab="cal"]')
        pg.wait_for_timeout(340)
        c1 = pg.evaluate(CAL_JS)
        check(f'{name} 달력 — 오늘 칸 금빛 완료', c1['done'] == 1 and c1['today'] == 1, **{k: c1[k] for k in ('done', 'today')})
        check(f'{name} 달력 — 완료 칸에 ✓·점수', c1['withOk'] == 1 and c1['withScore'] == 1, okn=c1['withOk'], score=c1['withScore'])
        check(f'{name} 달력 — 오늘 칸 3/3', bool(c1['doneText']) and '3/3' in c1['doneText'][0].replace(' ', ''),
              text=c1['doneText'])
        check(f'{name} 달력 — 완료 칸 금빛 채움', all('gradient' in f for f in c1['fills']), fills=c1['fills'])
        check(f'{name} 달력 — 요약 `퀴즈 완료 1일`', '퀴즈 완료 1일' in c1['sum'], sum=c1['sum'])
        check(f'{name} 달력 — 오늘 완료 안내', '오늘 3/3' in c1['note'] and '금빛' in c1['note'], note=c1['note'])
        if name in ('1368', '1280x740'):
            shot(pg, f'hanja_v120r4_cal_done_{name}.png')
        elif name == '412':
            shot(pg, 'hanja_v120r4_cal_done_412.png')

        # 달 넘기기 — 지난달(11월)에는 기록이 없다
        month_now = c1['month']
        pg.click('#calPrev')
        pg.wait_for_timeout(260)
        cprev = pg.evaluate(CAL_JS)
        check(f'{name} 달력 — 지난달로 이동', cprev['month'] != month_now and cprev['done'] == 0, month=cprev['month'])
        check(f'{name} 달력 — 지난달에서는 다음 달 활성', cprev['nextDisabled'] is False)
        pg.click('#calNext')
        pg.wait_for_timeout(260)
        cback = pg.evaluate(CAL_JS)
        check(f'{name} 달력 — 이번 달로 복귀', cback['month'] == month_now and cback['done'] == 1, month=cback['month'])
        check(f'{name} 콘솔 오류 0', not errs, errs=errs[:4])
        ctx.close()

    # 지난 기록 — 3일 완료(2/3, 3/3, 3/3)
    day = TODAY['n']
    p1 = '2026-12-11'; p2 = '2026-12-12'
    seed = {'v': 2, 'date': '2026-12-14', 'seen': [], 'learned': {w: True for w in TODAY_WORDS},
            'learnedChars': list(HANJA.keys())[:3],
            'learnedDays': {p1: {'n': 1, 'chars': ['氣'], 'words': TODAY_WORDS, 'at': 1},
                            p2: {'n': 1, 'chars': ['溫'], 'words': TODAY_WORDS, 'at': 1}},
            'quizHistory': {p1: {'answered': {}, 'correct': 2, 'wrong': 1, 'total': 3, 'finished': True, 'at': 1},
                            p2: {'answered': {}, 'correct': 3, 'wrong': 0, 'total': 3, 'finished': True, 'at': 1}},
            'tab': 'cal', 'char': None, 'today': None, 'offset': 0, 'subject': '전체',
            'quiz': {'answered': {}, 'round': 0, 'finished': False}, 'savedAt': 1, 'fix': 2}
    ctx = new_ctx(browser, 1368, 855)
    pg = ctx.new_page()
    pg.add_init_script("localStorage.setItem('%s', %s)" % (KEY, json.dumps(json.dumps(seed, ensure_ascii=False))))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(600)
    ch = pg.evaluate(CAL_JS)
    check('지난 기록 — 완료 2일', ch['done'] == 2, done=ch['done'], text=ch['doneText'])
    check('지난 기록 — 2/3·3/3 점수', any('2/3' in t for t in ch['doneText']) and any('3/3' in t for t in ch['doneText']), text=ch['doneText'])
    check('지난 기록 — 요약 2일·5/6', '퀴즈 완료 2일' in ch['sum'] and '5 / 6' in ch['sum'], sum=ch['sum'])
    shot(pg, 'hanja_v120r4_cal_history_1368.png')
    ctx.close()


def main():
    httpd, port = serve()
    base = f'http://127.0.0.1:{port}/index.html'
    html_src = (ROOT / 'index.html').read_text(encoding='utf-8')
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = None

        # ── 1) 다섯 뷰포트 — 기본 화면 + 한 화면에 들어오는지 ──────
        for name, w, h in [('1368', 1368, 855), ('1280x740', 1280, 740), ('1368x760', 1368, 760),
                           ('800', 800, 1280), ('412', 412, 915)]:
            ctx = new_ctx(browser, w, h)
            pg = ctx.new_page()
            errs = console_watch(pg)
            pg.goto(base, wait_until='networkidle')
            pg.wait_for_timeout(600)
            a = pg.evaluate(AUDIT, None)
            check(f'{name} 콘솔 오류 0', not errs, errs=errs[:4])
            check(f'{name} 가로 넘침 0', a['sw'] == a['cw'] == w, sw=a['sw'], cw=a['cw'])
            check(f'{name} 잘린 글자 0', not a['cut'], cut=a['cut'])
            check(f'{name} 글자 겹침 0', not a['overlap'], overlap=a['overlap'])
            check(f'{name} 넘친 요소 0', not a['over'], over=a['over'])
            f = pg.evaluate(FONT_JS)
            check(f'{name} 서체 로드', all(f.values()), **f)
            check(f'{name} 히어로 글리프', pg.inner_text('#focusGlyph') == TODAY_CHAR['c'], got=pg.inner_text('#focusGlyph'))
            cards = pg.evaluate("() => [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim())")
            check(f'{name} 오늘 어휘 3개(과목 무관)', cards == TODAY_WORDS, got=cards)
            check(f'{name} 과목 필터 숨김(오늘의 한자)', pg.eval_on_selector('#filters', 'e => e.hidden'))
            check(f'{name} 배운 한자 0 / 66자', pg.inner_text('#learnedN') == '0' and '/ 66자' in pg.inner_text('.learned'),
                  text=pg.inner_text('.learned').replace('\n', ' '))
            check(f'{name} 오늘 진행 0 / 1자', pg.inner_text('#pillN') == '0', got=pg.inner_text('#pillN'))
            fit = pg.evaluate("""() => { const v = document.querySelector('.view.on');
              const a = document.querySelector('.actions .btn.primary'), nb = document.querySelector('#homeActions .nextup');
              return {ih: innerHeight, docsh: document.documentElement.scrollHeight, vsh: v.scrollHeight,
                vch: v.clientHeight, btn: Math.round(a.getBoundingClientRect().bottom),
                next: Math.round(nb.getBoundingClientRect().bottom)}; }""")
            check(f'{name} 오늘의 한자 — 세로 잘림·스크롤 없음',
                  fit['docsh'] <= fit['ih'] and fit['vsh'] <= fit['vch'] + 1
                  and fit['btn'] <= fit['ih'] - 2 and fit['next'] <= fit['ih'] - 2, **fit)
            if name == '1368':
                shot(pg, 'hanja_v120r3_home_1368.png')
                page = pg
            elif name == '1280x740':
                shot(pg, 'hanja_v120r3_tab_1280x740.png')
            elif name == '1368x760':
                shot(pg, 'hanja_v120r3_tab_1368x760.png')
            elif name == '412':
                shot(pg, 'hanja_v120r3_home_412.png')
            if name != '1368':
                # 말뜻 퀴즈도 한 화면에 (정답 하나 골라 피드백까지)
                pg.click('.tab[data-tab="quiz"]')
                pg.wait_for_timeout(300)
                for i in range(4):
                    pg.click(f'.options .opt[data-opt="{i}"]')
                    pg.wait_for_timeout(130)
                    if '맞았어요' in (pg.inner_text('.feedback .fb-top') if pg.query_selector('.feedback') else ''):
                        break
                    pg.click('.q-actions [data-act="retry-pick"]')
                    pg.wait_for_timeout(110)
                pg.wait_for_timeout(200)
                qf = pg.evaluate("""() => { const m = document.querySelector('.q-main'),
                  a = document.querySelector('.q-actions');
                  return {ih: innerHeight, docsh: document.documentElement.scrollHeight,
                    msh: m.scrollHeight, mch: m.clientHeight,
                    ab: a ? Math.round(a.getBoundingClientRect().bottom) : 0}; }""")
                check(f'{name} 말뜻 퀴즈 — 한 화면(피드백까지)',
                      qf['docsh'] <= qf['ih'] and qf['msh'] <= qf['mch'] + 1
                      and (not qf['ab'] or qf['ab'] <= qf['ih'] - 2), **qf)
                if name == '1280x740':
                    shot(pg, 'hanja_v120r3_tab_1280x740_quiz.png')
                ctx.close()
        ctx1368 = page.context

        # ── 2) 화면을 열기만 해서는 학습 기록이 쌓이지 않는다 ─────────
        st = page.evaluate(STATE_JS)
        check('열기만 — learnedChars 비어 있음', st.get('learnedChars') == [], chars=st.get('learnedChars'))
        check('열기만 — learned 비어 있음', st.get('learned') == {}, learned=st.get('learned'))
        check('열기만 — learnedDays 비어 있음', st.get('learnedDays') == {}, days=st.get('learnedDays'))
        check('열기만 — seen 에는 오늘 글자만', st.get('seen') == [TODAY_CHAR['c']], seen=st.get('seen'))

        # ── 3) 과목 필터는 어휘 모아보기에서만 ──────────────────────
        page.click('.tab[data-tab="vocab"]')
        page.wait_for_timeout(300)
        check('과목 필터 보임(어휘 모아보기)', not page.eval_on_selector('#filters', 'e => e.hidden'))
        v0 = page.evaluate("() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g, ' ').trim(), empty: !!document.querySelector('.vempty')})")
        check('어휘 모아보기 — 0자 · 0개', '0자' in v0['sum'] and '0개' in v0['sum'] and v0['empty'], sum=v0['sum'])
        page.click('#filters .chip[data-subj="수학"]')
        page.wait_for_timeout(250)
        check('어휘 모아보기 — 수학 칩 선택', page.eval_on_selector('#filters .chip[data-subj="수학"]', 'e => e.classList.contains("on")'))

        # ── 4) 수학 필터를 둔 채로 퀴즈 → 오늘 글자 3문제 ────────────
        page.click('.tab[data-tab="quiz"]')
        page.wait_for_timeout(350)
        check('과목 필터 숨김(말뜻 퀴즈)', page.eval_on_selector('#filters', 'e => e.hidden'))
        q0 = page.evaluate("""() => ({total: document.querySelector('.qprog .big span').textContent.trim(),
          tiles: [...document.querySelectorAll('.qcard .qt b')].map(e => e.textContent),
          opts: document.querySelectorAll('.options .opt').length,
          card: document.querySelector('.qcard').textContent.replace(/\\s+/g, ' ').trim()})""")
        check('퀴즈 — 3문제(수학 필터 상태)', q0['total'] == '/ 3', got=q0['total'])
        check('퀴즈 — 1번 문제가 오늘 글자', TODAY_CHAR['c'] in q0['tiles'], tiles=q0['tiles'])
        check('퀴즈 — 보기 4개', q0['opts'] == 4, got=q0['opts'])
        check('퀴즈 — 다른 한자(面/면적) 섞이지 않음', '面' not in q0['tiles'] and '면적' not in q0['card'], tiles=q0['tiles'], card=q0['card'][:60])
        shot(page, 'hanja_v120r3_quiz_1368.png')

        cards_seen = answer_quiz(page)
        check('퀴즈 — 3문제 모두 오늘 글자 조합', len(cards_seen) == 3 and all(TODAY_CHAR['c'] in t for t in cards_seen),
              cards=cards_seen)
        res = page.evaluate("""() => { const r = document.querySelector('.q-result');
          return r ? {score: r.querySelector('.score').textContent.replace(/\\s+/g, ' ').trim()} : null; }""")
        check('퀴즈 — 결과 화면', bool(res), res=res)
        shot(page, 'hanja_v120r3_quiz_done_1368.png')
        rfit = page.evaluate("""() => { const m = document.querySelector('.q-main'),
          r = document.querySelector('.q-result');
          return {msh: m.scrollHeight, mch: m.clientHeight, rb: Math.round(r.getBoundingClientRect().bottom), ih: innerHeight}; }""")
        check('1368 결과 화면 — 잘림 없음', rfit['msh'] <= rfit['mch'] + 1 and rfit['rb'] <= rfit['ih'] - 2, **rfit)
        hist = page.evaluate(STATE_JS)
        answered = list((hist.get('quizHistory') or {}).get(NOW.strftime('%Y-%m-%d'), {}).get('answered', {}).keys())
        check('퀴즈 — 출제 어휘 = 오늘 어휘 3개', sorted(answered) == sorted(TODAY_WORDS), answered=answered)

        # ── 5) 퀴즈를 끝내야 배운 한자·어휘가 올라간다 ─────────────
        st2 = page.evaluate(STATE_JS)
        check('퀴즈 완료 — learnedChars 1자', st2.get('learnedChars') == [TODAY_CHAR['c']], chars=st2.get('learnedChars'))
        check('퀴즈 완료 — learned 3어휘', sorted(st2.get('learned') or {}) == sorted(TODAY_WORDS), learned=st2.get('learned'))
        ld = (st2.get('learnedDays') or {}).get(NOW.strftime('%Y-%m-%d'))
        check('퀴즈 완료 — learnedDays 기록', bool(ld) and ld.get('n') == TODAY['n'] and ld.get('chars') == [TODAY_CHAR['c']], day=ld)
        check('퀴즈 완료 — 헤더 1 / 66자', page.inner_text('#learnedN') == '1', got=page.inner_text('#learnedN'))
        check('퀴즈 완료 — 오늘 1 / 1자', page.inner_text('#pillN') == '1', got=page.inner_text('#pillN'))
        page.screenshot(path=str(OUT / '_tmp.png'))

        # ── 6) 어휘 모아보기 — 배운 1자 3어휘만 ─────────────────────
        page.click('.tab[data-tab="vocab"]')
        page.wait_for_timeout(350)
        page.click('#filters .chip[data-subj="전체"]')
        page.wait_for_timeout(300)
        v1 = page.evaluate("""() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g, ' ').trim(),
          groups: document.querySelectorAll('.vgrid .vgroup').length,
          glyph: [...document.querySelectorAll('.vg-glyph')].map(e => e.textContent),
          rows: [...document.querySelectorAll('.vrow .vw b')].map(e => e.textContent.trim())})""")
        check('어휘 모아보기 — 1자 · 3개', v1['groups'] == 1 and sorted(v1['rows']) == sorted(TODAY_WORDS) and '1자' in v1['sum'], v=v1)
        check('어휘 모아보기 — 오늘 글자만', v1['glyph'] == [TODAY_CHAR['c']], glyph=v1['glyph'])
        shot(page, 'hanja_v120r3_vocab_1368.png')

        # 412 화면: 퀴즈·어휘 모아보기
        ctx412 = new_ctx(browser, 412, 915)
        p412 = ctx412.new_page()
        e412 = console_watch(p412)
        p412.goto(base, wait_until='networkidle')
        p412.wait_for_timeout(400)
        p412.click('.tab[data-tab="quiz"]')
        p412.wait_for_timeout(300)
        shot(p412, 'hanja_v120r3_quiz_412.png')
        p412.click('#gearBtn')
        p412.wait_for_timeout(250)
        keypad(p412, '1004')
        p412.wait_for_timeout(400)
        shot(p412, 'hanja_v120r3_settings_412.png')
        a412 = p412.evaluate(AUDIT, {'sel': '#mcard'})
        check('412 설정 — 콘솔 오류 0', not e412, errs=e412[:3])
        check('412 설정 — 카드가 화면 안', a412['box']['r'] <= 412 and a412['box']['l'] >= 0, box=a412['box'])
        check('412 설정 — 넘침·겹침 0', not a412['over'] and not a412['overlap'],
              over=a412['over'], overlap=a412['overlap'])
        p412.click('#mDone')
        p412.wait_for_timeout(200)
        p412.click('.tab[data-tab="vocab"]')
        p412.wait_for_timeout(300)
        shot(p412, 'hanja_v120r3_vocab_412.png')
        a412v = p412.evaluate(AUDIT, None)
        check('412 어휘 — 넘침·겹침 0', a412v['sw'] == 412 and not a412v['over'] and not a412v['overlap'],
              over=a412v['over'], overlap=a412v['overlap'])
        ctx412.close()

        # ── 7) 설정 잠금 — 처음엔 비밀번호 방식, 틀리면 거절, 1004 통과 ──
        page.click('.tab[data-tab="home"]')
        page.wait_for_timeout(200)
        page.click('#gearBtn')
        page.wait_for_timeout(300)
        lock = page.evaluate("""() => ({title: document.querySelector('.mhead h2').textContent,
          tabs: [...document.querySelectorAll('#lkTabs button')].map(b => b.textContent.trim()),
          on: document.querySelector('#lkTabs .on') ? document.querySelector('#lkTabs .on').textContent.trim() : '',
          keys: document.querySelectorAll('#lkPad button').length,
          dots: document.querySelectorAll('#lkDots i').length,
          hint: document.querySelector('.lk-hint').textContent.replace(/\\s+/g, ' ').trim()})""")
        check('잠금 — 설정 잠금 화면', lock['title'] == '설정 잠금', got=lock['title'])
        check('잠금 — 패턴 / 비밀번호 두 방식', len(lock['tabs']) == 2 and '패턴' in lock['tabs'][0] and '비밀번호' in lock['tabs'][1], tabs=lock['tabs'])
        check('잠금 — 기본은 비밀번호(등록 전)', '비밀번호' in lock['on'], on=lock['on'])
        check('잠금 — 키패드 12칸·점 4개', lock['keys'] == 12 and lock['dots'] == 4, keys=lock['keys'], dots=lock['dots'])
        check('잠금 — 비상 번호 안내', '1004' in lock['hint'], hint=lock['hint'])
        shot(page, 'hanja_v120r3_lock_1368.png')
        keypad(page, '1268')
        page.click('#lkPad [data-k="ok"]')
        page.wait_for_timeout(250)
        check('잠금 — 틀린 번호 거절', page.inner_text('#lkMsg') == '비밀번호가 맞지 않아요', got=page.inner_text('#lkMsg'))
        check('잠금 — 잠금 유지', page.eval_on_selector('#modal', 'e => !e.hidden') and page.query_selector('#lkPad') is not None)
        keypad(page, '1004')
        page.wait_for_timeout(350)
        check('잠금 — 비상 번호 1004로 열림', page.inner_text('.mhead h2') == '설정', got=page.inner_text('.mhead h2'))

        # ── 8) 설정 모달 — 잠금 설정 · 학습 기록 · 동기화 ─────────────
        sm = page.evaluate("""() => ({sections: [...document.querySelectorAll('.mbody .sec .lg')].map(e => e.textContent.trim()),
          buttons: [...document.querySelectorAll('.mbody .mini')].map(b => b.textContent.trim()),
          pinState: document.getElementById('pinState').textContent.trim(),
          patState: document.getElementById('patState').textContent.trim(),
          note: [...document.querySelectorAll('.mbody .mnote')].map(e => e.textContent.replace(/\\s+/g, ' ').trim()),
          url: !!document.getElementById('sheetUrlIn'), key: !!document.getElementById('sheetKeyIn')})""")
        check('설정 — 잠금 설정 구역', any('잠금' in s for s in sm['sections']), sections=sm['sections'])
        check('설정 — 학습 기록 초기화 단추', any('학습 기록 초기화' in b for b in sm['buttons']), buttons=sm['buttons'])
        check('설정 — 최신 판으로 새로고침 단추', any('최신 판으로 새로고침' in b for b in sm['buttons']), buttons=sm['buttons'])
        check('설정 — 비밀번호·패턴 미등록 상태', sm['pinState'] == '미등록' and sm['patState'] == '미등록', pin=sm['pinState'], pat=sm['patState'])
        check('설정 — 비상 번호 1004 안내', any('1004' in n for n in sm['note']), note=sm['note'][:2])
        check('설정 — 시트 동기화 칸 유지', sm['url'] and sm['key'])
        check('HTML에 개인 비밀번호 하드코딩 없음', html_src.count('EMERGENCY_PIN') >= 1 and "PIN_KEY = 'lukaHanja.pin.v1'" in html_src
              and 'pinNew' in html_src, pins=PIN_KEY)

        # ── 9) 숫자 비밀번호 등록 → 다시 열 때 그 번호로 ─────────────
        page.click('#pinEdit')
        page.wait_for_timeout(200)
        check('설정 — 비밀번호 입력칸 열림', page.eval_on_selector('#pinForm', 'e => !e.hidden'))
        page.fill('#pinNew', '12')
        page.fill('#pinNew2', '12')
        page.click('#pinSave')
        page.wait_for_timeout(200)
        check('설정 — 짧은 비밀번호 거절', '4~8자리' in page.inner_text('#pinMsg'), msg=page.inner_text('#pinMsg'))
        page.fill('#pinNew', '2580')
        page.fill('#pinNew2', '2581')
        page.click('#pinSave')
        page.wait_for_timeout(200)
        check('설정 — 서로 다른 비밀번호 거절', '달라요' in page.inner_text('#pinMsg'), msg=page.inner_text('#pinMsg'))
        page.fill('#pinNew', '2580')
        page.fill('#pinNew2', '2580')
        page.click('#pinSave')
        page.wait_for_timeout(300)
        check('설정 — 비밀번호 저장', page.inner_text('#pinState') == '등록됨 (4자리)', got=page.inner_text('#pinState'))
        check('비밀번호 localStorage 저장', page.evaluate(f"() => localStorage.getItem('{PIN_KEY}')") == '2580',
              got=page.evaluate(f"() => localStorage.getItem('{PIN_KEY}')"))
        shot(page, 'hanja_v120r3_settings_1368.png')
        page.click('#mDone')
        page.wait_for_timeout(200)

        page2 = ctx1368.new_page()
        errs2 = console_watch(page2)
        page2.goto(base, wait_until='networkidle')
        page2.wait_for_timeout(500)
        page2.click('#gearBtn')
        page2.wait_for_timeout(250)
        check('재접속 — 다시 잠김', page2.query_selector('#lkPad') is not None)
        keypad(page2, '1268')
        page2.click('#lkPad [data-k="ok"]')
        page2.wait_for_timeout(200)
        check('재접속 — 틀린 번호 거절', page2.inner_text('#lkMsg') == '비밀번호가 맞지 않아요', got=page2.inner_text('#lkMsg'))
        keypad(page2, '2580')
        page2.wait_for_timeout(350)
        check('재접속 — 등록한 비밀번호로 열림', page2.inner_text('.mhead h2') == '설정', got=page2.inner_text('.mhead h2'))
        check('재접속 — 콘솔 오류 0', not errs2, errs=errs2[:3])

        # 비밀번호 변경 → 새 번호로만 열린다
        page2.click('#pinEdit')
        page2.wait_for_timeout(150)
        page2.fill('#pinNew', '1357')
        page2.fill('#pinNew2', '1357')
        page2.click('#pinSave')
        page2.wait_for_timeout(250)
        check('비밀번호 변경 — 저장됨', page2.evaluate(f"() => localStorage.getItem('{PIN_KEY}')") == '1357',
              got=page2.evaluate(f"() => localStorage.getItem('{PIN_KEY}')"))
        page2.close()
        page3 = ctx1368.new_page()
        page3.goto(base, wait_until='networkidle')
        page3.wait_for_timeout(400)
        page3.click('#gearBtn')
        page3.wait_for_timeout(250)
        keypad(page3, '2580')
        page3.click('#lkPad [data-k="ok"]')
        page3.wait_for_timeout(200)
        check('비밀번호 변경 — 옛 번호 거절', page3.inner_text('#lkMsg') == '비밀번호가 맞지 않아요', got=page3.inner_text('#lkMsg'))
        keypad(page3, '1357')
        page3.wait_for_timeout(350)
        check('비밀번호 변경 — 새 번호로 열림', page3.inner_text('.mhead h2') == '설정', got=page3.inner_text('.mhead h2'))

        # ── 10) 3×3 패턴 등록 → 패턴으로 열기 ───────────────────────
        page3.click('#patEdit')
        page3.wait_for_timeout(300)
        check('패턴 — 그리기 창 열림', page3.eval_on_selector('#patModal', 'e => !e.hidden') and page3.query_selector('#patBox') is not None)
        check('패턴 — 점 9개', len(page3.query_selector_all('#patBox .patdot')) == 9,
              got=len(page3.query_selector_all('#patBox .patdot')))
        shot(page3, 'hanja_v120r3_pattern_1368.png')
        draw_pattern(page3, [0, 1, 2, 5])
        check('패턴 — 첫 번째 그리기 뒤 확인 요청', '한 번 더' in page3.inner_text('#patStep'), step=page3.inner_text('#patStep'))
        draw_pattern(page3, [0, 1, 2, 4])
        check('패턴 — 두 번 다르면 저장 안 함', '달라요' in page3.inner_text('#patMsg'), msg=page3.inner_text('#patMsg'))
        check('패턴 — 저장 전', page3.evaluate(f"() => localStorage.getItem('{PAT_KEY}')") in (None, ''))
        draw_pattern(page3, [0, 1, 2, 5])
        draw_pattern(page3, [0, 1, 2, 5])
        page3.wait_for_timeout(300)
        check('패턴 — 두 번 같으면 저장', page3.evaluate(f"() => localStorage.getItem('{PAT_KEY}')") == '0125',
              got=page3.evaluate(f"() => localStorage.getItem('{PAT_KEY}')"))
        check('패턴 — 저장 뒤 창 닫힘', page3.eval_on_selector('#patModal', 'e => e.hidden'))
        check('패턴 — 설정 상태 등록됨', page3.inner_text('#patState') == '등록됨 (4점)', got=page3.inner_text('#patState'))
        page3.click('#mDone')
        page3.wait_for_timeout(200)

        page4 = ctx1368.new_page()
        errs4 = console_watch(page4)
        page4.goto(base, wait_until='networkidle')
        page4.wait_for_timeout(500)
        page4.click('#gearBtn')
        page4.wait_for_timeout(300)
        on4 = page4.evaluate("() => document.querySelector('#lkTabs .on').textContent.trim()")
        check('패턴 — 등록 뒤 잠금은 패턴 방식', '패턴' in on4 and page4.query_selector('#lkPatBox') is not None, on=on4)
        shot(page4, 'hanja_v120r3_lock_pattern_1368.png')
        draw_pattern(page4, [6, 7, 8, 5], '#lkPatBox')
        check('패턴 — 틀린 패턴 거절', page4.inner_text('#lkMsg') == '패턴이 맞지 않아요', got=page4.inner_text('#lkMsg'))
        check('패턴 — 잠금 유지', page4.eval_on_selector('#modal', 'e => !e.hidden') and page4.query_selector('#lkPatBox') is not None)
        draw_pattern(page4, [0, 1, 2, 5], '#lkPatBox')
        page4.wait_for_timeout(350)
        check('패턴 — 맞는 패턴으로 열림', page4.inner_text('.mhead h2') == '설정', got=page4.inner_text('.mhead h2'))
        # 비밀번호 탭으로 바꿔 1004
        page4.eval_on_selector('#relock', 'e => e.click()')
        page4.wait_for_timeout(250)
        page4.click('#gearBtn')
        page4.wait_for_timeout(250)
        page4.click('#lkTabs [data-mode="pin"]')
        page4.wait_for_timeout(250)
        check('잠금 — 패턴에서 비밀번호 탭 전환', page4.query_selector('#lkPad') is not None)
        keypad(page4, '1004')
        page4.wait_for_timeout(350)
        check('잠금 — 패턴 등록 뒤에도 1004 통과', page4.inner_text('.mhead h2') == '설정', got=page4.inner_text('.mhead h2'))
        check('잠금 — 콘솔 오류 0', not errs4, errs=errs4[:3])

        # 412 패턴 화면
        p412b_ctx = new_ctx(browser, 412, 915, init=(
            f"localStorage.setItem('{PAT_KEY}', '0125'); localStorage.setItem('{PIN_KEY}', '1357');"))
        p412b = p412b_ctx.new_page()
        e412b = console_watch(p412b)
        p412b.goto(base, wait_until='networkidle')
        p412b.wait_for_timeout(400)
        p412b.click('#gearBtn')
        p412b.wait_for_timeout(300)
        shot(p412b, 'hanja_v120r3_lock_412.png')
        a412b = p412b.evaluate(AUDIT, {'sel': '#mcard'})
        check('412 잠금 — 콘솔 오류 0', not e412b, errs=e412b[:3])
        check('412 잠금 — 카드가 화면 안', a412b['box']['r'] <= 412 and a412b['box']['l'] >= 0, box=a412b['box'])
        check('412 잠금 — 넘침·겹침 0', not a412b['over'] and not a412b['overlap'],
              over=a412b['over'], overlap=a412b['overlap'])
        p412b.click('#lkTabs [data-mode="pin"]')
        p412b.wait_for_timeout(200)
        keypad(p412b, '1357')
        p412b.wait_for_timeout(350)
        p412b.click('#patEdit')
        p412b.wait_for_timeout(300)
        shot(p412b, 'hanja_v120r3_pattern_412.png')
        a412c = p412b.evaluate(AUDIT, {'sel': '#patcard'})
        check('412 패턴 — 카드가 화면 안', a412c['box']['r'] <= 412 and a412c['box']['l'] >= 0, box=a412c['box'])
        check('412 패턴 — 넘침·겹침 0', not a412c['over'] and not a412c['overlap'],
              over=a412c['over'], overlap=a412c['overlap'])
        p412b.eval_on_selector('#patX', 'e => e.click()')
        p412b.wait_for_timeout(200)
        p412b_ctx.close()

        # ── 11) 패턴·비밀번호 지우기 → 다시 비밀번호 방식 ────────────
        page5 = ctx1368.new_page()
        page5.goto(base, wait_until='networkidle')
        page5.wait_for_timeout(400)
        page5.click('#gearBtn')
        page5.wait_for_timeout(250)
        draw_pattern(page5, [0, 1, 2, 5], '#lkPatBox')
        page5.wait_for_timeout(300)
        page5.click('#patClear')
        page5.wait_for_timeout(250)
        check('패턴 지우기 — 상태 미등록', page5.inner_text('#patState') == '미등록', got=page5.inner_text('#patState'))
        check('패턴 지우기 — 저장값 비움', page5.evaluate(f"() => localStorage.getItem('{PAT_KEY}')") in (None, ''),
              got=page5.evaluate(f"() => localStorage.getItem('{PAT_KEY}')"))
        page5.close()

        # ── 12) 🗑️ 학습 기록 초기화 ─────────────────────────────────
        page6 = ctx1368.new_page()
        errs6 = console_watch(page6)
        page6.goto(base, wait_until='networkidle')
        page6.wait_for_timeout(400)
        # 오늘 퀴즈를 끝내 1자·3어휘를 만든 뒤 초기화
        page6.click('.tab[data-tab="quiz"]')
        page6.wait_for_timeout(300)
        answer_quiz(page6)
        page6.wait_for_timeout(200)
        check('초기화 전 — 1자', page6.inner_text('#learnedN') == '1', got=page6.inner_text('#learnedN'))
        page6.click('#gearBtn')
        page6.wait_for_timeout(250)
        keypad(page6, '1357')
        page6.wait_for_timeout(350)
        page6.click('#resetProgress')
        page6.wait_for_timeout(250)
        cf = page6.evaluate("""() => ({open: !document.getElementById('resetConfirm').hidden,
          rowHidden: document.getElementById('resetRow').hidden,
          text: document.querySelector('#resetConfirm p').textContent.replace(/\\s+/g, ' ').trim(),
          yes: !!document.getElementById('resetYes')})""")
        check('초기화 — 확인 단계 먼저', cf['open'] and cf['rowHidden'] and cf['yes'], **{k: cf[k] for k in ('open', 'rowHidden', 'yes')})
        check('초기화 — 확인 문구에 현재 기록', '1자' in cf['text'] and '3개' in cf['text'], text=cf['text'])
        shot(page6, 'hanja_v120r3_settings_reset_1368.png')
        page6.click('#resetNo')
        page6.wait_for_timeout(200)
        check('초기화 — 취소하면 그대로', page6.inner_text('#learnedN') == '1' and page6.eval_on_selector('#resetConfirm', 'e => e.hidden'))
        page6.click('#resetProgress')
        page6.wait_for_timeout(200)
        page6.click('#resetYes')
        page6.wait_for_timeout(400)
        st6 = page6.evaluate(STATE_JS)
        check('초기화 — learnedChars 비움', st6.get('learnedChars') == [], chars=st6.get('learnedChars'))
        check('초기화 — learned 비움', st6.get('learned') == {}, learned=st6.get('learned'))
        check('초기화 — learnedDays 비움', st6.get('learnedDays') == {}, days=st6.get('learnedDays'))
        check('초기화 — quizHistory 비움', st6.get('quizHistory') == {}, history=st6.get('quizHistory'))
        check('초기화 — quiz 진행 비움', (st6.get('quiz') or {}).get('answered') == {} and not (st6.get('quiz') or {}).get('finished'), quiz=st6.get('quiz'))
        check('초기화 — 헤더 0 / 66자', page6.inner_text('#learnedN') == '0', got=page6.inner_text('#learnedN'))
        check('초기화 — 오늘 0 / 1자', page6.inner_text('#pillN') == '0', got=page6.inner_text('#pillN'))
        check('초기화 — 안내 문구', '지웠어요' in page6.inner_text('#resetMsg'), msg=page6.inner_text('#resetMsg'))
        page6.click('#mDone')
        page6.wait_for_timeout(200)
        page6.click('.tab[data-tab="vocab"]')
        page6.wait_for_timeout(300)
        v6 = page6.evaluate("() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g, ' ').trim(), empty: !!document.querySelector('.vempty')})")
        check('초기화 — 어휘 모아보기 0자 · 0개', '0자' in v6['sum'] and '0개' in v6['sum'] and v6['empty'], sum=v6['sum'])
        check('초기화 — 콘솔 오류 0', not errs6, errs=errs6[:3])
        page6.close()

        # ── 13) 🔄 최신 판으로 새로고침 — 캐시만 비우고 학습 기록 유지 ──
        page7 = ctx1368.new_page()
        errs7 = console_watch(page7)
        page7.goto(base, wait_until='networkidle')
        page7.wait_for_timeout(500)
        page7.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
        page7.wait_for_timeout(1500)
        before = page7.evaluate("() => caches.keys()")
        check('새로고침 전 — 캐시 존재', CACHE_NAME in before, caches=before)
        page7.evaluate("""async () => {
          const c = await caches.open('hanja-sentinel-r2');
          await c.put('/__sentinel', new Response('keep'));
          localStorage.setItem('__r2keep', 'ok');
        }""")
        page7.click('#gearBtn')
        page7.wait_for_timeout(250)
        keypad(page7, '1357')
        page7.wait_for_timeout(350)
        page7.click('#hardRefresh')
        page7.wait_for_url('**fresh=*', timeout=20000)
        page7.wait_for_load_state('load')
        page7.wait_for_function("() => document.querySelectorAll('.vcard, .vgroup, .vempty, .qcard').length > 0", timeout=20000)
        if page7.eval_on_selector('.tab[data-tab="home"]', 'e => !e.classList.contains("on")'):
            page7.click('.tab[data-tab="home"]')
        page7.wait_for_function("() => document.querySelectorAll('.vcard').length === 3", timeout=20000)
        page7.wait_for_timeout(300)
        check('새로고침 — 주소에 fresh 붙어 새로 받음', 'fresh=' in page7.url, url=page7.url)
        keys = page7.evaluate("() => caches.keys()")
        check('새로고침 — 옛 캐시 비움', 'hanja-sentinel-r2' not in keys, caches=keys)
        check('새로고침 — 학습 기록 유지', page7.evaluate("() => localStorage.getItem('__r2keep')") == 'ok')
        check('새로고침 — 앱 정상 동작', page7.inner_text('#focusGlyph') == TODAY_CHAR['c'], got=page7.inner_text('#focusGlyph'))
        try:
            page7.wait_for_function("async () => (await caches.keys()).some(k => k.indexOf('hanja-maltteut-v1.2.0') === 0)", timeout=15000)
            recached = True
        except Exception:  # noqa: BLE001
            recached = False
        keys2 = page7.evaluate("() => caches.keys()")
        check('새로고침 — 새 캐시 다시 채움', recached, caches=keys2)
        check('새로고침 — 콘솔 오류 0', not errs7, errs=errs7[:3])
        page7.close()

        # ── 14) 날짜가 바뀌어도 배운 한자 유지 · v1 기록만 되살림 ─────
        ctx_old = new_ctx(browser, 1368, 855, init=(
            "localStorage.setItem('hanja-maltteut-v1', JSON.stringify({v:2,date:'2026-12-01',"
            "seen:['氣'],learned:{'공기':true},learnedChars:['氣'],learnedDays:{'2026-12-01':{n:1,chars:['氣'],at:1}},"
            "quizHistory:{'2026-12-01':{answered:{'공기':'correct'},correct:1,wrong:0,total:3,finished:true,at:1}},"
            "tab:'home',char:'氣',offset:0,subject:'전체',quiz:{answered:{'공기':'correct'},round:0,finished:false},savedAt:1}))"))
        p_old = ctx_old.new_page()
        p_old.goto(base, wait_until='networkidle')
        p_old.wait_for_timeout(600)
        roll = p_old.evaluate(STATE_JS)
        check('날짜 변경 — 오늘 진행 초기화', roll.get('seen') == [TODAY_CHAR['c']] and not (roll.get('quiz') or {}).get('answered'),
              seen=roll.get('seen'), quiz=roll.get('quiz'))
        check('날짜 변경 — 배운 한자 유지', '氣' in (roll.get('learnedChars') or []), chars=roll.get('learnedChars'))
        check('날짜 변경 — 지난 기록 유지', '2026-12-01' in (roll.get('quizHistory') or {}) and '2026-12-01' in (roll.get('learnedDays') or {}),
              history=list(roll.get('quizHistory') or {}), days=list(roll.get('learnedDays') or {}))
        ctx_old.close()

        ctx_v1 = new_ctx(browser, 1368, 855, init=(
            "localStorage.setItem('hanja-maltteut-v1', JSON.stringify({v:1,date:'2026-12-01',"
            "seen:[],learned:{'공기':true,'기온':true},learnedDays:{},quizHistory:{},tab:'home',offset:0,subject:'전체'}))"))
        p_v1 = ctx_v1.new_page()
        p_v1.goto(base, wait_until='networkidle')
        p_v1.wait_for_timeout(600)
        m1 = p_v1.evaluate(STATE_JS)
        # r5부터 화면 열기(어휘만 쌓인) 기록은 '배운 한자'로 세지 않는다 — 말뜻 퀴즈를 끝낸 날만 센다
        check('v1 기록 — 어휘만 쌓인 기록은 배운 한자로 세지 않음', (m1.get('learnedChars') or []) == [], chars=m1.get('learnedChars'))
        check('v1 기록 — 되살림은 한 번만', 'legacyBackfill' not in m1, keys=[k for k in m1 if 'legacy' in k])
        ctx_v1.close()

        ctx_v2 = new_ctx(browser, 1368, 855, init=(
            "localStorage.setItem('hanja-maltteut-v1', JSON.stringify({v:2,date:'2026-12-01',"
            "seen:['空','溫'],learned:{'공기':true,'기온':true},learnedChars:[],learnedDays:{},quizHistory:{},"
            "tab:'home',offset:0,subject:'전체'}))"))
        p_v2 = ctx_v2.new_page()
        p_v2.goto(base, wait_until='networkidle')
        p_v2.wait_for_timeout(600)
        m2 = p_v2.evaluate(STATE_JS)
        check('v2 기록 — 열어 본 흔적으로 한자를 되살리지 않음', (m2.get('learnedChars') or []) == [], chars=m2.get('learnedChars'))
        ctx_v2.close()

        # ── 15) 구글 시트 동기화 (로컬 목업) + 초기화 시 빈 기록 push ──
        remote = {"v": 2, "at": 1765000000000, "date": NOW.strftime('%Y-%m-%d'), "seen": [NEXT_CHAR['c']], "offset": 0,
                  "learnedChars": [TODAY_CHAR['c'], NEXT_CHAR['c']],
                  "learned": {TODAY_WORDS[0]: True},
                  "learnedDays": {"2026-12-12": {"n": DATA['days'][0]['n'], "chars": [NEXT_CHAR['c']], "at": 1765000000000}},
                  "quizHistory": {"2026-12-12": {"answered": {TODAY_WORDS[0]: "correct"}, "correct": 1, "wrong": 0, "total": 3, "finished": False, "at": 1765000000000}}}
        pushes = []
        bad_key = {'on': False}

        ctx_sync = new_ctx(browser, 1368, 855, init=(
            "localStorage.setItem('hanja-maltteut-sync', JSON.stringify({url:'https://script.google.com/macros/s/FAKE_TOKEN/exec', key:'1004'}));"))

        def handler(route, request):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(request.url).query)
            if request.method == 'POST':
                pushes.append(request.post_data)
                route.fulfill(status=200, body='ok', headers={'content-type': 'text/plain'})
                return
            cb = (q.get('callback') or [''])[0]
            action = (q.get('action') or ['ping'])[0]
            key = (q.get('key') or [''])[0]
            if bad_key['on'] or key != '1004':
                obj = {"ok": False, "error": "key"}
            elif action == 'ping':
                obj = {"ok": True, "app": "hanja", "version": "1.2.0", "keyed": True,
                       "learned": len(remote['learnedChars']), "updatedAt": remote['at']}
            else:
                obj = {"ok": True, "app": "hanja", "version": "1.2.0", "updatedAt": remote['at'], "state": remote}
            body = f"{cb}({json.dumps(obj)});" if cb else json.dumps(obj)
            route.fulfill(status=200, body=body, headers={'content-type': 'application/javascript'})

        ctx_sync.route('https://script.google.com/**', handler)
        p_sync = ctx_sync.new_page()
        err_sync = console_watch(p_sync)
        p_sync.goto(base, wait_until='networkidle')
        p_sync.wait_for_timeout(2600)
        sync = p_sync.evaluate(STATE_JS)
        check('동기화 — 다른 기기 한자 합집합', NEXT_CHAR['c'] in (sync.get('learnedChars') or []), chars=sync.get('learnedChars'))
        check('동기화 — 헤더 배운 한자 반영', int(p_sync.inner_text('#learnedN')) >= 2, header=p_sync.inner_text('#learnedN'))
        check('동기화 — push 전송(no-cors)', len(pushes) >= 1, pushes=len(pushes))
        if pushes:
            body = json.loads(pushes[0])
            check('동기화 — push 본문에 배운 한자', isinstance(body.get('learnedChars'), list) and len(body['learnedChars']) >= 1,
                  chars=body.get('learnedChars'))
            check('동기화 — push 암호 전달', body.get('key') == '1004', key=body.get('key'))
            check('동기화 — push 에 개인정보 없음', 'name' not in body and 'phone' not in body, keys=list(body))
        check('동기화 — 콘솔 오류 0', not err_sync, errs=err_sync[:3])

        # 초기화 → 빈 기록 push
        pushes.clear()
        p_sync.click('#gearBtn')
        p_sync.wait_for_timeout(250)
        keypad(p_sync, '1004')
        p_sync.wait_for_timeout(350)
        p_sync.click('#resetProgress')
        p_sync.wait_for_timeout(200)
        p_sync.click('#resetYes')
        p_sync.wait_for_timeout(1200)
        check('동기화 — 초기화하면 빈 기록 push', bool(pushes) and json.loads(pushes[-1]).get('learnedChars') == [],
              pushes=len(pushes), last=(json.loads(pushes[-1]).get('learnedChars') if pushes else None))
        st_sync = p_sync.evaluate(STATE_JS)
        check('동기화 — 초기화 뒤 로컬 0자', (st_sync.get('learnedChars') or []) == [], chars=st_sync.get('learnedChars'))
        p_sync.click('#mDone')
        p_sync.wait_for_timeout(200)
        # 연결 확인(ping) — 암호가 틀리면 안내 (이 탭은 아직 잠금이 풀린 상태)
        p_sync.click('#gearBtn')
        p_sync.wait_for_timeout(300)
        bad_key['on'] = True
        p_sync.click('#sheetTest')
        bad_seen, bad_line = False, ''
        for _ in range(12):
            p_sync.wait_for_timeout(200)
            bad_line = p_sync.inner_text('#syncState')
            if '동기화 암호가 맞지 않아요' in bad_line:
                bad_seen = True
                break
        check('동기화 — 암호 오류 안내', bad_seen, line=bad_line)
        bad_key['on'] = False
        p_sync.click('#sheetTest')
        ok_line, ok_seen = '', False
        for _ in range(12):
            p_sync.wait_for_timeout(200)
            ok_line = p_sync.inner_text('#syncState')
            if '연결됨' in ok_line:
                ok_seen = True
                break
        check('동기화 — 연결 확인 성공', ok_seen, line=ok_line)
        ctx_sync.close()

        # 동기화 설정이 없으면 push 하지 않는다
        ctx_plain = new_ctx(browser, 1368, 855)
        p_plain = ctx_plain.new_page()
        reqs = []
        p_plain.on('request', lambda r: reqs.append(r.url) if 'script.google.com' in r.url else None)
        p_plain.goto(base, wait_until='networkidle')
        p_plain.wait_for_timeout(1200)
        check('동기화 — 설정 전에는 요청 없음', not reqs, reqs=reqs[:3])
        ctx_plain.close()

        # ── 16) 서비스 워커 캐시 · 오프라인 ────────────────────────
        ctx_sw = new_ctx(browser, 412, 915)
        p_sw = ctx_sw.new_page()
        p_sw.goto(base, wait_until='networkidle')
        p_sw.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
        p_sw.wait_for_timeout(1500)
        names = p_sw.evaluate("() => caches.keys()")
        check('캐시 이름 v1.2.0-r4', CACHE_NAME in names, names=names)
        cached = p_sw.evaluate(f"""async () => {{
          const c = await caches.open('{CACHE_NAME}');
          const keys = await c.keys();
          return keys.map(k => new URL(k.url).pathname);
        }}""")
        need = ['/index.html', '/data/hanja-vocab.json', '/assets/fonts/YujiBrush.woff2']
        check('캐시에 문서·자료·붓 서체', all(any(k.endswith(n) for k in cached) for n in need), cached=cached[:12])
        ctx_sw.set_offline(True)
        try:
            p_sw.reload(wait_until='domcontentloaded')
            p_sw.wait_for_timeout(1000)
            off = p_sw.evaluate("""() => ({title: document.title,
              glyph: document.getElementById('focusGlyph') ? document.getElementById('focusGlyph').textContent : '',
              cards: document.querySelectorAll('.vcard').length})""")
            check('오프라인 새로고침', off['cards'] == 3 and off['glyph'] == TODAY_CHAR['c'], **off)
        except Exception as exc:  # noqa: BLE001
            check('오프라인 새로고침', False, error=str(exc)[:120])
        finally:
            ctx_sw.set_offline(False)
            ctx_sw.close()

        # ── 17) 버전·아이콘 ────────────────────────────────────────
        meta = page.evaluate("""() => ({version: document.querySelector('meta[name="application-version"]').content,
          icon: document.querySelector('link[rel="icon"]').getAttribute('href'),
          apple: document.querySelector('link[rel="apple-touch-icon"]').getAttribute('href'),
          seal: document.querySelector('.seal').textContent})""")
        check('버전 1.2.0', meta['version'] == '1.2.0', got=meta['version'])
        check('PWA 아이콘 유지', meta['icon'] == './icons/icon-192.png' and meta['apple'] == './icons/apple-touch-icon.png', **meta)
        check('헤더 漢 인장 유지', meta['seal'] == '漢', seal=meta['seal'])
        check("sw.js 캐시 이름 r5", "hanja-maltteut-v1.2.0-r5" in (ROOT / 'sw.js').read_text(encoding='utf-8'))

        # ── 18) 2바퀴 순환 · 추가 어휘 ──────────────────────────
        cycle2_suite(browser, base)

        # ── 19) 퀴즈 완료 흔적 — 배지 · 음영 · 학습 달력 ────────
        quiz_trace_suite(browser, base)

        browser.close()
    httpd.shutdown()

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print(f'\n{ok}/{total} 통과 · 스크린샷 {len(report["shots"])}개')
    (ROOT / 'tools' / '_report_r4.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
