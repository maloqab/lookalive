# The page

`web/` is the whole browser side: plain modules with no dependencies and no build step.

| File | What it does |
| --- | --- |
| `character.js` | `mountCharacter(element, options)`: puts the still and the head canvas in an element and wires them up. Start here. |
| `mind.js` | What the character pays attention to: the cursor, a finger, the things around it, blinks. All the tunable behaviour is in `DEFAULTS` at the top. |
| `face.js` | The WebGL renderer. Rarely needs touching. |
| `character.d.ts` | Types, so TypeScript projects import `character.js` directly. |
| `LiveCharacter.tsx` | The same as a React component. |
| `demo.html` | A bare page for checking a character before it goes into a real site. It puts the character on the side it does not face (`rig.faces`, or `?faces=left` / `?faces=right`). |

Copy `character.js`, `mind.js` and `face.js` (and `character.d.ts` for TypeScript) into the site's
source. They import each other by relative path, so keep them in one folder.

## What the page loads

From one folder (`base`): `still.webp`, `head.webp`, `lids.webp`, `flow.webp`, the `-sm` copies of
the first three, and `rig.json`. For a 7x5 grid that is 1.2 to 1.6 MB for a large or high-density
display and 0.7 to 0.9 MB otherwise. The still (100 to 180 kB) is all a visitor waits for; the rest
arrives after and the head takes over when it is ready.

## How it is put together

1. The still shows the whole figure, with the centre pose already pasted in, so nothing changes
   visibly when the live head takes over.
2. A square canvas sits exactly over the head (`rig.head`) and draws the pose for the current look.
3. In the same frame the canvas appears, a hole is cut in the still under it (`rig.hole`, a CSS mask),
   so no hair of the still shows behind the live head. The canvas fades out toward its own edge, over
   still that is left whole there, which is why there is no seam at the neck.

The character stays a plain still, and nothing else is downloaded, for a visitor with reduced motion
or data saver on. Without WebGL, or on a GPU that cannot address the atlas precisely, the still also
stays.

## Using it

```html
<div id="character" style="width: 440px"></div>
<script type="module">
  import { mountCharacter } from './character.js'
  const base = '/character/'
  const rig = await (await fetch(base + 'rig.json')).json()
  mountCharacter(document.getElementById('character'), { base, rig, alt: 'Who the character is and what they are doing' })
</script>
```

Give the element a width; its height follows from the still. `mountCharacter` returns
`{ set({ follow, blink }), measure(scale), destroy(), debug }`.

Three things that are easy to get wrong:

- **Never lazy-load the character's files**, and preload the still:
  `<link rel="preload" as="image" type="image/webp" href="/character/still.webp">`.
- **Call `measure()` when a transform changes the size on screen.** The canvas is measured when it is
  laid out. If a parent scales (an entrance animation, a zoomable canvas), call `measure()` when it
  settles, or `measure(scale)` with the known zoom, or the head is drawn at the wrong resolution.
- **Show the character at about half the still's pixel width** (`sizes` option, default 460 px). The
  head is rendered at 512 px; much larger than that on a dense screen and it turns soft next to the body.

## What the character looks at

A look is `u` (-1 far toward picture-left, 1 right) and `v` (-1 up, 1 down); `0, 0` is at the visitor.
With a mouse the character follows the cursor and goes back to its own business 2.8 s after it stops.
On a touch screen it looks at wherever a finger lands. Left alone, it alternates between the visitor
and the `spots` you give it:

```js
mountCharacter(el, {
  base, rig, alt,
  spots: [
    { at: '#headline', jitter: [0.06, 0.05], stay: [1200, 1900], weight: 1 },                 // a thing on the page
    { u: -0.46, v: 0.86, jitter: [0.1, 0.06], stay: [650, 1500], hops: [2, 5], weight: 3 },   // a laptop in the hands
  ],
})
```

- **A thing on the page** (the headline, a button): name it with `at`, a CSS selector or an element.
  It is found again at every glance, so it stays right on a phone, where the headline is above the
  character and not beside it.
- **A thing in the picture** (a prop in the hands): give `u` and `v`. Measure from between the eyes
  to the prop, in CSS pixels at the size the character is shown (`dx` right, `dy` down):
  `u = dx / hypot(dx, 420)`, `v = dy / hypot(dy, 320)`, then add about 0.25 to `v`, because a thing
  in the hands is nearer than the page is. Worked example: shown 440 px wide, a mug 90 px right of
  the eyes and 200 px below them gives `u = 0.21`, `v = 0.53 + 0.25 = 0.78`. To see where a look
  lands, hold it in the browser console: `character.debug.hold(0.21, 0.78)`, then `.release()`.

The default spots are two neutral glances to the sides; replace them with what is really there.
`hops` makes several short looks in a row at one spot, which reads as reading or working.

## Laying it out

- The character faces the content. If the text is on the left, the still was generated turned toward
  the left.
- Keep the prop out of the text: make the character exactly as wide as its column, and let only the
  back overhang the frame.
- Stand the figure on the bottom edge of its frame so the cut at the legs is hidden by it.
- On a phone, put it under the text, centred, about 80% of the width.

## Checking it

The check needs `playwright-core` and the three browsers, in a scratch folder outside the site:

```bash
mkdir -p $WORK/pw && cd $WORK/pw && npm init -y >/dev/null && npm install playwright-core
npx playwright-core install chromium webkit firefox
```

`check.mjs` looks `playwright-core` up from the folder it is run in, so run it from that folder. If a
folder like it already exists on the machine, use it. `CHROMIUM=/path/to/chrome` makes the Chromium
run use a browser that is already installed.

To check a character before it goes into a site, make the demo page and serve it as a background
command (a foreground server blocks the session):

```bash
sh <skill>/scripts/preview.sh $WORK/build $WORK/site        # a third argument sets the port it prints
python3 -m http.server 8000 --directory $WORK/site
```

A draft grid says so: a label in the corner of the demo page, a warning in the browser console, and a
`NOTE` from `check.mjs`. It can pass the check as a draft and must still not be published.

Then, from the folder that has playwright-core:

```bash
node <skill>/scripts/check.mjs http://localhost:8000/demo.html $WORK/checks/chromium
node <skill>/scripts/check.mjs http://localhost:8000/demo.html $WORK/checks/webkit --engine webkit
node <skill>/scripts/check.mjs http://localhost:8000/demo.html $WORK/checks/firefox --engine firefox
```

It exits non-zero unless the head turns, the eyes close, the character follows the pointer and moves
when left alone, with no console errors or failed requests. Then open what it wrote and look.

`check-sheet.png`, the head in every pose:

- every head in the sweeps is one sharp face, with no doubled features between key poses;
- both eyes move together and both close;
- in the magnified rows the neck, collar and hair ends meet the body with no line, gap or ghost;
- no stray hair and no coloured rim around the head.

`page.png` and `page-phone.png`, the whole page at desktop and phone size:

- the character faces the content, and nothing it holds covers the text;
- on the phone the character sits under the text and is not cut off at the sides.

WebKit is the engine that finds what Chromium hides, and most visitors arriving from a shared link
are on phones, so the WebKit run is not optional. On a real page, expose the handle
(`window.character = mountCharacter(...)`) for the duration of the check.

## Regenerating a character that is already live

The files have fixed names. Browsers and hosts cache them, and a new `rig.json` with an old `head.webp`
puts the face in the wrong place. Put a regenerated set in a new folder (`/character-2/`) and point
`base` at it, rather than overwriting.

## Limits

- Head and eyes only. The body is still; no walking, waving or lip-sync.
- About 14 degrees of head turn each way and 10 to 13 of nod, with the eyes going further.
- One look direction for both eyes and head together: the head cannot stay still while only the eyes
  move, although near the centre a glance is nearly all eyes.
