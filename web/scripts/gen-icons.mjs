// Generates the PWA icons in public/icons from one SVG design (a sail and
// buoy on navy). Run after changing the design: `npm run icons`.
// Renders with Playwright's Chromium, so it needs no network and no image
// libraries. Set CHROME=/path/to/chrome to use an existing browser binary.
import { chromium } from '@playwright/test'
import { mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const OUT = fileURLToPath(new URL('../public/icons/', import.meta.url))

/** The icon art on a 512 canvas. `scale` shrinks the art for maskable safe zones, `radius` rounds the tile. */
function iconSvg({ scale = 1, radius = 0 } = {}) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d3a63"/><stop offset=".55" stop-color="#132c50"/><stop offset="1" stop-color="#0b1f3a"/></linearGradient>
    <radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#facc15" stop-opacity=".45"/><stop offset="1" stop-color="#facc15" stop-opacity="0"/></radialGradient>
  </defs>
  <rect width="512" height="512" rx="${radius}" fill="url(#bg)"/>
  <g transform="translate(256 256) scale(${scale}) translate(-256 -262)">
    <circle cx="372" cy="146" r="86" fill="url(#glow)"/>
    <circle cx="372" cy="146" r="40" fill="#facc15"/>
    <path d="M252 92v276" stroke="#fff" stroke-width="13" stroke-linecap="round"/>
    <path d="M268 104 386 350H268z" fill="#fff"/>
    <path d="M236 138 126 350h110z" fill="#facc15"/>
    <path d="M98 372h316l-40 52H138z" fill="#3b82f6"/>
    <path d="M110 388h292" stroke="#c4e0f4" stroke-width="7" opacity=".8"/>
    <path d="M62 452q32-20 64 0t64 0 64 0 64 0 64 0 64 0" fill="none" stroke="#5ea7dc" stroke-width="16" stroke-linecap="round"/>
  </g>
</svg>`
}

const FAVICON = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0b1f3a"/>
  <circle cx="47" cy="17" r="6" fill="#facc15"/>
  <path d="M31 9v35" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
  <path d="M33 11 48 42H33z" fill="#fff"/>
  <path d="M29 16 15 42h14z" fill="#facc15"/>
  <path d="M11 46h42l-5 7H16z" fill="#3b82f6"/>
</svg>`

const targets = [
  { file: 'icon-192.png', size: 192, svg: iconSvg({ radius: 96 }) },
  { file: 'icon-512.png', size: 512, svg: iconSvg({ radius: 112 }) },
  { file: 'maskable-512.png', size: 512, svg: iconSvg({ scale: 0.74 }) },
  { file: 'maskable-192.png', size: 192, svg: iconSvg({ scale: 0.74 }) },
  { file: 'apple-touch-icon.png', size: 180, svg: iconSvg({ scale: 0.86 }) },
]

mkdirSync(OUT, { recursive: true })
writeFileSync(`${OUT}favicon.svg`, FAVICON)
writeFileSync(`${OUT}icon.svg`, iconSvg({ radius: 112 }))
const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {})
const page = await browser.newPage({ deviceScaleFactor: 1 })
for (const t of targets) {
  await page.setViewportSize({ width: t.size, height: t.size })
  const svg = t.svg.replace('<svg ', `<svg width="${t.size}" height="${t.size}" `)
  await page.setContent(`<html><body style="margin:0;background:transparent">${svg}</body></html>`)
  await page.locator('svg').screenshot({ path: `${OUT}${t.file}`, omitBackground: true })
  console.log(`wrote public/icons/${t.file}`)
}
await browser.close()
