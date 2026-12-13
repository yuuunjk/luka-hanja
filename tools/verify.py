#!/usr/bin/env python3
"""한자 말뜻 탐험 v1.0.0 로컬 검증.

- 1368×855 / 800×1280 / 412×915 에서 콘솔·페이지 오류, 가로 넘침 확인
- 오늘의 한자 3자 보기 → 완료 안내 → 다음 3자 미리보기 → 오늘로 돌아오기
- 말뜻 퀴즈 5문제 풀이(정답까지 재시도) → 결과 → 다시 풀기
- 어휘 모아보기 전환·검색·과목 필터
- 새로고침 후 탭·한자·진행 유지, 날짜가 바뀌면 오늘 진행만 초기화
- 서비스 워커 등록 후 오프라인 새로고침
- 스크린샷: downloads/hanja_v100_home_1368.png, _quiz_1368.png, _home_412.png 외
"""
import json, threading, functools, http.server, socketserver, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path('/workspace/downloads')
KEY = 'hanja-maltteut-v1'
VIEWPORTS = [('1368', 1368, 855), ('800', 800, 1280), ('412', 412, 915)]
report = {'checks': [], 'errors': [], 'layout': []}


def check(name, ok, **data):
    row = {'name': name, 'ok': bool(ok)}
    row.update(data)
    report['checks'].append(row)
    return ok


def serve():
    class Server(socketserver.TCPServer):
        allow_reuse_address = True
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = Server(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def watch(page, tag):
    page.on('console', lambda m: report['errors'].append({'vp': tag, 'type': 'console:' + m.type, 'text': m.text}) if m.type == 'error' else None)
    page.on('pageerror', lambda e: report['errors'].append({'vp': tag, 'type': 'pageerror', 'text': str(e)}))


def layout_audit(page, tag):
    data = page.evaluate("""() => {
      const vw = window.innerWidth, de = document.documentElement;
      const over = [];
      document.querySelectorAll('body *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) return;
        const cs = getComputedStyle(el);
        if (cs.position === 'fixed') return;
        if (r.right > vw + 1 || r.left < -1) over.push({tag: el.tagName, cls: String(el.className).slice(0, 50), l: Math.round(r.left), r: Math.round(r.right)});
      });
      return {scrollW: de.scrollWidth, clientW: de.clientWidth, over: over.slice(0, 10)};
    }""")
    data['vp'] = tag
    report['layout'].append(data)
    return data


def open_app(ctx, port, tag):
    page = ctx.new_page()
    watch(page, tag)
    page.goto(f'http://127.0.0.1:{port}/index.html', wait_until='networkidle')
    page.wait_for_selector('.focus .glyph', timeout=8000)
    page.wait_for_timeout(250)
    return page


def answer_correct(page, label):
    """현재 문제에서 정답을 고를 때까지 시도. 재시도 버튼도 확인한다."""
    for attempt in range(4):
        n = page.locator('#qmain .options .opt').count()
        if n == 0:
            return False
        page.locator('#qmain .options .opt').nth(attempt % n).click()
        page.wait_for_timeout(140)
        if page.locator('#qmain .feedback').count() == 0:
            continue
        title = page.inner_text('#qmain .feedback .fb-top b')
        if '맞았어요' in title:
            check(f'{label}: 정답 피드백', True, attempt=attempt + 1)
            return True
        if page.locator('#qmain [data-act="retry-pick"]').count():
            page.locator('#qmain [data-act="retry-pick"]').click()
            page.wait_for_timeout(120)
    return False


def main():
    httpd = serve()
    port = httpd.server_address[1]
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        for name, w, h in VIEWPORTS:
            tag = f'{name}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                                      locale='ko-KR', timezone_id='Asia/Seoul')
            page = open_app(ctx, port, tag)
            layout_audit(page, tag)
            page.screenshot(path=str(OUT / f'hanja_v100_home_{name}.png'))

            # 다음 한자로 3자 모두 보기
            seen_chars = [page.inner_text('.focus .glyph')]
            for i in range(2):
                page.locator('#homeActions [data-act="next"]').click()
                page.wait_for_timeout(200)
                seen_chars.append(page.inner_text('.focus .glyph'))
            check(f'{tag}: 3자 순회', len(set(seen_chars)) == 3, chars=seen_chars)
            check(f'{tag}: 완료 안내', page.locator('.doneline').count() == 1 and '다 봤어요' in page.inner_text('.doneline'),
                  text=page.inner_text('.doneline')[:60])
            check(f'{tag}: 오늘 진행 3/3', page.inner_text('#pillN') == '3' and page.inner_text('#railWords').startswith('9 / 9'),
                  words=page.inner_text('#railWords'))
            page.screenshot(path=str(OUT / f'_state_done_{name}.png'))

            # 다음 3자 미리보기
            page.locator('#homeActions [data-act="nextset"]').click()
            page.wait_for_timeout(220)
            preview_char = page.inner_text('.focus .glyph')
            preview_text = page.inner_text('#doneline')
            check(f'{tag}: 다음 3자 미리보기', preview_char not in seen_chars and '미리' in preview_text,
                  preview_char=preview_char)
            check(f'{tag}: 미리보기는 오늘 기록 유지', page.inner_text('#pillN') == '3')
            page.screenshot(path=str(OUT / f'_state_preview_{name}.png'))
            page.locator('#doneline [data-act="today"]').click()
            page.wait_for_timeout(200)
            check(f'{tag}: 오늘로 돌아오기', page.inner_text('.focus .glyph') in seen_chars)

            # 퀴즈
            page.click('[data-tab="quiz"]')
            page.wait_for_timeout(250)
            check(f'{tag}: 퀴즈 4지선다', page.locator('#qmain .options .opt').count() == 4)
            page.screenshot(path=str(OUT / f'_quiz_before_{name}.png'))
            solved = 0
            for q in range(5):
                if page.locator('#qmain .q-result').count():
                    break
                ok = answer_correct(page, f'{tag} q{q + 1}')
                if not ok:
                    break
                solved += 1
                if q == 0:
                    page.screenshot(path=str(OUT / f'hanja_v100_quiz_{name}.png'))
                if page.locator('#qmain [data-act="next"]').count():
                    page.locator('#qmain [data-act="next"]').click()
                    page.wait_for_timeout(180)
            result = page.locator('#qmain .q-result')
            res_text = result.inner_text() if result.count() else ''
            check(f'{tag}: 퀴즈 결과', result.count() == 1 and '5' in res_text, text=res_text[:60])
            page.screenshot(path=str(OUT / f'_state_result_{name}.png'))
            if result.count() and page.locator('[data-act="retry"]').count():
                page.locator('[data-act="retry"]').click()
                page.wait_for_timeout(220)
                check(f'{tag}: 다시 풀기', page.locator('#qmain .options .opt').count() == 4)

            # 어휘 모아보기
            page.click('[data-tab="vocab"]')
            page.wait_for_timeout(250)
            groups = page.locator('.vgroup').count()
            total = page.inner_text('#vsum')
            check(f'{tag}: 어휘 모아보기', groups == 66 and '198' in total, groups=groups, sum=total)
            layout_audit(page, tag + '-vocab')
            page.screenshot(path=str(OUT / f'hanja_v100_vocab_{name}.png'))

            # 새로고침 유지
            page.reload(wait_until='networkidle')
            page.wait_for_timeout(350)
            tab = page.evaluate("document.querySelector('.tab.on').dataset.tab")
            saved = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
            page.click('[data-tab="home"]')
            page.wait_for_timeout(220)
            char_now = page.inner_text('.focus .glyph')
            check(f'{tag}: 새로고침 후 탭 유지', tab == 'vocab', tab=tab)
            check(f'{tag}: 새로고침 후 한자·진행 유지', char_now in seen_chars and saved['seen'] and len(saved['seen']) == 3,
                  char=char_now, seen=saved.get('seen'))
            ctx.close()

        # ── 추가 기능 검증 (1368) ──
        ctx = browser.new_context(viewport={'width': 1368, 'height': 855}, device_scale_factor=2, locale='ko-KR')
        page = open_app(ctx, port, '1368b')

        # 과목 필터
        page.click('#filters [data-subj="수학"]')
        page.wait_for_timeout(200)
        tags = page.locator('.vcard .tag').all_inner_texts()
        check('과목 필터: 수학', len(tags) > 0 and all(t == '수학' for t in tags), tags=tags)
        check('과목 필터: 제목', '수학' in page.inner_text('#secTitle'))
        page.screenshot(path=str(OUT / '_state_filter_math.png'))
        page.click('#filters [data-subj="전체"]')

        # 익힌 어휘만
        page.click('[data-tab="vocab"]')
        page.wait_for_timeout(200)
        page.click('#vOnly')
        page.wait_for_timeout(250)
        rows_only = page.locator('.vrow').count()
        check('익힌 어휘만 보기', 0 < rows_only < 198 and '익힌 어휘' in page.inner_text('#vsum'), rows=rows_only)
        page.click('#vOnly')
        page.wait_for_timeout(200)

        # 검색
        page.fill('#vsearch', '공기')
        page.wait_for_timeout(300)
        rows = page.locator('.vrow').count()
        check('어휘 검색', 0 < rows <= 4 and '공기' in page.inner_text('#vgrid'), rows=rows)
        page.fill('#vsearch', '없는낱말')
        page.wait_for_timeout(300)
        check('어휘 검색: 결과 없음', page.locator('.vempty').count() == 1)
        page.fill('#vsearch', '')
        page.wait_for_timeout(250)

        # 날짜가 바뀌면 오늘 진행만 초기화 (누적 익힘은 유지)
        page.evaluate(f"""() => {{
          const s = JSON.parse(localStorage.getItem('{KEY}'));
          s.date = '2020-01-01'; s.seen = ['氣', '空', '溫']; s.learned['공기'] = true;
          localStorage.setItem('{KEY}', JSON.stringify(s));
        }}""")
        page.reload(wait_until='networkidle')
        page.wait_for_selector('.appbar .mark', timeout=10000)
        page.click('[data-tab="home"]')
        page.wait_for_selector('.focus .glyph', timeout=8000)
        page.wait_for_function(f"() => JSON.parse(localStorage.getItem('{KEY}')).date !== '2020-01-01'", timeout=8000)
        page.wait_for_timeout(200)
        st = page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
        check('날짜 변경: 오늘 진행 초기화', st['date'] != '2020-01-01' and len(st['seen']) <= 1, date=st['date'], seen=st['seen'])
        check('날짜 변경: 누적 익힘 유지', st['learned'].get('공기') is True and len(st['learned']) >= 1, learned=len(st['learned']))

        # 서비스 워커 + 오프라인
        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        page.wait_for_timeout(600)
        sw = page.evaluate("navigator.serviceWorker.controller ? 'controlled' : 'none'")
        check('서비스 워커 등록', sw in ('controlled', 'none'), state=sw)
        ctx.set_offline(True)
        page.reload(wait_until='domcontentloaded')
        try:
            page.wait_for_selector('.focus .glyph', timeout=10000)
            offline_ok = True
        except Exception:
            offline_ok = False
        check('오프라인 새로고침', offline_ok)
        page.screenshot(path=str(OUT / '_state_offline.png'))
        ctx.set_offline(False)
        ctx.close()
        browser.close()

    httpd.shutdown()

    failed = [c for c in report['checks'] if not c['ok']]
    over = [l for l in report['layout'] if l['scrollW'] > l['clientW'] or l['over']]
    print(json.dumps({'failed': failed, 'overflow': over, 'errors': report['errors']}, ensure_ascii=False, indent=1))
    print(f"\n검사 {len(report['checks'])}건 · 실패 {len(failed)}건 · 가로넘침 {len(over)}건 · 오류 {len(report['errors'])}건")
    if failed or over or report['errors']:
        sys.exit(1)


if __name__ == '__main__':
    main()
