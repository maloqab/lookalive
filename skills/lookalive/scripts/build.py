"""Turn the key poses into what the page loads.

    python build.py <poses dir> <out dir> [--still-crop x0,y0,x1,y1] [--no-avatar]

Writes, into <out dir>:
  still.png      the whole figure, cut out, with the centre pose pasted in
  head.png       every key pose, cut out, as one atlas (poses across x poses down); head-sm.png at 320 px a pose
  lids.png       the band around the eyes of every pose: half closed (top half) and closed (bottom half); lids-sm.png
  flow.png       for every pose, how each pixel moves on the way to its four neighbours
  avatar.png     the face on a quiet ground, for small round pictures
  rig.json       the numbers the browser needs
  check-*.png    pictures to look at before trusting any of it

encode.sh then turns the PNGs into the WebP files the page loads.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import cv2
import numpy as np

sys.dont_write_bytecode = True      # keep __pycache__ out of the installed skill folder
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from key import key, over

CELL = 512
SMALL = 320
FLOW_CELL = 128
RAMP = (3.0, 27.0)            # the head fades into the still between these distances from the square's edge, in cell px
AVATAR_GROUND = (236, 233, 228)


def load(path):
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f'missing {path}')
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def ramp(size=CELL, lo=RAMP[0], hi=RAMP[1]):
    g = np.arange(size, dtype=np.float32) + 0.5
    d = np.minimum(np.minimum(g[None, :], size - g[None, :]), np.minimum(g[:, None], size - g[:, None]))
    t = np.clip((d - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def flow(a, b):
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(0)
    return dis.calc(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), None)


def nearest(solid):
    """For every pixel, the row and column of the nearest pixel where `solid` is true."""
    _, labels = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(solid)
    ly = np.zeros(labels.max() + 1, np.int32)
    lx = np.zeros(labels.max() + 1, np.int32)
    ly[labels[ys, xs]] = ys
    lx[labels[ys, xs]] = xs
    return ly[labels], lx[labels]


def tidy(f, alpha):
    """The backdrop has no texture, so its flow is noise. Give it the motion of the nearest part of the figure instead."""
    ny, nx = nearest(alpha > 127)
    f = cv2.GaussianBlur(f[ny, nx], (0, 0), 2.5)
    return cv2.resize(f, (FLOW_CELL, FLOW_CELL), interpolation=cv2.INTER_AREA)


def bleed(rgba):
    """Give transparent pixels the colour of their nearest solid neighbour, so no edge can pick up a stray tint."""
    solid = rgba[..., 3] > 8
    ny, nx = nearest(solid)
    out = rgba.copy()
    out[..., :3] = np.where(solid[..., None], rgba[..., :3], rgba[ny, nx, :3])
    return out


def premult(rgba):
    out = rgba.astype(np.float32)
    out[..., :3] *= out[..., 3:4] / 255
    return out


def warp(img, flows, t):
    """Backward lookup with the flow read at the destination: exactly what the shader does."""
    h, w = img.shape[:2]
    fu, fv = (cv2.resize(f, (w, h), interpolation=cv2.INTER_LINEAR) for f in flows)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx - t[0] * fu[..., 0] - t[1] * fv[..., 0], gy - t[0] * fu[..., 1] - t[1] * fv[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def psnr(a, b):
    return float(10 * np.log10(255 ** 2 / max(((a.astype(np.float32) - b.astype(np.float32)) ** 2).mean(), 1e-6)))


def white(p):
    """A premultiplied picture laid on white."""
    return np.clip(p[..., :3] + 255 - p[..., 3:4], 0, 255)


def shrink(sheet, cols, rows, k):
    """A smaller copy of an atlas, cell by cell, so nothing bleeds between poses."""
    ch, cw = sheet.shape[0] // rows, sheet.shape[1] // cols
    nw, nh = int(round(cw * k)), int(round(ch * k))
    out = np.zeros((rows * nh, cols * nw, 4), np.uint8)
    for j in range(rows):
        for i in range(cols):
            f = cv2.resize(premult(sheet[j * ch:(j + 1) * ch, i * cw:(i + 1) * cw]), (nw, nh), interpolation=cv2.INTER_AREA)
            f[..., :3] = np.clip(f[..., :3] * 255 / np.maximum(f[..., 3:4], 1e-3), 0, 255)
            out[j * nh:(j + 1) * nh, i * nw:(i + 1) * nw] = bleed(f.round().astype(np.uint8))
    return out


def main():
    ap = argparse.ArgumentParser(description='Build the atlases, the still and rig.json from a folder of key poses.')
    ap.add_argument('poses')
    ap.add_argument('out')
    ap.add_argument('--still-crop', help='x0,y0,x1,y1 of the part of the picture the page shows (default: the figure, plus the head square)')
    ap.add_argument('--no-avatar', action='store_true')
    args = ap.parse_args()
    src, out = args.poses, args.out
    os.makedirs(out, exist_ok=True)

    grid = json.load(open(f'{src}/grid.json'))
    NU, NV, (bx, by, bsize), K = grid['nu'], grid['nv'], grid['box'], grid['channel']
    cells = [(i, j) for j in range(NV) for i in range(NU)]

    opened = {c: load(f'{src}/open-{c[1]}-{c[0]}.png') for c in cells}
    closed = {c: load(f'{src}/closed-{c[1]}-{c[0]}.png') for c in cells}
    half = {c: load(f'{src}/half-{c[1]}-{c[0]}.png') for c in cells}
    keyed = {c: key(opened[c], K) for c in cells}
    print(f'{len(cells)} poses ({NU} across, {NV} down)')
    draft = NU < 7 or NV < 5        # neighbours about twice as far apart as in the grid that ships

    # ---- motion between neighbours ----
    step = {(1, 0): 'u+', (-1, 0): 'u-', (0, 1): 'v+', (0, -1): 'v-'}
    flows = {}
    reach = 0.0
    for (i, j) in cells:
        for (di, dj), name in step.items():
            n = (i + di, j + dj)
            if n in opened:
                f = tidy(flow(opened[(i, j)], opened[n]), keyed[(i, j)][..., 3])
                reach = max(reach, float(np.abs(f).max()))
            else:
                f = np.zeros((FLOW_CELL, FLOW_CELL, 2), np.float32)
            flows[(i, j, name)] = f
    scale = float(np.ceil(reach * 1.08))
    print(f'largest motion between neighbouring poses: {reach:.1f} px (stored as +-{scale:.0f})')
    if reach > 42 and draft:
        print('note: over 42 px, as expected for a draft grid.')
    elif reach > 42:
        print('WARNING: neighbouring poses are far apart. In-betweens may smear; render a denser grid (--grid 9x5 or 9x7) or narrow the range.')

    # ---- how good is an in-between? compare with poses rendered for real ----
    def between(i, j, a, b, pics):
        acc = 0
        for (ci, cj, wa, wb) in ((i, j, a, b), (i + 1, j, 1 - a, b), (i, j + 1, a, 1 - b), (i + 1, j + 1, 1 - a, 1 - b)):
            fu = flows[(ci, cj, 'u+' if ci == i else 'u-')]
            fv = flows[(ci, cj, 'v+' if cj == j else 'v-')]
            acc = acc + (1 - wa) * (1 - wb) * warp(pics[(ci, cj)], (fu, fv), (wa, wb))
        return acc

    pm = {c: premult(keyed[c]) for c in cells}
    k = CELL / bsize
    fx0, fy0, fx1, fy1 = [(v - o) * k for v, o in zip(grid['face'], (bx, by, bx, by))]
    grow = 0.12 * (fx1 - fx0)
    face = (slice(int(max(0, fy0 - 2 * grow)), int(min(CELL, fy1 + grow))), slice(int(max(0, fx0 - grow)), int(min(CELL, fx1 + grow))))
    scores, tiles = [], []
    for path in sorted(glob.glob(f'{src}/mid-*.png')):
        j, i = (int(x) for x in path.rsplit('mid-', 1)[1][:-4].split('-'))
        truth = white(premult(key(load(path), K)))
        morph = white(between(i, j, 0.5, 0.5, pm))
        plain = white(sum(0.25 * pm[c] for c in ((i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1))))
        scores.append((i, j, psnr(morph[face], truth[face]), psnr(plain[face], truth[face])))
        tiles.append(np.hstack([truth[face], morph[face], plain[face]]))
    for i, j, m, p in scores:
        print(f'  in-between at cell ({i},{j}): sliding then blending {m:5.2f} dB, plain cross-fade {p:5.2f} dB')
    if scores:
        worst = min(s[2] for s in scores)
        if worst >= 26:
            verdict = ''
        elif draft and worst >= 19:
            verdict = '  note: under 26 dB, as expected for a draft grid. In check-between.png the middle column may be softer than the left one, but must show ONE nose and ONE pair of eyes.'
        else:
            verdict = '  WARNING: under 26 dB. Look at check-between.png; if the middle column smears, render a denser grid.'
        print(f'worst in-between {worst:.1f} dB' + verdict)
        cv2.imwrite(f'{out}/check-between.png', cv2.cvtColor(np.vstack(tiles[:4]).astype(np.uint8), cv2.COLOR_RGB2BGR))

    # ---- blink: only the band around the eyes changes ----
    # Generating a pose twice never gives the same pixels, so stray specks differ all over the head.
    # Only sizeable patches count as the eyes.
    change = np.zeros((CELL, CELL), np.uint8)
    for c in cells:
        d = np.abs(closed[c].astype(np.float32) - opened[c].astype(np.float32)).max(2)
        m = cv2.morphologyEx((d > 30).astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(m)
        for q in range(1, n):
            if stats[q, cv2.CC_STAT_AREA] >= 120:
                change[labels == q] = 1
    ys, xs = np.nonzero(change)
    if len(xs) == 0:
        raise SystemExit('closing the eyes changed nothing: the closed-eye poses are the same as the open ones. Check a closed-*.png by eye.')
    pad = 16
    band = [max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad), min(CELL, int(xs.max()) + pad + 1), min(CELL, int(ys.max()) + pad + 1)]
    band[2] -= (band[2] - band[0]) % 2
    band[3] -= (band[3] - band[1]) % 2
    bw, bh = band[2] - band[0], band[3] - band[1]
    print(f'eye band {band} ({bw} x {bh} px of the cell)')
    if bw * bh > 0.3 * CELL * CELL:
        print('WARNING: the eye band is very large, so something other than the eyes changes between open and closed poses. Look at check-lids.png.')

    lids = np.zeros((2 * NV * bh, NU * bw, 4), np.uint8)
    for (i, j) in cells:
        for row, pics in ((0, half), (NV, closed)):
            lids[(row + j) * bh:(row + j + 1) * bh, i * bw:(i + 1) * bw] = key(pics[(i, j)], K)[band[1]:band[3], band[0]:band[2]]

    # ---- atlases ----
    head = np.zeros((NV * CELL, NU * CELL, 4), np.uint8)
    for (i, j) in cells:
        head[j * CELL:(j + 1) * CELL, i * CELL:(i + 1) * CELL] = keyed[(i, j)]

    names = ['u+', 'u-', 'v+', 'v-']
    # Two blocks across (the x and the y of the motion) and four down (one per neighbour). Laid out this
    # way, rather than as one long strip, a grid of up to 16 poses a side still fits a 4096 px texture.
    fw, fh = NU * FLOW_CELL, NV * FLOW_CELL
    sheet = np.full((4 * fh, 2 * fw), 128, np.uint8)
    for (i, j) in cells:
        for n, name in enumerate(names):
            f = np.clip(flows[(i, j, name)] / scale, -1, 1)
            for axis in (0, 1):
                px, py = axis * fw, n * fh
                sheet[py + j * FLOW_CELL:py + (j + 1) * FLOW_CELL, px + i * FLOW_CELL:px + (i + 1) * FLOW_CELL] = np.round(128 + 127 * f[..., axis]).astype(np.uint8)

    write = lambda name, rgba: cv2.imwrite(f'{out}/{name}.png', cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    write('head', head)
    write('lids', lids)
    write('head-sm', shrink(head, NU, NV, SMALL / CELL))
    write('lids-sm', shrink(lids, NU, 2 * NV, SMALL / CELL))
    cv2.imwrite(f'{out}/flow.png', sheet)

    # ---- the still: the whole figure with the centre pose pasted in, the way LivePortrait pastes it ----
    still = load(grid['still']).astype(np.float32)
    H0, W0 = still.shape[:2]
    centre = ((NU - 1) // 2, (NV - 1) // 2)
    M = np.array([[bsize / CELL, 0, bx], [0, bsize / CELL, by]], np.float32)
    pasted = cv2.warpAffine(opened[centre].astype(np.float32), M, (W0, H0), flags=cv2.INTER_LINEAR)
    m = cv2.warpAffine(ramp(), M, (W0, H0), flags=cv2.INTER_LINEAR)[..., None]
    full = key(np.clip(m * pasted + (1 - m) * still, 0, 255).astype(np.uint8), K)
    if args.still_crop:
        x0, y0, x1, y1 = (int(v) for v in args.still_crop.split(','))
    else:
        # where the figure is solid, with room for its soft edges; a stray faint pixel in a corner must not widen it
        ys, xs = np.nonzero(full[..., 3] > 127)
        x0, y0 = max(0, min(int(xs.min()), bx) - 20), max(0, min(int(ys.min()), by) - 20)
        x1, y1 = min(W0, max(int(xs.max()) + 1, bx + bsize) + 20), min(H0, max(int(ys.max()) + 1, by + bsize) + 20)
    x1 -= (x1 - x0) % 2
    y1 -= (y1 - y0) % 2
    if bx < x0 or by < y0 or bx + bsize > x1 or by + bsize > y1:
        raise SystemExit('--still-crop must contain the whole head square')
    cut = full[y0:y1, x0:x1]
    write('still', cut)
    W, H = x1 - x0, y1 - y0

    if not args.no_avatar:
        fw_px = grid['face'][2] - grid['face'][0]
        side = int(round(1.73 * fw_px))
        ax = int(round(bx + bsize / 2 - side / 2)) - x0
        ay = int(round(by + grid['eyes'][1] * bsize + 0.03 * side - side / 2)) - y0
        ax, ay = max(0, min(W - side, ax)), max(0, min(H - side, ay))
        c = cut[ay:ay + side, ax:ax + side].astype(np.float32)
        a = c[..., 3:4] / 255
        avatar = c[..., :3] * a + np.array(AVATAR_GROUND, np.float32) * (1 - a)
        cv2.imwrite(f'{out}/avatar.png', cv2.cvtColor(cv2.resize(avatar, (192, 192), interpolation=cv2.INTER_AREA).round().astype(np.uint8), cv2.COLOR_RGB2BGR))

    # where the head square and the hole under it sit, as fractions of the still
    inset = (RAMP[1] + 3) * bsize / CELL
    rig = {
        'nu': NU, 'nv': NV, 'cell': CELL, 'small': SMALL,
        'still': [W, H],
        'head': [round((bx - x0) / W, 5), round((by - y0) / H, 5), round(bsize / W, 5)],
        'hole': [round((bx - x0 + inset) / W, 5), round((by - y0 + inset) / H, 5), round((bx - x0 + bsize - inset) / W, 5), round((by - y0 + bsize - inset) / H, 5)],
        'ramp': [RAMP[0] / CELL, RAMP[1] / CELL],
        'band': [band[0] / CELL, band[1] / CELL, bw / CELL, bh / CELL],
        'flow': scale / CELL,
        'eyes': grid['eyes'],
    }
    yaw = (grid.get('pose') or {}).get('yaw')
    if yaw is not None:
        rig['faces'] = 'left' if yaw > 0 else 'right'      # which side of the picture the head is turned to
    if draft:
        rig['draft'] = True                                 # the page says so in the console, and demo.html on screen
    json.dump(rig, open(f'{out}/rig.json', 'w'), indent=2)
    print('rig.json:', json.dumps(rig))

    # ---- things to look at ----
    cv2.imwrite(f'{out}/check-still.png', cv2.cvtColor(cv2.resize(over(cut), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))
    cv2.imwrite(f'{out}/check-head.png', cv2.cvtColor(cv2.resize(over(head), None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))
    cv2.imwrite(f'{out}/check-lids.png', cv2.cvtColor(cv2.resize(over(lids), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))
    edge = over(cut, (30, 30, 30))
    hx, hy = bx - x0, by - y0
    zoom = lambda img: cv2.resize(img[hy:hy + bsize, hx:hx + bsize], (CELL, CELL), interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(f'{out}/check-edges.png', cv2.cvtColor(np.hstack([zoom(over(cut)), zoom(edge)]), cv2.COLOR_RGB2BGR))
    print(f'wrote the atlases, still.png, rig.json and check-*.png to {out}. Look at the check pictures before encoding.')
    if draft:
        print(f'This is a draft grid ({NU}x{NV}): right for judging a character, too soft to publish. Render the full grid (poses.py without --draft) before it ships.')


if __name__ == '__main__':
    main()
