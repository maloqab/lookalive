import { createMind } from './mind.js'

// The character is one still picture until the head is ready, and stays one for anyone who asked for less
// motion or to save data, and wherever WebGL cannot run. Then a canvas takes over the square that holds the
// head, and the still gets a hole cut in it there, so no stray hair of the still shows when the live
// head turns away from where it was.

const wantsStill = () => matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData === true

/**
 * Put a living character into an element.
 *
 * @param {HTMLElement} root  an empty element; it is given the still's proportions. Size it with CSS width.
 * @param {object} options
 *   base   URL of the folder holding still.webp, head.webp, lids.webp, flow.webp and their -sm copies
 *   rig    the object in rig.json
 *   alt    what the picture shows, for people who cannot see it
 *   sizes  the `sizes` attribute for the still (how wide the character is shown), default "(min-width: 1024px) 460px, 70vw"
 *   ...    anything from DEFAULTS in mind.js: spots, home, reach, attention, spring, blink
 * @returns {{set: Function, measure: Function, destroy: Function, debug: object | null}}
 *   debug is null when the character stays a still on purpose (reduced motion, data saver)
 */
export function mountCharacter(root, { base, rig, alt = '', sizes = '(min-width: 1024px) 460px, 70vw', ...behaviour }) {
  if (!base.endsWith('/')) base += '/'
  if (rig.draft) console.warn('character: this is a draft grid, for judging a character. Render the full grid before publishing.')
  const [W, H] = rig.still
  const [hx, hy, hw] = rig.head
  const [l, t, r, b] = rig.hole
  // everything except the hole: an outer rectangle and an inner one, filled with the even-odd rule
  const hole = `url("data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1 1' preserveAspectRatio='none'><path fill-rule='evenodd' d='M0 0H1V1H0ZM${l} ${t}H${r}V${b}H${l}Z'/></svg>`,
  )}")`

  if (getComputedStyle(root).position === 'static') root.style.position = 'relative'
  root.style.aspectRatio = `${W} / ${H}`

  const still = new Image(W, H)
  still.alt = alt
  still.decoding = 'async'
  still.draggable = false
  still.sizes = sizes
  still.srcset = `${base}still-sm.webp ${Math.round(W / 2)}w, ${base}still.webp ${W}w`
  still.src = `${base}still.webp`
  Object.assign(still.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', userSelect: 'none' })

  const canvas = document.createElement('canvas')
  canvas.setAttribute('aria-hidden', 'true')
  Object.assign(canvas.style, {
    position: 'absolute',
    left: `${hx * 100}%`,
    top: `${hy * 100}%`,
    width: `${hw * 100}%`,
    aspectRatio: '1',
    pointerEvents: 'none',
    visibility: 'hidden',
  })
  root.append(still, canvas)

  const unmount = () => {
    still.remove()
    canvas.remove()
  }
  if (wantsStill()) return { set() {}, measure() {}, debug: null, destroy: unmount }

  const mask = { maskImage: hole, webkitMaskImage: hole, maskSize: '100% 100%', webkitMaskSize: '100% 100%', maskRepeat: 'no-repeat', webkitMaskRepeat: 'no-repeat' }
  const mind = createMind(canvas, {
    rig,
    base,
    ...behaviour,
    onLive(live) {
      // the hole and the canvas change together, in one frame, so there is never a head missing or doubled
      for (const k in mask) still.style[k] = live ? mask[k] : ''
      canvas.style.visibility = live ? 'visible' : 'hidden'
      behaviour.onLive?.(live)
    },
  })
  return {
    set: mind.set,
    measure: mind.measure,
    debug: mind.debug,
    destroy() {
      mind.destroy()
      unmount()
    },
  }
}
