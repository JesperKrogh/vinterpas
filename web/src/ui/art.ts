// Illustrations as trusted SVG strings: the brand mark, the landing hero
// scene and the friendly art for empty/loading states. Decorative — all are
// aria-hidden; the text next to them carries the meaning.

/** Brand mark: a sail on a navy roundel (also the app icon). */
export const LOGO = `<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">
  <circle cx="32" cy="32" r="31" fill="#132c50" stroke="rgba(255,255,255,.18)" stroke-width="2"/>
  <path d="M32 11v32" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>
  <path d="M34 13.5 48 41H34z" fill="#facc15"/>
  <path d="M30 18.5 18.5 41H30z" fill="#fff"/>
  <path d="M13 45h38l-5.5 7.5h-27z" fill="#3b82f6"/>
</svg>`

/** Landing hero: winter evening sea with a small boat and two buoys. */
export const HERO_SCENE = `<svg class="hero-scene" viewBox="0 0 400 230" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
  <defs>
    <linearGradient id="hs-sea1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2f86c6"/><stop offset="1" stop-color="#1d5f99"/></linearGradient>
    <linearGradient id="hs-sea2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5ea7dc"/><stop offset="1" stop-color="#2f86c6"/></linearGradient>
    <radialGradient id="hs-sun" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fde68a"/><stop offset=".55" stop-color="#facc15"/><stop offset="1" stop-color="#facc15" stop-opacity="0"/></radialGradient>
  </defs>
  <circle cx="318" cy="70" r="58" fill="url(#hs-sun)" opacity=".35"/>
  <circle cx="318" cy="70" r="24" fill="#facc15"/>
  <g fill="#fff">
    <circle class="hs-star" cx="46" cy="34" r="1.6"/><circle class="hs-star" cx="102" cy="62" r="1.2"/>
    <circle class="hs-star" cx="160" cy="24" r="1.8"/><circle class="hs-star" cx="232" cy="48" r="1.2"/>
    <circle class="hs-star" cx="372" cy="138" r="1.3"/><circle class="hs-star" cx="20" cy="96" r="1.1"/>
  </g>
  <path d="M0 150c40-10 70 6 110-2s70-14 110-4 80 8 110 0 50-8 70-4v90H0z" fill="#1d3a63"/>
  <g class="hs-wave-back"><path d="M-40 168c30-12 60-12 90 0s60 12 90 0 60-12 90 0 60 12 90 0 60-12 90 0 60 12 90 0v70H-40z" fill="url(#hs-sea1)"/></g>
  <g transform="translate(84 136)"><g class="hs-buoy hs-buoy--a">
    <path d="M10 2h8v10h-8z" fill="#0b1f3a"/><path d="M14 -6v8" stroke="#0b1f3a" stroke-width="2"/><path d="M14 -10l6 4h-12z" fill="#facc15"/>
    <path d="M4 14q0-4 4-4h12q4 0 4 4l3 22q0 4-4 4H5q-4 0-4-4z" fill="#facc15" stroke="#0b1f3a" stroke-width="2.4"/>
    <path d="M2.6 24h24.6v6H1.8z" fill="#fff" opacity=".9"/>
  </g></g>
  <g transform="translate(286 150)"><g class="hs-buoy hs-buoy--b">
    <path d="M14 -6v8" stroke="#0b1f3a" stroke-width="2"/><path d="M14 -10l6 4h-12z" fill="#facc15"/>
    <path d="M4 6q0-4 4-4h12q4 0 4 4l3 22q0 4-4 4H5q-4 0-4-4z" fill="#e3f0fa" stroke="#0b1f3a" stroke-width="2.4"/>
    <path d="M1.4 18h27.2l1 6H.6z" fill="#facc15"/><path d="M1.4 18h27.2l-.6-4H2z" fill="#facc15"/>
  </g></g>
  <g transform="translate(170 104)"><g class="hs-boat">
    <g class="hs-boat__rock">
      <path d="M30 2v58" stroke="#0b1f3a" stroke-width="3" stroke-linecap="round"/>
      <path d="M33 5 62 56H33z" fill="#fff"/>
      <path d="M27 14 6 56h21z" fill="#facc15"/>
      <path d="M-2 62h68l-9 12H7z" fill="#0b1f3a"/>
      <path d="M2 66h60" stroke="#1a56db" stroke-width="3"/>
    </g>
  </g></g>
  <g class="hs-wave-front"><path d="M-40 196c30-10 60-10 90 0s60 10 90 0 60-10 90 0 60 10 90 0 60-10 90 0 60 10 90 0v50H-40z" fill="url(#hs-sea2)"/>
  <path d="M-40 196c30-10 60-10 90 0s60 10 90 0 60-10 90 0 60 10 90 0 60-10 90 0 60 10 90 0" fill="none" stroke="#c4e0f4" stroke-width="2.5" opacity=".7"/></g>
  <path d="M0 218c50-6 100 4 150 0s100-8 150-2 80 4 100 0v20H0z" fill="#f4f8fb"/>
</svg>`

/** Empty state: a calm buoy on still water. */
export const ART_CALM = `<svg viewBox="0 0 140 110" aria-hidden="true" focusable="false">
  <ellipse cx="70" cy="92" rx="58" ry="10" fill="#e3f0fa"/>
  <path d="M70 18v14" stroke="#0b1f3a" stroke-width="3" stroke-linecap="round"/><path d="M70 12l9 7H61z" fill="#facc15" stroke="#0b1f3a" stroke-width="2" stroke-linejoin="round"/>
  <path d="M56 40q0-6 6-6h16q6 0 6 6l5 40q0 6-6 6H57q-6 0-6-6z" fill="#e8effd" stroke="#0b1f3a" stroke-width="3"/>
  <path d="M52.6 58h34.8l1 9H51.6z" fill="#fff" stroke="#0b1f3a" stroke-width="2"/>
  <path d="M20 88c8-4 16-4 24 0s16 4 24 0 16-4 24 0 16 4 24 0" fill="none" stroke="#5ea7dc" stroke-width="3" stroke-linecap="round"/>
  <path d="M34 98c6-3 12-3 18 0s12 3 18 0 12-3 18 0" fill="none" stroke="#95c6ea" stroke-width="2.5" stroke-linecap="round"/>
</svg>`

/** Loading: a small bobbing buoy (animated by CSS). */
export const ART_BUOY = `<svg viewBox="0 0 60 70" aria-hidden="true" focusable="false">
  <path d="M30 4v10" stroke="#0b1f3a" stroke-width="3" stroke-linecap="round"/><path d="M30 0l7 5H23z" fill="#facc15"/>
  <path d="M18 22q0-6 6-6h12q6 0 6 6l4 30q0 6-6 6H20q-6 0-6-6z" fill="#facc15" stroke="#0b1f3a" stroke-width="3"/>
  <path d="M15.4 34h29.2l1 8H14.4z" fill="#fff"/>
  <path d="M4 60c6-3 12-3 18 0s12 3 18 0 12-3 18 0" fill="none" stroke="#5ea7dc" stroke-width="3" stroke-linecap="round"/>
</svg>`

/** Error / offline: a boat resting at anchor. */
export const ART_ANCHORED = `<svg viewBox="0 0 140 110" aria-hidden="true" focusable="false">
  <path d="M10 84c10-5 20-5 30 0s20 5 30 0 20-5 30 0 20 5 30 0v26H10z" fill="#e3f0fa"/>
  <path d="M66 22v52" stroke="#0b1f3a" stroke-width="3" stroke-linecap="round"/>
  <path d="M69 26 94 70H69z" fill="#fff" stroke="#0b1f3a" stroke-width="2.5" stroke-linejoin="round"/>
  <path d="M63 34 44 70h19z" fill="#facc15" stroke="#0b1f3a" stroke-width="2.5" stroke-linejoin="round"/>
  <path d="M36 76h64l-8 11H44z" fill="#0b1f3a"/>
  <path d="M96 80q8 6 6 22" fill="none" stroke="#5b6b80" stroke-width="2" stroke-dasharray="3 3"/>
  <path d="M102 96v10M97 101q5 7 10 0" fill="none" stroke="#0b1f3a" stroke-width="2.5" stroke-linecap="round"/>
</svg>`
