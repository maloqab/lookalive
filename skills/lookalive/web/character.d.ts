/** Types for character.js, so a TypeScript project can import it without `allowJs`. */

/** The contents of rig.json, written by scripts/build.py. */
export interface Rig {
  nu: number
  nv: number
  cell: number
  small: number
  still: [number, number]
  head: [number, number, number]
  hole: [number, number, number, number]
  ramp: [number, number]
  band: [number, number, number, number]
  flow: number
  eyes: [number, number]
  /** which side of the picture the character faces in the still, when build.py could tell */
  faces?: 'left' | 'right'
  /** true for a draft grid: fine to look at, too soft to publish */
  draft?: boolean
}

/** Something the character looks at when left alone. u: -1 picture-left .. 1 right. v: -1 up .. 1 down. */
export interface Spot {
  /** a thing on the page to look at: a CSS selector or an element, found again at every look */
  at?: string | Element
  /** or a fixed look, for something in the picture itself (a prop in the hands) */
  u?: number
  v?: number
  /** how far each look may land from the spot */
  jitter?: [number, number]
  /** how long each look lasts, in ms */
  stay: [number, number]
  /** looks in a row before looking back at the visitor; several short ones read as reading or working */
  hops?: [number, number]
  /** how often this spot is chosen, relative to the others (default 1) */
  weight?: number
}

export interface CharacterOptions {
  /** URL of the folder holding still.webp, head.webp, lids.webp, flow.webp and their -sm copies */
  base: string
  rig: Rig
  /** what the picture shows, for people who cannot see it */
  alt?: string
  /** the `sizes` attribute for the still: how wide the character is shown */
  sizes?: string
  spots?: Spot[]
  home?: { u: number; v: number; jitter: [number, number]; stay: [number, number] }
  /** px from the character's eyes at which a look is about 70% of the way to its limit */
  reach?: { x: number; y: number }
  /** ms the character keeps watching a cursor that has stopped */
  attention?: number
  touchAttention?: number
  spring?: { k: number; c: number }
  blink?: { close: number; shut: number; open: number; every: [number, number]; twice: number }
  /** called when the live head takes over from the still, and when it has to hand back */
  onLive?: (live: boolean) => void
}

export interface Character {
  /** turn cursor-watching and blinking on or off */
  set(next: { follow?: boolean; blink?: boolean }): void
  /** call after a CSS transform changes the character's size on screen; pass the scale when you know it */
  measure(scale?: number): void
  destroy(): void
  /** for checks only; null when the character stays a still on purpose (reduced motion, data saver) */
  debug: { hold(u: number, v: number, lid?: number): boolean; release(): void; blink(): void; live(): boolean; where(): { u: number; v: number } } | null
}

export function mountCharacter(root: HTMLElement, options: CharacterOptions): Character
