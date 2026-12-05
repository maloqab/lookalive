# The still

Everything is made from one picture of the character. Most failures later trace back to this picture,
so generate it again rather than work around it.

## Start with the art you have

Open it and go down the table below. Art made for a poster or a profile picture almost never passes:
a profile, one hidden eye, a gradient or grey backdrop, or a body turned away from where the page's
content will be. If any row fails, do not animate it and do not repair it in an editor: regenerate it
with opening A of the prompt, using the art as the reference. If every row passes, copy it to
`$WORK/still.png` and go on.

## What the picture must have

| Requirement | Why |
| --- | --- |
| A human-like face. Stylised 3D, cartoon and photo-like all work; animals and robots do not. | The pose model finds the face with a human face detector. |
| Both eyes fully visible and open, head within about 20 degrees of the camera. A gentle three-quarter view is ideal. A profile is not usable. | An eye the picture does not show cannot be animated. This is what makes a character look cross-eyed or lazy-eyed. |
| Looking into the camera, mouth closed, relaxed expression. | The picture is the pose the character returns to when it looks at the visitor. |
| Nothing across the eyes or brows: no hair strands, hands, steam, props. | Whatever covers the face is dragged along with it. |
| The body turned toward where the page's content will be, with any prop on that side. | The character should face the text, not the edge of the page. |
| One flat, saturated backdrop with no gradient, shadow, floor line or vignette, in a colour the character does not contain. See "Blue or green". | The cut-out reads transparency from how far the backdrop's colour leads. |
| Empty space above the hair (about a sixth of the height) and on both sides of the head. | The square around the head needs room. `box.py` pads when it must, but real space is better. |
| 1024 x 1536 or larger, face at least 200 px wide. | Below that the eyes come out soft. |
| Hair that fits around the head: shoulder length or shorter moves as one piece. | Hair hanging below the square stays still while the head turns. |

Glasses work, with one limit: see "Glasses" in pipeline.md.

## Blue or green

| The character has | Backdrop |
| --- | --- |
| No blue, purple, violet or cyan anywhere, eyes included | Blue `#1F4FBF` (the default) |
| Any of those colours | Green `#18B24B`. Then nothing green, lime or teal. |
| Both families (blue jeans and a green scarf) | Change one of them in the prompt first. There is no third backdrop. |

Wherever the backdrop's colour is the strongest of the three in part of the character, that part loses
the colour in the cut-out (blue eyes come out grey on blue), and where it is strong the part turns
see-through. `box.py` checks for this and paints such patches magenta in its preview. Yellow, blond,
red and brown are safe on both. On blue, cool white and grey lose their bluish cast.

## The prompt

One prompt with two openings. With opening A, describe only pose, camera, framing and backdrop, and
never the face, hair or outfit: the attached art carries those, and words about them pull the result
away from it. With opening B, one sentence says who the character is.

```
Use your image generation tool to create ONE new image, then reply with only the absolute path of
the saved file. Do not write code and do not run any other commands.

<OPENING>

The character stands in a three-quarter view with the BODY TURNED TOWARD THE <LEFT/RIGHT> side of the
picture. <What the hands hold or do, on that side of the picture. A prop is plain, with no logo.>

The HEAD is upright and turned toward the camera in a gentle three-quarter view, so that BOTH EYES
are fully visible, open and symmetrical. The character looks directly into the camera with a relaxed,
closed-mouth smile. Nothing covers the eyes or eyebrows.

Soft, even, neutral white studio lighting. The background colour does not light or tint the
character: hair, skin and clothes keep their own colours.

Framing: vertical 2:3 portrait, from mid-thigh up. The whole head is inside the frame, with clear
empty space above the hair (about a sixth of the picture height) and on both sides of the head.

Background: one perfectly flat, uniform, saturated blue (#1F4FBF) with no gradient, no shadow,
no floor line and no vignette. Nothing in the character is blue. Size 1024x1536.
```

**Opening A, the character already exists at the wrong angle.** Attach the existing art.

```
The attached image is the reference: a 3D animated character in a Pixar-like render style.
Re-render the SAME character: same face, hair, skin tone, outfit and render style.
Change only the pose and camera.
```

**Opening B, a new character from a description.**

```
A 3D animated character in a Pixar-like render style: <who they are, hair, clothes, in one sentence>.
```

Name the style the art really has in place of "Pixar-like" when it differs. For the green backdrop the
last paragraph becomes:

```
Background: one perfectly flat, uniform, saturated green (#18B24B) with no gradient, no shadow,
no floor line and no vignette. Nothing in the character is green. Size 1024x1536.
```

## Generating with the Codex CLI

Any image generator that takes a reference image will do. This is the path that was tested:

```bash
cp <the existing art> "$WORK/reference.png"        # opening A only
# write the finished prompt to $WORK/prompt.txt, then:
cd "$WORK" && codex exec --skip-git-repo-check -s read-only -C "$WORK" -i reference.png -o "$WORK/last.txt" \
  "$(cat prompt.txt)" < /dev/null > "$WORK/run.log" 2>&1
cp "$(tail -1 "$WORK/last.txt")" "$WORK/cand1.png"   # the picture itself is under ~/.codex/generated_images/
```

- `< /dev/null` is required. Without it `codex exec` waits for standard input and never starts.
- Leave out `-i reference.png` for opening B.
- Each run takes about a minute. Make two candidates (`cand1.png`, `cand2.png`; they can run at the
  same time, each with its own `last` file), choose one, and copy it to `$WORK/still.png`.

## Choosing between candidates

Put the candidates side by side, with the reference when there is one
(`magick a.png b.png ref.png +append side.png`), and look.

- With a reference: prefer the candidate whose skin tone, hair colour and face proportions are closest
  to it; the outfit rarely drifts.
- Without one: prefer the candidate with both eyes equally open, the head nearest a gentle
  three-quarter view, and the most room around the hair.

Then check the requirements table again on the one you chose.

The backdrop also lights the character a little, and pale, glossy things show it most: silver hair
came out lavender on blue. The lighting paragraph of the prompt is there to hold that down (measured:
it halved the cast), so keep it. If a cast still shows on the chosen candidate, generate again.

## Likeness and privacy

- Use art you made or have the right to use. Redrawing someone else's character does not make it
  yours.
- A prompt never contains a name or any personal detail. Describe what is visible.
- When the character is a real person, the new picture is a regenerated likeness of them. They see it
  and approve it before it is published.
- If the character faces the wrong way and cannot be regenerated, mirror the file before anything else
  (`magick still.png -flop still.png`). Never mirror with CSS afterwards: the page measures where the
  cursor is relative to the eyes, and a mirrored parent makes the character look the wrong way.
