# -*- coding: utf-8 -*-
"""라이브 페이지 검증 — 하늘천 따지 v1.1.0 (r3).

이름·부제(하루 1자)·알약·복건 도령·하루 1자 화면·퀴즈 3문제·배운 어휘만 모아보기·
서비스 워커 캐시(r3) 확인, 1368×855 / 800×1280 / 412×915 배치와 스크린샷,
말뜻 퀴즈 위 정렬(사이드바·문제 컬럼 상단 라인 일치) 확인.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

LIVE = 'https://yuuunjk.github.io/luka-hanja/'
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.abspath(os.path.join(ROOT, '..', '..', 'downloads'))

DATA = json.load(open(os.path.join(ROOT, 'data', 'hanja-vocab.json'), encoding='utf-8'))
EPOCH = datetime(2026, 12, 13, tzinfo=timezone(timedelta(hours=9)))
now = datetime.now(timezone(timedelta(hours=9)))
di = round((datetime(now.year, now.month, now.day, tzinfo=EPOCH.tzinfo) - EPOCH).days) % len(DATA['days'])
TODAY = DATA['days'][di]
NEXT = DATA['days'][(di + 1) % len(DATA['days'])]
TODAY_WORDS = [w['w'] for h in DATA['hanja'] if h['c'] == TODAY['hanja'][0] for w in h['words']]

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))
    return ok


def shot(page, name):
    page.screenshot(path=os.path.join(OUT, name))
    report['shots'].append(name)


AUDIT = """() => {
  const vw = window.innerWidth, de = document.documentElement;
  const over = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (getComputedStyle(el).position === 'fixed') return;
    if (r.right > vw + 1 || r.left < -1) over.push({tag: el.tagName, cls: String(el.className).slice(0, 40)});
  });
  const cut = [];
  document.querySelectorAll('.view, .home-main, .q-main, .vbody, .rail').forEach(el => {
    const cs = getComputedStyle(el);
    if ((cs.overflow === 'hidden' || cs.overflowY === 'hidden') && el.scrollHeight > el.clientHeight + 1) {
      cut.push({cls: String(el.className).slice(0, 30), sh: el.scrollHeight, ch: el.clientHeight});
    }
  });
  return {sw: de.scrollWidth, cw: de.clientWidth, over: over.slice(0, 6), cut};
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(args=['--no-sandbox'])

    for tag, w, h in [('1368', 1368, 855), ('800', 800, 1280), ('412', 412, 915)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = ctx.new_page()
        page.on('console', lambda m: report['errors'].append('console:' + m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: report['errors'].append('pageerror:' + str(e)))
        page.goto(LIVE, wait_until='networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_selector('.focus .glyph', timeout=20000)
        page.wait_for_timeout(600)

        info = page.evaluate("""async () => {
          const mf = document.querySelector('link[rel="manifest"]');
          const sw = await fetch('./sw.js', {cache: 'no-store'}).then(r => r.text());
          return {
            title: document.title,
            h1: document.querySelector('.brand h1').textContent.trim(),
            sub: document.querySelector('.brand .sub').textContent.trim(),
            pill: document.getElementById('todayPill').innerText.replace(/\\s+/g, ' ').trim(),
            glyph: document.querySelector('.focus .glyph').textContent.trim(),
            cards: [...document.querySelectorAll('.vcard .word')].map(e => e.textContent.trim()),
            sym: document.getElementById('doryeong').innerHTML,
            version: (document.querySelector('meta[name=application-version]') || {}).content || null,
            installBtn: !!document.getElementById('btnInstall'),
            cache: (sw.match(/const CACHE = '([^']+)'/) || [])[1] || null,
            icon: mf ? mf.href : null,
            uses: document.querySelectorAll('use').length,
            man: await fetch('./manifest.webmanifest', {cache: 'no-store'}).then(r => r.json())
          };
        }""")

        if tag == '1368':
            check('제목', '하늘천 따지' in info['title'], v=info['title'])
            check('헤더', info['h1'] == '하늘천 따지', v=info['h1'])
            check('부제: 하루 1자', '하루 1자' in info['sub'], v=info['sub'])
            check('알약: / 1자', '/ 1자' in info['pill'], v=info['pill'])
            check('매니페스트 설명: 하루 1자', '하루 1자' in info['man']['description'], v=info['man']['description'])
            check('버전 1.1.0', info['version'] == '1.1.0', v=info['version'])
            check('설치 버튼 없음', info['installBtn'] is False)
            check('도령: 복건 모자 띠', '#3E5482' in info['sym'])
            check('도령: 댕기 없음', 'cx="32" cy="17"' not in info['sym'])
            check('캐시 r3', info['cache'] == 'hanja-maltteut-v1.1.0-r3', v=info['cache'])
            check('도령 캐릭터 2곳', info['uses'] == 2, v=info['uses'])

        audit = page.evaluate(AUDIT)
        check(f'{tag}: 배치', audit['sw'] <= audit['cw'] and not audit['over'] and not audit['cut'], **audit)

        check(f'{tag}: 오늘의 한자 1자', info['glyph'] == TODAY['hanja'][0], got=info['glyph'], want=TODAY['hanja'][0])
        check(f'{tag}: 어휘 카드 3개', info['cards'] == TODAY_WORDS, cards=info['cards'])

        shot(page, {'1368': 'hanja_v110r3_home_1368.png',
                    '412': 'hanja_v110r3_home_412.png'}.get(tag, f'_live_r3_home_{tag}.png'))

        # 내일 한자 미리보기 → 오늘로
        page.locator('#homeActions [data-act="nextday"]').click()
        page.wait_for_timeout(300)
        prev = page.inner_text('.focus .glyph').strip()
        check(f'{tag}: 내일 한자 미리보기', prev == NEXT['hanja'][0], got=prev, want=NEXT['hanja'][0])
        page.locator('#homeActions [data-act="today"]').click()
        page.wait_for_timeout(250)

        # 말뜻 퀴즈 3문제
        page.click('[data-tab="quiz"]')
        page.wait_for_timeout(350)
        prog = page.inner_text('#qmprog' if tag == '412' else '#qprog')
        check(f'{tag}: 퀴즈 3문제', '/ 3' in prog, v=prog[:24])
        check(f'{tag}: 보기 4개', page.locator('#qmain .options .opt').count() == 4)
        tiles = page.locator('#qmain .qcard .qt').all_inner_texts()
        check(f'{tag}: 한자 조합 카드', len(tiles) >= 2, tiles=tiles)
        top = page.evaluate("""() => {
          const t = (s) => { const e = document.querySelector(s); if (!e) return null;
            const b = e.getBoundingClientRect(); return b.width || b.height ? Math.round(b.top) : null; };
          const rail = document.querySelector('.q-rail');
          const vis = !!rail && rail.getBoundingClientRect().width > 0;
          return {rail: vis ? t('.q-rail') : null, prog: vis ? t('#qprog') : null,
                  main: t('#qmain'), head: t('.q-head')};
        }""")
        check(f'{tag}: 퀴즈 위 정렬(문제 컬럼 상단 여백 0)', top['head'] == top['main'], **top)
        if top['rail'] is not None:
            check(f'{tag}: 퀴즈 위 정렬(사이드바·문제 상단 라인 일치)',
                  top['rail'] == top['main'] and top['prog'] == top['head'], **top)
        if tag == '1368':
            shot(page, 'hanja_v110r3_quiz_1368.png')
        if tag == '412':
            shot(page, 'hanja_v110r3_quiz_412.png')
        audit = page.evaluate(AUDIT)
        check(f'{tag}: 퀴즈 배치', audit['sw'] <= audit['cw'] and not audit['over'] and not audit['cut'], **audit)

        page.locator('#qmain .options .opt').first.click()
        page.wait_for_timeout(300)
        check(f'{tag}: 해설 열림', page.locator('#qmain .feedback').count() == 1)
        top2 = page.evaluate("""() => {
          const t = (s) => { const e = document.querySelector(s); if (!e) return null;
            const b = e.getBoundingClientRect(); return b.width || b.height ? Math.round(b.top) : null; };
          const rail = document.querySelector('.q-rail');
          const vis = !!rail && rail.getBoundingClientRect().width > 0;
          return {rail: vis ? t('.q-rail') : null, prog: vis ? t('#qprog') : null,
                  main: t('#qmain'), head: t('.q-head')};
        }""")
        check(f'{tag}: 해설 열려도 위 정렬 유지',
              top2['head'] == top2['main'] == top['head'] and
              (top2['rail'] is None or top2['rail'] == top2['main']), **top2)
        if tag == '1368':
            shot(page, 'hanja_v110r3_quiz_answered_1368.png')
        audit = page.evaluate(AUDIT)
        check(f'{tag}: 퀴즈 해설 배치', audit['sw'] <= audit['cw'] and not audit['over'] and not audit['cut'], **audit)

        # 어휘 모아보기 — 배운 것만
        page.click('[data-tab="home"]')
        page.wait_for_timeout(200)
        page.click('[data-tab="vocab"]')
        page.wait_for_timeout(300)
        vsum = page.inner_text('#vsum')
        groups = page.locator('.vgroup').count()
        check(f'{tag}: 모아보기 = 배운 한자만', '지금까지 배운 한자 1자' in vsum and groups == 1, vsum=vsum, groups=groups)
        if tag == '1368':
            shot(page, 'hanja_v110r3_vocab_1368.png')
        audit = page.evaluate(AUDIT)
        check(f'{tag}: 모아보기 배치', audit['sw'] <= audit['cw'] and not audit['over'] and not audit['cut'], **audit)
        ctx.close()

    # 아무것도 배우지 않은 새 브라우저 → 모아보기 0개 안내
    ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                              locale='ko-KR', timezone_id='Asia/Seoul')
    page = ctx.new_page()
    page.goto(LIVE, wait_until='networkidle')
    page.wait_for_selector('.focus .glyph', timeout=20000)
    page.evaluate("""() => localStorage.setItem('hanja-maltteut-v1', JSON.stringify({
      v: 1, date: new Date().toISOString().slice(0, 10), seen: [], learned: {}, learnedChars: [],
      tab: 'vocab', char: null, offset: 0, subject: '전체', quiz: {answered: {}, round: 0, finished: false}}))""")
    page.reload(wait_until='networkidle')
    page.wait_for_selector('#vgrid .vempty', timeout=20000)
    check('모아보기 0개 안내', '차곡차곡 모여요' in page.inner_text('#vgrid'))
    check('모아보기 0개 버튼', page.locator('#vgrid [data-act="gohome"]').count() == 1)
    shot(page, '_live_vocab_empty.png')
    ctx.close()
    browser.close()

failed = [c for c in report['checks'] if not c['ok']]
print(json.dumps({'failed': failed, 'errors': report['errors'], 'shots': report['shots']}, ensure_ascii=False, indent=1))
print(f"\n검사 {len(report['checks'])}건 · 실패 {len(failed)}건 · 오류 {len(report['errors'])}건 · 스크린샷 {len(report['shots'])}장")
if failed or report['errors']:
    sys.exit(1)
