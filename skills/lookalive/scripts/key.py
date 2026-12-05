"""Cut a figure out of a flat, saturated blue or green backdrop.

    python key.py in.png out.png            # writes an RGBA PNG

The backdrop is the only strongly blue (or green) thing in the picture, so "how far does that channel
lead the other two" places every pixel on a line between backdrop and figure. Transparency is read
off that line, and the backdrop's share of the colour is then subtracted, which is what stops a
coloured rim showing when the figure sits on a white page. Last, any lead the backdrop's colour still has
on the figure itself (its reflection in the hair) is removed.

Which of the two the backdrop is gets read off the border of the picture. Pass `channel` to `key()`
when keying a crop whose border is mostly figure.
"""

from __future__ import annotations

import sys

import cv2
import numpy as np

NAMES = {1: 'green', 2: 'blue'}


def backdrop_channel(rgb8: np.ndarray) -> int:
    """1 for a green backdrop, 2 for a blue one, judged from the picture's border."""
    h, w = rgb8.shape[:2]
    m = max(4, min(h, w) // 50)
    border = np.concatenate([rgb8[:m].reshape(-1, 3), rgb8[-m:].reshape(-1, 3), rgb8[:, :m].reshape(-1, 3), rgb8[:, -m:].reshape(-1, 3)])
    median = np.median(border.astype(np.float32), axis=0)
    k = int(np.argmax(median))
    lead = median[k] - max(median[c] for c in range(3) if c != k)
    if k == 0 or lead < 60:
        raise SystemExit(
            f'backdrop colour {median.round().astype(int).tolist()} is not a flat, saturated blue or green. '
            'Regenerate the picture on one (see references/art-direction.md).'
        )
    return k


def lead_of(rgb: np.ndarray, k: int) -> np.ndarray:
    """How far the backdrop's channel leads the other two: large on the backdrop, near zero or below on the figure."""
    others = [c for c in range(3) if c != k]
    return rgb[..., k] - np.maximum(rgb[..., others[0]], rgb[..., others[1]])


def backdrop(rgb: np.ndarray, sure: np.ndarray, sigma: float = 24.0) -> np.ndarray:
    """The backdrop colour behind every pixel: its sure pixels, blurred across the figure."""
    w = sure.astype(np.float32)
    num = cv2.GaussianBlur(rgb * w[..., None], (0, 0), sigma)
    den = cv2.GaussianBlur(w, (0, 0), sigma)
    est = num / np.maximum(den, 1e-4)[..., None]
    # far inside the figure no backdrop pixel is within reach, so fall back to the overall colour
    mean = rgb[sure].mean(0)
    k = np.clip(den / 0.02, 0, 1)[..., None]
    return est * k + mean * (1 - k)


def _split(rgb8: np.ndarray, k: int, reach: int):
    """The first reading of a picture: how far every pixel leans toward the backdrop."""
    rgb = rgb8.astype(np.float32)
    lead = lead_of(rgb, k)
    level = float(np.median(lead[lead > 0.6 * lead.max()]))             # how far it leads on the backdrop itself
    bg = backdrop(rgb, lead > 0.88 * level)
    bg_lead = np.maximum(lead_of(bg, k), 1.0)
    rough = np.clip(1 - lead / bg_lead, 0, 1)                          # exact only for colours with no lead of their own
    opened = rough < 0.12                                              # clearly backdrop
    near = cv2.dilate(opened.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1))) > 0
    return rgb, lead, bg, bg_lead, rough, near


def leaning(rgb8: np.ndarray, channel: int | None = None, reach: int = 5):
    """Where the figure itself is close to the backdrop's colour: blue eyes or a blue shirt on blue.

    Returns (mask, size in pixels of the largest such patch). Those pixels lose that colour in the
    cut-out and the strongest of them turn see-through, so a large patch means the picture is on the
    wrong backdrop. Specks of a few dozen pixels in the gaps of the hair are normal.
    """
    k = backdrop_channel(rgb8) if channel is None else channel
    _, _, _, _, rough, near = _split(rgb8, k, reach)
    mask = (rough < 0.88) & ~near
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    return mask, int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0


def key(rgb8: np.ndarray, channel: int | None = None, reach: int = 5, lo: float = 0.06, hi: float = 0.96, sheen: float = 0.0, spill: float = 22.0) -> np.ndarray:
    k = backdrop_channel(rgb8) if channel is None else channel
    rgb, lead, bg, bg_lead, rough, near = _split(rgb8, k, reach)
    core = cv2.erode((rough > 0.985).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) > 0

    # the figure's own colour next to each edge pixel: the nearest pixel that is certainly figure
    _, labels = cv2.distanceTransformWithLabels((~core).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(core)
    lut_y = np.zeros(labels.max() + 1, np.int32)
    lut_x = np.zeros(labels.max() + 1, np.int32)
    lut_y[labels[ys, xs]] = ys
    lut_x[labels[ys, xs]] = xs
    fg = rgb[lut_y[labels], lut_x[labels]]
    fg_lead = np.minimum(lead_of(fg, k), 0.5 * bg_lead)

    alpha = np.clip((bg_lead - lead) / (bg_lead - fg_lead), 0, 1)
    alpha = np.clip((alpha - lo) / (hi - lo), 0, 1)
    # away from the open backdrop only a strongly backdrop-coloured pixel can be see-through: a slit between two locks of hair
    alpha = np.where(near | (rough < 0.75), alpha, 1.0).astype(np.float32)

    # take the backdrop's share out of the colour; where almost nothing is left, use the neighbour's colour
    a = alpha[..., None]
    pure = np.clip((rgb - (1 - a) * bg) / np.maximum(a, 1e-3), 0, 255)
    trust = np.clip((alpha - 0.12) / 0.4, 0, 1)[..., None]
    colour = np.where(core[..., None], rgb, pure * trust + fg * (1 - trust))
    colour = np.where(a > 0, colour, fg)                               # bleed under the transparent part
    # The backdrop also lights the figure: hair picks up its colour, in the gaps between locks most of
    # all. Nothing on the figure may lead in the backdrop's channel, so that lead is taken out (`sheen` is the
    # share of it to keep; anything above zero shows as coloured specks in curly or red hair).
    others = [c for c in range(3) if c != k]
    top = np.maximum(colour[..., others[0]], colour[..., others[1]])
    colour[..., k] = np.where(colour[..., k] > top, top + sheen * (colour[..., k] - top), colour[..., k])
    # Near the open backdrop the figure also carries its reflected light, most of all in the gaps between
    # curls, and a see-through pixel keeps whatever of the backdrop could not be subtracted exactly: olive
    # in red hair on green, violet at the edge of skin on blue. So close to the backdrop, and fading out
    # over `spill` pixels, the backdrop's channel is held down to the average of the other two, plus
    # whatever it has over that average in the figure's own colours a little further in. That last part is what
    # lets blond hair and yellow clothes keep their colour at the edge on a green backdrop.
    away = cv2.distanceTransform((alpha > 0).astype(np.uint8), cv2.DIST_L2, 5)
    over_average = colour[..., k] - (colour[..., others[0]] + colour[..., others[1]]) / 2
    inner = ((alpha >= 1) & (away > 0.45 * spill)).astype(np.float32)
    reach_in = 1.5 * spill
    weight = cv2.GaussianBlur(inner, (0, 0), reach_in)
    own = cv2.GaussianBlur(np.maximum(over_average, 0) * inner, (0, 0), reach_in) / np.maximum(weight, 1e-4)
    own *= np.clip(weight / 0.02, 0, 1)                                 # nothing of the figure within reach: hold to the average
    hold = np.clip(1.25 - away / spill, 0, 1)
    colour[..., k] -= hold * np.maximum(0, over_average - own)
    return np.dstack([np.clip(colour, 0, 255), alpha * 255]).round().astype(np.uint8)


def over(rgba: np.ndarray, colour=(255, 255, 255)) -> np.ndarray:
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3] * a + np.array(colour, np.float32) * (1 - a)).round().astype(np.uint8)


if __name__ == '__main__':
    src, dst = sys.argv[1:3]
    rgb = cv2.cvtColor(cv2.imread(src, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    k = backdrop_channel(rgb)
    out = key(rgb, k)
    cv2.imwrite(dst, cv2.cvtColor(out, cv2.COLOR_RGBA2BGRA))
    print(NAMES[k], 'backdrop; alpha: clear', round(float((out[..., 3] == 0).mean()), 3), 'solid', round(float((out[..., 3] == 255).mean()), 3))
