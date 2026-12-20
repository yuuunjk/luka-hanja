#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r11 로컬 검증 — 잠금 화면·설정 모달 비상 번호 노출 제거.

무엇을 확인하나
 A) 잠금 화면(비밀번호·패턴 두 탭)에 '1004' 숫자가 화면 글자·placeholder·aria 어디에도 없다
 B) 설정 모달에도 '1004' 숫자가 없고, 동기화 암호 입력칸 placeholder 가 '비밀번호 입력'이다
 C) 내부 검증은 그대로 — 틀린 번호는 거절, 1004 입력 시 여전히 설정이 열린다
    (비밀번호 등록 뒤에도, 패턴 등록 뒤에도)
 D) 화면 버전 v1.2.0 유지 · sw.js 캐시 hanja-maltteut-v1.2.0-r11 · 콘솔 오류 0

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r11.py
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
PIN_KEY = 'lukaHanja.pin.v1'
PAT_KEY = 'lukaHanja.pattern.v1'
CACHE_NAME = 'hanja-maltteut-v1.2.0-r11'
MAIN_SHOT = 'hanja_r9_no_1004_1368.png'

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:700])
    return ok


def serve():
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def open_app(browser, base, w, h, init=''):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs


def modal_text(pg):
    return pg.evaluate("() => { const c = document.getElementById('mcard'); return c ? c.innerText : ''; }")


def modal_html(pg):
    return pg.evaluate("() => { const c = document.getElementById('mcard'); return c ? c.innerHTML : ''; }")


def visible_leak(pg):
    """모달과 문서 전체에서 화면에 보이는 '1004' · placeholder · aria-label 을 모은다."""
    return pg.evaluate("""() => {
      const out = [];
      const body = document.body.innerText || '';
      if (body.indexOf('1004') >= 0) out.push('body:' + body.split('\\n').filter(l => l.indexOf('1004') >= 0).join(' | ').slice(0, 120));
      document.querySelectorAll('[placeholder],[aria-label],[title]').forEach(el => {
        ['placeholder', 'aria-label', 'title'].forEach(a => {
          const v = el.getAttribute(a);
          if (v && v.indexOf('1004') >= 0) out.push(a + '=' + v);
        });
      });
      return out;
    }""")


def tap_pin(pg, digits):
    for d in digits:
        pg.click('#lkPad [data-k="%s"]' % d)
        pg.wait_for_timeout(90)


def title(pg):
    return pg.inner_text('#mcard .mhead h2')


def main():
    httpd, port = serve()
    base = 'http://127.0.0.1:%d/index.html' % port
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── 1) 기본(등록 없음) — 1368×855 · 800×1280 · 412×915 ──
        for (w, h) in [(1368, 855), (800, 1280), (412, 915)]:
            tag = '%dx%d' % (w, h)
            ctx, pg, errs = open_app(browser, base, w, h)
            pg.click('#gearBtn')
            pg.wait_for_timeout(350)
            check('[%s] 잠금 화면 열림' % tag, title(pg) == '설정 잠금', got=title(pg))
            t = modal_text(pg)
            hraw = modal_html(pg)
            check('[%s] 잠금(비밀번호) 글자에 1004 없음' % tag, '1004' not in t, text=t[:240])
            check('[%s] 잠금(비밀번호) HTML에 1004 없음' % tag, '1004' not in hraw)
            check('[%s] 잠금 화면 비상 번호 문구 없음' % tag, ('비상' not in t), text=t[:240])
            check('[%s] 잠금 화면 노출 누수 0' % tag, visible_leak(pg) == [], leak=visible_leak(pg))

            # 패턴 탭
            pg.click('#lkTabs [data-mode="pattern"]')
            pg.wait_for_timeout(300)
            t2 = modal_text(pg)
            check('[%s] 잠금(패턴) 글자에 1004 없음' % tag, '1004' not in t2, text=t2[:240])
            check('[%s] 잠금(패턴) HTML에 1004 없음' % tag, '1004' not in modal_html(pg))
            check('[%s] 잠금(패턴) 노출 누수 0' % tag, visible_leak(pg) == [], leak=visible_leak(pg))
            check('[%s] 패턴 탭 안내문 유지' % tag, '잊었으면' in t2 and '비밀번호' in t2, text=t2[:240])

            # 비밀번호 탭으로 돌아와 틀린 번호 → 거절
            pg.click('#lkTabs [data-mode="pin"]')
            pg.wait_for_timeout(300)
            if (w, h) == (1368, 855):
                pg.screenshot(path=str(OUT / MAIN_SHOT))
                report['shots'].append(MAIN_SHOT)
            tap_pin(pg, '1234')
            pg.click('#lkPad [data-k="ok"]')
            pg.wait_for_timeout(250)
            check('[%s] 틀린 번호 거절' % tag, title(pg) == '설정 잠금' and '맞지' in pg.inner_text('#lkMsg'), msg=pg.inner_text('#lkMsg'))
            check('[%s] 거절 문구에도 1004 없음' % tag, '1004' not in modal_text(pg))

            # 1004 입력 → 여전히 설정이 열린다
            tap_pin(pg, '1004')
            pg.wait_for_timeout(450)
            check('[%s] 1004 로 설정 열림' % tag, title(pg) == '설정', got=title(pg))
            st = modal_text(pg)
            check('[%s] 설정 글자에 1004 없음' % tag, '1004' not in st, text=st[:300])
            check('[%s] 설정 HTML에 1004 없음' % tag, '1004' not in modal_html(pg))
            check('[%s] 설정 노출 누수 0' % tag, visible_leak(pg) == [], leak=visible_leak(pg))
            check('[%s] 설정 잠금 안내 유지' % tag, '설정을 열 때 이 잠금을 먼저 물어요.' in st)
            check('[%s] 설정 잠금 안내에 비상 번호 없음' % tag, '비상' not in st)
            ph = pg.get_attribute('#sheetKeyIn', 'placeholder')
            check('[%s] 동기화 암호 placeholder 변경' % tag, ph == '비밀번호 입력', placeholder=ph)
            check('[%s] 화면 버전 v1.2.0 유지' % tag, '하늘천 따지 v1.2.0' in st or 'v1.2.0' in st)
            if (w, h) == (1368, 855):
                pg.screenshot(path=str(OUT / 'hanja_v120r11_settings_1368.png'))
                report['shots'].append('hanja_v120r11_settings_1368.png')
            # 서비스 워커 캐시 이름
            caches = pg.evaluate("async () => (await caches.keys())")
            check('[%s] 캐시 이름 r11' % tag, CACHE_NAME in caches, caches=caches)
            check('[%s] 콘솔 오류 0' % tag, not errs, errs=errs[:3])
            ctx.close()

        # ── 2) 비밀번호를 직접 등록한 상태 ──
        ctx, pg, errs = open_app(browser, base, 1368, 855,
                                 "localStorage.setItem('%s', '2580');" % PIN_KEY)
        pg.click('#gearBtn'); pg.wait_for_timeout(300)
        check('[비번 등록] 잠금 화면 1004 없음', '1004' not in modal_text(pg) and visible_leak(pg) == [], text=modal_text(pg)[:200])
        tap_pin(pg, '2580'); pg.wait_for_timeout(400)
        check('[비번 등록] 직접 등록한 2580 으로 열림', title(pg) == '설정', got=title(pg))
        pg.click('#relock'); pg.wait_for_timeout(250)
        pg.click('#gearBtn'); pg.wait_for_timeout(300)
        tap_pin(pg, '1004'); pg.wait_for_timeout(400)
        check('[비번 등록] 1004 로도 열림', title(pg) == '설정', got=title(pg))
        check('[비번 등록] 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        # ── 3) 패턴을 등록한 상태 ──
        ctx, pg, errs = open_app(browser, base, 1368, 855,
                                 "localStorage.setItem('%s', '0124');" % PAT_KEY)
        pg.click('#gearBtn'); pg.wait_for_timeout(300)
        check('[패턴 등록] 첫 화면은 패턴 탭', title(pg) == '설정 잠금' and pg.is_visible('#lkPatBox'))
        t = modal_text(pg)
        check('[패턴 등록] 패턴 탭에 1004 없음', '1004' not in t and visible_leak(pg) == [], text=t[:200])
        pg.click('#lkTabs [data-mode="pin"]'); pg.wait_for_timeout(300)
        check('[패턴 등록] 비밀번호 탭 1004 없음', '1004' not in modal_text(pg) and visible_leak(pg) == [])
        tap_pin(pg, '1004'); pg.wait_for_timeout(400)
        check('[패턴 등록] 1004 로 여전히 열림', title(pg) == '설정', got=title(pg))
        check('[패턴 등록] 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()

        browser.close()
    httpd.shutdown()

    sw = (ROOT / 'sw.js').read_text(encoding='utf-8')
    check('sw.js 캐시 상수 r11', "const CACHE = '%s'" % CACHE_NAME in sw)
    check('sw.js r10 문자열 없음', 'v1.2.0-r10' not in sw)
    src = (ROOT / 'index.html').read_text(encoding='utf-8')
    check('index.html 내부 비상 번호 상수 유지', "const EMERGENCY_PIN = '1004';" in src)
    check('index.html 화면 문구에 1004 없음', src.count('1004') == 1, count=src.count('1004'))

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print('%d/%d 통과 · 스크린샷 %s' % (ok, total, ', '.join(report['shots'])))
    if ok != total:
        sys.exit(1)


if __name__ == '__main__':
    main()
