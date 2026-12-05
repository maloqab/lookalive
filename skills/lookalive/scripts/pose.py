"""Pose a still portrait with LivePortrait: head turn, gaze and eyelids.

    python pose.py <LivePortrait dir> <box.json> <sheet.png> [--yaw L,R] [--pitch UP,DOWN] [--gaze L,R,UP,DOWN]

That writes a contact sheet of the extreme poses the grid will use. Look at it before rendering
the grid: every tile must show one clean face with both eyes. box.json comes from box.py and names
the still and the head square; a picture and `--box x,y,size` are accepted in its place.

As a module:

    rig = Rig(lp_root, image_path, box=(x0, y0, size))
    crop = rig.render(crop_only=True, **look(u, v, rig.range))     # the 512 px head square, RGB uint8

`u` runs from -1 (looking toward the left of the picture) to 1, `v` from -1 (up) to 1 (down).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict, dataclass

import cv2
import numpy as np
import torch

CELL = 512


@dataclass
class Range:
    """How far the character can look, in LivePortrait's units: degrees of head turn, and its gaze numbers."""

    yaw_left: float = 13.0     # extra turn toward picture-left
    yaw_right: float = 13.0
    pitch_up: float = 10.0
    pitch_down: float = 13.0
    gaze_left: float = 15.0
    gaze_right: float = 13.0
    gaze_up: float = 13.0
    gaze_down: float = 14.0

    @staticmethod
    def for_pose(yaw0: float) -> 'Range':
        """Past about 30 degrees from the camera the far eye starts to hide, and nothing can paint it back.
        So the turn allowed each way depends on how far the still is already turned."""
        clamp = lambda v: float(min(14.0, max(5.0, v)))
        return Range(yaw_left=clamp(30.0 - yaw0), yaw_right=clamp(30.0 + yaw0))


def ease_head(t: float, p: float = 1.35) -> float:
    return float(np.sign(t) * abs(t) ** p)


def ease_eye(t: float, p: float = 1.7) -> float:
    return float(np.sign(t) * (1 - (1 - abs(t)) ** p))


def look(u: float, v: float, r: Range) -> dict:
    """A look direction as head angles and gaze. The eyes lead and the head follows: near the centre a
    glance is nearly all eyes, further out the head turns too. That is what makes a glance read as real."""
    return dict(
        yaw=-ease_head(u) * (r.yaw_left if u < 0 else r.yaw_right),       # positive yaw turns toward picture-left
        pitch=ease_head(v) * (r.pitch_down if v > 0 else r.pitch_up),     # positive pitch is down
        eye_x=ease_eye(u) * (r.gaze_left if u < 0 else r.gaze_right),     # negative is picture-left
        eye_y=-ease_eye(v) * (r.gaze_down if v > 0 else r.gaze_up),       # positive is up
    )


def load_cropper(lp_root: str):
    """LivePortrait's face finder alone: quick to load, enough to locate the face."""
    if lp_root not in sys.path:
        sys.path.insert(0, lp_root)
    from src.config.crop_config import CropConfig
    from src.utils.cropper import Cropper

    cfg = CropConfig(flag_do_rot=False)
    return Cropper(crop_cfg=cfg, flag_force_cpu=True), cfg


def face_points(cropper, cfg, bgr: np.ndarray) -> dict:
    """Where the face is, in pixels of the picture."""
    from src.utils.crop import parse_pt2_from_pt_x

    faces = cropper.face_analysis_wrapper.get(bgr, flag_do_landmark_2d_106=True, direction=cfg.direction, max_face_num=1)
    if len(faces) == 0:
        raise SystemExit('no face found. The pipeline needs a human-like face, mostly toward the camera, large enough to read.')
    lmk = faces[0].landmark_2d_106
    eyes, lips = parse_pt2_from_pt_x(lmk, use_lip=True)
    (x0, y0), (x1, y1) = lmk.min(0), lmk.max(0)
    return {'landmarks': lmk, 'face': [float(x0), float(y0), float(x1), float(y1)], 'eyes': [float(eyes[0]), float(eyes[1])], 'lips': [float(lips[0]), float(lips[1])]}


class Rig:
    def __init__(self, lp_root: str, image_path: str, box=None, cpu: bool = True):
        if lp_root not in sys.path:
            sys.path.insert(0, lp_root)
        from src.config.inference_config import InferenceConfig
        from src.live_portrait_wrapper import LivePortraitWrapper
        from src.utils.camera import get_rotation_matrix
        from src.utils.crop import paste_back, prepare_paste_back
        from src.utils.retargeting_utils import calc_eye_close_ratio

        self._rotation = get_rotation_matrix
        self._paste_back = paste_back

        # On Apple's GPU backend the 3D warp returns coloured streaks instead of a face, so this runs on
        # the CPU unless told otherwise. About 5 to 9 seconds a pose on an M-series Mac.
        self.inference = InferenceConfig(flag_force_cpu=cpu, flag_use_half_precision=not cpu)
        self.lp = LivePortraitWrapper(self.inference)
        self.cropper, self.crop_cfg = load_cropper(lp_root)
        self.device = self.lp.device

        bgr = cv2.imread(image_path, cv2.IMREAD_COLOR)
        if bgr is None:
            raise SystemExit(f'cannot read {image_path}')
        h, w = bgr.shape[:2]
        bgr = bgr[: h - h % 2, : w - w % 2]
        self.image = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        self.points = face_points(self.cropper, self.crop_cfg, bgr)

        if box is None:
            # LivePortrait's own crop. Fine for a first look; it hugs the face and clips the hair, so the
            # grid is always rendered with an explicit box (box.py suggests one).
            info = self.cropper.crop_source_image(self.image, self.crop_cfg)
            if info is None:
                raise SystemExit('no face found in the still')
            self.box = None
        else:
            x0, y0, size = (int(v) for v in box)
            if x0 < 0 or y0 < 0 or x0 + size > self.image.shape[1] or y0 + size > self.image.shape[0]:
                raise SystemExit(f'box {box} does not fit inside the picture {self.image.shape[1]}x{self.image.shape[0]}; run box.py, which pads the picture when it has to')
            k = CELL / size
            crop = cv2.resize(self.image[y0:y0 + size, x0:x0 + size], (CELL, CELL), interpolation=cv2.INTER_AREA)
            info = {
                'img_crop': crop,
                'img_crop_256x256': cv2.resize(crop, (256, 256), interpolation=cv2.INTER_AREA),
                'lmk_crop': self.cropper.human_landmark_runner.run(self.image, self.points['landmarks']),
                'M_c2o': np.array([[1 / k, 0, x0], [0, 1 / k, y0], [0, 0, 1]], np.float32),
            }
            self.box = (x0, y0, size)
        self.crop_info = info
        self.M_c2o = info['M_c2o']
        self.lmk = info['lmk_crop']
        self.mask = prepare_paste_back(self.inference.mask_crop, self.M_c2o, dsize=(self.image.shape[1], self.image.shape[0]))

        source = self.lp.prepare_source(info['img_crop_256x256'])
        self.kp = self.lp.get_kp_info(source)
        self.R_s = get_rotation_matrix(self.kp['pitch'], self.kp['yaw'], self.kp['roll'])
        self.features = self.lp.extract_feature_3d(source)
        self.x_s = self.lp.transform_keypoint(self.kp)
        self.eye_ratio = float(calc_eye_close_ratio(self.lmk[None]).mean())
        self.range = Range.for_pose(self.pose()[1])

    def pose(self):
        """(pitch, yaw, roll) of the head in the still, as LivePortrait reads it."""
        return tuple(float(self.kp[k].reshape(-1)[0]) for k in ('pitch', 'yaw', 'roll'))

    @torch.no_grad()
    def render(self, yaw=0.0, pitch=0.0, roll=0.0, eye_x=0.0, eye_y=0.0, lids=1.0, smile=0.0, brow=0.0, stitch=True, crop_only=False):
        """`lids` is the eye opening as a fraction of the opening in the still: 1 leaves it alone, 0 closes."""
        kp = self.kp
        R_d = self._rotation(kp['pitch'] + pitch, kp['yaw'] + yaw, kp['roll'] + roll)
        R_new = (R_d @ self.R_s.permute(0, 2, 1)) @ self.R_s
        delta = kp['exp'].clone()

        if eye_x or eye_y:
            if eye_x > 0:
                delta[0, 11, 0] += eye_x * 0.0007
                delta[0, 15, 0] += eye_x * 0.001
            else:
                delta[0, 11, 0] += eye_x * 0.001
                delta[0, 15, 0] += eye_x * 0.0007
            delta[0, 11, 1] += eye_y * -0.001
            delta[0, 15, 1] += eye_y * -0.001
            follow = -eye_y / 2.0          # the lids follow a vertical glance a little
            delta[0, 11, 1] += follow * -0.001
            delta[0, 13, 1] += follow * 0.0003
            delta[0, 15, 1] += follow * -0.001
            delta[0, 16, 1] += follow * 0.0003
        if smile:
            delta[0, 20, 1] += smile * -0.01
            delta[0, 14, 1] += smile * -0.02
            delta[0, 17, 1] += smile * 0.0065
            delta[0, 17, 2] += smile * 0.003
            delta[0, 13, 1] += smile * -0.00275
            delta[0, 16, 1] += smile * -0.00275
            delta[0, 3, 1] += smile * -0.0035
            delta[0, 7, 1] += smile * -0.0035
        if brow:
            if brow > 0:
                delta[0, 1, 1] += brow * 0.001
                delta[0, 2, 1] += brow * -0.001
            else:
                delta[0, 1, 0] += brow * -0.001
                delta[0, 2, 0] += brow * 0.001
                delta[0, 1, 1] += brow * 0.0003
                delta[0, 2, 1] += brow * -0.0003

        x_d = kp['scale'] * (kp['kp'] @ R_new + delta) + kp['t']
        if lids != 1.0:
            ratio = self.lp.calc_combined_eye_ratio([[self.eye_ratio * lids]], self.lmk)
            x_d = x_d + self.lp.retarget_eye(self.x_s, ratio)
        if stitch:
            x_d = self.lp.stitching(self.x_s, x_d)
        out = self.lp.warp_decode(self.features, self.x_s, x_d)
        crop = self.lp.parse_output(out['out'])[0]
        if crop_only:
            return crop
        return self._paste_back(crop, self.M_c2o, self.image, self.mask)


def sheet(frames, cols, labels=None, pad=6, bg=(255, 255, 255)):
    h, w = frames[0].shape[:2]
    rows = -(-len(frames) // cols)
    canvas = np.full((rows * (h + pad) + pad, cols * (w + pad) + pad, 3), bg, np.uint8)
    for i, f in enumerate(frames):
        r, c = divmod(i, cols)
        y, x = pad + r * (h + pad), pad + c * (w + pad)
        canvas[y:y + h, x:x + w] = f
        if labels:
            cv2.putText(canvas, labels[i], (x + 8, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 3, cv2.LINE_AA)
            cv2.putText(canvas, labels[i], (x + 8, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (20, 20, 20), 1, cv2.LINE_AA)
    return canvas


def parse_box(text):
    return tuple(int(v) for v in text.split(',')) if text else None


def apply_range(r: Range, args) -> Range:
    """Command-line overrides for the range: --yaw L,R  --pitch UP,DOWN  --gaze L,R,UP,DOWN"""
    if getattr(args, 'yaw', None):
        r.yaw_left, r.yaw_right = (float(v) for v in args.yaw.split(','))
    if getattr(args, 'pitch', None):
        r.pitch_up, r.pitch_down = (float(v) for v in args.pitch.split(','))
    if getattr(args, 'gaze', None):
        r.gaze_left, r.gaze_right, r.gaze_up, r.gaze_down = (float(v) for v in args.gaze.split(','))
    return r


def add_range_options(ap):
    ap.add_argument('--yaw', help='head turn limits in degrees: toward picture-left, toward picture-right (default: from the still)')
    ap.add_argument('--pitch', help='head nod limits in degrees: up, down (default 10,13)')
    ap.add_argument('--gaze', help='eye limits: left, right, up, down (default 15,13,13,14)')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Contact sheet of the extreme poses, to check before rendering the grid.')
    ap.add_argument('lp_root')
    ap.add_argument('still', help='box.json from box.py, or a picture together with --box')
    ap.add_argument('out')
    ap.add_argument('--box', help='x,y,size of the head square, when a picture is given instead of box.json')
    add_range_options(ap)
    args = ap.parse_args()

    still, box = args.still, parse_box(args.box)
    if still.lower().endswith('.json'):
        import json
        spec = json.load(open(still))
        still, box = spec['still'], box or tuple(spec['box'])
    elif box is None:
        print('WARNING: no head square given, so LivePortrait picks its own, which clips the hair. Run box.py and pass its box.json.')
    rig = Rig(args.lp_root, still, box=box)
    r = apply_range(rig.range, args)
    pitch0, yaw0, roll0 = rig.pose()
    print(f'device {rig.device}; head in the still: yaw {yaw0:.1f} (positive is toward picture-left), pitch {pitch0:.1f}, roll {roll0:.1f}; eye opening {rig.eye_ratio:.3f}')
    print('range', {k: round(v, 1) for k, v in asdict(r).items()})
    tests = [
        ('the still', None), ('centre', (0, 0, 1)),
        ('left', (-1, 0, 1)), ('right', (1, 0, 1)), ('up', (0, -1, 1)), ('down', (0, 1, 1)),
        ('up-left', (-1, -1, 1)), ('up-right', (1, -1, 1)), ('down-left', (-1, 1, 1)), ('down-right', (1, 1, 1)),
        ('a small glance left', (-0.33, 0, 1)), ('a small glance right', (0.33, 0, 1)),
        ('half closed', (0, 0, 0.5)), ('closed', (0, 0, 0.0)), ('closed, down-left', (-1, 1, 0.0)), ('closed, up-right', (1, -1, 0.0)),
    ]
    frames = []
    for name, spec in tests:
        if spec is None:
            frames.append(cv2.resize(rig.crop_info['img_crop'], (CELL, CELL)))
        else:
            u, v, lids = spec
            frames.append(rig.render(crop_only=True, lids=lids, **look(u, v, r)))
    small = [cv2.resize(f, (384, 384), interpolation=cv2.INTER_AREA) for f in frames]
    cv2.imwrite(args.out, cv2.cvtColor(sheet(small, 4, [t[0] for t in tests]), cv2.COLOR_RGB2BGR))
    print('wrote', args.out, '- look at it: every tile must be one clean face with both eyes showing')
