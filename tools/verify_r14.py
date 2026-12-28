#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0-r14 로컬/라이브 검증 — 설정 잠금 화면 '우드·크림 2단 스튜디오' 통일.

무엇을 확인하나
 A) 412×915 · 800×1280 · 1368×855 세 화면에서 설정 잠금 화면이 우드·크림 2단 스튜디오로 뜬다
    (좌/상단 안내 + 우/하단 크림 키패드, 우드 프레임, 앰버 선택 탭) · 가로 넘침 0 · 잘림 0
 B) 비상 번호 1004 는 화면 글자·placeholder·aria-label·DOM 텍스트 어디에도 없다
    (내부 통과용 EMERGENCY_PIN 상수 1곳만 코드에 남는다)
 C) 잠금 동작 그대로 — 틀린 번호는 거절, 1004 로 설정 열림, 직접 등록한 비번(2580)으로 열림,
    등록한 3×3 패턴(0124)으로 열림, 탭 전환(비밀번호↔패턴), ✕ 닫기
 D) 화면 버전 v1.2.0 유지 · sw.js 캐시 hanja-maltteut-v1.2.0-r14 · 콘솔/페이지 오류 0
 E) 기존 기능 유지 스모크 — 오늘의 한자·말뜻 퀴즈(보기 4개, '두 한자가' 문구)·어휘 모아보기·학습 달력 탭이 그대로 열린다
 F) 라이브(https://yuuunjk.github.io/luka-hanja/) — 같은 잠금 확인 + downloads/hanja_lock_studio_1368.png · _412.png 저장

실행: LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r14.py
      LD_LIBRARY_PATH=/workspace/.libs/all python3 tools/verify_r14.py --live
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
CACHE_NAME = 'hanja-maltteut-v1.2.0-r14'
LIVE_URL = 'https://yuuunjk.github.io/luka-hanja/'

report = {'checks': [], 'errors': [], 'shots': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False)[:800])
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
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1,
                              timezone_id='Asia/Seoul')
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs


def visible_leak(pg):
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


def lock_state(pg):
    return pg.evaluate("""() => {
      const sc = document.getElementById('lkScene');
      const vis = !!sc && !sc.hidden;
      const q = (s) => document.querySelector(s);
      const rect = (s) => { const e = q(s); if (!e) return null; const r = e.getBoundingClientRect(); return {l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom), w: Math.round(r.width), h: Math.round(r.height)}; };
      const cs = (s, prop) => { const e = q(s); return e ? getComputedStyle(e)[prop] : ''; };
      const foot = rect('#lkScene .hlk-foot');
      const studio = rect('#lkScene .hlk-studio');
      const welcome = rect('#lkScene .hlk-welcome');
      return {
        visible: vis,
        title: (q('#lkTitle') || {}).textContent || '',
        overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        sceneOverflowX: sc ? sc.scrollWidth - sc.clientWidth : -1,
        sceneOverflowY: sc ? sc.scrollHeight - sc.clientHeight : -1,
        vw: innerWidth, vh: innerHeight,
        studio, welcome, foot,
        footInside: !!foot && foot.b >= 0 && foot.b <= innerHeight + 1 && foot.l >= -1 && foot.r <= innerWidth + 1,
        studioInside: !!studio && studio.b >= 0 && studio.b <= innerHeight + 1 && studio.l >= -1 && studio.r <= innerWidth + 1,
        frameBg: cs('#lkScene .hlk-frame', 'backgroundImage'),
        frameRadius: cs('#lkScene .hlk-frame', 'borderRadius'),
        panelBg: cs('#lkScene .hlk-panel', 'backgroundImage'),
        tabOnBg: cs('#lkScene .hlk-tab.on', 'backgroundImage'),
        keyBg: cs('#lkScene .hlk-key', 'backgroundImage'),
        dotOnBg: cs('#lkScene .hlk-dots span.on', 'backgroundImage'),
        padW: rect('#lkScene .hlk-pad') ? rect('#lkScene .hlk-pad').w : 0,
        sceneText: sc ? (sc.innerText || '').slice(0, 500) : '',
        sceneHTMLHas1004: sc ? sc.innerHTML.indexOf('1004') >= 0 : false,
        modalOpen: !document.getElementById('modal').hidden,
        modalText: (document.getElementById('mcard') || {}).innerText || '',
        patVisible: !document.getElementById('lkPanePat').hidden,
        pinVisible: !document.getElementById('lkPanePin').hidden,
      };
    }""")


def tap_pin(pg, digits):
    for d in digits:
        pg.click('#lkPad [data-k="%s"]' % d)
        pg.wait_for_timeout(90)


def expect_wood_cream(tag, st):
    f = st['frameBg']
    check('[%s] 우드 프레임 (밝은 나무결 그라데이션)' % tag,
          'rgb(220, 171, 114)' in f and 'repeating-linear-gradient' in f and 'rgb(26, 22, 17)' not in f,
          frameBg=f[:160])
    check('[%s] 크림 카드 패널' % tag, 'rgb(255, 253, 248)' in st['panelBg'], panelBg=st['panelBg'][:120])
    check('[%s] 앰버 선택 탭' % tag, 'rgb(240, 166, 96)' in st['tabOnBg'] or 'rgb(215, 129, 65)' in st['tabOnBg'], tabOnBg=st['tabOnBg'][:120])
    check('[%s] 크림 키캡' % tag, 'rgb(255, 255, 255)' in st['keyBg'], keyBg=st['keyBg'][:120])
    # 입력 점 색은 바로 아래에서 실제로 한 자리 눌러 확인


def lock_checks(browser, base, w, h, shot=None, cache_check=False):
    tag = '%dx%d' % (w, h)
    ctx, pg, errs = open_app(browser, base, w, h)
    pg.click('#gearBtn')
    pg.wait_for_timeout(400)
    st = lock_state(pg)
    check('[%s] 설정 잠금 화면 열림' % tag, st['visible'] and st['title'] == '잠금을 풀어 주세요', title=st['title'])
    check('[%s] 1004 글자 노출 0' % tag, '1004' not in st['sceneText'] and visible_leak(pg) == [], leak=visible_leak(pg))
    check('[%s] 1004 DOM 노출 0' % tag, not st['sceneHTMLHas1004'])
    check('[%s] 가로 넘침 0' % tag, st['overflowX'] <= 0 and st['sceneOverflowX'] <= 0,
          ox=st['overflowX'], sox=st['sceneOverflowX'])
    check('[%s] 화면 잘림 0 (잠금판·안내 모두 화면 안)' % tag,
          st['footInside'] and st['studioInside'] and st['sceneOverflowY'] <= 1,
          foot=st['foot'], studio=st['studio'], soy=st['sceneOverflowY'], vh=st['vh'])
    expect_wood_cream(tag, st)
    if shot:
        pg.screenshot(path=str(OUT / shot))
        report['shots'].append(shot)

    # 한 자리 눌렀을 때 입력 점 앰버
    pg.click('#lkPad [data-k="1"]'); pg.wait_for_timeout(120)
    dot_bg = pg.evaluate("() => { const e = document.querySelector('#lkDots span.on'); return e ? getComputedStyle(e).backgroundImage : ''; }")
    check('[%s] 입력 점 앰버' % tag, 'rgb(248, 192, 141)' in dot_bg, dotOnBg=dot_bg[:120])
    pg.click('#lkPad [data-k="clear"]'); pg.wait_for_timeout(120)

    # 패턴 탭 전환
    pg.click('#lkTabs [data-lk="pat"]')
    pg.wait_for_timeout(300)
    st2 = lock_state(pg)
    check('[%s] 패턴 탭 전환' % tag, st2['patVisible'] and not st2['pinVisible'])
    check('[%s] 패턴 탭 1004 노출 0' % tag, visible_leak(pg) == [])
    check('[%s] 패턴 판 가로 넘침 0' % tag, st2['overflowX'] <= 0 and st2['sceneOverflowX'] <= 0)
    if (w, h) == (1368, 855):
        pg.screenshot(path=str(OUT / 'hanja_lock_studio_pat_1368.png'))
        report['shots'].append('hanja_lock_studio_pat_1368.png')
    pg.click('#lkTabs [data-lk="pin"]')
    pg.wait_for_timeout(300)

    # 틀린 번호 → 거절문
    tap_pin(pg, '1234')
    pg.wait_for_timeout(250)
    msg = pg.inner_text('#lkMsg')
    st3 = lock_state(pg)
    check('[%s] 틀린 번호 거절' % tag, st3['visible'] and '맞지' in msg, msg=msg)
    check('[%s] 거절 문구에도 1004 없음' % tag, visible_leak(pg) == [])
    if (w, h) == (1368, 855):
        pg.screenshot(path=str(OUT / 'hanja_lock_studio_err_1368.png'))
        report['shots'].append('hanja_lock_studio_err_1368.png')

    # 1004 → 잠금 해제 · 설정 열림
    tap_pin(pg, '1004')
    pg.wait_for_timeout(450)
    st4 = lock_state(pg)
    check('[%s] 1004 로 설정 열림' % tag, (not st4['visible']) and st4['modalOpen'] and '설정' in st4['modalText'])
    check('[%s] 설정 글자에 1004 없음' % tag, '1004' not in st4['modalText'] and visible_leak(pg) == [])
    check('[%s] 화면 버전 v1.2.0 유지' % tag, 'v1.2.0' in st4['modalText'])
    if (w, h) == (1368, 855):
        pg.screenshot(path=str(OUT / 'hanja_lock_studio_settings_1368.png'))
        report['shots'].append('hanja_lock_studio_settings_1368.png')
    if cache_check:
        pg.wait_for_timeout(1000)
        caches = pg.evaluate("async () => (await caches.keys())")
        check('[%s] 서비스워커 캐시 r14' % tag, CACHE_NAME in caches, caches=caches)
        check('[%s] 옛 캐시 없음' % tag, all('r13' not in c and 'r12' not in c for c in caches), caches=caches)
    check('[%s] 콘솔/페이지 오류 0' % tag, not errs, errs=errs[:3])
    ctx.close()


def extra_lock_checks(browser, base):
    # ✕ 닫기
    ctx, pg, errs = open_app(browser, base, 1368, 855)
    pg.click('#gearBtn'); pg.wait_for_timeout(350)
    pg.click('#lkClose'); pg.wait_for_timeout(250)
    st = lock_state(pg)
    check('[닫기] ✕ 로 잠금 화면 닫힘 · 설정 안 열림', (not st['visible']) and (not st['modalOpen']))
    check('[닫기] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # 직접 등록한 비번 2580
    ctx, pg, errs = open_app(browser, base, 1368, 855, "localStorage.setItem('%s', '2580');" % PIN_KEY)
    pg.click('#gearBtn'); pg.wait_for_timeout(350)
    tap_pin(pg, '2580'); pg.wait_for_timeout(400)
    st = lock_state(pg)
    check('[비번 등록] 2580 으로 설정 열림', (not st['visible']) and st['modalOpen'] and '설정' in st['modalText'])
    pg.click('#relock'); pg.wait_for_timeout(300)
    pg.click('#gearBtn'); pg.wait_for_timeout(350)
    tap_pin(pg, '1004'); pg.wait_for_timeout(400)
    st = lock_state(pg)
    check('[비번 등록] 1004 로도 설정 열림', (not st['visible']) and st['modalOpen'])
    check('[비번 등록] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()

    # 등록한 3×3 패턴 0124 → 실제 포인터로 그려서 열기
    ctx, pg, errs = open_app(browser, base, 1368, 855, "localStorage.setItem('%s', '0124');" % PAT_KEY)
    pg.click('#gearBtn'); pg.wait_for_timeout(400)
    st = lock_state(pg)
    check('[패턴 등록] 첫 화면은 패턴 탭', st['visible'] and st['patVisible'])
    dots = pg.query_selector_all('#lkPatBox .hlk-patdot')
    boxes = [d.bounding_box() for d in dots]
    seq = [0, 1, 2, 4]
    c = lambda b: (b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    pg.mouse.move(*c(boxes[seq[0]]))
    pg.mouse.down()
    for i in seq[1:]:
        pg.mouse.move(*c(boxes[i]), steps=6)
        pg.wait_for_timeout(60)
    pg.mouse.up()
    pg.wait_for_timeout(500)
    st = lock_state(pg)
    check('[패턴 등록] 0124 패턴으로 설정 열림', (not st['visible']) and st['modalOpen'] and '설정' in st['modalText'],
          visible=st['visible'], pat=st['modalText'][:40])
    check('[패턴 등록] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()


def smoke_existing(browser, base):
    """기존 기능 유지 스모크 — 오늘의 한자 · 말뜻 퀴즈(r13 보기 균형 문구) · 어휘 모아보기 · 학습 달력."""
    ctx, pg, errs = open_app(browser, base, 1368, 855)
    check('[스모크] 오늘의 한자 홈', pg.query_selector('#view-home') is not None)
    pg.click('.tab[data-tab="quiz"]'); pg.wait_for_timeout(450)
    hint = pg.evaluate("() => (document.querySelector('.hintline') || {}).innerText || ''")
    opts = pg.evaluate("() => [...document.querySelectorAll('.options .opt .om')].map(e => e.textContent.trim())")
    check('[스모크] 말뜻 퀴즈 보기 4개', len(opts) == 4, opts=opts)
    check('[스모크] 말뜻 퀴즈 문구 유지', ('두 한자가' in hint or '이 한자들이' in hint) and '한자이' not in hint, hint=hint)
    pg.click('.tab[data-tab="vocab"]'); pg.wait_for_timeout(400)
    check('[스모크] 어휘 모아보기 열림', pg.query_selector('#view-vocab') is not None and pg.is_visible('#view-vocab'))
    pg.click('.tab[data-tab="cal"]'); pg.wait_for_timeout(400)
    check('[스모크] 학습 달력 열림', pg.query_selector('#view-cal') is not None and pg.is_visible('#view-cal'))
    check('[스모크] 가로 넘침 0', pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0)
    check('[스모크] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()


def static_checks():
    sw = (ROOT / 'sw.js').read_text(encoding='utf-8')
    check('sw.js 캐시 상수 r14', "const CACHE = '%s'" % CACHE_NAME in sw)
    check('sw.js 옛 r13 상수 없음', 'v1.2.0-r13\'' not in sw)
    src = (ROOT / 'index.html').read_text(encoding='utf-8')
    check('index.html 화면 버전 v1.2.0 유지', "const APP_VERSION = '1.2.0';" in src and 'content="1.2.0"' in src)
    check('index.html 내부 비상 번호 상수 1곳만 유지', src.count('1004') == 1, count=src.count('1004'))
    check('우드·크림 프레임 색 적용', '#DCAB72' in src and '#4A3E30' not in src)
    check('앰버 선택 탭 색 적용', '--amber-hi:#F0A560' in src)


def scenario_live(browser, url):
    for (w, h, shot) in [(1368, 855, 'hanja_lock_studio_1368.png'), (412, 915, 'hanja_lock_studio_412.png'),
                         (800, 1280, 'hanja_lock_studio_800.png')]:
        tag = '라이브 %dx%d' % (w, h)
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1,
                                  timezone_id='Asia/Seoul')
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url, wait_until='networkidle')
        pg.wait_for_timeout(1500)
        pg.click('#gearBtn')
        pg.wait_for_timeout(500)
        st = lock_state(pg)
        check('[%s] 라이브 설정 잠금 화면 열림' % tag, st['visible'] and st['title'] == '잠금을 풀어 주세요', title=st['title'])
        check('[%s] 라이브 1004 노출 0' % tag, '1004' not in st['sceneText'] and not st['sceneHTMLHas1004'] and visible_leak(pg) == [])
        check('[%s] 라이브 가로 넘침 0' % tag, st['overflowX'] <= 0 and st['sceneOverflowX'] <= 0,
              ox=st['overflowX'], sox=st['sceneOverflowX'])
        check('[%s] 라이브 화면 잘림 0' % tag,
              st['footInside'] and st['studioInside'] and st['sceneOverflowY'] <= 1,
              foot=st['foot'], studio=st['studio'], soy=st['sceneOverflowY'], vh=st['vh'])
        expect_wood_cream(tag, st)
        pg.screenshot(path=str(OUT / shot))
        report['shots'].append(shot)
        tap_pin(pg, '1004')
        pg.wait_for_timeout(500)
        st2 = lock_state(pg)
        check('[%s] 라이브 1004 로 설정 열림' % tag, (not st2['visible']) and st2['modalOpen'] and '설정' in st2['modalText'])
        check('[%s] 라이브 설정 글자에 1004 없음' % tag, '1004' not in st2['modalText'] and visible_leak(pg) == [])
        check('[%s] 라이브 화면 버전 v1.2.0' % tag, 'v1.2.0' in st2['modalText'])
        caches = pg.evaluate("async () => (await caches.keys())")
        check('[%s] 라이브 캐시 r14' % tag, CACHE_NAME in caches, caches=caches)
        check('[%s] 라이브 콘솔/페이지 오류 0' % tag, not errs, errs=errs[:3])
        ctx.close()

    # 라이브 스모크 — 퀴즈·어휘·달력 그대로
    ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=1, timezone_id='Asia/Seoul')
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='networkidle'); pg.wait_for_timeout(1500)
    pg.click('.tab[data-tab="quiz"]'); pg.wait_for_timeout(500)
    hint = pg.evaluate("() => (document.querySelector('.hintline') || {}).innerText || ''")
    opts = pg.evaluate("() => [...document.querySelectorAll('.options .opt .om')].map(e => e.textContent.trim())")
    check('[라이브 스모크] 말뜻 퀴즈 보기 4개', len(opts) == 4, opts=opts)
    check('[라이브 스모크] 말뜻 퀴즈 문구 유지', ('두 한자가' in hint or '이 한자들이' in hint) and '한자이' not in hint, hint=hint)
    pg.click('.tab[data-tab="vocab"]'); pg.wait_for_timeout(400)
    check('[라이브 스모크] 어휘 모아보기 열림', pg.is_visible('#view-vocab'))
    check('[라이브 스모크] 콘솔/페이지 오류 0', not errs, errs=errs[:3])
    ctx.close()


def main():
    live = '--live' in sys.argv
    static_checks()
    if live:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            scenario_live(browser, LIVE_URL)
            browser.close()
        out = OUT / 'hanja_r14_live_report.json'
    else:
        httpd, port = serve()
        base = 'http://127.0.0.1:%d/index.html' % port
        with sync_playwright() as p:
            browser = p.chromium.launch()
            lock_checks(browser, base, 1368, 855, shot='hanja_lock_studio_local_1368.png', cache_check=True)
            lock_checks(browser, base, 800, 1280, shot='hanja_lock_studio_local_800.png')
            lock_checks(browser, base, 412, 915, shot='hanja_lock_studio_local_412.png')
            extra_lock_checks(browser, base)
            smoke_existing(browser, base)
            browser.close()
        httpd.shutdown()
        out = OUT / 'hanja_r14_local_report.json'

    failed = [c for c in report['checks'] if not c['ok']]
    summary = {'total': len(report['checks']), 'passed': len(report['checks']) - len(failed), 'failed': len(failed)}
    report['summary'] = summary
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('SUMMARY', json.dumps(summary, ensure_ascii=False))
    if failed:
        for c in failed[:20]:
            print('FAILED:', c['name'])
    print('shots:', ', '.join(report['shots']))
    print('report:', out)
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
