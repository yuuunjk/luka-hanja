#!/usr/bin/env python3
"""하늘천 따지 v1.1.0 (r3) 로컬 검증.

1368×855 · 800×1280 · 412×915 세 뷰포트에서
- 콘솔/페이지 오류 0, 가로 넘침 0, overflow:hidden 잘림 0, 글자 겹침 0
- 이름·부제(하루 1자)·알약(오늘 N / 1자)·매니페스트 이름
- 도령 캐릭터가 복건(도령 모자)인지 — 심볼에 모자 띠(#3E5482)·금 매듭이 있고 댕기(정수리 매듭)가 없음
- 오늘의 한자 1자 + 어휘 3개 → 도령 안내 줄 → 내일 한자 미리보기 → 오늘로
- 말뜻 퀴즈 3문제(한자 조합 → 뜻), 정답/오답 해설·예문·비교표, 결과(3문제) → 다시 풀기
- 과목 필터: 그 과목 어휘만 남기고 퀴즈 문제 수도 줄어듦
- 어휘 모아보기: 배운 한자/어휘만 누적, 0개일 때 안내+버튼, 검색
- 날짜가 바뀌면 오늘 진행만 초기화되고 배운 한자(learnedChars)는 남음
- 서비스 워커 캐시 hanja-maltteut-v1.1.0-r3 + 오프라인 새로고침
- 말뜻 퀴즈 위 정렬: 사이드바·문제 컬럼 상단 라인 일치, 해설이 열려도 위가 밀리지 않음

스크린샷: downloads/hanja_v110r3_home_1368.png, hanja_v110r3_quiz_1368.png,
        hanja_v110r3_quiz_answered_1368.png, hanja_v110r3_quiz_412.png,
        hanja_v110r3_vocab_1368.png, hanja_v110r3_home_412.png 외
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
KEY = 'hanja-maltteut-v1'
EPOCH = datetime(2026, 12, 13, tzinfo=timezone(timedelta(hours=9)))
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
BY_WORD = {}
MEANINGS = set()
HANJA = {}
for h in DATA['hanja']:
    HANJA[h['c']] = h
    for w in h['words']:
        BY_WORD[w['w']] = w
        MEANINGS.add(w['m'])


def day_index(dt):
    t = datetime(dt.year, dt.month, dt.day, tzinfo=timezone(timedelta(hours=9)))
    return round((t - EPOCH).days) % len(DATA['days'])


TODAY = DATA['days'][day_index(datetime.now(timezone(timedelta(hours=9))))]
TODAY_CHAR = HANJA[TODAY['hanja'][0]]
NEXT = DATA['days'][(day_index(datetime.now(timezone(timedelta(hours=9)))) + 1) % len(DATA['days'])]
NEXT_CHAR = HANJA[NEXT['hanja'][0]]

VIEWPORTS = [('1368', 1368, 855), ('800', 800, 1280), ('412', 412, 915)]
report = {'checks': [], 'errors': [], 'layout': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))
    return ok


def shot(page, name):
    p = OUT / name
    page.screenshot(path=str(p))
    report['shots'].append(name)
    return p


def serve():
    class Server(socketserver.TCPServer):
        allow_reuse_address = True
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def watch(page, tag):
    page.on('console', lambda m: report['errors'].append({'vp': tag, 'type': 'console:' + m.type, 'text': m.text})
            if m.type == 'error' else None)
    page.on('pageerror', lambda e: report['errors'].append({'vp': tag, 'type': 'pageerror', 'text': str(e)}))


AUDIT = """() => {
  const vw = window.innerWidth, de = document.documentElement;
  const over = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (getComputedStyle(el).position === 'fixed') return;
    if (r.right > vw + 1 || r.left < -1) over.push({tag: el.tagName, cls: String(el.className).slice(0, 50),
      l: Math.round(r.left), r: Math.round(r.right)});
  });
  const cut = [];
  document.querySelectorAll('.view, .home-main, .q-main, .vbody, .rail, .q-rail').forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.overflow === 'hidden' || cs.overflowY === 'hidden') {
      if (el.scrollHeight > el.clientHeight + 1) cut.push({cls: String(el.className).slice(0, 40),
        sh: el.scrollHeight, ch: el.clientHeight});
    }
  });
  const leaves = [...document.querySelectorAll('.appbar *, .view *')].filter(el => {
    if (!el.textContent.trim()) return false;
    if (el.children.length) return false;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || cs.opacity === '0') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  });
  const overlaps = [];
  for (let i = 0; i < leaves.length; i++) {
    const a = leaves[i].getBoundingClientRect();
    for (let j = i + 1; j < leaves.length; j++) {
      const b = leaves[j].getBoundingClientRect();
      if (leaves[i].contains(leaves[j]) || leaves[j].contains(leaves[i])) continue;
      const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
      const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (ox > 2 && oy > 2) overlaps.push([leaves[i].textContent.trim().slice(0, 12), leaves[j].textContent.trim().slice(0, 12)]);
    }
  }
  return {scrollW: de.scrollWidth, clientW: de.clientWidth, over: over.slice(0, 8), cut, overlaps: overlaps.slice(0, 5)};
}"""


def audit(page, tag):
    data = page.evaluate(AUDIT)
    data['vp'] = tag
    report['layout'].append(data)
    ok = data['scrollW'] <= data['clientW'] and not data['over'] and not data['cut'] and not data['overlaps']
    check(f'{tag}: 배치(가로넘침·잘림·겹침 0)', ok,
          over=data['over'], cut=data['cut'], overlaps=data['overlaps'])
    return data


def open_app(ctx, port, tag):
    page = ctx.new_page()
    watch(page, tag)
    page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
    page.evaluate('document.fonts.ready')
    page.wait_for_selector('.focus .glyph', timeout=10000)
    page.wait_for_timeout(250)
    return page


def answer_feedback(page):
    return page.evaluate("""() => {
      const fb = document.querySelector('#qmain .feedback');
      if (!fb) return null;
      const t = fb.querySelector('.fb-top b').textContent.trim();
      const eq = fb.querySelector('.eq').textContent.trim();
      const parts = eq.split('=');
      return {correct: t.indexOf('맞았') >= 0, title: t, eq: eq,
              word: parts.length > 1 ? parts[parts.length - 1].trim() : ''};
    }""")


def option_texts(page):
    return [t.strip() for t in page.locator('#qmain .options .opt .om').all_inner_texts()]


def quiz_top(page):
    """퀴즈 화면 위쪽 기준선 — 사이드바·문제 컬럼·'1번째 문제' 라벨의 top."""
    return page.evaluate("""() => {
      const t = (s) => { const e = document.querySelector(s); if (!e) return null;
        const b = e.getBoundingClientRect(); return b.width || b.height ? Math.round(b.top) : null; };
      const rail = document.querySelector('.q-rail');
      const vis = !!rail && rail.getBoundingClientRect().width > 0;
      return {rail: vis ? t('.q-rail') : null, prog: vis ? t('#qprog') : null,
              main: t('#qmain'), head: t('.q-head'), card: t('.qcard')};
    }""")


def pick(page, idx):
    page.locator('#qmain .options .opt').nth(idx).click()
    page.wait_for_timeout(160)
    return answer_feedback(page)


def solve_current(page):
    """지금 문제를 정답까지 푼다. 이미 고른 보기가 있으면 '다시 고르기'부터."""
    for attempt in range(4):
        if page.locator('#qmain [data-act="retry-pick"]').count():
            page.locator('#qmain [data-act="retry-pick"]').click()
            page.wait_for_timeout(150)
        info = pick(page, attempt)
        if info and info['correct']:
            return info['word'], attempt + 1
    return None, 4


def main():
    httpd = serve()
    port = httpd.server_address[1]
    OUT.mkdir(exist_ok=True)
    quiz_log = []

    with sync_playwright() as p:
        browser = p.chromium.launch()

        for name, w, h in VIEWPORTS:
            tag = name
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                                      locale='ko-KR', timezone_id='Asia/Seoul')
            page = open_app(ctx, port, tag)

            if name == '1368':
                check('이름: 문서 제목', '하늘천 따지' in page.title(), title=page.title())
                check('이름: 헤더 제목', page.inner_text('.brand h1').strip() == '하늘천 따지')
                check('부제: 하루 1자', '하루 1자' in page.inner_text('.brand .sub'), text=page.inner_text('.brand .sub'))
                check('알약: / 1자', '/ 1자' in page.inner_text('#todayPill'), text=page.inner_text('#todayPill'))
                check('알약: 오늘 1', page.inner_text('#pillN').strip() == '1')
                check('설치 버튼 없음', page.locator('#btnInstall, .install-btn').count() == 0)
                man = page.evaluate("fetch('./manifest.webmanifest').then(r => r.json())")
                check('매니페스트 이름·설명', man['name'].startswith('하늘천 따지') and '하루 1자' in man['description'],
                      desc=man['description'])
                check('테마 색', page.evaluate("document.querySelector('meta[name=theme-color]').content") == '#F7F1E3')
                check('버전 표시', page.evaluate("document.querySelector('meta[name=application-version]').content") == '1.1.0')
                sym = page.evaluate("document.getElementById('doryeong').innerHTML")
                check('도령: 복건 모자 띠', '#3E5482' in sym, sym=sym[:60])
                check('도령: 금 매듭', '#D49A2A' in sym)
                check('도령: 댕기(정수리 매듭) 없음', 'cx="32" cy="17"' not in sym)
                check('도령 캐릭터: 머리+안내 줄 2곳',
                      page.locator('.appbar .logo use, .cheer .ms use').count() == 2)

            audit(page, tag)
            shot(page, {'1368': 'hanja_v110r3_home_1368.png',
                        '412': 'hanja_v110r3_home_412.png'}.get(name, f'_r3_home_{name}.png'))

            # 오늘의 한자 — 하루 1자
            glyph = page.inner_text('.focus .glyph').strip()
            check(f'{tag}: 오늘의 한자 1자', glyph == TODAY['hanja'][0], got=glyph, want=TODAY['hanja'][0])
            cards = page.locator('.vcard').count()
            check(f'{tag}: 어휘 카드 3개', cards == 3, n=cards)
            check(f'{tag}: 어휘 카드 = 오늘 한자의 어휘',
                  [t.strip() for t in page.locator('.vcard .word').all_inner_texts()] ==
                  [w['w'] for w in TODAY_CHAR['words']])
            check(f'{tag}: 알약 1자 채워짐', page.inner_text('#pillN').strip() == '1')
            cheer = page.evaluate("document.getElementById('doneline').textContent")
            check(f'{tag}: 도령 안내 줄', '만났어요' in cheer and page.locator('.cheer .ms use').count() == 1, text=cheer[:80])
            if name != '412':
                check(f'{tag}: 레일 요약(한자·훈음)', page.inner_text('#todaySummary').find(TODAY_CHAR['hun']) >= 0)
                check(f'{tag}: 레일 진행도', page.inner_text('#railChars').strip() == f"1 / {len(DATA['hanja'])}자",
                      text=page.inner_text('#railChars'))
                check(f'{tag}: 레일 주제', TODAY['t'] in page.inner_text('#railNote'))

            # 내일 한자 미리보기 → 오늘로
            page.locator('#homeActions [data-act="nextday"]').click()
            page.wait_for_timeout(260)
            prev = page.inner_text('.focus .glyph').strip()
            check(f'{tag}: 내일 한자 미리보기', prev == NEXT['hanja'][0], got=prev, want=NEXT['hanja'][0])
            check(f'{tag}: 미리보기 문구', '미리' in page.evaluate("document.getElementById('doneline').textContent"))
            check(f'{tag}: 미리보기는 오늘 기록 유지', page.inner_text('#pillN').strip() == '1')
            if name != '412':
                check(f'{tag}: 미리보기 레일 제목', '내일의 한자' == page.inner_text('#railTitle'))
            page.locator('#homeActions [data-act="today"]').click()
            page.wait_for_timeout(240)
            check(f'{tag}: 오늘의 한자로', page.inner_text('.focus .glyph').strip() == TODAY['hanja'][0])

            # 말뜻 퀴즈 — 3문제
            page.click('[data-tab="quiz"]')
            page.wait_for_timeout(300)
            audit(page, tag + '-quiz')
            top = quiz_top(page)
            check(f'{tag}: 퀴즈 위 정렬 — 문제 컬럼 상단 여백 0', top['head'] == top['main'], **top)
            if top['rail'] is not None:
                check(f'{tag}: 퀴즈 위 정렬 — 사이드바·문제 상단 라인 일치',
                      top['rail'] == top['main'] and top['prog'] == top['head'], **top)
            if name == '412':
                shot(page, 'hanja_v110r3_quiz_412.png')
            if name == '1368':
                shot(page, 'hanja_v110r3_quiz_1368.png')
            prog_txt = page.inner_text('#qmprog' if name == '412' else '#qprog')
            check(f'{tag}: 퀴즈 3문제', '/ 3' in prog_txt, prog=prog_txt[:24])
            check(f'{tag}: 보기 4개', page.locator('#qmain .options .opt').count() == 4)
            tiles = page.locator('#qmain .qcard .qt').all_inner_texts()
            label = page.locator('#qmain .qcard').get_attribute('aria-label') or ''
            check(f'{tag}: 문제 카드 한자+훈음', len(tiles) >= 2 and label.count('(') == len(tiles), tiles=tiles)
            opts = option_texts(page)
            check(f'{tag}: 보기가 모두 뜻', all(o in MEANINGS for o in opts), opts=opts)
            check(f'{tag}: 보기 뜻 중복 없음', len(set(opts)) == 4, opts=opts)

            info = pick(page, 0)
            if not (info and info['correct']):
                check(f'{tag}: 오답 피드백', page.locator('#qmain .opt.wrong').count() == 1 and
                      page.locator('#qmain .opt.reveal').count() == 1)
                check(f'{tag}: 오답에 다시 고르기', page.locator('#qmain [data-act="retry-pick"]').count() == 1)
                check(f'{tag}: 오답 해설', '뜻이에요' in page.inner_text('#qmain .feedback .expl'))
                if name == '1368':
                    shot(page, '_r3_quiz_wrong_1368.png')
                got, _ = solve_current(page)
            else:
                got = info['word']
            check(f'{tag}: 정답 어휘', got in BY_WORD, word=got)
            top2 = quiz_top(page)
            check(f'{tag}: 해설 열려도 위 정렬 유지',
                  top2['head'] == top2['main'] == top['head'] and
                  (top2['rail'] is None or top2['rail'] == top2['main']), **top2)
            if got in BY_WORD:
                wk = BY_WORD[got]
                o = option_texts(page)
                check(f'{tag}: 정답 = 그 말의 뜻', o.index(wk['m']) >= 0 if wk['m'] in o else False, word=got)
                check(f'{tag}: 해설 예문', wk['e'] in page.inner_text('#qmain .feedback .fb-ex'))
                check(f'{tag}: 헷갈리는 말 4개', page.locator('#qmain .feedback .cmp').count() == 4)
                check(f'{tag}: 정답 표시', page.locator('#qmain .opt.on').count() == 1)
                quiz_log.append({'word': got, 'tiles': len(tiles)})
            if name == '1368':
                shot(page, 'hanja_v110r3_quiz_answered_1368.png')

            page.locator('#qmain [data-act="next"]').click()
            page.wait_for_timeout(220)
            for q in range(2, 4):
                if page.locator('#qmain .q-result').count():
                    break
                got, tries = solve_current(page)
                check(f'{tag}: {q}번 문제 정답', got is not None, word=got, tries=tries)
                page.locator('#qmain [data-act="next"]').click()
                page.wait_for_timeout(220)
            res = page.locator('#qmain .q-result')
            res_text = res.inner_text() if res.count() else ''
            check(f'{tag}: 결과 화면 3문제', res.count() == 1 and '/ 3' in res_text, text=res_text[:60])
            check(f'{tag}: 결과 3/3', page.locator('#qmain .q-result .score b').inner_text() == '3')
            audit(page, tag + '-result')
            if name == '1368':
                shot(page, '_r3_result_1368.png')
            if page.locator('[data-act="retry"]').count():
                page.locator('[data-act="retry"]').click()
                page.wait_for_timeout(260)
                check(f'{tag}: 다시 풀기', page.locator('#qmain .options .opt').count() == 4)

            # 어휘 모아보기 — 배운 것만
            page.click('[data-tab="vocab"]')
            page.wait_for_timeout(280)
            groups = page.locator('.vgroup').count()
            rows = page.locator('.vrow').count()
            check(f'{tag}: 모아보기 = 배운 한자만', groups == 1 and rows == 3, groups=groups, rows=rows)
            check(f'{tag}: 모아보기 누적 요약',
                  page.inner_text('#vsum').strip().startswith('지금까지 배운 한자 1자 · 어휘 3개'),
                  text=page.inner_text('#vsum'))
            check(f'{tag}: 미배운 한자 없음', page.locator('.vglyph, .vg-glyph').count() == 1)
            audit(page, tag + '-vocab')
            shot(page, 'hanja_v110r3_vocab_1368.png' if name == '1368' else f'_r3_vocab_{name}.png')

            # 새로고침 유지
            page.reload(wait_until='networkidle')
            page.wait_for_timeout(400)
            tab = page.evaluate("document.querySelector('.tab.on').dataset.tab")
            saved = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
            check(f'{tag}: 새로고침 후 탭 유지', tab == 'vocab', tab=tab)
            check(f'{tag}: 새로고침 후 누적 유지', saved.get('learnedChars') == [TODAY['hanja'][0]],
                  chars=saved.get('learnedChars'))
            ctx.close()

        # ── 과목 필터 (1368) ──
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = open_app(ctx, port, 'filter')
        for subj in ['국어', '과학']:
            page.click(f'#filters [data-subj="{subj}"]')
            page.wait_for_timeout(240)
            tags = [t.strip() for t in page.locator('.vcard .tag').all_inner_texts()]
            want = [w['w'] for w in TODAY_CHAR['words'] if w['s'] == subj]
            check(f'과목 필터({subj}): 카드', [t.strip() for t in page.locator('.vcard .word').all_inner_texts()] == want,
                  tags=tags, want=want)
            check(f'과목 필터({subj}): 제목', subj in page.inner_text('#secTitle'))
            page.click('[data-tab="quiz"]')
            page.wait_for_timeout(260)
            n = len(want)
            check(f'과목 필터({subj}): 퀴즈 {n}문제', page.locator('#qmain .options .opt').count() == 4 and
                  f'/ {n}' in page.inner_text('#qprog'), prog=page.inner_text('#qprog')[:24])
            audit(page, f'filter-{subj}')
            shot(page, f'_r3_filter_{subj}.png')
            page.click('[data-tab="home"]')
            page.wait_for_timeout(200)
        page.click('#filters [data-subj="전체"]')
        page.wait_for_timeout(200)

        # 필터에 없는 과목 → 안내
        page.click('#filters [data-subj="수학"]')
        page.wait_for_timeout(240)
        if not any(w['s'] == '수학' for w in TODAY_CHAR['words']):
            check('과목 필터(수학): 빈 안내', page.locator('#focus .empty').count() == 1)
            audit(page, 'filter-empty')
            shot(page, '_r3_filter_empty.png')
        page.click('#filters [data-subj="전체"]')
        page.wait_for_timeout(200)
        ctx.close()

        # ── 어휘 모아보기 0개 · 누적 이틀 ──
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = ctx.new_page()
        watch(page, 'vocab0')
        page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
        page.wait_for_selector('.focus .glyph', timeout=10000)
        # 아직 아무것도 배우지 않은 상태로 '어휘 모아보기'를 바로 연다
        page.evaluate(f"""() => {{
          localStorage.setItem('{KEY}', JSON.stringify({{
            v: 1, date: new Date().toISOString().slice(0, 10), seen: [], learned: {{}}, learnedChars: [],
            tab: 'vocab', char: null, offset: 0, subject: '전체',
            quiz: {{answered: {{}}, round: 0, finished: false}}
          }}));
        }}""")
        page.reload(wait_until='networkidle')
        page.wait_for_selector('#vgrid .vempty', timeout=10000)
        page.wait_for_timeout(200)
        check('모아보기 0개: 안내 문구',
              '차곡차곡 모여요' in page.inner_text('#vgrid'), text=page.inner_text('#vgrid')[:80])
        check('모아보기 0개: 요약', page.inner_text('#vsum').strip() == '지금까지 배운 한자 0자 · 어휘 0개',
              text=page.inner_text('#vsum'))
        btn = page.locator('#vgrid [data-act="gohome"]')
        check('모아보기 0개: 오늘의 한자 보러 가기 버튼', btn.count() == 1)
        audit(page, 'vocab-empty')
        shot(page, '_r3_vocab_empty.png')
        btn.click()
        page.wait_for_timeout(240)
        check('모아보기 0개: 버튼 → 오늘의 한자', page.evaluate("document.querySelector('.tab.on').dataset.tab") == 'home')

        # 이틀치 누적: 어제 배운 한자를 남긴 채 날짜만 바꾼다
        page.evaluate(f"""() => {{
          const s = JSON.parse(localStorage.getItem('{KEY}'));
          s.date = '2020-01-01';
          s.seen = [];
          s.learnedChars = ['氣', '空'];
          s.learned = {{'공기': true, '기온': true, '기분': true, '공간': true, '빈터': true, '공허': true}};
          localStorage.setItem('{KEY}', JSON.stringify(s));
        }}""")
        page.reload(wait_until='networkidle')
        page.wait_for_selector('.focus .glyph', timeout=10000)
        page.wait_for_function(f"() => JSON.parse(localStorage.getItem('{KEY}')).date !== '2020-01-01'", timeout=8000)
        page.wait_for_timeout(250)
        st = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
        check('날짜 변경: 오늘 진행 초기화', len(st['seen']) <= 1, seen=st['seen'])
        check('날짜 변경: 배운 한자 유지', set(st['learnedChars']) >= {'氣', '空'}, chars=st['learnedChars'][:5])
        page.click('[data-tab="vocab"]')
        page.wait_for_timeout(260)
        check('이틀 누적: 두 묶음', page.locator('.vgroup').count() == 2, n=page.locator('.vgroup').count())
        check('이틀 누적: 요약', '지금까지 배운 한자 2자' in page.inner_text('#vsum'), text=page.inner_text('#vsum'))
        audit(page, 'vocab-2days')
        shot(page, '_r3_vocab_2days.png')

        # 어휘 검색
        page.fill('#vsearch', '공기')
        page.wait_for_timeout(300)
        check('어휘 검색', 1 <= page.locator('.vrow').count() <= 4 and '찾은 어휘' in page.inner_text('#vsum'),
              rows=page.locator('.vrow').count())
        page.fill('#vsearch', '없는낱말')
        page.wait_for_timeout(300)
        check('어휘 검색: 결과 없음', page.locator('#vgrid .vempty').count() == 1)
        page.fill('#vsearch', '')
        page.wait_for_timeout(240)

        # 서비스 워커 + 오프라인 (오프라인 새로고침은 '오늘의 한자'에서 확인)
        page.click('[data-tab="home"]')
        page.wait_for_timeout(240)
        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        page.wait_for_timeout(800)
        caches = page.evaluate("caches.keys()")
        check('서비스 워커 캐시 r3', any('hanja-maltteut-v1.1.0-r3' in c for c in caches), caches=caches)
        ctx.set_offline(True)
        page.reload(wait_until='domcontentloaded')
        try:
            page.wait_for_selector('.focus .glyph', timeout=10000)
            offline_ok = True
        except Exception:
            offline_ok = False
        check('오프라인 새로고침', offline_ok)
        ctx.set_offline(False)
        ctx.close()
        browser.close()

    httpd.shutdown()
    failed = [c for c in report['checks'] if not c['ok']]
    bad_layout = [l for l in report['layout']
                  if l['scrollW'] > l['clientW'] or l['over'] or l['cut'] or l['overlaps']]
    print(json.dumps({'failed': failed, 'layout': bad_layout, 'errors': report['errors'], 'shots': report['shots']},
                     ensure_ascii=False, indent=1))
    print(f"\n검사 {len(report['checks'])}건 · 실패 {len(failed)}건 · 배치문제 {len(bad_layout)}건 · 오류 {len(report['errors'])}건")
    print(f"스크린샷 {len(report['shots'])}장")
    if failed or bad_layout or report['errors']:
        sys.exit(1)


if __name__ == '__main__':
    main()
