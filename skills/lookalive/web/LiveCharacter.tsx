// The same thing as demo.html, as a React component. (It is not called Character.tsx on purpose: beside
// character.js that name sends TypeScript's import to the wrong file on a case-insensitive disk.)
// Copy face.js, mind.js, character.js and character.d.ts next to it, put the encoded files where `base` points (for Vite: public/character/), and
// copy rig.json next to this file too: importing it lets the still start loading at once.
import { useEffect, useRef } from 'react'
import { type Rig, type Spot, mountCharacter } from './character.js'
import rigJson from './rig.json'

const rig = rigJson as unknown as Rig

// What the character looks at between looks at the visitor. These two are examples: point them at what is really
// beside it on your page, and delete the ones that are not there. See references/runtime.md.
const SPOTS: Spot[] = [
  { u: -0.46, v: 0.86, jitter: [0.1, 0.06], stay: [650, 1500], hops: [2, 5], weight: 3 }, // a laptop held in the hands
  { at: 'h1', jitter: [0.06, 0.05], stay: [1200, 1900], weight: 1 }, // the headline, wherever the layout puts it
]

export function LiveCharacter({ base, alt, className }: { base: string; alt: string; className?: string }) {
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // mounting twice in development (StrictMode) is fine: destroy removes everything it added
    const character = mountCharacter(root.current!, { base, rig, alt, spots: SPOTS })
    return () => character.destroy()
  }, [base, alt])
  // give it a width; the height follows from the still's proportions
  return <div ref={root} className={className} />
}
