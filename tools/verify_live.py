# -*- coding: utf-8 -*-
"""라이브 페이지 검증 (v1.1.0).

이름·매니페스트·캐시·설치 버튼 없음·한자 조합 퀴즈 카드·보기(뜻) 확인,
1368×855 / 800×1280 / 412×915 배치와 스크린샷.
"""
import json
import os

from playwright.sync_api import sync_playwright

LIVE = 'https://yuuunjk.github.io/luka-hanja/'
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'downloads'))

report = {}
errors = []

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

    # ── 1368: 기능 확인 + 스크린샷 ──
    ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2,
                              locale='ko-KR', timezone_id='Asia/Seoul')
    page = ctx.new_page()
    page.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append('pageerror:' + str(e)))
    page.goto(LIVE, wait_until='networkidle')
    page.evaluate('document.fonts.ready')
    page.wait_for_selector('.focus .glyph', timeout=15000)
    page.wait_for_timeout(500)

    info = page.evaluate("""async () => {
      const mf = document.querySelector('link[rel="manifest"]');
      const out = {manifestHref: mf ? mf.href : null, title: document.title,
                   h1: document.querySelector('.brand h1').textContent.trim(),
                   sub: document.querySelector('.brand .sub').textContent.trim(),
                   theme: document.querySelector('meta[name=theme-color]').content,
                   version: (document.querySelector('meta[name=application-version]') || {}).content || null,
                   installBtn: document.getElementById('btnInstall') ? true : false,
                   mascotUses: document.querySelectorAll('use').length};
      const r = await fetch('./manifest.webmanifest', {cache: 'no-store'});
      const j = await r.json();
      out.manifest = {name: j.name, short_name: j.short_name, orientation: j.orientation === undefined ? 'ABSENT' : j.orientation,
                      icons: j.icons.map(i => i.src + ' ' + i.sizes)};
      out.caches = await caches.keys();
      if ('serviceWorker' in navigator) {
        const regs = await navigator.serviceWorker.getRegistrations();
        out.sw = regs.map(x => x.active && x.active.state);
      }
      return out;
    }""")
    report['info'] = info
    report['layout_1368_home'] = page.evaluate(AUDIT)
    page.screenshot(path=os.path.join(OUT, 'hanja_v110_home_1368.png'))

    # 퀴즈: 한자 조합 카드 + 보기가 뜻인지
    page.click('[data-tab="quiz"]')
    page.wait_for_timeout(500)
    quiz = page.evaluate("""() => ({
      tiles: document.querySelectorAll('#qmain .qcard .qt').length,
      label: document.querySelector('#qmain .qcard').getAttribute('aria-label'),
      options: [...document.querySelectorAll('#qmain .options .opt .om')].map(e => e.textContent.trim()),
      blank: document.querySelectorAll('#qmain .blank').length,
      counts: document.querySelectorAll('#qmain .options .opt').length
    })""")
    report['quiz'] = quiz
    page.locator('#qmain .options .opt').nth(0).click()
    page.wait_for_timeout(500)
    report['feedback'] = page.evaluate("""() => {
      const fb = document.querySelector('#qmain .feedback');
      return fb ? {title: fb.querySelector('.fb-top b').textContent.trim(),
                   eq: fb.querySelector('.eq').textContent.trim(),
                   hasExample: !!fb.querySelector('.fb-ex'),
                   compare: fb.querySelectorAll('.cmp').length,
                   next: !!document.querySelector('#qmain [data-act="next"]')} : null;
    }""")
    report['layout_1368_quiz'] = page.evaluate(AUDIT)
    page.screenshot(path=os.path.join(OUT, 'hanja_v110_quiz_1368.png'))
    ctx.close()

    # ── 800 / 412 배치 ──
    for name, w, h in [('800', 800, 1280), ('412', 412, 915)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = ctx.new_page()
        page.on('console', lambda m, n=name: errors.append(n + ' console:' + m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e, n=name: errors.append(n + ' pageerror:' + str(e)))
        page.goto(LIVE, wait_until='networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_selector('.focus .glyph', timeout=15000)
        page.wait_for_timeout(400)
        report['layout_%s_home' % name] = page.evaluate(AUDIT)
        if name == '412':
            page.screenshot(path=os.path.join(OUT, 'hanja_v110_home_412.png'))
        else:
            page.screenshot(path=os.path.join(OUT, '_v110_live_home_%s.png' % name))
        page.click('[data-tab="quiz"]')
        page.wait_for_timeout(400)
        report['layout_%s_quiz' % name] = page.evaluate(AUDIT)
        page.screenshot(path=os.path.join(OUT, '_v110_live_quiz_%s.png' % name))
        page.click('[data-tab="vocab"]')
        page.wait_for_timeout(400)
        report['layout_%s_vocab' % name] = page.evaluate(AUDIT)
        ctx.close()

    browser.close()

report['errors'] = errors
print(json.dumps(report, ensure_ascii=False, indent=1))

bad = [k for k, v in report.items() if k.startswith('layout') and (v['sw'] > v['cw'] or v['over'] or v['cut'])]
print('\n배치 문제:', bad or '없음')
print('콘솔 오류:', errors or '없음')
