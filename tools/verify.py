#!/usr/bin/env python3
"""하늘천 따지 v1.1.0 로컬 검증.

1368×855 · 800×1280 · 412×915 세 뷰포트에서
- 콘솔/페이지 오류 0, 가로 넘침 0, overflow:hidden 잘림 0, 글자 겹침 0
- 이름·부제·설치 버튼 제거·매니페스트 이름
- 오늘의 3자 순회 → 도령 안내 → 다음 3자 미리보기 → 오늘로
- 말뜻 퀴즈: 한자 조합 카드(+훈음), 보기 4개가 모두 '뜻'인지, 정답/오답 해설·예문·비교표,
  5문제 → 결과(틀린 어휘 표시) → 다시 풀기
- 어휘 모아보기·검색·과목 필터·익힌 어휘만
- 새로고침 유지, 날짜가 바뀌면 오늘 진행만 초기화
- 서비스 워커 캐시(v1.1.0) + 오프라인 새로고침
- 3~4글자 한자 조합 문제 카드(11일차로 시계를 옮겨 확인)

스크린샷: downloads/hanja_v110_home_1368.png, hanja_v110_quiz_1368.png, hanja_v110_home_412.png 외
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
KEY = 'hanja-maltteut-v1'
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
BY_WORD = {}
MEANINGS = set()
HANJA = {}
for h in DATA['hanja']:
    HANJA[h['c']] = h
    for w in h['words']:
        BY_WORD[w['w']] = w
        MEANINGS.add(w['m'])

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
  // 글자 겹침: 잎 노드 사각형 교차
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


def open_app(ctx, port, tag, wait_char=True):
    page = ctx.new_page()
    watch(page, tag)
    page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
    page.evaluate('document.fonts.ready')
    page.wait_for_selector('.focus .glyph', timeout=10000)
    page.wait_for_timeout(250)
    return page


def answer_feedback(page):
    """지금 고른 보기의 피드백을 읽어 {correct, word, chosen} 로 돌려준다."""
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


def pick(page, idx):
    page.locator('#qmain .options .opt').nth(idx).click()
    page.wait_for_timeout(160)
    return answer_feedback(page)


def solve_current(page):
    """현재 문제를 정답까지 풀고 (word, 시도 횟수) 를 돌려준다."""
    for attempt in range(4):
        info = pick(page, attempt)
        if info and info['correct']:
            return info['word'], attempt + 1
        if page.locator('#qmain [data-act="retry-pick"]').count():
            page.locator('#qmain [data-act="retry-pick"]').click()
            page.wait_for_timeout(140)
    return None, 4


def check_question_card(page, tag, idx):
    tiles = page.locator('#qmain .qcard .qt').all_inner_texts()
    label = page.locator('#qmain .qcard').get_attribute('aria-label') or ''
    check(f'{tag}: {idx}번 문제 카드에 한자+훈음', len(tiles) >= 2 and label.count('(') == len(tiles),
          tiles=tiles, label=label)
    return tiles, label


def main():
    httpd = serve()
    port = httpd.server_address[1]
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        quiz_log = []

        for name, w, h in VIEWPORTS:
            tag = name
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                                      locale='ko-KR', timezone_id='Asia/Seoul')
            page = open_app(ctx, port, tag)

            # 이름·부제·설치 버튼
            if name == '1368':
                check('이름: 문서 제목', '하늘천 따지' in page.title(), title=page.title())
                check('이름: 헤더 제목', page.inner_text('.brand h1').strip() == '하늘천 따지',
                      text=page.inner_text('.brand h1'))
                check('이름: 부제', '하루 3자' in page.inner_text('.brand .sub'), text=page.inner_text('.brand .sub'))
                check('설치 버튼 제거', page.locator('#btnInstall, .install-btn').count() == 0)
                check('도령 캐릭터 2곳', page.locator('.appbar .logo use, .cheer .ms use').count() == 2,
                      n=page.locator('use').count())
                man = page.evaluate("fetch('./manifest.webmanifest').then(r => r.json())")
                check('매니페스트 이름', man['name'].startswith('하늘천 따지') and man['short_name'] == '하늘천 따지',
                      mname=man['name'], short=man['short_name'])
                check('매니페스트 orientation 없음', 'orientation' not in man)
                check('테마 색', page.evaluate("document.querySelector('meta[name=theme-color]').content") == '#F7F1E3')
                check('버전 표시', page.evaluate("document.querySelector('meta[name=application-version]').content") == '1.1.0')

            audit(page, tag)
            if name == '1368':
                shot(page, 'hanja_v110_home_1368.png')
            elif name == '412':
                shot(page, 'hanja_v110_home_412.png')
            else:
                shot(page, f'_v110_home_{name}.png')

            # 3자 순회
            seen_chars = [page.inner_text('.focus .glyph')]
            for i in range(2):
                page.locator('#homeActions [data-act="next"]').click()
                page.wait_for_timeout(200)
                seen_chars.append(page.inner_text('.focus .glyph'))
            check(f'{tag}: 3자 순회', len(set(seen_chars)) == 3, chars=seen_chars)
            cheer = page.evaluate("document.getElementById('doneline').textContent")
            check(f'{tag}: 완료 안내(도령)', '다 봤어요' in cheer and page.locator('.cheer .ms use').count() == 1,
                  text=cheer[:70])
            check(f'{tag}: 오늘 진행 3/3', page.inner_text('#pillN') == '3' and page.inner_text('#railWords').startswith('9 / 9'),
                  words=page.inner_text('#railWords'))

            # 다음 3자 미리보기 (좁은 화면은 도령 카드가 숨겨져 아래 버튼으로)
            link = page.locator('#doneline [data-act="nextset"]')
            if link.count() and link.first.is_visible():
                link.first.click()
            else:
                page.locator('#homeActions [data-act="nextset"]').click()
            page.wait_for_timeout(240)
            preview_char = page.inner_text('.focus .glyph')
            check(f'{tag}: 다음 3자 미리보기', preview_char not in seen_chars and
                  '미리' in page.evaluate("document.getElementById('doneline').textContent"),
                  char=preview_char)
            check(f'{tag}: 미리보기는 오늘 기록 유지', page.inner_text('#pillN') == '3')
            back = page.locator('#doneline [data-act="today"]')
            if back.count() and back.first.is_visible():
                back.first.click()
            else:
                page.locator('#homeActions [data-act="today"]').click()
            page.wait_for_timeout(220)
            check(f'{tag}: 오늘로 돌아오기', page.inner_text('.focus .glyph') in seen_chars)

            # 말뜻 퀴즈
            page.click('[data-tab="quiz"]')
            page.wait_for_timeout(300)
            audit(page, tag + '-quiz')
            check(f'{tag}: 문맥 빈칸 없음', page.locator('#qmain .blank, #qmain .txt').count() == 0)
            check(f'{tag}: 보기 4개', page.locator('#qmain .options .opt').count() == 4)
            tiles, label = check_question_card(page, tag, 1)
            check(f'{tag}: 문제 문구', '만나' in label and '뜻' in label, label=label)
            opts = option_texts(page)
            check(f'{tag}: 보기가 모두 뜻', all(o in MEANINGS for o in opts), opts=opts)
            check(f'{tag}: 보기 뜻 중복 없음', len(set(opts)) == 4, opts=opts)

            # 1번: 첫 보기부터 차례로 정답까지 (오답이면 오답 화면도 확인)
            info = pick(page, 0)
            if not (info and info['correct']):
                check(f'{tag}: 오답 피드백', page.locator('#qmain .opt.wrong').count() == 1 and
                      page.locator('#qmain .opt.reveal').count() == 1, eq=info['eq'] if info else None)
                check(f'{tag}: 오답에 다시 고르기', page.locator('#qmain [data-act="retry-pick"]').count() == 1)
                check(f'{tag}: 오답 해설에 고른 말 뜻', '뜻이에요' in page.inner_text('#qmain .feedback .expl'),
                      text=page.inner_text('#qmain .feedback .expl')[:80])
                shot(page, f'_v110_quiz_wrong_{name}.png')
                page.locator('#qmain [data-act="retry-pick"]').click()
                page.wait_for_timeout(150)
                info = pick(page, 1)
                attempt = 1
                while not (info and info['correct']) and attempt < 4:
                    page.locator('#qmain [data-act="retry-pick"]').click()
                    page.wait_for_timeout(140)
                    attempt += 1
                    info = pick(page, attempt)
            word = info['word'] if info else ''
            check(f'{tag}: 정답 어휘 확인', word in BY_WORD, word=word)
            correct_idx = -1
            if word in BY_WORD:
                w = BY_WORD[word]
                opts = option_texts(page)
                correct_idx = opts.index(w['m']) if w['m'] in opts else -1
                check(f'{tag}: 정답 보기 = 그 말의 뜻', correct_idx >= 0, word=word, meaning=w['m'], opts=opts)
                check(f'{tag}: 카드 한자 = 어휘 한자', ''.join(t.split('\n')[0].strip() for t in tiles) == w['h'],
                      tiles=tiles, h=w['h'])
                check(f'{tag}: 해설 예문', w['e'] in page.inner_text('#qmain .feedback .fb-ex'))
                check(f'{tag}: 헷갈리는 말 4개', page.locator('#qmain .feedback .cmp').count() == 4)
                check(f'{tag}: 정답 표시', page.locator('#qmain .opt.on').count() == 1)
                check(f'{tag}: 다음 문제 버튼', page.locator('#qmain [data-act="next"]').count() == 1)
                quiz_log.append({'word': word, 'correct_idx': correct_idx})
            shot(page, f'_v110_quiz_right_{name}.png')
            if name == '1368':
                shot(page, 'hanja_v110_quiz_1368.png')

            page.locator('#qmain [data-act="next"]').click()
            page.wait_for_timeout(220)

            for q in range(2, 6):
                if page.locator('#qmain .q-result').count():
                    break
                got, tries = solve_current(page)
                check(f'{tag}: {q}번 문제 정답', got is not None, word=got, tries=tries)
                if got in BY_WORD:
                    o = option_texts(page)
                    quiz_log.append({'word': got, 'correct_idx': o.index(BY_WORD[got]['m']) if BY_WORD[got]['m'] in o else -1})
                if q == 2:
                    shot(page, f'_v110_quiz_q2_{name}.png')
                page.locator('#qmain [data-act="next"]').click()
                page.wait_for_timeout(220)

            res = page.locator('#qmain .q-result')
            res_text = res.inner_text() if res.count() else ''
            check(f'{tag}: 퀴즈 결과 화면', res.count() == 1 and '5문제' in res_text, text=res_text[:60])
            check(f'{tag}: 결과 5/5', page.locator('#qmain .q-result .score b').inner_text() == '5' and
                  page.locator('#qmain .q-result .miss .mp').count() == 0,
                  score=page.locator('#qmain .q-result .score b').inner_text())
            audit(page, tag + '-result')
            shot(page, f'_v110_result_{name}.png')
            if page.locator('[data-act="retry"]').count():
                page.locator('[data-act="retry"]').click()
                page.wait_for_timeout(260)
                check(f'{tag}: 다시 풀기', page.locator('#qmain .options .opt').count() == 4)

            # 어휘 모아보기
            page.click('[data-tab="vocab"]')
            page.wait_for_timeout(300)
            groups = page.locator('.vgroup').count()
            check(f'{tag}: 어휘 모아보기 66묶음·198개', groups == 66 and '198' in page.inner_text('#vsum'),
                  groups=groups, sum=page.inner_text('#vsum'))
            audit(page, tag + '-vocab')
            if name == '412':
                shot(page, '_v110_vocab_412.png')
            else:
                shot(page, f'_v110_vocab_{name}.png')

            # 새로고침 유지
            page.reload(wait_until='networkidle')
            page.wait_for_timeout(400)
            tab = page.evaluate("document.querySelector('.tab.on').dataset.tab")
            saved = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
            page.click('[data-tab="home"]')
            page.wait_for_timeout(240)
            char_now = page.inner_text('.focus .glyph')
            check(f'{tag}: 새로고침 후 탭 유지', tab == 'vocab', tab=tab)
            check(f'{tag}: 새로고침 후 진행 유지', char_now in seen_chars and len(saved['seen']) == 3,
                  char=char_now, seen=saved.get('seen'))
            ctx.close()

        # ── 추가 기능 (1368) ──
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = open_app(ctx, port, '1368b')

        page.click('#filters [data-subj="수학"]')
        page.wait_for_timeout(220)
        tags = page.locator('.vcard .tag').all_inner_texts()
        check('과목 필터: 수학', len(tags) > 0 and all(t == '수학' for t in tags), tags=tags)
        check('과목 필터: 제목', '수학' in page.inner_text('#secTitle'))
        shot(page, '_v110_filter_math.png')
        page.click('#filters [data-subj="전체"]')

        page.click('[data-tab="vocab"]')
        page.wait_for_timeout(220)
        page.click('#vOnly')
        page.wait_for_timeout(280)
        rows_only = page.locator('.vrow').count()
        check('익힌 어휘만 보기', 0 < rows_only < 198 and '익힌 어휘' in page.inner_text('#vsum'), rows=rows_only)
        page.click('#vOnly')
        page.wait_for_timeout(220)

        page.fill('#vsearch', '공기')
        page.wait_for_timeout(320)
        rows = page.locator('.vrow').count()
        check('어휘 검색', 0 < rows <= 4 and '공기' in page.inner_text('#vgrid'), rows=rows)
        page.fill('#vsearch', '없는낱말')
        page.wait_for_timeout(320)
        check('어휘 검색: 결과 없음', page.locator('.vempty').count() == 1)
        page.fill('#vsearch', '')
        page.wait_for_timeout(250)

        # 날짜가 바뀌면 오늘 진행만 초기화
        page.evaluate(f"""() => {{
          const s = JSON.parse(localStorage.getItem('{KEY}'));
          s.date = '2020-01-01'; s.seen = ['氣', '空', '溫']; s.learned['공기'] = true;
          localStorage.setItem('{KEY}', JSON.stringify(s));
        }}""")
        page.reload(wait_until='networkidle')
        page.wait_for_selector('.appbar .logo', timeout=10000)
        page.click('[data-tab="home"]')
        page.wait_for_selector('.focus .glyph', timeout=8000)
        page.wait_for_function(f"() => JSON.parse(localStorage.getItem('{KEY}')).date !== '2020-01-01'", timeout=8000)
        page.wait_for_timeout(250)
        st = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
        check('날짜 변경: 오늘 진행 초기화', len(st['seen']) <= 1, seen=st['seen'])
        check('날짜 변경: 누적 익힘 유지', st['learned'].get('공기') is True, learned=len(st['learned']))

        # 서비스 워커 + 오프라인
        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        page.wait_for_timeout(700)
        caches = page.evaluate("caches.keys()")
        check('서비스 워커 캐시 v1.1.0', any('v1.1.0' in c for c in caches), caches=caches)
        ctx.set_offline(True)
        page.reload(wait_until='domcontentloaded')
        try:
            page.wait_for_selector('.focus .glyph', timeout=10000)
            offline_ok = True
        except Exception:
            offline_ok = False
        check('오프라인 새로고침', offline_ok)
        shot(page, '_v110_offline.png')
        ctx.set_offline(False)
        ctx.close()

        # ── 오답 경로와 틀린 어휘 결과 (새 저장소, 1368) ──
        if len(quiz_log) >= 5:
            log5 = quiz_log[:5]
            ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                                      locale='ko-KR', timezone_id='Asia/Seoul')
            page = ctx.new_page()
            watch(page, 'wrong')
            page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
            page.wait_for_selector('.focus .glyph', timeout=10000)
            page.click('[data-tab="quiz"]')
            page.wait_for_timeout(300)
            wrong_idx = (log5[0]['correct_idx'] + 1) % 4
            info = pick(page, wrong_idx)
            check('오답: 정답 아님', bool(info) and not info['correct'], info=info)
            check('오답: 고른 보기에 표시', page.locator('#qmain .opt.wrong').count() == 1)
            check('오답: 정답 보기 드러남', page.locator('#qmain .opt.reveal').count() == 1)
            check('오답: 다시 고르기 버튼', page.locator('#qmain [data-act="retry-pick"]').count() == 1)
            expl = page.inner_text('#qmain .feedback .expl')
            check('오답: 고른 말의 뜻 설명', '뜻이에요' in expl and BY_WORD[log5[0]['word']]['m'] in expl, text=expl[:100])
            audit(page, 'wrong')
            shot(page, '_v110_quiz_wrong_1368.png')

            page.locator('#qmain [data-act="retry-pick"]').click()
            page.wait_for_timeout(160)
            info = pick(page, log5[0]['correct_idx'])
            check('다시 고르기 후 정답', bool(info) and info['correct'], info=info)
            page.locator('#qmain [data-act="next"]').click()
            page.wait_for_timeout(200)

            # 2번은 틀린 채로 넘어가 결과에 남긴다
            info = pick(page, (log5[1]['correct_idx'] + 1) % 4)
            check('2번 일부러 오답', bool(info) and not info['correct'])
            page.locator('#qmain [data-act="next"]').click()
            page.wait_for_timeout(200)
            for i in range(2, 5):
                page.locator('#qmain .options .opt').nth(log5[i]['correct_idx']).click()
                page.wait_for_timeout(170)
                check(f'{i + 1}번 정답', page.locator('#qmain .opt.on').count() == 1)
                page.locator('#qmain [data-act="next"]').click()
                page.wait_for_timeout(200)
            score = page.locator('#qmain .q-result .score b').inner_text()
            miss = page.locator('#qmain .q-result .miss .mp').all_inner_texts()
            check('결과: 4/5점', score == '4', score=score)
            check('결과: 틀린 어휘 한 개', miss == [log5[1]['word']], miss=miss, word=log5[1]['word'])
            audit(page, 'result-miss')
            shot(page, '_v110_result_miss_1368.png')
            ctx.close()

        # ── 3~4글자 한자 조합 문제 (11일차 = 2026-12-23) ──
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = ctx.new_page()
        watch(page, 'day11')
        page.clock.install(time=datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone(timedelta(hours=9))))
        page.clock.pause_at(datetime(2026, 12, 23, 10, 0, 5, tzinfo=timezone(timedelta(hours=9))))
        page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
        page.wait_for_selector('.focus .glyph', timeout=10000)
        page.click('[data-tab="quiz"]')
        page.wait_for_timeout(300)
        found = None
        for round_no in range(4):
            for qi in range(5):
                if page.locator('#qmain .q-result').count():
                    break
                n = page.locator('#qmain .qcard .qt').count()
                if n >= 3 and not found:
                    found = n
                    shot(page, '_v110_quiz_long_1368.png')
                    audit(page, 'day11-long')
                    break
                got, _ = solve_current(page)
                page.locator('#qmain [data-act="next"]').click()
                page.wait_for_timeout(200)
            if found:
                break
            if page.locator('[data-act="retry"]').count():
                page.locator('[data-act="retry"]').click()
                page.wait_for_timeout(260)
        check('3~4글자 조합 문제 카드', found is not None, tiles=found)
        if not found:
            # 레이아웃만이라도 확인: 3·4글자 카드를 페이지에 직접 그려 넘침을 본다
            page.evaluate("""() => {
              const m = document.getElementById('qmain');
              m.innerHTML = '<div class="q-inner"><div class="q-head"><span class="step-tag">3번째 문제</span>' +
                '<span class="ask">한자 조합을 보고 만들어진 말의 뜻을 골라 보세요</span></div>' +
                '<section class="panel qcard"><span class="qsub">수학 · 도형의 기초</span>' +
                '<div class="qtiles n4"><span class="qt"><b>直</b><i>곧을 직</i></span><span class="qop">+</span>' +
                '<span class="qt"><b>四</b><i>넉 사</i></span><span class="qop">+</span>' +
                '<span class="qt"><b>角</b><i>뿔 각</i></span><span class="qop">+</span>' +
                '<span class="qt"><b>形</b><i>모양 형</i></span><span class="qop">=</span>' +
                '<span class="qq">?</span></div>' +
                '<p class="qask">이 한자들이 만나 만들어진 말의 <b>뜻</b>은 무엇일까요?</p></section></div>';
            }""")
            page.wait_for_timeout(200)
            audit(page, 'day11-synth')
            shot(page, '_v110_quiz_long_1368.png')
        ctx.close()
        browser.close()

    httpd.shutdown()

    failed = [c for c in report['checks'] if not c['ok']]
    bad_layout = [l for l in report['layout']
                  if l['scrollW'] > l['clientW'] or l['over'] or l['cut'] or l['overlaps']]
    print(json.dumps({'failed': failed, 'layout': bad_layout, 'errors': report['errors']}, ensure_ascii=False, indent=1))
    print(f"\n검사 {len(report['checks'])}건 · 실패 {len(failed)}건 · 배치문제 {len(bad_layout)}건 · 오류 {len(report['errors'])}건")
    if failed or bad_layout or report['errors']:
        sys.exit(1)


if __name__ == '__main__':
    main()
