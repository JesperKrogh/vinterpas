// Remembers which screen the user came from, for the bug report's technical
// context ("sidste skærm"). Wraps history.pushState/replaceState once and
// announces every route change as a `vp:route` event (the time bar uses it).

let previous = ''
let current = location.pathname
let started = false

export function trackScreens(): void {
  if (started) return
  started = true
  const move = () => {
    if (location.pathname !== current) { previous = current; current = location.pathname }
    window.dispatchEvent(new CustomEvent('vp:route'))
  }
  for (const m of ['pushState', 'replaceState'] as const) {
    const orig = history[m].bind(history)
    history[m] = (...args: Parameters<History['pushState']>) => { orig(...args); move() }
  }
  window.addEventListener('popstate', move)
}

/** The screen before the current one (a path), or the current one when there is none. */
export function lastScreen(): string {
  return previous || current
}
