# What goes wrong, and why

Each row was seen for real. Find the symptom, fix the cause; do not patch the symptom.

## Wrong approach

| What it looks like | Cause | Do instead |
| --- | --- | --- |
| One eye moves and the other stays: cross-eyed, or a "lazy eye" | A pupil drawn over the art, or the art shows only one eye properly (a profile or steep three-quarter) | Regenerate the still with both eyes visible (art-direction.md). Never animate an eye the picture does not show. |
| The head looks detached from the neck when it moves | The head was cut out as a layer and rotated on a pivot | Never cut the art into moving parts. Render whole-head poses from the still; the neck and collar are redrawn with the head each time. |
| Every pose is a slightly different face; features jump | Each pose was generated separately with an image model | One still, posed by LivePortrait. Its poses share one identity and line up pixel for pixel. |
| Double nose, eyes or brows between poses | Poses were cross-faded | Slide neighbours along the motion fields first (`face.js` does). Measured on two characters: 27 to 36 dB against 19 to 26 dB for a plain cross-fade. |
| The character looks at the edge of the page | The still faces away from the content | Regenerate facing the content, or mirror the file before the pipeline. |

## The still and the cut-out

| What it looks like | Cause | Fix |
| --- | --- | --- |
| `box.py` or `pose.py` says no face found | Not a human-like face, face too small, or turned too far | Regenerate closer to the camera. Animals and robots are out of scope. |
| Holes in the eyes or clothes after the cut-out, or blue eyes gone grey | The backdrop's colour is also in the character | `box.py` warns and paints those parts magenta in its preview. Regenerate on the other backdrop (art-direction.md, "Blue or green"). |
| `key.py` refuses the backdrop | Gradient, grey or pale backdrop | Regenerate; say "perfectly flat, uniform, saturated". |
| Coloured rim around hair on a white page | The cut-out was done with a generic background remover | Use `key.py` (`build.py` does); it subtracts the backdrop's share of each edge pixel. |
| Specks of the backdrop's colour in the gaps of curly hair | The backdrop lights the hair, most of all between curls | `key.py` takes out what it safely can. Judge at the size the character is shown, not enlarged: a few specks at three times the size are normal. |
| Pale line around the hair that appears when the head moves | WebP was encoded without `exact` and sharp YUV, so skin colour smeared under the hair's edge | Encode with `encode.sh`, not by hand. |

## Posing

| What it looks like | Cause | Fix |
| --- | --- | --- |
| Poses are coloured vertical streaks, not a face | LivePortrait ran on Apple's GPU backend (MPS) | Run on the CPU. `pose.py` does this by default; do not "speed it up". |
| Hair ghosts or doubles at the edge of the head when it turns | The head square clips the hair (LivePortrait's own crop does) | Use the square from `box.py`. All moving hair must sit inside the yellow line of the preview. |
| The far eye smears or vanishes at one end of the sweep | The head turns past about 30 degrees from the camera | `Range.for_pose` already limits this. If the sheet still shows it, lower that side with `--yaw`. |
| The far lens of the glasses smears past the cheek | Turning further toward the side the head already faces | Narrow that side: `--yaw 14,6` for a head facing picture-right, `--yaw 6,14` for picture-left. |
| Eyes soft or mushy | The face is small in the cell (under about 130 px), or the still is small | Regenerate framed closer, or with less hair volume so the square can be tighter. |
| In-betweens smear; `build.py` warns under 26 dB or over 42 px of motion | Neighbouring poses too far apart | A denser grid (`--grid 9x5`, `9x7`) or a narrower range. |
| `poses.py` stops: the folder "already holds poses rendered from a different picture, square, grid or range" | Pictures are kept by cell name so a run can resume, and a cell means a different look under other settings | Render into a new folder, or pass `--fresh`. |
| The eye band is huge (`build.py` warns) | Something besides the eyes changes between open and closed poses | Look at `check-lids.png`. Usually a still with a hand or prop near the face. |
| A faint tint or wobble on a hood or collar in corner poses | The pose model redraws everything in the square, clothes included | Normal when slight. If it shows at display size, narrow the range or regenerate with the collar lower. |

## In the browser

| What it looks like | Cause | Fix |
| --- | --- | --- |
| A static copy of the hair shows behind the head when it turns | The live head was drawn over an uncut still | The still gets a hole where the head is (`character.js` does this with a mask, in the same frame the canvas appears). |
| A visible line or see-through ring where head meets body | The hole is soft-edged, or the canvas alpha was faded twice | Keep the hole hard-edged and inside the fully solid part of the head square; only the canvas fades at its edge. |
| A halo around the hair in Safari | Textures loaded through `createImageBitmap`, whose alpha options browsers honour unevenly | Load plain `<img>` elements and let WebGL premultiply (`face.js` does). |
| Head never appears on a phone after switching apps | The GPU took the WebGL context back and nothing asked for it again | Listen for `webglcontextlost` for the canvas's whole life and call `preventDefault` (`mind.js` does), then rebuild on `webglcontextrestored`. |
| Smeared or blocky face on an old phone | The GPU only has medium float precision in fragment shaders | `face.js` checks for high precision and leaves the still in place without it. |
| Head slightly blurry | The canvas was measured while a parent was scaled (a fade-in), or the page zooms with a transform | Call `measure()` after the transition, or `measure(scale)` when the host knows the zoom. |
| Images, or the head, never load for a visitor | They were lazy-loaded and the heuristic never fired (embedded browsers, background tabs) | Never lazy-load the character's files. Preload the still. |
| The character is frozen on phones | There is no cursor to follow | `mind.js` looks at wherever a finger lands, and keeps glancing and blinking by itself. |
| The character looks the wrong way | A parent element is mirrored with CSS | Mirror the still file before the pipeline instead. |
| The face sits in the wrong place after an update | A new `rig.json` met an old cached `head.webp` | Put a regenerated set in a new folder and point `base` at it. |
| On the demo page the character stands with its back to the text | The head's turn in the still was read the wrong way round, or the body faces the other way | Add `?faces=left` or `?faces=right` to the demo's address. On a real page, lay it out so the character faces the content. |
| Idle glances go to empty space | The `spots` are numbers copied from another character or layout | Point a spot at the real element with `at: '#id'`; keep numbers only for a prop in the picture itself. |

## Tooling

| What it looks like | Cause | Fix |
| --- | --- | --- |
| `codex exec` hangs with "Reading additional input from stdin" | Standard input is open | Add `< /dev/null`. |
| TypeScript says `character.js` "declares mountCharacter locally, but it is not exported" | A component file named `Character.tsx` sits beside `character.js`, and on a case-insensitive disk the import resolves to the component itself | Give the component file another name (`LiveCharacter.tsx`). |
| `check.mjs` says playwright-core is not installed | It is looked up from the folder you run in | Run it from the scratch folder that has `node_modules`. |
| `check.mjs` says it could not start a browser | That engine is not downloaded for this version of playwright-core | `npx playwright-core install <engine>` in the scratch folder, or `CHROMIUM=/path/to/chrome` for Chromium. |
| `check.mjs` says the character is not live | The page does not expose the handle, or it asked for reduced motion | Set `window.character = mountCharacter(...)` for the check. |
| A local preview dies and the page breaks later | A server started by an agent stops when the session ends | Check against a build served for the length of the check, and judge the deployed page, not a long-lived local one. |
| A browser build disappeared from the Playwright cache | `playwright install` removes builds that no registered install needs | Harmless; they download again on demand. Install from a scratch folder you keep. |
