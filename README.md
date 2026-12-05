# lookalive

An agent skill that turns one still picture of a 3D character into a head that follows the cursor, blinks, and glances around on a web page.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/overview-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/overview-light.svg">
  <img alt="lookalive turning one still picture of a character into a head that follows the cursor on a web page" src="./assets/overview-light.svg" width="100%">
</picture>

When a character on a landing page has to move, the usual shortcuts show. A pupil drawn over the art looks cross-eyed, a head cut out and rotated looks detached from its neck, and poses generated one at a time come back as a slightly different face each time.

With `lookalive` installed, give your agent the art, or a description of a character, and ask it to bring the character to life. It gets one clean still (regenerating the art if it shows a profile or only one eye), renders 35 head poses from that still with [LivePortrait](https://github.com/KwaiVGI/LivePortrait) so every pose is the same face, and puts a small WebGL module on the page that slides between the poses along stored motion fields. The head and both eyes move together, and the face stays sharp between poses.

![The example character following the cursor, blinking, and glancing at the headline](assets/demo.gif)

## Install

Copy `skills/lookalive` into your agent's skills directory:

```bash
git clone https://github.com/maloqab/lookalive.git
cd lookalive

# Standard agent skills path (Codex, OpenCode, Antigravity, etc.)
mkdir -p ~/.agents/skills
cp -R skills/lookalive ~/.agents/skills/lookalive

# Claude Code
mkdir -p ~/.claude/skills
cp -R skills/lookalive ~/.claude/skills/lookalive
```

The first run downloads LivePortrait and its model weights (about 1.8 GB) into a scratch folder.

## Usage

Ask your agent in plain words:

> Bring the character in `art/mascot.png` to life on the landing page. The text sits to the left of it.

> Make me a new character for the hero section, a barista with a green apron, and have it follow the cursor.

> The mascot on our home page looks cross-eyed when it moves. Fix it.

The agent works through eight steps. Each one ends at a picture it has to open and look at, because every failure in this work is visual and a script can exit cleanly while the nose is doubled.

| Step | What happens | What it looks at |
| --- | --- | --- |
| 1 | One still: both eyes visible, facing the page's content, on a flat blue or green backdrop | The still |
| 2 | A square around the head that holds all the hair that moves | `box-preview.png` |
| 3 | Sixteen extreme poses, to catch problems in two minutes | `sheet.png` |
| 4 | The grid: 35 poses, each with open, half-closed and closed eyes (10 to 15 minutes on the CPU) | |
| 5 | Cut-outs, the motion between neighbouring poses, and the band a blink repaints | `check-*.png` |
| 6 | A bare demo page with the character on it | The page |
| 7 | A check in Chromium, WebKit and Firefox | `check-sheet.png`, `page.png` |
| 8 | The files and three modules go into the real site | The real page |

## Try the example

[`examples/raincoat`](examples/raincoat) holds a finished character with its still and the prompt that made it.

```bash
python3 -m http.server 8000     # from the repository root
# then open http://localhost:8000/examples/raincoat/
```

## Run the pipeline yourself

The scripts work without an agent. This rebuilds the example from its still:

```bash
S=skills/lookalive/scripts; WORK=/tmp/character
sh $S/setup.sh $WORK/lp                               # first time: 3 min, 1.8 GB
LP=$WORK/lp/LivePortrait; PY=$WORK/lp/venv/bin/python

$PY $S/box.py   $LP examples/raincoat/still.png $WORK # open box-preview.png
$PY $S/pose.py  $LP $WORK/box.json $WORK/sheet.png    # open sheet.png
$PY $S/poses.py $LP $WORK/box.json $WORK/poses        # 10 to 15 minutes
$PY $S/build.py $WORK/poses $WORK/build               # open the check-*.png pictures
sh  $S/preview.sh $WORK/build $WORK/site              # prints how to serve it
```

## On the page

Three plain JavaScript modules with no dependencies and no build step:

```html
<div id="character" style="width: 440px"></div>
<script type="module">
  import { mountCharacter } from './character.js'
  const base = '/character/'
  const rig = await (await fetch(base + 'rig.json')).json()
  mountCharacter(document.getElementById('character'), {
    base, rig,
    alt: 'A woman in a yellow raincoat holding a tablet',
    spots: [{ at: 'h1', stay: [1200, 1900] }],   // glance at the headline when left alone
  })
</script>
```

The page loads 1.6 to 1.8 MB on a large or dense screen and about 1 MB otherwise. The still (under 200 kB) is all a visitor waits for; the head takes over when it is ready.

| Visitor | What the character does |
| --- | --- |
| Moves a mouse | Head and eyes follow the cursor, then go back to their own business 2.8 seconds after it stops |
| Uses a touch screen | Looks at wherever a finger lands |
| Does nothing | Looks at the visitor, glances at the elements you name, and blinks |
| Asked for reduced motion or data saving, or has no WebGL | Stays a still, and nothing else is downloaded |

A React wrapper is in [`web/LiveCharacter.tsx`](skills/lookalive/web/LiveCharacter.tsx).

## Reference

| File | Covers |
| --- | --- |
| [`SKILL.md`](skills/lookalive/SKILL.md) | The steps and their gates |
| [`references/art-direction.md`](skills/lookalive/references/art-direction.md) | What the still must have, the prompt, blue or green |
| [`references/pipeline.md`](skills/lookalive/references/pipeline.md) | Each script, its options, and what its numbers mean |
| [`references/runtime.md`](skills/lookalive/references/runtime.md) | Mounting, what the character glances at, layout, the browser check |
| [`references/pitfalls.md`](skills/lookalive/references/pitfalls.md) | What goes wrong, by symptom |

## Requirements

- macOS on Apple silicon is what it was tested on. LivePortrait runs on the CPU there; on Apple's GPU backend it returns streaks.
- Python 3.10 to 3.13 (tested on 3.12), `git`, and [ImageMagick](https://imagemagick.org).
- An image generator for the still, unless your art already fits. The tested route is the [Codex CLI](https://github.com/openai/codex).
- Node.js and [playwright-core](https://playwright.dev) for the browser check.

## Limits

- Human-like faces only: stylised 3D, cartoon or photo-like. Animals and robots are out, because the pose model finds the face with a human face detector.
- Head, eyes and blinking. The body stays still, and there is no lip-sync.
- About 14 degrees of head turn each way, with the eyes going further. Glasses work with a narrower turn on one side.
- Use art you have the right to use, and do not animate a real person's likeness without their consent.

## License

[MIT](LICENSE). Community project, not affiliated with the LivePortrait authors. Setup downloads LivePortrait under its own MIT licence, along with InsightFace detection models that are published for non-commercial research only; LivePortrait's licence says to replace them before commercial use. The example character is AI-generated and depicts no real person.
