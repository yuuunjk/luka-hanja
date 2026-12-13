#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 페이지 검증 — 하늘천 따지 v1.2.0 (1안 화선지 먹빛 서예 모던 + 다기기 시트 동기화).

https://yuuunjk.github.io/luka-hanja/ 에서
- 버전 1.2.0 · 서비스 워커 캐시 hanja-maltteut-v1.2.0-r1 (sw.js 본문)
- 세 뷰포트(1368×855 · 800×1280 · 412×915): 콘솔 오류 0, 가로 넘침 0, 글자 겹침 0
- 붓 서체 로드 · `說` HanjaSerif 폴백
- 오늘의 한자: `오늘의 한자 · N일차 · 주제`, 오른쪽 주제 구역 없음, `天` 낙관 없음, `말뜻 퀴즈 풀기` 단추 하나
- 말뜻 퀴즈 3문제 · 정답 피드백 · 어휘 모아보기
- 설정 잠금(비상 번호 1004) → 설정 모달(웹 앱 URL·🔄 지금 동기화)

스크린샷(downloads/): hanja_v120_home_1368.png, hanja_v120_quiz_1368.png,
  hanja_v120_vocab_1368.png, hanja_v120_home_412.png, hanja_v120_home_800.png,
  hanja_v120_quiz_412.png, hanja_v120_settings_1368.png
"""
import json
import os
import sys
import urllib.request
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
HANJA = {h['c']: h for h in DATA['hanja']}
TODAY_CHAR = HANJA[TODAY['hanja'][0]]
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words']]
NEXT_CHAR = HANJA[DATA['days'][(di + 1) % len(DATA['days'])]['hanja'][0]]
CACHE_NAME = 'hanja-maltteut-v1.2.0-r1'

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


AUDIT = r"""() => {
  const vw = window.innerWidth, de = document.documentElement;
  const over = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (getComputedStyle(el).position === 'fixed') return;
    if (r.right > vw + 1 || r.left < -1) over.push({tag: el.tagName, cls: String(el.className).slice(0, 36),
      text: (el.textContent || '').trim().slice(0, 18)});
  });
  const scope = '.appbar *, .tabbar *, .focus-text *, .sec-head *, .vcard *, .actions *, .qprog *, .tip *, .hanpair *, .q-head *, .qcard *, .opt *, .feedback *, .vgroup *';
  const leaves = [...document.querySelectorAll(scope)]
    .filter(el => { const t = (el.textContent || '').trim(); return t && el.children.length === 0 && !el.closest('[aria-hidden="true"]'); });
  const boxes = leaves.map(el => ({el, r: el.getBoundingClientRect(), t: (el.textContent || '').trim().slice(0, 16)}));
  const overlap = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
    const ix = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
    const iy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (ix > 1.5 && iy > 1.5) overlap.push({a: a.t, b: b.t});
  }
  return {sw: de.scrollWidth, cw: de.clientWidth, over: over.slice(0, 6), overlap: overlap.slice(0, 6)};
}"""

FONT_JS = r"""async () => {
  await Promise.all([
    document.fonts.load('100px BrushHanja', '氣說'),
    document.fonts.load('100px HanjaSerif', '氣說'),
    document.fonts.load('100px HanSerif', '기운'),
    document.fonts.load('16px BusanDandiGothic', '가')
  ]);
  await document.fonts.ready;
  const c = document.createElement('canvas').getContext('2d');
  const ink = (font, text) => { c.font = font; const m = c.measureText(text);
    return +(m.actualBoundingBoxLeft + m.actualBoundingBoxRight).toFixed(2); };
  return {
    brushLoaded: document.fonts.check('100px BrushHanja'),
    hanjaLoaded: document.fonts.check('100px HanjaSerif'),
    wBrush: ink('120px "BrushHanja", "HanjaSerif"', '氣'),
    wSerif: ink('120px "HanjaSerif"', '氣'),
    wShuoStack: ink('48px "BrushHanja", "HanjaSerif"', '說'),
    wShuoSerif: ink('48px "HanjaSerif"', '說')
  };
}"""


def main():
    # sw.js 본문에 캐시 이름이 올라갔는지 (정적 파일 직접 확인)
    try:
        sw = urllib.request.urlopen(LIVE + 'sw.js?_=' + str(int(now.timestamp())), timeout=30).read().decode('utf-8')
        check('라이브 sw.js 캐시 이름 v1.2.0-r1', CACHE_NAME in sw)
    except Exception as exc:  # noqa: BLE001
        check('라이브 sw.js 캐시 이름 v1.2.0-r1', False, error=str(exc)[:120])

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, w, h in [('1368', 1368, 855), ('800', 800, 1280), ('412', 412, 915)]:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
            page = ctx.new_page()
            errs = []
            page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            page.on('pageerror', lambda e: errs.append(str(e)))
            page.goto(LIVE + '?v=120&t=' + str(int(now.timestamp())), wait_until='networkidle', timeout=60000)
            page.wait_for_timeout(900)
            a = page.evaluate(AUDIT)
            check(f'{name} 가로 넘침 0', a['sw'] == a['cw'] == w, sw=a['sw'], cw=a['cw'])
            check(f'{name} 넘친 요소 0', not a['over'], over=a['over'])
            check(f'{name} 글자 겹침 0', not a['overlap'], overlap=a['overlap'])
            check(f'{name} 콘솔 오류 0', not errs, errs=errs[:3])
            f = page.evaluate(FONT_JS)
            check(f'{name} 붓 서체 로드', f['brushLoaded'] and f['hanjaLoaded'], **f)
            check(f'{name} 붓글씨 사용', abs(f['wBrush'] - f['wSerif']) > 3, wBrush=f['wBrush'], wSerif=f['wSerif'])
            check(f'{name} 說 폴백', abs(f['wShuoStack'] - f['wShuoSerif']) < 1.0, stack=f['wShuoStack'], serif=f['wShuoSerif'])

            hd = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              const primary = [...document.querySelectorAll('#homeActions .btn.primary')].map(b => b.textContent.trim());
              const acts = [...document.querySelectorAll('#homeActions button')].map(b => b.textContent.trim());
              return {
                version: document.querySelector('meta[name="application-version"]').content,
                eyebrow: q('.eyebrow') ? q('.eyebrow').textContent.replace(/\\s+/g, ' ').trim() : '',
                hero: q('#focusGlyph') ? q('#focusGlyph').textContent : '',
                side: !!q('.focus-side'), stamp: !!q('.stamp'),
                words: [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim()),
                primary, acts, hasVocab: acts.some(t => t.indexOf('어휘 모아보기') >= 0),
                paper: getComputedStyle(document.body).backgroundColor
              };
            }""")
            check(f'{name} 버전 1.2.0', hd['version'] == '1.2.0', got=hd['version'])
            check(f'{name} 오늘의 한자 · N일차 · 주제', hd['eyebrow'] == f"오늘의 한자 · {TODAY['n']}일차 · {TODAY['t']}", got=hd['eyebrow'])
            check(f'{name} 오른쪽 주제 구역 없음', not hd['side'])
            check(f'{name} 天 낙관 없음', not hd['stamp'])
            check(f'{name} 오늘 글자', hd['hero'] == TODAY_CHAR['c'], got=hd['hero'])
            check(f'{name} 어휘 3개', hd['words'] == TODAY_WORDS, got=hd['words'])
            check(f'{name} 말뜻 퀴즈 단추 하나', len(hd['primary']) == 1 and '말뜻 퀴즈 풀기' in hd['primary'][0] and not hd['hasVocab'], primary=hd['primary'], acts=hd['acts'])
            check(f'{name} 화선지 바탕', hd['paper'].lower() in ('rgb(241, 234, 219)', '#f1eadb'), got=hd['paper'])

            if name == '1368':
                shot(page, 'hanja_v120_home_1368.png')
                # 내일 한자 미리보기
                page.click('#homeActions [data-act="nextday"]')
                page.wait_for_timeout(300)
                pv = page.evaluate("""() => ({hero: document.getElementById('focusGlyph').textContent,
                  back: !!document.querySelector('#homeActions [data-act="today"]')})""")
                check('라이브 미리보기 — 내일 글자', pv['hero'] == NEXT_CHAR['c'] and pv['back'], **pv)
                page.click('#homeActions [data-act="today"]')
                page.wait_for_timeout(250)

                # 말뜻 퀴즈
                page.click('.tab[data-tab="quiz"]')
                page.wait_for_timeout(400)
                q = page.evaluate("""() => ({total: document.querySelector('.qprog .big span').textContent.trim(),
                  step: document.querySelector('.q-head .step').textContent.trim(),
                  opts: document.querySelectorAll('.options .opt').length,
                  tiles: document.querySelectorAll('.qcard .qt').length})""")
                check('라이브 퀴즈 — 3문제', q['total'] == '/ 3', got=q['total'])
                check('라이브 퀴즈 — 보기 4개', q['opts'] == 4, got=q['opts'])
                check('라이브 퀴즈 — 한자 조합', q['tiles'] >= 2, got=q['tiles'])
                shot(page, 'hanja_v120_quiz_1368.png')
                ok = False
                for i in range(4):
                    page.click(f'.options .opt[data-opt="{i}"]')
                    page.wait_for_timeout(180)
                    fb = page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''
                    if '맞았어요' in fb:
                        ok = True
                        check('라이브 퀴즈 — 정답 正 도장', page.inner_text('.feedback .stamp-sm') == '正')
                        check('라이브 퀴즈 — 해설·비교표', page.query_selector('.fb-ex') is not None and page.eval_on_selector_all('.compare2 .cmp', 'e=>e.length') == 4)
                        page.click('.q-actions [data-act="next"]')
                        page.wait_for_timeout(250)
                        break
                    page.click('.q-actions [data-act="retry-pick"]')
                    page.wait_for_timeout(150)
                check('라이브 퀴즈 — 정답 고르기', ok)

                # 어휘 모아보기
                page.click('.tab[data-tab="vocab"]')
                page.wait_for_timeout(400)
                v = page.evaluate("""() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g,' ').trim(),
                  rows: [...document.querySelectorAll('.vrow .vw b')].map(e => e.textContent.trim()),
                  groups: document.querySelectorAll('.vgroup').length})""")
                check('라이브 어휘 모아보기 — 배운 어휘', all(w in v['rows'] for w in TODAY_WORDS) and v['groups'] >= 1, rows=v['rows'], sum=v['sum'])
                shot(page, 'hanja_v120_vocab_1368.png')

                # 설정 잠금 → 비상 번호 1004
                page.click('.tab[data-tab="home"]')
                page.wait_for_timeout(200)
                page.click('#gearBtn')
                page.wait_for_timeout(300)
                check('라이브 설정 — 잠금 화면', page.inner_text('.mhead h2') == '설정 잠금')
                check('라이브 설정 — 키패드 12키', page.eval_on_selector_all('#lkPad button', 'e=>e.length') == 12)
                for k in ['1', '0', '0', '4']:
                    page.click(f'#lkPad [data-k="{k}"]')
                page.wait_for_timeout(350)
                st = page.evaluate("""() => ({title: document.querySelector('.mhead h2').textContent,
                  url: !!document.getElementById('sheetUrlIn'),
                  sync: !!document.getElementById('sheetSync'),
                  steps: document.querySelector('.morebox') ? document.querySelector('.morebox').textContent : ''})""")
                check('라이브 설정 — 1004로 열림', st['title'] == '설정', got=st['title'])
                check('라이브 설정 — 웹 앱 URL·지금 동기화', st['url'] and st['sync'])
                check('라이브 설정 — 연결 순서 안내', '배포' in st['steps'])
                shot(page, 'hanja_v120_settings_1368.png')
            elif name == '800':
                shot(page, 'hanja_v120_home_800.png')
            else:
                shot(page, 'hanja_v120_home_412.png')
                page.click('.tab[data-tab="quiz"]')
                page.wait_for_timeout(350)
                page.click('.options .opt[data-opt="0"]')
                page.wait_for_timeout(300)
                shot(page, 'hanja_v120_quiz_412.png')

            # 서비스 워커 등록 확인 (라이브)
            try:
                page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
                names = page.evaluate("() => caches.keys()")
                if name == '1368':
                    check('라이브 캐시 이름 v1.2.0-r1', CACHE_NAME in names, names=names)
            except Exception as exc:  # noqa: BLE001
                check('라이브 캐시 이름 v1.2.0-r1', False, error=str(exc)[:100])
            ctx.close()
        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print(f'\n{ok}/{total} 통과 · 스크린샷 {len(report["shots"])}개')
    with open(os.path.join(ROOT, 'tools', '_report_live_v120.json'), 'w', encoding='utf-8') as fp:
        json.dump(report, fp, ensure_ascii=False, indent=1)
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
