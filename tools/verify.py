#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""하늘천 따지 v1.2.0 로컬 검증 — 1안 화선지 먹빛 서예 모던 + 다기기 구글 시트 동기화.

1368×855 · 800×1280 · 412×915 세 뷰포트에서
- 콘솔/페이지 오류 0, 가로 넘침 0, overflow:hidden 잘림 0, 글자 겹침 0
- 붓글씨 서체(BrushHanja) 로드 · 붓으로 그린 글자 폭 확인 · 說(U+8AAA)은 HanjaSerif 폴백
- 오늘의 한자: `오늘의 한자 · N일차 · 주제` 한 줄, 오른쪽 주제 구역 없음, 종이 위 天 낙관 없음,
  아래 단추는 `말뜻 퀴즈 풀기` 하나(어휘 모아보기 단추 없음), 어휘 카드 3개
- 내일 한자 미리보기 → 오늘로 돌아오기
- 말뜻 퀴즈 3문제(한자 조합 → 뜻), 정답 正 도장·오답 다시 고르기, 결과 → 다시 풀기
- 과목 필터: 그 과목 어휘만 남고 퀴즈 문제 수도 줄어듦
- 어휘 모아보기: 배운 한자/어휘만 누적, 0개일 때 안내, 검색
- 날짜가 바뀌면 오늘 진행만 초기화되고 배운 한자(learnedChars)는 남음
- 설정: 스텔스 키패드 잠금(틀린 번호 거절 · 비상 번호 1004 · 동기화 암호), 설정 모달 내용
- 구글 시트 동기화(로컬 목업): 다른 기기 기록 합집합 병합 · push 본문 · ping 상태 · 암호 오류 안내
- 서비스 워커 캐시 hanja-maltteut-v1.2.0-r1 + 오프라인 새로고침

스크린샷(downloads/): hanja_v120_home_1368.png, hanja_v120_quiz_1368.png,
  hanja_v120_vocab_1368.png, hanja_v120_home_412.png, hanja_v120_quiz_answered_1368.png,
  hanja_v120_settings_1368.png, hanja_v120_lock_1368.png, hanja_v120_home_800.png, hanja_v120_quiz_412.png
"""
import functools
import http.server
import json
import re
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
CACHE_NAME = 'hanja-maltteut-v1.2.0-r1'
EPOCH = datetime(2026, 12, 13, tzinfo=timezone(timedelta(hours=9)))
DATA = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
HANJA = {h['c']: h for h in DATA['hanja']}
BY_WORD = {w['w']: w for h in DATA['hanja'] for w in h['words']}


def day_index(dt):
    t = datetime(dt.year, dt.month, dt.day, tzinfo=timezone(timedelta(hours=9)))
    return round((t - EPOCH).days) % len(DATA['days'])


NOW = datetime.now(timezone(timedelta(hours=9)))
TODAY = DATA['days'][day_index(NOW)]
TODAY_CHAR = HANJA[TODAY['hanja'][0]]
NEXT_CHAR = HANJA[DATA['days'][(day_index(NOW) + 1) % len(DATA['days'])]['hanja'][0]]
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words']]
TODAY_MEANINGS = [w['m'] for w in TODAY_CHAR['words']]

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
    page.screenshot(path=str(OUT / name))
    report['shots'].append(name)


def serve():
    class Server(socketserver.TCPServer):
        allow_reuse_address = True
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


AUDIT = r"""() => {
  const vw = window.innerWidth, de = document.documentElement;
  const over = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (getComputedStyle(el).position === 'fixed') return;
    if (r.right > vw + 1 || r.left < -1) over.push({tag: el.tagName, cls: String(el.className).slice(0, 40),
      text: (el.textContent || '').trim().slice(0, 20)});
  });
  const cut = [];
  document.querySelectorAll('.view, .home-main, .q-main, .vbody, .focus, .grid, .vcard').forEach(el => {
    const cs = getComputedStyle(el);
    if ((cs.overflow === 'hidden' || cs.overflowY === 'hidden') && el.scrollHeight > el.clientHeight + 1) {
      const cr = el.getBoundingClientRect();
      const clipped = [...el.querySelectorAll('*')].filter(ch => {
        if (ch.children.length) return false;
        if (!(ch.textContent || '').trim()) return false;
        const r = ch.getBoundingClientRect();
        if (!r.width || !r.height) return false;
        return r.bottom > cr.bottom + 1 || r.top < cr.top - 1 || r.right > cr.right + 1 || r.left < cr.left - 1;
      }).map(ch => (ch.textContent || '').trim().slice(0, 18));
      if (clipped.length) cut.push({cls: String(el.className).slice(0, 24), sh: el.scrollHeight, ch: el.clientHeight, clipped});
    }
  });
  const scope = '.appbar *, .tabbar *, .focus-text *, .focus *, .sec-head *, .vcard *, .actions *, .qprog *, .tip *, .hanpair *, .q-head *, .qcard *, .opt *, .feedback *, .q-actions *, .vhead *, .vgroup *';
  const leaves = [...document.querySelectorAll(scope)]
    .filter(el => { const t = (el.textContent || '').trim(); return t && el.children.length === 0 && !el.closest('[aria-hidden="true"]'); });
  const boxes = leaves.map(el => ({el, r: el.getBoundingClientRect(), t: (el.textContent || '').trim().slice(0, 16)}));
  const overlap = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
    const ix = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
    const iy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (ix > 1.5 && iy > 1.5) overlap.push({a: a.t, b: b.t, ix: +ix.toFixed(1), iy: +iy.toFixed(1)});
  }
  return {vw, sw: de.scrollWidth, cw: de.clientWidth, over: over.slice(0, 8), cut, overlap: overlap.slice(0, 8),
          view: (() => { const v = document.querySelector('.view.on'); return v ? {cls: v.className, sh: v.scrollHeight, ch: v.clientHeight} : null; })()};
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
  // 글자의 잉크 폭(actualBoundingBox) — 같은 1em 이라도 서체마다 다릅니다.
  const ink = (font, text) => { c.font = font; const m = c.measureText(text);
    return +(m.actualBoundingBoxLeft + m.actualBoundingBoxRight).toFixed(2); };
  const glyph = document.getElementById('focusGlyph');
  const gs = glyph ? getComputedStyle(glyph) : null;
  return {
    brushLoaded: document.fonts.check('100px BrushHanja'),
    serifLoaded: document.fonts.check('100px HanSerif'),
    uiLoaded: document.fonts.check('16px BusanDandiGothic'),
    hanjaLoaded: document.fonts.check('100px HanjaSerif'),
    // 붓 서체로 그린 氣 는 한자 세리프와 잉크 모양이 다르다 → 붓글씨가 실제로 쓰였는지
    wBrush: ink('120px "BrushHanja", "HanjaSerif"', '氣'),
    wSerif: ink('120px "HanjaSerif"', '氣'),
    // 說 은 붓 서체에 없어 HanjaSerif 로 떨어진다 → 두 잉크 폭이 같아야 한다
    wShuoStack: ink('48px "BrushHanja", "HanjaSerif"', '說'),
    wShuoSerif: ink('48px "HanjaSerif"', '說'),
    glyphFont: gs ? gs.fontFamily : ''
  };
}"""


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


def main():
    httpd, port = serve()
    base = f'http://127.0.0.1:{port}/index.html'
    with sync_playwright() as p:
        browser = p.chromium.launch()
        main_ctx = None
        main_page = None

        # ── 1) 세 뷰포트 — 넘침·잘림·겹침·서체 ────────────────────────
        for name, w, h in VIEWPORTS:
            ctx = new_ctx(browser, w, h)
            page = ctx.new_page()
            errs = console_watch(page)
            page.goto(base, wait_until='networkidle')
            page.wait_for_timeout(600)
            a = page.evaluate(AUDIT)
            check(f'{name} 콘솔 오류 0', not errs, errs=errs[:4])
            check(f'{name} 가로 넘침 0', a['sw'] == a['cw'] == w, sw=a['sw'], cw=a['cw'])
            check(f'{name} 잘린 글자 0', not a['cut'], cut=a['cut'])
            check(f'{name} 글자 겹침 0', not a['overlap'], overlap=a['overlap'])
            check(f'{name} 넘친 요소 0', not a['over'], over=a['over'])
            f = page.evaluate(FONT_JS)
            check(f'{name} 붓 서체 로드', f['brushLoaded'] and f['serifLoaded'] and f['uiLoaded'] and f['hanjaLoaded'], **f)
            check(f'{name} 붓글씨 실제 사용(氣 잉크 폭 다름)', abs(f['wBrush'] - f['wSerif']) > 3, wBrush=f['wBrush'], wSerif=f['wSerif'])
            check(f'{name} 說은 HanjaSerif 폴백', abs(f['wShuoStack'] - f['wShuoSerif']) < 1.0, stack=f['wShuoStack'], serif=f['wShuoSerif'], fallback=True)
            check(f'{name} 히어로 글리프', page.inner_text('#focusGlyph') == TODAY_CHAR['c'], got=page.inner_text('#focusGlyph'))
            if name == '412':
                hdr = page.evaluate("""() => ({disp: getComputedStyle(document.querySelector('.learned')).display,
                  text: document.querySelector('.learned').textContent.replace(/\\s+/g, ' ').trim(),
                  right: +document.querySelector('.gear').getBoundingClientRect().right.toFixed(0)})""")
                check('412 헤더 — 배운 한자 N / 66자 보임', hdr['disp'] != 'none' and hdr['text'].endswith('/ 66자') and hdr['right'] <= 412, **hdr)
            if name == '1368':
                shot(page, 'hanja_v120_home_1368.png')
                main_ctx, main_page = ctx, page
            elif name == '800':
                shot(page, 'hanja_v120_home_800.png')
            else:
                shot(page, 'hanja_v120_home_412.png')
            if name != '1368':
                ctx.close()

        page = main_page
        page.wait_for_timeout(200)

        # ── 2) 오늘의 한자 — 1안 + 확정 다듬기 2가지 ─────────────────
        hd = page.evaluate("""() => {
          const q = s => document.querySelector(s);
          const acts = [...document.querySelectorAll('#homeActions button')].map(b => b.textContent.trim());
          const primary = [...document.querySelectorAll('#homeActions .btn.primary')].map(b => b.textContent.trim());
          return {
            eyebrow: (q('.eyebrow') ? q('.eyebrow').textContent.replace(/\\s+/g, ' ').trim() : ''),
            sideCap: !!q('.focus-side'), stamp: !!q('.stamp'), lint: !!q('.cheer'),
            hun: q('.hun') ? q('.hun').textContent.trim() : '',
            core: q('.core') ? q('.core').textContent.trim() : '',
            meta: q('.meta') ? q('.meta').textContent.replace(/\\s+/g, ' ').trim() : '',
            words: [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim()),
            meanings: [...document.querySelectorAll('.vcard .meaning')].map(e => e.textContent.trim()),
            acts, primary,
            hasVocabBtn: acts.some(t => t.indexOf('어휘 모아보기') >= 0),
            learnedN: q('#learnedN').textContent, learnedText: q('.learned').textContent.replace(/\\s+/g, ' ').trim(),
            version: document.querySelector('meta[name="application-version"]').content,
            heroCss: getComputedStyle(q('.glyph')).fontFamily,
            paper: getComputedStyle(document.body).backgroundColor
          };
        }""")
        expect_eb = f"오늘의 한자 · {TODAY['n']}일차 · {TODAY['t']}"
        check('머리 — 오늘의 한자 · N일차 · 주제', hd['eyebrow'] == expect_eb, got=hd['eyebrow'], want=expect_eb)
        check('머리 — 오른쪽 주제 구역 없음', not hd['sideCap'])
        check('머리 — 종이 위 天 낙관 없음', not hd['stamp'])
        check('머리 — 도령 안내줄 없음(1안)', not hd['lint'])
        check('훈음 표시', hd['hun'] == f"{TODAY_CHAR['hun']} {TODAY_CHAR['eum']}", got=hd['hun'])
        check('핵심 뜻 표시', hd['core'] == TODAY_CHAR['core'], got=hd['core'])
        check('어휘 3개', hd['words'] == TODAY_WORDS, got=hd['words'])
        check('어휘 뜻 3개', hd['meanings'] == TODAY_MEANINGS, got=hd['meanings'])
        check('아래 단추 — 말뜻 퀴즈 풀기 하나', len(hd['primary']) == 1 and '말뜻 퀴즈 풀기' in hd['primary'][0], primary=hd['primary'])
        check('아래 어휘 모아보기 단추 없음', not hd['hasVocabBtn'], acts=hd['acts'])
        check('아래 단추 총 2개 이하(내일 글자 글자단추 + 퀴즈)', len(hd['acts']) <= 2, acts=hd['acts'])
        check('헤더 배운 한자 N / 66자', hd['learnedText'].startswith(f'배운 한자 {hd["learnedN"]} / 66자'), text=hd['learnedText'])
        check('버전 1.2.0', hd['version'] == '1.2.0', got=hd['version'])
        check('붓 서체가 CSS에 연결됨', 'BrushHanja' in hd['heroCss'], css=hd['heroCss'])
        check('화선지 바탕 #F1EADB', hd['paper'].lower() in ('rgb(241, 234, 219)', '#f1eadb'), got=hd['paper'])

        # 1368 한 화면(스크롤 0)
        fit = page.evaluate("""() => {
          const v = document.querySelector('.view.on');
          return {vsh: v.scrollHeight, vch: v.clientHeight, docsh: document.documentElement.scrollHeight, ih: innerHeight,
                  actions: document.querySelector('.actions').getBoundingClientRect().bottom,
                  cardBottom: document.querySelector('.vcard').getBoundingClientRect().bottom};
        }""")
        check('1368 한 화면 — 오늘의 한자 넘침 없음', fit['vsh'] <= fit['vch'] + 1, **fit)

        # ── 3) 내일 한자 미리보기 → 오늘로 ──────────────────────────
        page.click('#homeActions [data-act="nextday"]')
        page.wait_for_timeout(250)
        pv = page.evaluate("""() => ({eb: document.querySelector('.eyebrow').textContent.replace(/\\s+/g,' ').trim(),
          hero: document.getElementById('focusGlyph').textContent,
          back: !!document.querySelector('#homeActions [data-act="today"]'),
          quiz: !!document.querySelector('#homeActions [data-act="quiz"]'),
          learned: document.getElementById('learnedN').textContent})""")
        check('미리보기 — 내일의 한자 · N일차', pv['eb'].startswith('내일의 한자') and f"{DATA['days'][(TODAY['n']) % len(DATA['days'])]['n']}일차" in pv['eb'], eb=pv['eb'])
        check('미리보기 — 내일 글자', pv['hero'] == NEXT_CHAR['c'], got=pv['hero'], want=NEXT_CHAR['c'])
        check('미리보기 — 오늘로 돌아가기 + 퀴즈 단추', pv['back'] and pv['quiz'])
        page.click('#homeActions [data-act="today"]')
        page.wait_for_timeout(250)
        back_eb = page.inner_text('.eyebrow').replace('\n', ' ')
        check('오늘로 돌아오기', back_eb.startswith('오늘의 한자'), eb=back_eb)

        # ── 4) 말뜻 퀴즈 ────────────────────────────────────────────
        page.click('.tab[data-tab="quiz"]')
        page.wait_for_timeout(300)
        q0 = page.evaluate("""() => {
          const tiles = [...document.querySelectorAll('.qcard .qt b')].map(e => e.textContent);
          const opts = [...document.querySelectorAll('.options .opt .om')].map(e => e.textContent.trim());
          return {step: document.querySelector('.q-head .step').textContent.trim(),
                  tiles, opts, total: document.querySelector('.qprog .big span').textContent.trim(),
                  hanpair: document.querySelector('.hanpair').textContent.trim()};
        }""")
        check('퀴즈 — 3문제', q0['total'] == '/ 3', got=q0['total'])
        check('퀴즈 — 1번째 문제', q0['step'] == '1번째 문제', got=q0['step'])
        check('퀴즈 — 보기 4개', len(q0['opts']) == 4, opts=q0['opts'])
        check('퀴즈 — 한자 조합 타일', len(q0['tiles']) >= 2, tiles=q0['tiles'])
        shot(page, 'hanja_v120_quiz_1368.png')

        # 정답 고르기 (정답 뜻 = 보기 중 하나)
        correct_idx = None
        shown = q0['opts']
        for i, om in enumerate(shown):
            if om in [w['m'] for w in BY_WORD.values()]:
                # 어떤 어휘의 뜻인지 → 정답인지 판별은 안내 문구로 확인
                pass
        # 정답은 같은 날 풀의 어휘 뜻 중 하나 — 화면에서 '맞았어요'가 나올 때까지 순서대로
        got_correct = False
        for i in range(4):
            page.click(f'.options .opt[data-opt="{i}"]')
            page.wait_for_timeout(180)
            fb = page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''
            shot_ans = i
            if '맞았어요' in fb:
                got_correct = True
                correct_idx = i
                break
            # 틀리면 '다시 고르기'로 되돌리고 다음 보기
            page.click('.q-actions [data-act="retry-pick"]')
            page.wait_for_timeout(160)
        check('퀴즈 — 정답 고르면 맞았어요', got_correct, idx=correct_idx)
        if got_correct:
            shot(page, 'hanja_v120_quiz_answered_1368.png')
            fb = page.evaluate("""() => ({
              stamp: document.querySelector('.feedback .stamp-sm').textContent,
              expl: document.querySelector('.feedback .expl').textContent.trim(),
              ex: document.querySelector('.fb-ex') ? document.querySelector('.fb-ex').textContent.trim() : '',
              cmp: document.querySelectorAll('.feedback .cmp').length,
              next: document.querySelector('.q-actions [data-act="next"]').textContent.trim()})""")
            check('퀴즈 — 정답 正 도장', fb['stamp'] == '正', got=fb['stamp'])
            check('퀴즈 — 해설·예문', len(fb['expl']) > 6 and '예문' in fb['ex'], expl=fb['expl'][:40], ex=fb['ex'][:30])
            check('퀴즈 — 헷갈리는 말 4개', fb['cmp'] == 4, got=fb['cmp'])
            check('퀴즈 — 다음 문제 단추', '다음 문제' in fb['next'] or '결과 보기' in fb['next'], got=fb['next'])

            # 오답 흐름: 다음 문제에서 일부러 틀린 보기
            page.click('.q-actions [data-act="next"]')
            page.wait_for_timeout(250)
            wrong_done = page.evaluate("""() => {
              const opts = [...document.querySelectorAll('.options .opt')];
              return opts.length;
            }""")
            # 두 번째 문제: 정답이 아닌 보기를 골라 오답 화면 확인
            n_opts = wrong_done
            wrong_ok = False
            for i in range(n_opts):
                page.click(f'.options .opt[data-opt="{i}"]')
                page.wait_for_timeout(140)
                txt = page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''
                if '한 번 더 볼까요' in txt:
                    wrong_ok = True
                    check('퀴즈 — 오답 표시·다시 고르기', page.query_selector('.q-actions [data-act="retry-pick"]') is not None)
                    page.click('.q-actions [data-act="retry-pick"]')
                    page.wait_for_timeout(160)
                    # 정답을 다시 골라 진행
                    break
                if '맞았어요' in txt:
                    break
            check('퀴즈 — 오답 흐름', wrong_ok, tried=n_opts)

            # 끝까지 풀어 결과 화면
            for _ in range(6):
                if page.query_selector('.q-result'):
                    break
                if not page.query_selector('.options .opt'):
                    break
                answered = False
                for i in range(4):
                    page.click(f'.options .opt[data-opt="{i}"]')
                    page.wait_for_timeout(120)
                    txt = page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''
                    if '맞았어요' in txt:
                        answered = True
                        page.click('.q-actions [data-act="next"]')
                        page.wait_for_timeout(200)
                        break
                    page.click('.q-actions [data-act="retry-pick"]')
                    page.wait_for_timeout(120)
                if not answered:
                    break
            res = page.evaluate("""() => {
              const r = document.querySelector('.q-result');
              return r ? {score: r.querySelector('.score').textContent.replace(/\\s+/g,' ').trim(),
                          retry: !!r.querySelector('[data-act="retry"]'),
                          vocab: !!r.querySelector('[data-act="vocab"]'),
                          msg: r.querySelector('.msg').textContent.trim()} : null;
            }""")
            check('퀴즈 — 결과 화면', bool(res) and res['retry'], res=res)
            if res:
                page.click('.q-result [data-act="retry"]')
                page.wait_for_timeout(250)
                check('퀴즈 — 다시 풀기', page.inner_text('.qprog .big b') == '1', got=page.inner_text('.qprog .big b'))

        # 퀴즈 기록이 quizHistory 에 남는지
        hist = page.evaluate(f"() => {{ const s = JSON.parse(localStorage.getItem('{KEY}')); return s.quizHistory || {{}}; }}")
        check('퀴즈 기록 quizHistory 저장', bool(hist), keys=list(hist)[:3])

        # ── 5) 과목 필터 ───────────────────────────────────────────
        page.click('.tab[data-tab="home"]')
        page.wait_for_timeout(200)
        page.click('#filters .chip[data-subj="국어"]')
        page.wait_for_timeout(300)
        fil = page.evaluate("""() => ({
          words: [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim()),
          eb: document.querySelector('.eyebrow').textContent.replace(/\\s+/g,' ').trim(),
          meta: document.querySelector('.meta') ? document.querySelector('.meta').textContent.replace(/\\s+/g,' ').trim() : '',
          empty: !!document.querySelector('.grid .empty')})""")
        korean = [w['w'] for w in TODAY_CHAR['words'] if w['s'] == '국어']
        check('과목 필터 — 국어 어휘만', fil['words'] == korean, got=fil['words'], want=korean)
        page.click('#filters .chip[data-subj="수학"]')
        page.wait_for_timeout(250)
        mathw = [w['w'] for w in TODAY_CHAR['words'] if w['s'] == '수학']
        if not mathw:
            check('과목 필터 — 없는 과목은 안내', page.query_selector('.grid .empty') is not None,
                  empty=page.query_selector('.grid .empty') is not None)
            page.click('.grid .empty [data-act="allsubj"]')
            page.wait_for_timeout(200)
            check('과목 필터 — 전체로 되돌리기', page.eval_on_selector('#filters .chip[data-subj="전체"]', 'e=>e.classList.contains("on")'))
        else:
            check('과목 필터 — 수학 어휘만', page.evaluate("[...document.querySelectorAll('.vcard .vword .w')].map(e=>e.textContent.trim())") == mathw)
            page.click('#filters .chip[data-subj="전체"]')
            page.wait_for_timeout(150)

        # ── 6) 어휘 모아보기 ────────────────────────────────────────
        page.click('.tab[data-tab="vocab"]')
        page.wait_for_timeout(300)
        v = page.evaluate("""() => ({sum: document.getElementById('vsum').textContent.replace(/\\s+/g,' ').trim(),
          groups: document.querySelectorAll('.vgrid .vgroup').length,
          rows: [...document.querySelectorAll('.vrow .vw b')].map(e => e.textContent.trim())})""")
        check('어휘 모아보기 — 배운 어휘만', all(w in v['rows'] for w in TODAY_WORDS), rows=v['rows'])
        check('어휘 모아보기 — 상단 합계', '지금까지 배운 한자' in v['sum'] and '어휘' in v['sum'], sum=v['sum'])
        shot(page, 'hanja_v120_vocab_1368.png')
        page.fill('#vsearch', TODAY_WORDS[0])
        page.wait_for_timeout(350)
        sr = page.evaluate("""() => ({rows: [...document.querySelectorAll('.vrow .vw b')].map(e => e.textContent.trim()),
          marks: document.querySelectorAll('.vrow mark').length})""")
        hit_rows = sr['rows']
        check('어휘 모아보기 — 검색', TODAY_WORDS[0] in hit_rows and sr['marks'] >= 1, got=sr)
        page.fill('#vsearch', '없는말zzz')
        page.wait_for_timeout(350)
        check('어휘 모아보기 — 검색 결과 없음 안내', page.query_selector('.vempty') is not None)
        page.fill('#vsearch', '')
        page.wait_for_timeout(300)

        # 412 어휘·퀴즈 스크린샷
        ctx412 = new_ctx(browser, 412, 915)
        p412 = ctx412.new_page()
        e412 = console_watch(p412)
        p412.goto(base, wait_until='networkidle')
        p412.wait_for_timeout(400)
        p412.click('.tab[data-tab="quiz"]')
        p412.wait_for_timeout(300)
        p412.click('.options .opt[data-opt="0"]')
        p412.wait_for_timeout(300)
        shot(p412, 'hanja_v120_quiz_412.png')
        a412 = p412.evaluate(AUDIT)
        check('412 퀴즈 넘침·겹침 0', not a412['over'] and not a412['overlap'] and a412['sw'] == 412, over=a412['over'], overlap=a412['overlap'])
        check('412 퀴즈 콘솔 오류 0', not e412, errs=e412[:3])
        ctx412.close()

        # ── 7) 설정 잠금 · 모달 ────────────────────────────────────
        page.click('.tab[data-tab="home"]')
        page.wait_for_timeout(150)
        page.click('#gearBtn')
        page.wait_for_timeout(250)
        lock = page.evaluate("""() => ({
          title: document.querySelector('.mhead h2').textContent,
          keys: document.querySelectorAll('#lkPad button').length,
          dots: document.querySelectorAll('#lkDots i').length,
          hint: document.querySelector('.lk-hint').textContent.replace(/\\s+/g, ' ').trim(),
          style: (() => { const b = document.querySelector('#lkPad button'); const cs = getComputedStyle(b);
            return {bg: cs.backgroundColor, border: cs.borderColor}; })()
        })""")
        check('설정 — 잠금 화면', lock['title'] == '설정 잠금' and lock['keys'] == 12, **{k: lock[k] for k in ('title', 'keys', 'dots')})
        check('설정 — 비상 번호 안내', '1004' in lock['hint'], hint=lock['hint'])
        shot(page, 'hanja_v120_lock_1368.png')
        # 틀린 번호
        for k in ['1', '2', '3', '4']:
            page.click(f'#lkPad [data-k="{k}"]')
        page.click('#lkPad [data-k="ok"]')
        page.wait_for_timeout(200)
        check('설정 — 틀린 번호 거절', page.inner_text('#lkMsg') == '비밀번호가 맞지 않아요', got=page.inner_text('#lkMsg'))
        check('설정 — 잠금 유지', page.eval_on_selector('#modal', 'e=>!e.hidden') and page.query_selector('#lkPad') is not None)
        # 스텔스 키패드: 누른 숫자가 배경·테두리 변화로 드러나지 않음
        before = page.evaluate("""() => { const b = document.querySelector('#lkPad [data-k="7"]'); const cs = getComputedStyle(b); return [cs.backgroundColor, cs.borderColor, cs.color, cs.boxShadow]; }""")
        page.click('#lkPad [data-k="7"]')
        page.wait_for_timeout(80)
        after = page.evaluate("""() => { const b = document.querySelector('#lkPad [data-k="7"]'); const cs = getComputedStyle(b); return [cs.backgroundColor, cs.borderColor, cs.color, cs.boxShadow]; }""")
        check('설정 — 스텔스 키패드(누름 표시 없음)', before == after, before=before, after=after)
        # 비상 번호 1004
        page.click('#lkPad [data-k="clear"]')
        for k in ['1', '0', '0', '4']:
            page.click(f'#lkPad [data-k="{k}"]')
        page.wait_for_timeout(300)
        st = page.evaluate("""() => ({title: document.querySelector('.mhead h2').textContent,
          url: document.getElementById('sheetUrlIn') !== null,
          urlPlaceholder: document.getElementById('sheetUrlIn') ? document.getElementById('sheetUrlIn').placeholder : '',
          keyInput: document.getElementById('sheetKeyIn') !== null,
          buttons: [...document.querySelectorAll('.mcard .mini')].map(b => b.textContent.trim()),
          steps: document.querySelector('.morebox') ? document.querySelector('.morebox').textContent : '',
          note: document.querySelector('.mnote') ? document.querySelector('.mnote').textContent.replace(/\\s+/g,' ').trim() : '',
          status: document.getElementById('syncState').textContent.trim()})""")
        check('설정 — 비상 번호로 열림', st['title'] == '설정', got=st['title'])
        check('설정 — 웹 앱 URL·암호 입력칸', st['url'] and 'scripts.google' not in st['urlPlaceholder'] and st['keyInput'], ph=st['urlPlaceholder'])
        check('설정 — 지금 동기화 단추', any('지금 동기화' in b for b in st['buttons']), buttons=st['buttons'])
        check('설정 — 연결 순서 안내(배포 관리)', '배포' in st['steps'], steps=st['steps'][:80])
        shot(page, 'hanja_v120_settings_1368.png')
        page.click('#mDone')
        page.wait_for_timeout(150)
        check('설정 — 닫기', page.eval_on_selector('#modal', 'e=>e.hidden'))

        # ── 8) 날짜가 바뀌어도 배운 한자 유지 ──────────────────────
        ctx_old = new_ctx(browser, 1368, 855, init=(
            "localStorage.setItem('hanja-maltteut-v1', JSON.stringify({v:2,date:'2026-12-01',"
            "seen:['空'],learned:{'공기':true},learnedChars:['空'],learnedDays:{'2026-12-01':{n:1,chars:['空'],at:1}},"
            "quizHistory:{'2026-12-01':{answered:{'공기':'correct'},correct:1,wrong:0,total:3,finished:false,at:1}},"
            "tab:'home',char:'空',offset:0,subject:'전체',quiz:{answered:{'공기':'correct'},round:0,finished:false},savedAt:1}))"))
        p_old = ctx_old.new_page()
        p_old.goto(base, wait_until='networkidle')
        p_old.wait_for_timeout(500)
        roll = p_old.evaluate(f"""() => {{ const s = JSON.parse(localStorage.getItem('{KEY}'));
          return {{date: s.date, seen: s.seen, quiz: s.quiz, chars: s.learnedChars,
                   history: Object.keys(s.quizHistory), days: Object.keys(s.learnedDays)}}; }}""")
        check('날짜 변경 — 오늘 진행 초기화', roll['seen'] == [TODAY_CHAR['c']] and not roll['quiz']['answered'], seen=roll['seen'], quiz=roll['quiz'])
        check('날짜 변경 — 배운 한자 유지', '空' in roll['chars'], chars=roll['chars'])
        check('날짜 변경 — 지난 기록 유지', '2026-12-01' in roll['history'] and '2026-12-01' in roll['days'], history=roll['history'], days=roll['days'])
        ctx_old.close()

        # ── 9) 구글 시트 동기화 (로컬 목업) ─────────────────────────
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
        p_sync.wait_for_timeout(2500)
        sync = p_sync.evaluate(f"""() => {{ const s = JSON.parse(localStorage.getItem('{KEY}'));
          return {{chars: s.learnedChars, learned: Object.keys(s.learned), days: Object.keys(s.learnedDays),
                   history: Object.keys(s.quizHistory), header: document.getElementById('learnedN').textContent}}; }}""")
        check('동기화 — 다른 기기 한자 합집합', NEXT_CHAR['c'] in sync['chars'] and TODAY_CHAR['c'] in sync['chars'], chars=sync['chars'])
        check('동기화 — 다른 기기 어휘 합집합', TODAY_WORDS[0] in sync['learned'], learned=sync['learned'][:4])
        check('동기화 — 날짜별 기록 받기', '2026-12-12' in sync['days'] and '2026-12-12' in sync['history'], days=sync['days'], history=sync['history'])
        check('동기화 — 헤더 배운 한자 반영', int(sync['header']) >= 2, header=sync['header'])
        check('동기화 — push 전송(no-cors)', len(pushes) >= 1, pushes=len(pushes))
        if pushes:
            body = json.loads(pushes[0])
            check('동기화 — push 본문에 배운 한자', isinstance(body.get('learnedChars'), list) and len(body['learnedChars']) >= 2,
                  keys=list(body)[:8], chars=body.get('learnedChars'))
            check('동기화 — push 암호 전달', body.get('key') == '1004', key=body.get('key'))
            check('동기화 — push 에 개인정보 없음', 'name' not in body and 'phone' not in body, keys=list(body))
        check('동기화 — 콘솔 오류 0', not err_sync, errs=err_sync[:3])

        # 설정 모달의 [지금 동기화] + 상태 문구
        p_sync.click('#gearBtn')
        p_sync.wait_for_timeout(200)
        for k in ['1', '0', '0', '4']:
            p_sync.click(f'#lkPad [data-k="{k}"]')
        p_sync.wait_for_timeout(250)
        p_sync.click('#sheetSync')
        p_sync.wait_for_timeout(2200)
        line = p_sync.inner_text('#syncState')
        check('동기화 — 지금 동기화 상태 문구', '동기화' in line and '❌' not in line, line=line)
        shot(p_sync, 'hanja_v120_settings_synced_1368.png')
        # 연결 확인(ping) — 암호가 틀리면 안내
        bad_key['on'] = True
        p_sync.click('#sheetTest')
        p_sync.wait_for_timeout(900)
        line2 = p_sync.inner_text('#syncState')
        check('동기화 — 암호 오류 안내', '동기화 암호가 맞지 않아요' in line2, line=line2)
        bad_key['on'] = False
        p_sync.click('#sheetTest')
        p_sync.wait_for_timeout(900)
        line3 = p_sync.inner_text('#syncState')
        check('동기화 — 연결 확인 성공', '연결됨' in line3 and '배운 한자' in line3, line=line3)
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

        # ── 10) 서비스 워커 캐시 · 오프라인 ────────────────────────
        ctx_sw = new_ctx(browser, 412, 915)
        p_sw = ctx_sw.new_page()
        p_sw.goto(base, wait_until='networkidle')
        p_sw.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
        p_sw.wait_for_timeout(1200)
        names = p_sw.evaluate("() => caches.keys()")
        check('캐시 이름 v1.2.0-r1', CACHE_NAME in names, names=names)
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
            p_sw.wait_for_timeout(900)
            off = p_sw.evaluate("""() => ({title: document.title, glyph: document.getElementById('focusGlyph') ? document.getElementById('focusGlyph').textContent : '',
                 cards: document.querySelectorAll('.vcard').length})""")
            check('오프라인 새로고침', off['cards'] == 3 and off['glyph'] == TODAY_CHAR['c'], **off)
        except Exception as exc:  # noqa: BLE001
            check('오프라인 새로고침', False, error=str(exc)[:120])
        finally:
            ctx_sw.set_offline(False)
            ctx_sw.close()

        # ── 11) 아이콘(기존 유지) ─────────────────────────────────
        ico = main_page.evaluate("""() => ({icon: document.querySelector('link[rel="icon"]').getAttribute('href'),
          apple: document.querySelector('link[rel="apple-touch-icon"]').getAttribute('href'),
          seal: document.querySelector('.seal').textContent})""")
        check('PWA 아이콘 기존 유지', ico['icon'] == './icons/icon-192.png' and ico['apple'] == './icons/apple-touch-icon.png', **ico)
        check('헤더 漢 인장 유지', ico['seal'] == '漢', seal=ico['seal'])

        main_page.wait_for_timeout(100)
        browser.close()
    httpd.shutdown()

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print(f'\n{ok}/{total} 통과 · 스크린샷 {len(report["shots"])}개')
    (ROOT / 'tools' / '_report_v120.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
