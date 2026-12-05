---
name: lookalive
description: Use when a 3D or cartoon character, mascot, avatar or portrait render has to look alive on a web page (head and eyes that follow the cursor, blinking, idle glances), when existing character art must be redrawn from a new angle, or when an animated character looks cross-eyed, lazy-eyed, ghosted, or has a head that seems detached from its neck.
---

# lookalive

## Overview

One still picture of a character becomes a head that turns, eyes that look and lids that blink,
following the visitor's cursor. A finished example, with its still and its prompt, is in
`examples/raincoat` of https://github.com/maloqab/lookalive.

Three ideas carry it. Hold to all three:

1. **Never cut the art into moving parts.** A pivoting head layer looks detached from its neck, and a
   pupil drawn over the art looks cross-eyed.
2. **Render every head pose from the one still** with LivePortrait, so all poses are the same
   character and line up pixel for pixel.
3. **Slide neighbouring poses into line before blending them** in the browser, using stored motion
   fields. A plain cross-fade doubles the nose and eyes.

`<skill>` below is the folder this file is in. Everything except generating the still runs locally.

## When to use

Use for a human-like character: stylised 3D, cartoon or photo-like, with a face a human face detector
can find. It gives head and eye movement and blinking.

Do not use for animals or robots, for body movement (walking, waving), for lip-sync, or for video.
Before using it in a commercial product, read "Licence" in `references/pipeline.md`.

## Approaches that fail

These are what an agent reaches for first. Each was tried or measured.

| Approach | What the visitor sees |
| --- | --- |
| Head cut out as a layer, rotated on a neck pivot | A head floating off its neck |
| Irises or eyelids drawn over the art | One live eye and one dead one |
| Each head pose generated separately with an image model | A different face in every pose; nothing lines up |
| Cross-fading between poses | Two noses between poses (19-26 dB against 27-36 dB) |
| Animating art that shows one eye, or a profile | Nothing can fix it: regenerate the still first |

## The steps

Each step ends at a gate. **Open the picture the step wrote and look at it** before the next step;
the numbers a script prints cannot see a doubled nose. Details and options: `references/pipeline.md`.

```bash
WORK=/tmp/character; LP=$WORK/lp/LivePortrait; PY=$WORK/lp/venv/bin/python
```

If LivePortrait is already set up on this machine, point `LP` and `PY` at it and skip step 0.

| # | Do | Gate |
| --- | --- | --- |
| 0 | `sh <skill>/scripts/setup.sh $WORK/lp` (first time on a machine: 3 min, 1.8 GB; after that, seconds) | Prints `ready` |
| 1 | Look at the art you were given, then get the still: `references/art-direction.md`. Save as `$WORK/still.png` | Both eyes visible, facing the page's content, flat blue or green backdrop |
| 2 | `$PY <skill>/scripts/box.py $LP $WORK/still.png $WORK` | `box-preview.png`: all moving hair inside the yellow line, no magenta on the character |
| 3 | `$PY <skill>/scripts/pose.py $LP $WORK/box.json $WORK/sheet.png` (2 min) | `sheet.png`: sixteen clean faces, both eyes in each |
| 4 | `$PY <skill>/scripts/poses.py $LP $WORK/box.json $WORK/poses` (10 min, in the background; for a 4 min first look add `--draft` and use another folder) | Prints `done` |
| 5 | `$PY <skill>/scripts/build.py $WORK/poses $WORK/build` | No `WARNING` (a draft prints notes instead); the `check-*.png` pictures are clean |
| 6 | `sh <skill>/scripts/preview.sh $WORK/build $WORK/site`, then serve `$WORK/site` in the background | The demo page opens |
| 7 | `node <skill>/scripts/check.mjs <url> <out dir> --engine chromium`, then `webkit`, then `firefox` (run from a folder with playwright-core: `references/runtime.md`) | Exit 0 three times; each `check-sheet.png` and `page.png` looked at |
| 8 | Into the real site: `sh <skill>/scripts/encode.sh $WORK/build <site>/public/character`, copy `<skill>/web/*.js`, mount it (`references/runtime.md`), then step 7 again on that page | The character faces the content; its prop clears the text |

Range options chosen at step 3 (`--yaw`, `--pitch`, `--gaze`) are passed again at step 4.

## Quick reference

| Need | Where |
| --- | --- |
| The prompt for a new view of existing art, or for a new character; blue or green | `references/art-direction.md` |
| Glasses, a small face, long hair, denser grids, what the scores mean, licence | `references/pipeline.md` |
| Mounting in a page, what the character glances at, layout, React, the browser check | `references/runtime.md`, `web/demo.html`, `web/LiveCharacter.tsx` |
| A symptom you can see | `references/pitfalls.md` |

## Common mistakes

- **Skipping a gate because the script exited 0.** Every failure this skill prevents is visual.
- **Animating the art as given.** A profile, one visible eye or a gradient backdrop: regenerate first.
- **Rendering the full grid before looking at the sheet.** The sheet costs two minutes.
- **Moving LivePortrait to the Apple GPU for speed.** It returns coloured streaks. CPU only.
- **Running `codex exec` without `< /dev/null`.** It waits on standard input and never starts.
- **Encoding WebP by hand, or lazy-loading the character's files.** Use `encode.sh`; preload the still.
- **Checking in Chromium only.** WebKit is where the differences show, and it is what phones run.
- **Publishing a real person's regenerated likeness before they have seen it**, or animating art
  you have no right to use.
