import { createFace } from './face.js'

// What the character pays attention to. A look is two numbers: u from -1 (far toward picture-left) to 1, and v
// from -1 (up) to 1 (down). Zero is straight at the visitor. The pictures behind those numbers already
// hold the rule that makes a glance look real: the eyes go first and the head follows.

export const DEFAULTS = {
  /** px from the character's eyes at which a look is about 70% of the way to its limit */
  reach: { x: 420, y: 320 },
  /** ms the character keeps watching a cursor that has stopped, and a finger that has lifted */
  attention: 2800,
  touchAttention: 1700,
  /** just short of critical damping: a head has weight, and settles without wobbling */
  spring: { k: 120, c: 20 },
  blink: { close: 70, shut: 45, open: 135, every: [2300, 5600], twice: 0.16 },
  /** where the gaze rests: on the visitor, with the small shifts a gaze makes */
  home: { u: 0, v: 0, jitter: [0.04, 0.03], stay: [2400, 4600] },
  /**
   * What else the character looks at when left alone, between looks at the visitor. Point these at what is really
   * in the picture or on the page: a prop in its hands, the headline beside it.
   *   { u, v, jitter: [du, dv], stay: [lo, hi] ms per look, hops: [min, max] looks in a row, weight }
   *   { at: '#headline', ... }   a thing on the page, as a CSS selector or an element: found again at every
   *                              look, so it stays right when the layout changes
   * Several short hops at one spot read as reading or working.
   */
  spots: [
    { u: -0.45, v: 0.08, jitter: [0.06, 0.05], stay: [900, 1600], weight: 1 },
    { u: 0.42, v: -0.04, jitter: [0.06, 0.05], stay: [900, 1500], weight: 1 },
  ],
}

const between = (lo, hi) => lo + Math.random() * (hi - lo)
const ease = (t) => t * t * (3 - 2 * t)
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v))
const canHover = () => matchMedia('(hover: hover) and (pointer: fine)').matches

/**
 * Bring the head on a canvas to life.
 *
 * @param {HTMLCanvasElement} canvas  the square over the head (see character.js for where it goes)
 * @param {object} options  rig (from rig.json), base (asset folder URL with a trailing slash),
 *   onLive(live) called when the canvas takes over from the still and when it has to hand back,
 *   plus anything from DEFAULTS to override
 */
export function createMind(canvas, options) {
  const o = { ...DEFAULTS, ...options }
  const { rig, base, onLive = () => {} } = o
  const stop = new AbortController()
  let face = null
  let follow = true
  let blinks = true
  let onScreen = true

  // where the character is looking, where it wants to look, and how fast the head is moving
  const at = { u: o.home.u, v: o.home.v }
  const to = { ...at }
  const speed = { u: 0, v: 0 }
  let lid = 0
  let blinkAt = -1
  let again = false // a second blink straight after the first, which people do now and then

  let frame = 0
  let last = 0
  let frozen = false // held in one pose by a test
  let watching = false
  let attention = 0
  let idleTimer = 0
  let blinkTimer = 0
  const pointer = { x: 0, y: 0, inside: false }

  const awake = () => onScreen && !document.hidden && face !== null

  const tick = (now) => {
    frame = 0
    if (!face || frozen) return
    const dt = Math.min(0.05, (now - last) / 1000)
    last = now
    // small fixed steps keep the spring stable whatever the display's refresh rate
    for (let left = dt; left > 1e-5; left -= 1 / 240) {
      const h = Math.min(left, 1 / 240)
      for (const k of ['u', 'v']) {
        speed[k] += (o.spring.k * (to[k] - at[k]) - o.spring.c * speed[k]) * h
        at[k] += speed[k] * h
      }
    }
    let moving = Math.abs(to.u - at.u) + Math.abs(to.v - at.v) > 0.0012 || Math.abs(speed.u) + Math.abs(speed.v) > 0.006
    if (!moving) {
      at.u = to.u
      at.v = to.v
      speed.u = speed.v = 0
    }
    if (blinkAt >= 0) {
      const t = now - blinkAt // negative while waiting to blink a second time
      const { close, shut, open } = o.blink
      if (t < 0) lid = 0
      else if (t < close) lid = ease(t / close)
      else if (t < close + shut) lid = 1
      else if (t < close + shut + open) lid = 1 - ease((t - close - shut) / open)
      else {
        lid = 0
        blinkAt = again ? now + 90 : -1
        again = false
      }
      moving = true
    }
    face.draw(at.u, at.v, lid)
    if (moving && awake()) frame = requestAnimationFrame(tick)
  }

  const wake = () => {
    if (frame || frozen || !awake()) return
    last = performance.now()
    frame = requestAnimationFrame(tick)
  }

  const blink = (twice = Math.random() < o.blink.twice) => {
    if (!blinks || blinkAt >= 0) return
    blinkAt = performance.now()
    again = twice
    wake()
  }

  const look = (u, v) => {
    // a big change of direction usually comes with a blink
    if (Math.hypot(u - to.u, v - to.v) > 0.75 && Math.random() < 0.7) blink(false)
    to.u = clamp(u, -1, 1)
    to.v = clamp(v, -1, 1)
    wake()
  }

  // ---- left alone, the character looks at the visitor and, between times, at the things around it ----
  const pick = () => {
    let r = Math.random() * o.spots.reduce((n, s) => n + (s.weight ?? 1), 0)
    return o.spots.find((s) => (r -= s.weight ?? 1) <= 0) ?? o.spots[0]
  }
  const idle = (away = false) => {
    clearTimeout(idleTimer)
    if (!awake() || watching) return
    if (!away || !o.spots.length) {
      const [ju, jv] = o.home.jitter
      look(o.home.u + between(-ju, ju), o.home.v + between(-jv, jv))
      idleTimer = setTimeout(() => idle(true), between(...o.home.stay))
      return
    }
    const spot = pick()
    const [ju, jv] = spot.jitter ?? [0, 0]
    let hops = spot.hops ? Math.round(between(...spot.hops)) : 1
    const hop = () => {
      if (!awake() || watching) return
      const { u, v } = aim(spot)
      look(u + between(-ju, ju), v + between(-jv, jv))
      idleTimer = setTimeout(() => (--hops > 0 ? hop() : idle(false)), between(...spot.stay))
    }
    hop()
  }

  const rest = () => {
    watching = false
    look(o.home.u, o.home.v)
    clearTimeout(idleTimer)
    idleTimer = setTimeout(() => idle(true), between(1400, 2400))
  }

  /** The look that points the eyes at a place on the screen: far away is the limit, near the eyes is the visitor. */
  const toward = (x, y, r = canvas.getBoundingClientRect()) => {
    const dx = x - (r.left + r.width * rig.eyes[0])
    const dy = y - (r.top + r.height * rig.eyes[1])
    return { u: dx / Math.hypot(dx, o.reach.x), v: dy / Math.hypot(dy, o.reach.y) }
  }
  /** Where a spot is right now: its own numbers, or the middle of the page element it names. */
  function aim(spot) {
    const el = typeof spot.at === 'string' ? document.querySelector(spot.at) : spot.at
    if (!el) return { u: spot.u ?? o.home.u, v: spot.v ?? o.home.v }
    const r = el.getBoundingClientRect()
    return toward(r.left + r.width / 2, r.top + r.height / 2)
  }

  /** Look at a point on the screen and keep looking for a while. False when the character is too far off screen to bother. */
  const watch = (x, y, ms) => {
    const r = canvas.getBoundingClientRect()
    clearTimeout(attention)
    if (r.bottom < -200 || r.top > innerHeight + 200) return false
    const { u, v } = toward(x, y, r)
    clearTimeout(idleTimer)
    watching = true
    look(u, v)
    // something that has stopped moving is no longer interesting
    attention = setTimeout(rest, ms)
    return true
  }

  // ---- the visitor's cursor ----
  const track = () => {
    if (!face || !follow || !canHover()) return
    if (pointer.inside && watch(pointer.x, pointer.y, o.attention)) return
    clearTimeout(attention)
    if (watching) rest()
  }
  const moved = (e) => {
    if (e.pointerType === 'touch') return
    pointer.x = e.clientX
    pointer.y = e.clientY
    pointer.inside = true
    track()
  }
  const left = () => {
    pointer.inside = false
    track()
  }
  // ---- a touch screen has no cursor to follow, so the character looks at wherever a finger lands ----
  const pressed = (e) => {
    if (face && follow && !canHover()) watch(e.clientX, e.clientY, o.touchAttention)
  }

  const scheduleBlink = () => {
    clearTimeout(blinkTimer)
    blinkTimer = setTimeout(() => {
      if (awake()) blink()
      scheduleBlink()
    }, between(...o.blink.every))
  }

  // The larger of the layout size and the size on screen. A parent may be scaled down while the character fades in,
  // and a head measured then would stay a few pixels short; a parent scaled up (a zoomed canvas) needs more.
  // Pass `scale` when the host knows better, and call again whenever a transform changes the size on screen.
  let scale = 0
  const pixels = () => {
    const shown = scale ? canvas.clientWidth * scale : Math.max(canvas.clientWidth, canvas.getBoundingClientRect().width)
    return shown * Math.min(devicePixelRatio || 1, 3)
  }
  const measure = (s = scale) => {
    scale = s
    if (!face) return
    face.resize(pixels())
    face.draw(at.u, at.v, lid)
  }

  const sync = () => {
    if (awake()) {
      wake()
      scheduleBlink()
      if (!watching) idle(false)
    } else {
      clearTimeout(idleTimer)
      clearTimeout(blinkTimer)
    }
  }

  const watcher = new IntersectionObserver((entries) => {
    // one delivery can hold several changes, oldest first; only where it ended up matters
    onScreen = entries[entries.length - 1].isIntersecting
    sync()
  })
  const sizer = new ResizeObserver(() => measure())

  // Each attempt to set the head up gets a number, so that when two overlap (a context lost and given
  // back while the pictures are still downloading) only the latest one takes effect.
  let attempt = 0
  const start = async () => {
    const mine = ++attempt
    const made = await createFace(canvas, { rig, base, need: pixels(), signal: stop.signal })
    if (!made || stop.signal.aborted || mine !== attempt) return made?.destroy()
    face = made
    measure()
    onLive(true)
    watcher.observe(canvas)
    sizer.observe(canvas)
    sync()
  }
  const restart = () => void start().catch(() => {})
  const on = (target, type, fn, extra) => target.addEventListener(type, fn, { signal: stop.signal, ...extra })
  // The GPU can take the context back at any time; phones do it to background tabs. Saying so here, for
  // the canvas's whole life, is what lets the browser hand it back later, even if it went mid-download.
  on(canvas, 'webglcontextlost', (e) => {
    e.preventDefault()
    face = null
    onLive(false) // the still again, not an empty square
  })
  on(canvas, 'webglcontextrestored', restart)
  on(document, 'visibilitychange', sync)
  // a page brought back by the back button can return with its canvas blank until something draws
  on(window, 'pageshow', () => measure())
  on(window, 'pointermove', moved, { passive: true })
  on(window, 'pointerdown', pressed, { passive: true })
  on(document.documentElement, 'pointerleave', left)
  on(window, 'blur', left)
  restart()

  return {
    /** Turn cursor-watching and blinking on or off. */
    set(next) {
      if ('follow' in next) follow = next.follow
      if ('blink' in next) blinks = next.blink
      if (!follow && watching) {
        clearTimeout(attention)
        rest()
      }
    },
    measure,
    /** For checks: hold an exact pose, let go again, or blink now. */
    debug: {
      hold(u, v, l = 0) {
        frozen = true
        face?.draw(u, v, l)
        return face !== null
      },
      release() {
        frozen = false
        wake()
      },
      blink: () => blink(false),
      live: () => face !== null,
      /** the look being held or moved toward: { u, v } */
      where: () => ({ ...to }),
    },
    destroy() {
      stop.abort()
      watcher.disconnect()
      sizer.disconnect()
      cancelAnimationFrame(frame)
      clearTimeout(attention)
      clearTimeout(idleTimer)
      clearTimeout(blinkTimer)
      face?.destroy()
      face = null
    },
  }
}
