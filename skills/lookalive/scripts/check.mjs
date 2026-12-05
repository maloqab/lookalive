// Photograph the character on a real page, in exact poses, and say whether it is alive.
//
//   node check.mjs <page url> <out dir> [--engine chromium|webkit|firefox]
//
// The page must expose the handle from mountCharacter() as window.character (web/demo.html does).
// Needs playwright-core and a browser it can launch:
//   npm install playwright-core && npx playwright-core install chromium     (in a scratch folder; run this script from that folder)
// Set CHROMIUM=/path/to/chrome to use a browser that is already installed.
//
// It writes <out dir>/check-sheet.png (the head in every pose), page.png and page-phone.png (the whole
// page). LOOK AT THEM. The numbers this prints cannot see a doubled nose, or a character facing the wrong way.

import { mkdirSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'

const args = process.argv.slice(2)
const flag = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback)
const [url, out = 'check'] = args.filter((a, i) => !a.startsWith('--') && !args[i - 1]?.startsWith('--'))
if (!url) {
  console.error('usage: node check.mjs <page url> <out dir> [--engine chromium|webkit|firefox]')
  process.exit(2)
}
const engine = flag('--engine', 'chromium')

// playwright-core is looked up from the folder this is RUN IN, not the folder this file sits in, so the
// skill's own folder never needs a node_modules.
let pw
try {
  pw = createRequire(pathToFileURL(`${process.cwd()}/`))('playwright-core')
} catch {
  console.error('playwright-core is not installed in this folder. In a scratch folder: npm install playwright-core && npx playwright-core install chromium, then run this from there.')
  process.exit(2)
}
mkdirSync(out, { recursive: true })

// software GL for Chromium, so it also runs on a machine with no GPU
const launch = { chromium: { executablePath: process.env.CHROMIUM, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] } }[engine] ?? {}
if (!pw[engine]) {
  console.error(`unknown engine "${engine}": use chromium, webkit or firefox`)
  process.exit(2)
}
const browser = await pw[engine].launch(launch).catch((e) => {
  console.error(`could not start ${engine}: ${String(e.message).split('\n')[0]}`)
  console.error(`In this folder: npx playwright-core install ${engine}` + (engine === 'chromium' ? ', or set CHROMIUM=/path/to/chrome to use one that is already installed.' : ''))
  process.exit(2)
})
const problems = []
const shots = []
let draft = false

const open = async (options) => {
  const page = await browser.newPage(options)
  page.on('console', (m) => {
    if (m.type() === 'error') problems.push(`console: ${m.text().slice(0, 160)}`)
    if (/draft grid/.test(m.text())) draft = true
  })
  page.on('pageerror', (e) => problems.push(`error: ${String(e).slice(0, 160)}`))
  page.on('response', (r) => r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`))
  await page.goto(url, { waitUntil: 'load' })
  await page.waitForFunction(() => window.character?.debug?.live(), null, { timeout: 25000 }).catch(() => {})
  return page
}

const page = await open({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 })
const state = await page.evaluate(() => {
  const c = document.querySelector('canvas')
  const imgs = [...document.images]
  return {
    handle: !!window.character,
    live: !!window.character?.debug?.live(),
    reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
    webgl: !!document.createElement('canvas').getContext('webgl'),
    buffer: c?.width,
    shown: c ? Math.round(c.getBoundingClientRect().width) : 0,
    images: `${imgs.filter((i) => i.complete && i.naturalWidth > 0).length}/${imgs.length}`,
  }
})
console.log(engine, JSON.stringify(state))
if (!state.live) {
  console.error('The character is not live: the canvas never took over from the still. ' + (state.handle ? '' : 'window.character is missing. ') + (state.webgl ? '' : 'This browser has no WebGL. '))
  console.error(problems.join('\n'))
  await browser.close()
  process.exit(1)
}

const box = await page.evaluate(() => document.querySelector('canvas').getBoundingClientRect().toJSON())
const clip = { x: Math.max(0, box.x - 8), y: Math.max(0, box.y - 8), width: box.width + 16, height: box.height + 16 }
const hold = async (label, u, v, lid = 0, on = page, where = clip) => {
  await on.evaluate(([u, v, lid]) => window.character.debug.hold(u, v, lid), [u, v, lid])
  await on.waitForTimeout(70)
  const png = await on.screenshot({ clip: where })
  shots.push({ label, png })
  return png
}

// a slow sweep across and down: as many looks between the key poses as on them
for (let k = 0; k <= 8; k++) await hold(`across ${(-1 + k / 4).toFixed(2)}`, -1 + k / 4, 0.1)
for (let k = 0; k <= 4; k++) await hold(`down ${(-1 + k / 2).toFixed(1)}`, -0.3, -1 + k / 2)
for (const [n, u, v] of [['up-left', -1, -1], ['up-right', 1, -1], ['down-left', -1, 1], ['down-right', 1, 1]]) await hold(n, u, v)
for (const lid of [0, 0.25, 0.5, 0.75, 1]) await hold(`lids ${lid}`, 0.17, 0.2, lid)

// is it the same picture at different looks? (a frozen head would be)
const a = shots.find((s) => s.label === 'across -1.00').png
const b = shots.find((s) => s.label === 'across 1.00').png
const turns = !a.equals(b)
const open0 = shots.find((s) => s.label === 'lids 0').png
const shut = shots.find((s) => s.label === 'lids 1').png
const blinks = !open0.equals(shut)

// left alone: does the character do anything, and does it follow the pointer?
await page.evaluate(() => window.character.debug.release())
const seen = new Set()
for (let k = 0; k < 14; k++) {
  await page.waitForTimeout(350)
  seen.add((await page.screenshot({ clip })).toString('base64').length + ':' + (await page.screenshot({ clip })).subarray(2000, 2064).toString('hex'))
}
await page.mouse.move(Math.max(5, box.x - 420), box.y + box.height * 0.3, { steps: 6 })
await page.waitForTimeout(800)
const watching = await page.screenshot({ clip })
shots.push({ label: 'pointer far left', png: watching })
await page.mouse.move(box.x + box.width * 0.45, box.y + box.height * 0.5, { steps: 6 })
await page.waitForTimeout(800)
const atHer = await page.screenshot({ clip })
shots.push({ label: 'pointer on the character', png: atHer })
const follows = !watching.equals(atHer)

// the join between live head and still, magnified: neck, collar, hair ends
const near = await open({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 3 })
const nb = await near.evaluate(() => document.querySelector('canvas').getBoundingClientRect().toJSON())
const join = { x: Math.max(0, nb.x - 6), y: nb.y + nb.height * 0.62, width: nb.width + 12, height: nb.height * 0.46 }
const joins = []
for (const [n, u, v] of [['join, centre', 0, 0], ['join, down-left', -1, 1], ['join, up-right', 1, -1]]) {
  await near.evaluate(([u, v]) => window.character.debug.hold(u, v, 0), [u, v])
  await near.waitForTimeout(70)
  joins.push({ label: n, png: await near.screenshot({ clip: join }) })
}

// the whole page, as a visitor first sees it, at desktop and phone size
await page.mouse.move(2, 2)
await page.evaluate(() => window.character.debug.release())
await page.waitForTimeout(700)
writeFileSync(`${out}/page.png`, await page.screenshot())
const phone = await open({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 })
await phone.waitForTimeout(400)
writeFileSync(`${out}/page-phone.png`, await phone.screenshot({ fullPage: true }))

// one sheet to look at
const sheet = await browser.newPage({ viewport: { width: 1500, height: 900 }, deviceScaleFactor: 1 })
const tile = (s, w) => `<figure><img src="data:image/png;base64,${s.png.toString('base64')}" width="${w}"><figcaption>${s.label}</figcaption></figure>`
await sheet.setContent(`<style>body{margin:12px;font:12px system-ui;background:#fff}div{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px}figure{margin:0}figcaption{color:#555;text-align:center}img{display:block;background:#f5f5f5}</style>
<div>${shots.map((s) => tile(s, 156)).join('')}</div><div>${joins.map((s) => tile(s, 480)).join('')}</div>`)
await sheet.waitForTimeout(300)
writeFileSync(`${out}/check-sheet.png`, await sheet.screenshot({ fullPage: true }))
await browser.close()

const ok = turns && blinks && follows && seen.size > 1 && problems.length === 0
console.log(JSON.stringify({ headTurns: turns, eyesClose: blinks, followsPointer: follows, movesWhenLeftAlone: seen.size > 1, problems: problems.length ? problems : 'none' }))
console.log(`wrote ${out}/check-sheet.png. Look at it before saying it works:`)
console.log('  - every head in the sweeps is ONE sharp face: no doubled nose, eyes or brows between key poses')
console.log('  - both eyes move together, and both close in the lids row')
console.log('  - in the three magnified rows the neck, collar and hair ends join the body with no line, gap or ghost')
console.log('  - no stray hair or coloured rim around the head on the page background')
console.log(`and at ${out}/page.png and page-phone.png: the character faces the content, and nothing it holds covers the text`)
if (draft) console.log('NOTE: this is a draft grid. It passes as a draft; render the full grid before publishing.')
process.exit(ok ? 0 : 1)
