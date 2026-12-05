"""Find the square of the still that holds the whole head, and show it.

    python box.py <LivePortrait dir> <still.png> <out dir>

Writes <out dir>/box.json and <out dir>/box-preview.png. Look at the preview before going on.

LivePortrait's own crop hugs the face and clips the hair, so hair that crosses the edge of the square
ghosts when the head turns. The square has to hold everything that moves with the head, with room to
spare, and still keep the face large. If the head sits too close to an edge of the picture for that,
the picture is padded with its own backdrop colour and written as <out dir>/still-padded.png.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.dont_write_bytecode = True      # keep __pycache__ out of the installed skill folder
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from key import NAMES, backdrop_channel, key, leaning
from pose import CELL, face_points, load_cropper

MARGIN = 0.085        # clear space on each side, as a share of the square: about 44 px of the 512 px cell
BELOW_CHIN = 0.35     # the square reaches this far below the chin, in face heights: a bob, the neck, the collar
SIDEWAYS = 1.7        # hair is looked for this far either side of the face, in face widths (ignores a raised hand)


def suggest(alpha: np.ndarray, pts: dict):
    h, w = alpha.shape
    fx0, fy0, fx1, fy1 = pts['face']
    fw, fh = fx1 - fx0, fy1 - fy0
    cx = (fx0 + fx1) / 2
    lo, hi = int(max(0, cx - SIDEWAYS * fw)), int(min(w, cx + SIDEWAYS * fw))
    bottom = int(min(h, fy1 + BELOW_CHIN * fh))
    solid = alpha[:, lo:hi] > 127
    # top of the hair: the first row with figure in it, above the face
    rows = np.nonzero(solid[: int(fy0)].any(1))[0]
    top = int(rows.min()) if len(rows) else int(fy0)
    # how wide the hair is, measured down to just under the chin so that shoulders do not count
    cols = np.nonzero(solid[top: int(min(h, fy1 + 0.1 * fh))].any(0))[0]
    left, right = lo + int(cols.min()), lo + int(cols.max())
    side = int(np.ceil(max(right - left, bottom - top) / (1 - 2 * MARGIN) / 2) * 2)
    x0 = int(round((left + right) / 2 - side / 2))
    y0 = int(round((top + bottom) / 2 - side / 2))
    return x0, y0, side, (left, top, right, bottom)


def main():
    ap = argparse.ArgumentParser(description='Suggest the head square for a still, padding the picture if the head is near an edge.')
    ap.add_argument('lp_root')
    ap.add_argument('still')
    ap.add_argument('out')
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    args.still = os.path.abspath(args.still)      # later steps may run from another folder
    bgr = cv2.imread(args.still, cv2.IMREAD_COLOR)
    if bgr is None:
        raise SystemExit(f'cannot read {args.still}')
    bgr = bgr[: bgr.shape[0] - bgr.shape[0] % 2, : bgr.shape[1] - bgr.shape[1] % 2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    channel = backdrop_channel(rgb)
    cropper, cfg = load_cropper(args.lp_root)
    pts = face_points(cropper, cfg, bgr)
    x0, y0, side, head = suggest(key(rgb, channel)[..., 3], pts)
    shared, patch = leaning(rgb, channel)                # part of the figure that is close to the backdrop's colour
    seen = rgb.shape[:2]

    still = args.still
    h, w = rgb.shape[:2]
    pad = [max(0, -x0), max(0, -y0), max(0, x0 + side - w), max(0, y0 + side - h)]       # left, top, right, bottom
    if any(pad):
        pad = [p + p % 2 for p in pad]
        colour = np.median(np.concatenate([bgr[:8].reshape(-1, 3), bgr[:, :8].reshape(-1, 3), bgr[:, -8:].reshape(-1, 3)]), axis=0)
        bgr = cv2.copyMakeBorder(bgr, pad[1], pad[3], pad[0], pad[2], cv2.BORDER_CONSTANT, value=[float(c) for c in colour])
        x0, y0 = x0 + pad[0], y0 + pad[1]
        head = (head[0] + pad[0], head[1] + pad[1], head[2] + pad[0], head[3] + pad[1])
        for k in ('face',):
            pts[k] = [pts[k][0] + pad[0], pts[k][1] + pad[1], pts[k][2] + pad[0], pts[k][3] + pad[1]]
        pts['eyes'] = [pts['eyes'][0] + pad[0], pts['eyes'][1] + pad[1]]
        still = os.path.abspath(f'{args.out}/still-padded.png')
        cv2.imwrite(still, bgr)
        print(f'the head is too near an edge: padded the picture by {pad} (left, top, right, bottom) and wrote {still}')

    face_px = (pts['face'][2] - pts['face'][0]) * CELL / side
    preview = bgr.copy()
    cv2.rectangle(preview, (x0, y0), (x0 + side, y0 + side), (0, 0, 255), 3)
    inset = int(round(side * 27 / CELL))        # inside this line the live head fully replaces the still
    cv2.rectangle(preview, (x0 + inset, y0 + inset), (x0 + side - inset, y0 + side - inset), (0, 220, 255), 2)
    cv2.rectangle(preview, (int(head[0]), int(head[1])), (int(head[2]), int(head[3])), (255, 255, 255), 1)
    cv2.circle(preview, (int(pts['eyes'][0]), int(pts['eyes'][1])), 6, (255, 255, 255), 2)
    preview[pad[1]: pad[1] + seen[0], pad[0]: pad[0] + seen[1]][shared] = (255, 0, 255)
    legend = [((0, 0, 255), 'red: the head square, redrawn for every pose'), ((0, 220, 255), 'yellow: hair that moves must be inside this'),
              ((255, 255, 255), 'white: the hair that was found'), ((255, 0, 255), 'magenta: close to the backdrop colour')]
    size = max(0.5, preview.shape[1] / 1500)
    line, thick = int(34 * size), max(1, int(2 * size))
    wide = max(cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, size, thick)[0][0] for _, text in legend)
    top = preview.shape[0] - line * len(legend) - int(14 * size)
    preview[top:, : wide + int(32 * size)] = (preview[top:, : wide + int(32 * size)] * 0.25).astype(np.uint8)     # a dark panel behind the words
    for n, (colour, text) in enumerate(legend):
        cv2.putText(preview, text, (int(16 * size), top + line * (n + 1) - int(4 * size)), cv2.FONT_HERSHEY_SIMPLEX, size, colour, thick, cv2.LINE_AA)
    cv2.imwrite(f'{args.out}/box-preview.png', preview)
    json.dump({'box': [x0, y0, side], 'still': still, 'channel': channel, 'face_px': round(face_px, 1)}, open(f'{args.out}/box.json', 'w'))

    print(f'{NAMES[channel]} backdrop. Head square: --box {x0},{y0},{side}   (the face is {face_px:.0f} px wide in the 512 px cell)')
    if face_px < 130:
        print('WARNING: the face is small in the cell, so the eyes will come out soft. Regenerate the picture framed closer, or with less hair volume.')
    if patch >= 200:
        other = NAMES[3 - channel]
        print(f'WARNING: part of the character is close to the {NAMES[channel]} of the backdrop (largest patch {patch} px, painted magenta in the preview).')
        print(f'         It will lose that colour in the cut-out, or turn see-through. If the magenta is on the character, regenerate on a {other} backdrop.')
    print(f'wrote {args.out}/box.json and {args.out}/box-preview.png')
    print('Look at the preview: ALL the hair that should move with the head must sit inside the yellow line,')
    print('and the bottom edge of the red square should cross the chest or shoulders, not the hair.')


if __name__ == '__main__':
    main()
