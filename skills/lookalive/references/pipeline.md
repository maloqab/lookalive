# The pipeline, step by step

Step numbers are the ones in SKILL.md. Step 1 (the still) is in art-direction.md; steps 7 and 8 (the
browser check and the real page) are in runtime.md.

Work in one scratch folder, `$WORK`. Nothing in it goes into the site's repository except what
`encode.sh` writes at the end. `<skill>` is the folder SKILL.md is in.

```bash
WORK=/tmp/character            # anywhere outside the repo
LP=$WORK/lp/LivePortrait
PY=$WORK/lp/venv/bin/python
```

## 0. Setup, once per machine

```bash
sh <skill>/scripts/setup.sh $WORK/lp
```

Clones LivePortrait at the tested commit, makes a virtual environment and downloads the weights:
2 to 3 minutes, about 1.8 GB on disk. Needs git and Python 3.10 to 3.13 (`PYTHON=python3.12 sh ...`
if `python3` is newer than PyTorch supports). `encode.sh` needs ImageMagick (`brew install imagemagick`).
If a setup already exists on the machine, reuse it: point `LP` and `PY` at it.

Tested on Apple silicon with Python 3.12, PyTorch 2.15, OpenCV 4.12 and 5.1, NumPy 2.5.

## 2. The head square

```bash
$PY <skill>/scripts/box.py $LP $WORK/still.png $WORK
```

Prints the square and writes `box.json` and `box-preview.png`. **Open the preview**; a legend in its
corner says what each line is. The red square is what gets redrawn for every pose. All the hair that
should move with the head must sit inside the yellow line, and the bottom edge of the red square
should cross the chest or shoulders. If the head is near an edge of the picture, the script pads the
picture and uses the padded copy from then on (`box.json` names it).

Adjust by editing `box.json` (`"box": [x, y, size]`) when:
- hair is cut by the square: make it larger (the face gets smaller, so stop at a face of about 130 px);
- a raised hand or a tall hat was counted as hair: make it smaller.

**Magenta in the preview** marks parts that are close to the backdrop's colour. A few specks in the
gaps of the hair are normal. A patch on the character (an iris, a shirt) comes with a `WARNING`: that
part would lose its colour or turn see-through, so regenerate the still on the other backdrop.

## 3. The check sheet

```bash
$PY <skill>/scripts/pose.py $LP $WORK/box.json $WORK/sheet.png
```

Sixteen extreme poses in one to two minutes: the corners of the range, small glances, half-closed and
closed eyes. It also prints how the head sits in the still. **Open the sheet.** Every tile must be one
clean face with both eyes. Fix what is wrong here, where it costs two minutes, not after the full render.

| On the sheet | Change |
| --- | --- |
| Far eye smears, doubles or disappears in "left" or "right" tiles (narrower but whole is fine) | Lower that side: `--yaw L,R` (degrees toward picture-left, picture-right) |
| Glasses rim smears past the cheek | See "Glasses" below |
| Chin or forehead distorts in "up" / "down" | `--pitch UP,DOWN` (default 10,13) |
| Whites of the eyes show too much, or irises smear | `--gaze L,R,UP,DOWN` (default 15,13,13,14; never above about 18) |
| Closed eyes look wrong in one corner only | Acceptable; a blink lasts a quarter of a second |

Whatever range options you settle on, pass the same ones to `poses.py`.

### Glasses

They work, with a narrower turn on one side. Turning further toward the side the head already faces
pushes the far lens past the cheek, where it smears. Narrow that side only:

- head faces picture-right in the still (the script prints a negative yaw): `--yaw 14,6`
- head faces picture-left (positive yaw): `--yaw 6,14`

Tested: the default range smeared the far rim in four of sixteen tiles; with `--yaw 14,6` all sixteen
were clean.

## 4. The key poses

```bash
$PY <skill>/scripts/poses.py $LP $WORK/box.json $WORK/poses-draft --draft     # 5x3, about 4 minutes
$PY <skill>/scripts/poses.py $LP $WORK/box.json $WORK/poses                   # 7x5, about 10 minutes
```

Each pose is rendered with open, half-closed and closed eyes, plus a few true in-between poses used
only to score the result. About 5 seconds a render on an M-series CPU; run it in the background and
keep working. Rerunning skips pictures already on disk, so an interrupted run resumes.

A folder holds one set of poses. After changing the grid, the range, the square or the picture,
render into a new folder; the script stops if the folder holds poses made with other settings
(`--fresh` deletes them first).

| Grid | Renders | Use |
| --- | --- | --- |
| `--draft` (5x3) | about 50 | A first look at a new character. Good enough to judge, not to ship. |
| 7x5 (default) | about 110 | What ships. |
| `--grid 9x5`, `9x7` | 140 to 200 | Only when `build.py` warns that neighbouring poses are too far apart. |

The browser side works with any grid.

## 5. Build

```bash
$PY <skill>/scripts/build.py $WORK/poses $WORK/build
```

Cuts every pose out of its backdrop, measures the motion between neighbouring poses, finds the band
around the eyes that a blink repaints, pastes the centre pose into the still, and writes `rig.json`.
Ten seconds. Read what it prints:

- **in-between scores.** "Sliding then blending" should sit near 27 to 36 dB, 6 to 10 dB above the
  plain cross-fade beside it. Under 26 dB it warns.
- **largest motion between neighbouring poses.** Around 30 px is normal. Over 42 px it warns.
- **eye band.** Roughly 240 x 150 px. Much larger means something other than the eyes moved.

A draft grid has its poses twice as far apart, so it misses both bars (21 to 24 dB and 47 px were
measured) and prints a `note` for each in place of a warning. That is fine for judging a character:
in `check-between.png` the middle column may be softer than the left one, but it must still show one
nose and one pair of eyes. Never publish a draft grid; with the full grid a `WARNING` is a failure.

**Open the check pictures** before encoding:

| Picture | Look for |
| --- | --- |
| `check-still.png` | The whole figure on white: no holes in the figure, no backdrop left, no coloured rim |
| `check-edges.png` | The head on white and on dark: hair edges soft and clean on both |
| `check-head.png` | The grid of poses: looking left to right across, up to down |
| `check-lids.png` | Half-closed eyes in the top half, closed in the bottom half, for every pose |
| `check-between.png` | Left: a pose rendered for real. Middle: the same pose made by sliding and blending. They should be hard to tell apart. Right: a plain cross-fade, for contrast |

`--still-crop x0,y0,x1,y1` trims the still, for example to end the figure higher than the picture
does. It must contain the whole head square. `--no-avatar` skips the small square portrait.

## 6. A first look, and encoding

```bash
sh <skill>/scripts/preview.sh $WORK/build $WORK/site      # the bare demo page, ready to serve
sh <skill>/scripts/encode.sh $WORK/build <site>/public/character      # the files alone, for a real site
```

`preview.sh` encodes into `$WORK/site/assets` and puts `demo.html` and its three modules beside it;
serve that folder as a background command and check it (runtime.md) before touching a real site.
`encode.sh` writes the WebP files and copies `rig.json`. Always encode with these scripts: the
options they set are what keep a pale line from appearing around dark hair.

Typical sizes for a 7x5 grid: still 100 to 180 kB, head 800 to 1050 kB (450 to 560 kB small), lids
210 to 310 kB (120 to 160 kB small), flow 100 kB.

## What the look numbers mean

`pose.py` maps a look `(u, v)` to head angles and gaze:

- `u` -1 is toward picture-left, +1 picture-right. `v` -1 is up, +1 down. `(0, 0)` is the still.
- Positive yaw turns the head toward picture-left. Positive pitch is down.
- The eyes lead: at a third of the way out the eyes have done half their travel and the head a fifth
  of its own. That is what makes a small glance read as a glance and not a nod.
- `Range.for_pose` reads the head's yaw in the still and allows up to 14 degrees further each way,
  stopping where the total would pass 30 degrees from the camera.

## Licence

LivePortrait's code is MIT. The face detector it downloads (InsightFace `buffalo_l`) is published for
non-commercial research use. Both are used here only on the machine, to make pictures; neither is
shipped. For a commercial product, raise this with whoever owns the project before publishing.
