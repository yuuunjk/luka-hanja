#!/usr/bin/env python3
"""v1.2.0 서체 준비 — 3차 1안 서예 모던 서체를 실제 앱 assets/ 로 옮깁니다.

- _mock/fonts/HanjaNotoSerif-400.woff2, -700.woff2  → assets/ (한자 278자 서브셋 · Google Fonts Noto Serif KR 400/700)
- _mock/fonts/NotoSerifKR-400.woff2, -700.woff2 → 화면에 실제로 쓰는 글자만 서브셋해
  assets/HanSerifKR-400.woff2, -700.woff2 로 저장 (제목·훈음·숫자용)
- _mock/fonts/YujiBrush.woff2 (Yuji Syuku 서브셋 278자) → assets/fonts/YujiBrush.woff2
  (붓글씨 서체 — 說 U+8AAA 한 글자만 없어서 HanjaSerif 가 폴백으로 맡습니다)

글자 집합 = index.html 의 모든 글자 + data/hanja-vocab.json 의 모든 문자열 값.
(앱이 화면에 그릴 수 있는 글자는 이 둘 안에만 있으므로 서브셋으로 충분합니다.)
"""
import json
import re
import shutil
from pathlib import Path

from fontTools import subset

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'assets'
MOCK = ROOT / '_mock' / 'fonts'


def text_set():
    chars = set()
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    chars.update(ch for ch in html if ch.isprintable() and not ch.isspace())
    chars.update('\n\t ')

    data = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))

    def walk(v):
        if isinstance(v, str):
            chars.update(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(data)
    # 화면에 붙는 기호/숫자 안전망
    chars.update('0123456789/·「」‘’“”(),.!?%+-—·…  ')
    chars.discard('\n')
    return {c for c in chars if c.isprintable()}


def subset_font(src, dst, chars):
    args = [
        str(src),
        f'--text={"" .join(sorted(chars))}',
        '--flavor=woff2',
        f'--output-file={dst}',
        '--layout-features=*',
        '--no-hinting',
        '--desubroutinize',
    ]
    subset.main(args)


def main():
    chars = text_set()
    print('글자 수', len(chars))
    for name in ('HanjaNotoSerif-400.woff2', 'HanjaNotoSerif-700.woff2'):
        shutil.copyfile(MOCK / name, ASSETS / name)
        print('복사', name)

    brush_dir = ASSETS / 'fonts'
    brush_dir.mkdir(exist_ok=True)
    shutil.copyfile(MOCK / 'YujiBrush.woff2', brush_dir / 'YujiBrush.woff2')
    print('복사 fonts/YujiBrush.woff2', (brush_dir / 'YujiBrush.woff2').stat().st_size, 'bytes')

    for weight in ('400', '700'):
        src = MOCK / f'NotoSerifKR-{weight}.woff2'
        dst = ASSETS / f'HanSerifKR-{weight}.woff2'
        subset_font(src, dst, chars)
        print('서브셋', dst.name, dst.stat().st_size, 'bytes')

    from fontTools.ttLib import TTFont
    # 한자·기호는 한자 서체/부산단디고딕이 맡으므로, 세리프에는 한글·영문·숫자만 확인한다.
    # (버전 한글 포함 검사는 아래에서 이어진다)
    import unicodedata
    # 기호·그림문자(⚙️ 🔄 ❌ ✅ ✕ ▸ ═ ☁ …)와 변형선택자는 시스템 글꼴이 맡긴다.
    need = {c for c in chars
            if not ('\u4e00' <= c <= '\u9fff')
            and c not in '「」→〰'
            and unicodedata.category(c) not in ('So', 'Sk', 'Mn', 'Cs', 'Cf')}
    missing = []
    for weight in ('400', '700'):
        cmap = TTFont(ASSETS / f'HanSerifKR-{weight}.woff2').getBestCmap()
        miss = sorted(c for c in need if ord(c) not in cmap)
        if miss:
            missing.append((weight, miss))
    if missing:
        raise SystemExit(f'서브셋에 빠진 글자: {missing}')

    hanja = set()
    data = json.loads((ROOT / 'data' / 'hanja-vocab.json').read_text(encoding='utf-8'))
    for h in data['hanja']:
        hanja.add(h['c'])
        for w in h['words']:
            for b in w['build']:
                hanja.add(b['c'])
    for weight in ('400', '700'):
        cmap = TTFont(ASSETS / f'HanjaNotoSerif-{weight}.woff2').getBestCmap()
        miss = sorted(c for c in hanja if ord(c) not in cmap)
        if miss:
            raise SystemExit(f'한자 서체에 빠진 글자({weight}): {miss}')
    # 붓글씨 서체는 說 한 글자만 없고, 그 글자는 HanjaSerif(폴백)가 맡는다.
    brush = TTFont(brush_dir / 'YujiBrush.woff2').getBestCmap()
    brush_miss = sorted(c for c in hanja if ord(c) not in brush)
    if brush_miss != ['說']:
        raise SystemExit(f'붓 서체에 빠진 글자가 예상과 달라요: {brush_miss}')
    print(f'검증 통과: 세리프 한글 {len(need)}자 · 한자 {len(hanja)}자 모두 포함 · 붓 서체는 說만 폴백')


if __name__ == '__main__':
    main()
