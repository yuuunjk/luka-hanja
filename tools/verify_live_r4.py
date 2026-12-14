#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 검증 — 하늘천 따지 v1.2.0 r4 (https://yuuunjk.github.io/luka-hanja/).

- sw.js 본문 캐시 이름 hanja-maltteut-v1.2.0-r4 · 버전 1.2.0
- 1368×855 · 1280×740 · 800×1280 · 412×915: 콘솔 오류 0, 가로 넘침 0, 한 화면(아래 잘림 0)
- 오늘의 한자·말뜻 퀴즈는 오늘 화면 어휘로 고정, 과목 필터는 어휘 모아보기에서만
- 열기만 해서는 배운 한자 0 / 66자
- 설정 잠금(패턴/비밀번호 탭, 1004) → 잠금 설정·학습 기록 초기화·최신 판으로 새로고침 단추
- 2바퀴 순환(날짜 고정·1바퀴 완료 상태): 氣 → 기체·기후·용기, 퀴즈도 그 3개, 어휘 모아보기 6줄
- **퀴즈 완료 흔적** — 탭 4개(학습 달력) · 퀴즈 전 배지 없음/오늘 칸 점선 → 퀴즈 뒤 `✓ 오늘 퀴즈 완료 · 3/3`·금빛 칸·✓·점수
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
TODAY_WORDS = [w['w'] for w in TODAY_CHAR['words'][:3]]   # 1바퀴 3개
CACHE_NAME = 'hanja-maltteut-v1.2.0-r4'

report = {'checks': [], 'shots': []}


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


FIT = r"""() => {
  const v = document.querySelector('.view.on');
  const a = document.querySelector('.actions .btn.primary'), nb = document.querySelector('#homeActions .nextup');
  const m = document.querySelector('.q-main'), qa = document.querySelector('.q-actions');
  return {ih: innerHeight, docsh: document.documentElement.scrollHeight,
    vsh: v ? v.scrollHeight : 0, vch: v ? v.clientHeight : 0,
    btn: a ? Math.round(a.getBoundingClientRect().bottom) : null,
    next: nb ? Math.round(nb.getBoundingClientRect().bottom) : null,
    msh: m ? m.scrollHeight : 0, mch: m ? m.clientHeight : 0,
    qab: qa ? Math.round(qa.getBoundingClientRect().bottom) : null};
}"""



TRACE_JS = r"""() => {
  const grid = document.getElementById('calgrid');
  const cells = [...(grid ? grid.querySelectorAll('.cday') : [])];
  const done = cells.filter(c => c.classList.contains('is-done'));
  const today = cells.filter(c => c.classList.contains('is-today'));
  return {tabs: document.querySelectorAll('.tab').length,
    tabNames: [...document.querySelectorAll('.tab')].map(b => b.textContent.trim()),
    done: done.length, today: today.length,
    doneText: done.map(c => c.textContent.replace(/\s+/g, ' ').trim()),
    sum: (document.getElementById('calsum') || {}).textContent || '',
    note: (document.getElementById('calnote') || {}).textContent || '',
    dashed: today.length ? getComputedStyle(today[0]).borderTopStyle : ''};
}"""


def answer_all(page):
    for _ in range(8):
        if page.query_selector('.q-result'):
            break
        if not page.query_selector('.qcard .qtiles'):
            break
        ok = False
        for i in range(4):
            page.click(f'.options .opt[data-opt="{i}"]')
            page.wait_for_timeout(130)
            if '맞았어요' in (page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''):
                ok = True
                page.click('.q-actions [data-act="next"]')
                page.wait_for_timeout(220)
                break
            page.click('.q-actions [data-act="retry-pick"]')
            page.wait_for_timeout(120)
        if not ok:
            break


def trace_live(browser):
    """퀴즈 완료 흔적 — 라이브에서 배지·음영·학습 달력."""
    init = ("(() => { localStorage.removeItem('hanja-maltteut-v1');"
            " localStorage.removeItem('hanja-maltteut-sync'); })();")
    for name, w, h in [('1368', 1368, 855), ('1280x740', 1280, 740), ('412', 412, 915)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        ctx.add_init_script(init)
        page = ctx.new_page()
        errs = []
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.goto(LIVE + '?r4trace=' + str(int(now.timestamp())), wait_until='networkidle', timeout=60000)
        page.wait_for_timeout(900)
        tr0 = page.evaluate(TRACE_JS)
        check(f'라이브 {name} 탭 4개(학습 달력)', tr0['tabs'] == 4 and '학습 달력' in tr0['tabNames'], tabs=tr0['tabNames'])
        check(f'라이브 {name} 퀴즈 전 — 배지 없음', page.query_selector('.qbadge') is None)
        page.click('.tab[data-tab="cal"]')
        page.wait_for_timeout(400)
        c0 = page.evaluate(TRACE_JS)
        check(f'라이브 {name} 달력 — 오늘 1칸·완료 0칸', c0['today'] == 1 and c0['done'] == 0, **{k: c0[k] for k in ('today', 'done')})
        check(f'라이브 {name} 달력 — 오늘 칸 점선', c0['dashed'] == 'dashed', style=c0.get('dashed'))
        check(f'라이브 {name} 달력 — 다음 달 잠김', page.eval_on_selector('#calNext', 'e => e.disabled') is True)
        page.click('.tab[data-tab="quiz"]')
        page.wait_for_timeout(400)
        answer_all(page)
        page.wait_for_timeout(350)
        check(f'라이브 {name} 퀴즈 완료', bool(page.query_selector('.q-result')))
        page.click('.tab[data-tab="home"]')
        page.wait_for_timeout(350)
        badge = page.inner_text('.qbadge') if page.query_selector('.qbadge') else ''
        check(f'라이브 {name} 홈 — 완료 배지', badge.replace('\n', ' ').strip() == '오늘 퀴즈 완료 · 3/3', badge=badge)
        check(f'라이브 {name} 홈 — 완료 음영', page.eval_on_selector('#view-home', 'e => e.classList.contains("qdone")') is True)
        fit = page.evaluate(FIT)
        check(f'라이브 {name} 홈 — 배지 붙어도 한 화면', fit['docsh'] <= fit['ih'] and fit['vsh'] <= fit['vch'] + 1
              and fit['btn'] is not None and fit['btn'] <= fit['ih'] - 2, **fit)
        if name == '1368':
            shot(page, 'hanja_quiz_done_home_1368.png')
        if name == '1280x740':
            shot(page, 'hanja_quiz_done_home_1280x740.png')
        page.click('.tab[data-tab="cal"]')
        page.wait_for_timeout(400)
        c1 = page.evaluate(TRACE_JS)
        check(f'라이브 {name} 달력 — 오늘 금빛 완료', c1['done'] == 1 and c1['today'] == 1, **{k: c1[k] for k in ('done', 'today')})
        check(f'라이브 {name} 달력 — ✓·점수', bool(c1['doneText']) and '3/3' in c1['doneText'][0].replace(' ', ''), text=c1['doneText'])
        check(f'라이브 {name} 달력 — 요약 1일', '퀴즈 완료 1일' in c1['sum'], sum=c1['sum'])
        check(f'라이브 {name} 달력 — 오늘 완료 안내', '오늘 3/3' in c1['note'], note=c1['note'])
        ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,"
                           " bottom: Math.round(document.querySelector('.cal-card').getBoundingClientRect().bottom), ih: innerHeight})")
        check(f'라이브 {name} 달력 — 넘침·잘림 없음', ov['sw'] == ov['cw'] and ov['bottom'] <= ov['ih'], **ov)
        if name == '1368':
            shot(page, 'hanja_quiz_done_cal_1368.png')
        check(f'라이브 {name} 콘솔 오류 0', not errs, errs=errs[:3])
        ctx.close()


def main():
    try:
        sw = urllib.request.urlopen(LIVE + 'sw.js?_=' + str(int(now.timestamp())), timeout=30).read().decode('utf-8')
        check('라이브 sw.js 캐시 이름 v1.2.0-r4', CACHE_NAME in sw)
    except Exception as exc:  # noqa: BLE001
        check('라이브 sw.js 캐시 이름 v1.2.0-r4', False, error=str(exc)[:120])

    with sync_playwright() as p:
        browser = p.chromium.launch()
        trace_live(browser)
        for name, w, h in [('1368', 1368, 855), ('1280x740', 1280, 740), ('800', 800, 1280), ('412', 412, 915)]:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
            page = ctx.new_page()
            errs = []
            page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            page.on('pageerror', lambda e: errs.append(str(e)))
            page.goto(LIVE + '?r2live=' + str(int(now.timestamp())), wait_until='networkidle', timeout=60000)
            page.wait_for_timeout(800)
            check(f'{name} 콘솔 오류 0', not errs, errs=errs[:4])
            check(f'{name} 가로 넘침 0', page.evaluate('() => document.documentElement.scrollWidth === innerWidth'),
                  sw=page.evaluate('() => document.documentElement.scrollWidth'))
            check(f'{name} 히어로 글리프', page.inner_text('#focusGlyph') == TODAY_CHAR['c'], got=page.inner_text('#focusGlyph'))
            cards = page.evaluate("() => [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim())")
            check(f'{name} 오늘 어휘 3개', cards == TODAY_WORDS, got=cards)
            check(f'{name} 과목 필터 숨김(오늘의 한자)', page.eval_on_selector('#filters', 'e => e.hidden'))
            check(f'{name} 배운 한자 0 / 66자', page.inner_text('#learnedN') == '0' and '/ 66자' in page.inner_text('.learned'),
                  text=page.inner_text('.learned').replace('\n', ' '))
            fit = page.evaluate(FIT)
            check(f'{name} 오늘의 한자 — 한 화면(아래 잘림 0)',
                  fit['docsh'] <= fit['ih'] and fit['vsh'] <= fit['vch'] + 1
                  and fit['btn'] is not None and fit['btn'] <= fit['ih'] - 2
                  and (fit['next'] is None or fit['next'] <= fit['ih'] - 2), **fit)
            page.click('.tab[data-tab="quiz"]')
            page.wait_for_timeout(400)
            q = page.evaluate("""() => ({total: document.querySelector('.qprog .big span').textContent.trim(),
              tiles: [...document.querySelectorAll('.qcard .qt b')].map(e => e.textContent)})""")
            check(f'{name} 퀴즈 3문제', q['total'] == '/ 3', got=q['total'])
            check(f'{name} 퀴즈 — 오늘 글자', TODAY_CHAR['c'] in q['tiles'], tiles=q['tiles'])
            for i in range(4):
                page.click(f'.options .opt[data-opt="{i}"]')
                page.wait_for_timeout(150)
                if '맞았어요' in (page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''):
                    break
                page.click('.q-actions [data-act="retry-pick"]')
                page.wait_for_timeout(120)
            page.wait_for_timeout(300)
            qfit = page.evaluate(FIT)
            check(f'{name} 말뜻 퀴즈 — 한 화면(피드백까지)',
                  qfit['docsh'] <= qfit['ih'] and qfit['msh'] <= qfit['mch'] + 1
                  and (qfit['qab'] is None or qfit['qab'] <= qfit['ih'] - 2), **qfit)
            if name in ('1368', '1280x740'):
                shot(page, f'hanja_live_r3_quiz_{name}.png')
            page.click('.tab[data-tab="home"]')
            page.wait_for_timeout(300)
            if name in ('1368', '1280x740', '412'):
                shot(page, f'hanja_live_r3_home_{name}.png')
            if name == '1368':
                # 설정 잠금 · 새 단추들
                page.click('#gearBtn')
                page.wait_for_timeout(300)
                lock = page.evaluate("""() => ({title: document.querySelector('.mhead h2').textContent,
                  tabs: [...document.querySelectorAll('#lkTabs button')].map(b => b.textContent.trim()),
                  keys: document.querySelectorAll('#lkPad button').length,
                  hint: document.querySelector('.lk-hint').textContent.replace(/\\s+/g, ' ').trim()})""")
                check('라이브 잠금 — 패턴/비밀번호 두 방식', len(lock['tabs']) == 2 and lock['keys'] == 12, **{k: lock[k] for k in ('tabs', 'keys')})
                check('라이브 잠금 — 비상 번호 안내', '1004' in lock['hint'], hint=lock['hint'])
                for d in '1004':
                    page.click(f'#lkPad [data-k="{d}"]')
                    page.wait_for_timeout(70)
                page.wait_for_timeout(500)
                check('라이브 잠금 — 1004 로 열림', page.inner_text('.mhead h2') == '설정', got=page.inner_text('.mhead h2'))
                sm = page.evaluate("""() => ({sections: [...document.querySelectorAll('.mbody .sec .lg')].map(e => e.textContent.trim()),
                  buttons: [...document.querySelectorAll('.mbody .mini')].map(b => b.textContent.trim()),
                  pin: !!document.getElementById('pinEdit'), pat: !!document.getElementById('patEdit'),
                  reset: !!document.getElementById('resetProgress'), refresh: !!document.getElementById('hardRefresh')})""")
                check('라이브 설정 — 잠금 설정 구역', any('잠금' in s for s in sm['sections']) and sm['pin'] and sm['pat'], sections=sm['sections'])
                check('라이브 설정 — 학습 기록 초기화·새로고침 단추', sm['reset'] and sm['refresh']
                      and any('학습 기록 초기화' in b for b in sm['buttons'])
                      and any('최신 판으로 새로고침' in b for b in sm['buttons']), buttons=sm['buttons'])
                shot(page, 'hanja_live_r3_settings_1368.png')
                page.click('#mDone')
                page.wait_for_timeout(200)
                page.click('.tab[data-tab="vocab"]')
                page.wait_for_timeout(400)
                check('라이브 — 과목 필터 보임(어휘 모아보기)', not page.eval_on_selector('#filters', 'e => e.hidden'))
                shot(page, 'hanja_live_r3_vocab_1368.png')
            ctx.close()

        # ── 라이브 2바퀴 순환 — 날짜 고정 · 1바퀴 완료 상태 ──────────
        ALL_CHARS = [h['c'] for h in DATA['hanja']]
        CYCLE1 = [w for h in DATA['hanja'] for w in h['words'][:3]]
        ALL_WORDS = [w['w'] for h in DATA['hanja'] for w in h['words']]
        st = {'v': 2, 'date': '2027-02-17', 'seen': [], 'learned': {w['w']: True for w in CYCLE1},
              'learnedChars': ALL_CHARS, 'learnedDays': {}, 'quizHistory': {}, 'tab': 'home', 'char': None,
              'today': None, 'offset': 0, 'subject': '전체',
              'quiz': {'answered': {}, 'round': 0, 'finished': False}, 'savedAt': 1}
        init = ("(() => { const FIXED = new Date('2027-02-17T12:00:00Z').getTime();"
                " class D extends Date { constructor(...a) { if (a.length) super(...a); else super(FIXED); }"
                " static now() { return FIXED; } }"
                " window.Date = D;"
                " localStorage.setItem('hanja-maltteut-v1', JSON.stringify(" + json.dumps(st, ensure_ascii=False) + ")); })();")
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=1)
        ctx.add_init_script(init)
        page = ctx.new_page()
        errs = []
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.goto(LIVE + '?r3c2=' + str(int(now.timestamp())), wait_until='networkidle', timeout=60000)
        page.wait_for_timeout(900)
        check('라이브 2바퀴 — 콘솔 오류 0', not errs, errs=errs[:3])
        check('라이브 2바퀴 — 글자 氣', page.inner_text('#focusGlyph') == '氣', got=page.inner_text('#focusGlyph'))
        cards = page.evaluate("() => [...document.querySelectorAll('.vcard .vword .w')].map(e => e.textContent.trim())")
        check('라이브 2바퀴 — 안 배운 어휘 3개', cards == ['기체', '기후', '용기'], got=cards)
        check('라이브 2바퀴 — 배지', '2바퀴' in page.inner_text('.eyebrow'), eyebrow=page.inner_text('.eyebrow'))
        page.click('.tab[data-tab="quiz"]')
        page.wait_for_timeout(400)
        check('라이브 2바퀴 퀴즈 — 3문제', page.inner_text('.qprog .big span').strip() == '/ 3',
              got=page.inner_text('.qprog .big span'))
        for _ in range(8):
            if page.query_selector('.q-result'):
                break
            done = False
            for i in range(4):
                page.click(f'.options .opt[data-opt="{i}"]')
                page.wait_for_timeout(140)
                if '맞았어요' in (page.inner_text('.feedback .fb-top') if page.query_selector('.feedback') else ''):
                    done = True
                    page.click('.q-actions [data-act="next"]')
                    page.wait_for_timeout(250)
                    break
                page.click('.q-actions [data-act="retry-pick"]')
                page.wait_for_timeout(120)
            if not done:
                break
        page.wait_for_timeout(300)
        lw = page.evaluate("() => { try { return Object.keys(JSON.parse(localStorage.getItem('hanja-maltteut-v1')).learned).length; } catch (e) { return 0; } }")
        check('라이브 2바퀴 퀴즈 완료 — 어휘 201개', lw == 201, got=lw)
        page.click('.tab[data-tab="vocab"]')
        page.wait_for_timeout(400)
        rows = page.evaluate("() => [...document.querySelectorAll('.vgroup:first-child .vrow .vw b')].map(e => e.textContent.trim())")
        check('라이브 2바퀴 어휘 모아보기 — 6줄', rows == ['공기', '기온', '기분', '기체', '기후', '용기'], rows=rows)
        shot(page, 'hanja_live_r3_cycle2_vocab_1368.png')
        page.click('.tab[data-tab="home"]')
        page.wait_for_timeout(300)
        shot(page, 'hanja_live_r3_cycle2_1368.png')
        ctx.close()
        # 정복 화면
        st2 = dict(st)
        st2['learned'] = {w: True for w in ALL_WORDS}
        init2 = ("(() => { const FIXED = new Date('2027-02-17T12:00:00Z').getTime();"
                 " class D extends Date { constructor(...a) { if (a.length) super(...a); else super(FIXED); }"
                 " static now() { return FIXED; } }"
                 " window.Date = D;"
                 " localStorage.setItem('hanja-maltteut-v1', JSON.stringify(" + json.dumps(st2, ensure_ascii=False) + ")); })();")
        ctx = browser.new_context(viewport={'width': 412, 'height': 915}, device_scale_factor=1)
        ctx.add_init_script(init2)
        page = ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.goto(LIVE + '?r3done=' + str(int(now.timestamp())), wait_until='networkidle', timeout=60000)
        page.wait_for_timeout(900)
        check('라이브 정복 — 漢', page.inner_text('#focusGlyph') == '漢', got=page.inner_text('#focusGlyph'))
        check('라이브 정복 — 콘솔 오류 0', not errs, errs=errs[:3])
        shot(page, 'hanja_live_r3_done_412.png')
        ctx.close()
        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print(f'\n{ok}/{total} 통과 · 스크린샷 {len(report["shots"])}개')
    with open(os.path.join(ROOT, 'tools', '_report_live_r4.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
