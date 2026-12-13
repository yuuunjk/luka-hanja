# -*- coding: utf-8 -*-
"""라이브 페이지 검증: 콘솔 에러, SW/매니페스트, 아이콘 4종, 스크린샷."""
import json, os
from playwright.sync_api import sync_playwright

LIVE = 'https://yuuunjk.github.io/luka-hanja/'
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'downloads'))

report = {}

with sync_playwright() as p:
    browser = p.chromium.launch(args=['--no-sandbox'])
    for label, w, h in [('1368', 1368, 855), ('412', 412, 915)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1,
                                  locale='ko-KR', timezone_id='Asia/Seoul')
        page = ctx.new_page()
        errors, warns, failed = [], [], []
        page.on('console', lambda m: (errors if m.type == 'error' else warns if m.type == 'warning' else []).append(m.text))
        page.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
        page.on('requestfailed', lambda r: failed.append(r.url + ' ' + str(r.failure)))
        page.goto(LIVE, wait_until='networkidle')
        page.wait_for_timeout(1800)

        info = page.evaluate("""async () => {
          const mf = document.querySelector('link[rel="manifest"]');
          const out = {};
          out.manifestHref = mf ? mf.href : null;
          try {
            const r = await fetch('./manifest.webmanifest', {cache:'no-store'});
            const j = await r.json();
            out.manifestOk = true;
            out.manifest = {name: j.name, display: j.display, start_url: j.start_url,
                            orientation: j.orientation === undefined ? 'ABSENT' : j.orientation,
                            icons: j.icons.map(i => i.src + ' ' + i.sizes + ' ' + i.purpose)};
          } catch (e) { out.manifestOk = false; out.manifestErr = String(e); }
          const imgs = {};
          for (const src of ['./icons/icon-192.png','./icons/icon-512.png','./icons/icon-maskable-512.png','./icons/apple-touch-icon.png']) {
            const im = new Image();
            await new Promise(res => { im.onload = res; im.onerror = res; im.src = src + '?t=' + Date.now(); });
            imgs[src] = {w: im.naturalWidth, h: im.naturalHeight};
          }
          out.icons = imgs;
          if ('serviceWorker' in navigator) {
            const regs = await navigator.serviceWorker.getRegistrations();
            out.sw = regs.map(r => ({scope: r.scope, active: r.active && r.active.state}));
            out.swController = !!navigator.serviceWorker.controller;
          }
          out.caches = await caches.keys();
          const ib = document.getElementById('btnInstall');
          out.installBtn = ib ? {hidden: ib.hidden, text: ib.textContent.trim(), ready: ib.classList.contains('ready'),
                                 box: (() => { const b = ib.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; })()} : null;
          out.toast = !!document.getElementById('toast');
          out.title = document.title;
          out.scroll = {dw: document.documentElement.scrollWidth, dh: document.documentElement.scrollHeight};
          return out;
        }""")
        page.screenshot(path=os.path.join(OUT, 'hanja_live_r2_%s.png' % label))

        # 설치 버튼 탭 → 안내 토스트 (beforeinstallprompt 없는 상태)
        toast_txt = None
        try:
            page.click('#btnInstall')
            page.wait_for_timeout(450)
            toast_txt = page.inner_text('#toast')
            if label == '412':
                page.screenshot(path=os.path.join(OUT, '_hanja_install_toast_412.png'))
        except Exception as e:
            toast_txt = 'click failed: ' + str(e)

        # 앱 설치 후(standalone) 버튼 숨김 확인
        standalone_hidden = page.evaluate("""async () => {
          const mq = window.matchMedia('(display-mode: standalone)');
          return {matches: mq.matches, btnHiddenInStandaloneLogic: !document.getElementById('btnInstall').hidden};
        }""")

        report[label] = {'info': info, 'consoleErrors': errors, 'consoleWarnings': warns,
                         'requestFailed': failed, 'toastText': toast_txt, 'standalone': standalone_hidden}
        ctx.close()
    browser.close()

print(json.dumps(report, ensure_ascii=False, indent=1))
