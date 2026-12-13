# -*- coding: utf-8 -*-
"""서당 아이콘 원본(opt2)에서 검정 둥근 모서리를 한지 배경으로 메우고 PWA 아이콘 4종을 만든다.

입력: downloads/hanja_icon_opt2.png (1254×1254, 모서리가 검정 마스크)
출력: icons/icon-512.png, icons/icon-192.png, icons/icon-maskable-512.png, icons/apple-touch-icon.png
"""
import os
import numpy as np
import cv2

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC = os.path.abspath(os.path.join(ROOT, '..', '..', 'downloads', 'hanja_icon_opt2.png'))
ICONS = os.path.join(ROOT, 'icons')
BEIGE = np.array([194, 227, 246], np.float32)  # BGR


def paper_fix():
    """테두리와 이어진 검정 영역을 부드러운 한지 바탕(저주파 면 + 종이 결)으로 메운다."""
    img = cv2.imread(SRC, cv2.IMREAD_COLOR).astype(np.float32)
    H, W = img.shape[:2]
    lum = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2GRAY)

    # 1) 가장자리에서 번진 검정(=둥근 사각 마스크)만 flood fill 로 분리
    ff = (lum < 170).astype(np.uint8)
    m2 = np.zeros((H + 2, W + 2), np.uint8)
    for s in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]:
        if ff[s[1], s[0]]:
            cv2.floodFill(ff, m2, s, 2)
    mask = (ff == 2)

    # 2) 마스크 안쪽의 종이 가장자리 그림자까지 함께 편다
    dist = np.linalg.norm(img - BEIGE, axis=2)
    widen = cv2.dilate(mask.astype(np.uint8),
                       cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (71, 71))).astype(bool)
    mask2 = mask | (widen & (dist < 50))
    mask2 = cv2.morphologyEx(mask2.astype(np.uint8), cv2.MORPH_CLOSE,
                             np.ones((9, 9), np.uint8)).astype(bool)

    # 3) 한지 밝기 면을 3차 곡면으로 적합 (모서리 비네트 없이 고른 종이)
    paper = (dist < 26) & (~mask2)
    paper = cv2.erode(paper.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    ys, xs = np.where(paper)
    rng = np.random.default_rng(0)
    sel = rng.choice(len(xs), size=min(50000, len(xs)), replace=False)
    ys, xs = ys[sel], xs[sel]
    xn = xs / (W - 1) * 2 - 1
    yn = ys / (H - 1) * 2 - 1
    A = np.stack([np.ones_like(xn), xn, yn, xn * xn, xn * yn, yn * yn,
                  xn ** 3, yn ** 3, xn * xn * yn, xn * yn * yn], axis=1)
    gy, gx = np.mgrid[0:H, 0:W]
    X = gx / (W - 1) * 2 - 1
    Y = gy / (H - 1) * 2 - 1
    Afull = np.stack([np.ones_like(X), X, Y, X * X, X * Y, Y * Y,
                      X ** 3, Y ** 3, X * X * Y, X * Y * Y], axis=-1)
    field = np.zeros((H, W, 3), np.float32)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A, img[ys, xs, c], rcond=None)
        field[..., c] = Afull @ coef

    # 4) 실제 한지의 결(고주파)과 같은 세기의 잔결을 더한다
    hf = img - cv2.GaussianBlur(img, (0, 0), 9)
    sigma = hf[paper].std(axis=0)
    noise = cv2.GaussianBlur(rng.normal(0, 1, (H, W, 3)).astype(np.float32), (0, 0), 0.7) * sigma
    filled = field + noise

    alpha = cv2.GaussianBlur(mask2.astype(np.float32), (0, 0), 11)[..., None]
    out = np.clip(img * (1 - alpha) + filled * alpha, 0, 255).astype(np.uint8)
    return out, field


def art_bbox(img):
    dist = np.linalg.norm(img.astype(np.float32) - BEIGE, axis=2)
    art = (dist > 60).astype(np.uint8)
    art = cv2.morphologyEx(art, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(art, 8)
    keep = [i for i, s in enumerate(stats) if i > 0 and s[4] > 500]
    m = np.isin(lab, keep)
    ys, xs = np.where(m)
    return xs.min(), ys.min(), xs.max(), ys.max(), m


def save(img_bgr, path, size):
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    from PIL import Image
    im = Image.fromarray(rgb)
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    im.save(path, optimize=True)
    print('%-42s %s %d bytes' % (os.path.relpath(path, ROOT), im.size, os.path.getsize(path)))


def main():
    base, field = paper_fix()
    H, W = base.shape[:2]
    x0, y0, x1, y1, art = art_bbox(base)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    print('art bbox', x0, y0, x1, y1, 'center', cx, cy)

    # 아이콘 본체가 화면을 꽉 채우도록 정사각 크롭 (가장자리 장식은 잘라냄)
    side = min(W, H, 1150)
    left = int(round(cx - side / 2))
    top = int(round(cy - side / 2))
    left = max(0, min(W - side, left))
    top = max(0, min(H - side, top))
    square = base[top:top + side, left:left + side]
    print('crop', left, top, side, '→ art fill %.1f%% x %.1f%%' %
          ((x1 - x0 + 1) / side * 100, (y1 - y0 + 1) / side * 100))

    # any / apple : 정사각 그대로
    save(square, os.path.join(ICONS, 'icon-512.png'), 512)
    save(square, os.path.join(ICONS, 'icon-192.png'), 192)
    save(square, os.path.join(ICONS, 'apple-touch-icon.png'), 180)

    # maskable : 안전 영역(중앙 80% 원) 안에 그림이 모두 들어오도록 축소 + 한지 여백
    art_local = art[top:top + side, left:left + side]
    ys, xs = np.where(art_local)
    rmax = np.sqrt(((xs - side / 2) ** 2 + (ys - side / 2) ** 2)).max()
    # 원 지름 80% → 반지름 0.40, 살짝 여유를 둬 0.385
    scale = 0.385 * side / rmax
    scale = min(scale, 0.80)
    print('maskable scale %.3f (rmax %.0f of %d)' % (scale, rmax, side))
    new_side = int(round(side * scale))
    small = cv2.resize(square, (new_side, new_side),
                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LANCZOS4).astype(np.float32)
    o = (side - new_side) // 2
    # 배경 = 그림이 없는 위쪽 한지 띠를 거울 타일로 이어 붙인 뒤, 붙일 그림 테두리 색에 톤을 맞춘다
    strip = square[1046:1140, 70:1080].astype(np.float32)
    med = np.median(strip.reshape(-1, 3), axis=0)
    spot = (np.linalg.norm(strip - med, axis=2) > 9).astype(np.uint8)
    spot = cv2.dilate(spot, np.ones((7, 7), np.uint8))
    strip = cv2.inpaint(strip.astype(np.uint8), spot, 6, cv2.INPAINT_TELEA).astype(np.float32)
    ty = np.concatenate([strip, strip[::-1]], axis=0)
    ty = np.concatenate([ty, ty[::-1]], axis=0)
    tiled = np.concatenate([np.concatenate([ty] * 2, axis=1)] * 2, axis=0)
    # 낮은 주파수(그림자·반복 이음)는 지우고 종이 결만 남긴다
    low = cv2.GaussianBlur(tiled, (0, 0), 26)
    hf = tiled - low
    hf = hf - cv2.GaussianBlur(hf, (0, 0), 24)
    bg = cv2.resize(low + hf, (side, side), interpolation=cv2.INTER_LINEAR)
    c_ring = small[: int(new_side * 0.05)].reshape(-1, 3).mean(axis=0)
    c_bg = bg[o:o + int(new_side * 0.05)].reshape(-1, 3).mean(axis=0)
    bg = np.clip(bg + (c_ring - c_bg), 0, 255)
    rng2 = np.random.default_rng(3)
    bg = bg + cv2.GaussianBlur(rng2.normal(0, 1, (side, side, 3)).astype(np.float32), (0, 0), 0.7) * 2.2
    canvas = bg.astype(np.float32)
    # 그림 상자를 넉넉히 감싸는 곳까지는 그대로 두고, 바깥으로만 부드럽게 종이에 사라지게
    ax0, ay0, ax1, ay1 = (x0 - left, y0 - top, x1 - left, y1 - top)
    pad = int(new_side * 0.035)
    core = np.zeros((side, side), np.float32)
    core[max(0, int(ay0 * scale) - pad):int(ay1 * scale) + pad,
         max(0, int(ax0 * scale) - pad):int(ax1 * scale) + pad] = 1.0
    alpha = cv2.GaussianBlur(core, (0, 0), max(2, new_side * 0.022))[..., None]
    placed = canvas.copy()
    placed[o:o + new_side, o:o + new_side] = small
    out_m = canvas * (1 - alpha) + placed * alpha
    out_m = np.clip(out_m, 0, 255).astype(np.uint8)
    cv2.imwrite(os.path.join(ROOT, '..', '..', 'downloads', '_hanja_maskable_src.png'), out_m)
    save(out_m, os.path.join(ICONS, 'icon-maskable-512.png'), 512)

    cv2.imwrite(os.path.join(ROOT, '..', '..', 'downloads', '_hanja_icon_master.png'), square)


if __name__ == '__main__':
    main()
