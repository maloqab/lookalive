"""Render the key poses: a grid of look directions, each with open, half-closed and closed eyes.

    python poses.py <LivePortrait dir> <box.json> <out dir> [--draft] [--grid 7x5] [--fresh]

box.json comes from box.py and names the still and the head square. About 110 renders for the full
grid, at 5 to 9 seconds each on the CPU. `--draft` renders a 5x3 grid (about 50 renders) to judge a
character quickly; the browser side works with any grid size. Rerunning skips poses already on disk,
so an interrupted run resumes. A folder holds one set of poses: if the picture, square, grid or range
has changed since, the run stops, unless `--fresh` says to delete the old set first.

`u` runs from -1 (looking toward the left of the picture) to 1, `v` from -1 (up) to 1 (down).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import asdict

import cv2

sys.dont_write_bytecode = True      # keep __pycache__ out of the installed skill folder
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from pose import CELL, Rig, add_range_options, apply_range, look


def node(i, j, nu, nv):
    return (i - (nu - 1) / 2) / ((nu - 1) / 2), (j - (nv - 1) / 2) / ((nv - 1) / 2)


def check_cells(nu, nv):
    """Cells whose centre is rendered for real, to score the in-betweens against: the corners and the middle."""
    ci, cj = (nu - 1) // 2, (nv - 1) // 2
    picks = [(0, 0), (nu - 2, 0), (0, nv - 2), (nu - 2, nv - 2), (ci, cj), (ci - 1, cj), (ci, cj - 1), (ci - 1, cj - 1)]
    return sorted({(max(0, min(nu - 2, i)), max(0, min(nv - 2, j))) for i, j in picks})


def main():
    ap = argparse.ArgumentParser(description='Render the grid of key poses for one still.')
    ap.add_argument('lp_root')
    ap.add_argument('box_json')
    ap.add_argument('out')
    ap.add_argument('--grid', default='7x5', help='poses across x poses down, both odd so the centre is a pose (default 7x5)')
    ap.add_argument('--draft', action='store_true', help='a 5x3 grid, for a quick first look')
    ap.add_argument('--fresh', action='store_true', help='delete poses in the folder that were rendered with other settings, then render')
    add_range_options(ap)
    args = ap.parse_args()

    spec = json.load(open(args.box_json))
    nu, nv = (5, 3) if args.draft else (int(v) for v in args.grid.lower().split('x'))
    if nu % 2 == 0 or nv % 2 == 0 or nu < 3 or nv < 3:
        raise SystemExit('the grid needs odd numbers of at least 3 each way, so that looking straight out is one of the poses')
    os.makedirs(args.out, exist_ok=True)

    rig = Rig(args.lp_root, spec['still'], box=spec['box'])
    r = apply_range(rig.range, args)
    pitch0, yaw0, roll0 = rig.pose()
    x0, y0, size = rig.box
    eyes = [(rig.points['eyes'][0] - x0) / size, (rig.points['eyes'][1] - y0) / size]
    meta = {
        'nu': nu, 'nv': nv, 'cell': CELL, 'box': [x0, y0, size], 'still': spec['still'], 'channel': spec['channel'],
        'image': [rig.image.shape[1], rig.image.shape[0]], 'eyes': [round(eyes[0], 4), round(eyes[1], 4)],
        'face': [round(v, 1) for v in rig.points['face']], 'pose': {'pitch': round(pitch0, 2), 'yaw': round(yaw0, 2), 'roll': round(roll0, 2)},
        'range': {k: round(v, 2) for k, v in asdict(r).items()},
        'still_sha': hashlib.sha1(open(spec['still'], 'rb').read()).hexdigest()[:16],
    }
    # Poses already in the folder are kept, so that an interrupted run resumes. That is only right when
    # they came from the same picture, square, grid and range: a file's name says which cell it is, not
    # which look that cell stood for when it was rendered.
    ours = re.compile(r'(open|closed|half|mid)-\d+-\d+\.png|still-crop\.png')
    have = [f for f in os.listdir(args.out) if ours.fullmatch(f)]
    if have:
        try:
            old = json.load(open(f'{args.out}/grid.json'))
            same = all(old.get(k) == meta[k] for k in ('nu', 'nv', 'cell', 'box', 'channel', 'range', 'still_sha'))
        except (OSError, ValueError):
            same = False
        if not same and not args.fresh:
            raise SystemExit(
                f'{args.out} already holds {len(have)} poses rendered from a different picture, square, grid or range.\n'
                'Mixing the two would put the wrong pose under the right name. Render into a new folder, or pass --fresh to delete the old ones.'
            )
        if not same:
            for f in have:
                os.remove(f'{args.out}/{f}')
            print(f'removed {len(have)} poses rendered with other settings', flush=True)
    json.dump(meta, open(f'{args.out}/grid.json', 'w'), indent=1)
    print(f'{nu}x{nv} grid; head in the still: yaw {yaw0:.1f}, pitch {pitch0:.1f}; range {json.dumps({k: round(v, 1) for k, v in asdict(r).items()})}', flush=True)

    def save(name, rgb):
        # under another name first: a run stopped half-way through a picture must not leave one that looks finished
        part = f'{args.out}/.{name}.part.png'
        cv2.imwrite(part, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        os.replace(part, f'{args.out}/{name}.png')

    todo = [('still-crop', None)]
    for kind, lids in (('open', 1.0), ('closed', 0.0), ('half', 0.5)):
        todo += [(f'{kind}-{j}-{i}', (node(i, j, nu, nv), lids)) for j in range(nv) for i in range(nu)]
    for i, j in check_cells(nu, nv):
        (ua, va), (ub, vb) = node(i, j, nu, nv), node(i + 1, j + 1, nu, nv)
        todo.append((f'mid-{j}-{i}', (((ua + ub) / 2, (va + vb) / 2), 1.0)))

    started, done = time.time(), 0
    pending = [t for t in todo if not os.path.exists(f'{args.out}/{t[0]}.png')]
    print(f'{len(pending)} of {len(todo)} pictures to render', flush=True)
    for name, job in pending:
        if job is None:
            save(name, rig.crop_info['img_crop'])
        else:
            (u, v), lids = job
            save(name, rig.render(crop_only=True, lids=lids, **look(u, v, r)))
        done += 1
        if done % 10 == 0 or done == len(pending):
            each = (time.time() - started) / done
            print(f'  {done}/{len(pending)}  ({each:.1f} s each, about {each * (len(pending) - done) / 60:.0f} min left)', flush=True)
    print('done', flush=True)


if __name__ == '__main__':
    main()
