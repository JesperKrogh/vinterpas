// Icon badge (spec 8, Badging API). The service worker sets it when a reminder arrives;
// the page keeps it honest: cleared once every sailor is at goal, set again otherwise.

type BadgeNav = Navigator & { setAppBadge?: (n?: number) => Promise<void>; clearAppBadge?: () => Promise<void> }

export function setAppBadgeState(due: boolean): void {
  const nav = navigator as BadgeNav
  try {
    if (due) void nav.setAppBadge?.(1)?.catch(() => {})
    else void nav.clearAppBadge?.()?.catch(() => {})
  } catch { /* unsupported or blocked */ }
}

export interface BadgeSailor { status: string; sessions: number; goal: number }

/** Badge on while any active sailor the viewer covers is below goal, otherwise cleared. */
export function syncAppBadge(sailors: BadgeSailor[]): void {
  const active = sailors.filter(s => s.status === 'active')
  setAppBadgeState(active.some(s => s.sessions < s.goal))
}
