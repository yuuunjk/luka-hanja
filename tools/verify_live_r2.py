#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 검증 — 하늘천 따지 v1.2.0 r2 (https://yuuunjk.github.io/luka-hanja/).

- sw.js 본문 캐시 이름 hanja-maltteut-v1.2.0-r2 · 버전 1.2.0
- 1368×855 · 1280×740 · 800×1280 · 412×915: 콘솔 오류 0, 가로 넘침 0, 한 화면(아래 잘림 0)
- 오늘의 한자·말뜻 퀴즈는 오늘 글자 어휘 3개로 고정, 과목 필터는 어휘 모아보기에서만
- 열기만 해서는 배운 한자 0 / 66자
- 설정 잠금(패턴/비밀번호 탭, 1004) → 잠금 설정·학습 기록 초기화·최신 판으로 새로고침 단추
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
CACHE_NAME = 'hanja-maltteut-v1.2.0-r2'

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


def main():
    try:
        sw = urllib.request.urlopen(LIVE + 'sw.js?_=' + str(int(now.timestamp())), timeout=30).read().decode('utf-8')
        check('라이브 sw.js 캐시 이름 v1.2.0-r2', CACHE_NAME in sw)
    except Exception as exc:  # noqa: BLE001
        check('라이브 sw.js 캐시 이름 v1.2.0-r2', False, error=str(exc)[:120])

    with sync_playwright() as p:
        browser = p.chromium.launch()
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
                shot(page, f'hanja_live_r2_quiz_{name}.png')
            page.click('.tab[data-tab="home"]')
            page.wait_for_timeout(300)
            if name in ('1368', '1280x740', '412'):
                shot(page, f'hanja_live_r2_home_{name}.png')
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
                shot(page, 'hanja_live_r2_settings_1368.png')
                page.click('#mDone')
                page.wait_for_timeout(200)
                page.click('.tab[data-tab="vocab"]')
                page.wait_for_timeout(400)
                check('라이브 — 과목 필터 보임(어휘 모아보기)', not page.eval_on_selector('#filters', 'e => e.hidden'))
                shot(page, 'hanja_live_r2_vocab_1368.png')
            ctx.close()
        browser.close()

    ok = sum(1 for c in report['checks'] if c['ok'])
    total = len(report['checks'])
    print(f'\n{ok}/{total} 통과 · 스크린샷 {len(report["shots"])}개')
    with open(os.path.join(ROOT, 'tools', '_report_live_r2.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
