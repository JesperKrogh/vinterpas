// Admin mode vs user mode (ADR-023). An admin is in user mode by default: the app looks exactly
// like it does for an ordinary user. Admin mode is a separate frame (own navigation, ADMIN strip)
// that is only ever on while the admin is on an /admin or /dev screen. The flag is kept on the
// device so a reload stays where you were; the router turns it on when an admin opens an admin or
// dev route and off on any other route.

import { getMe } from './state'

const KEY = 'vp_admin_mode'

/** The URL paths that belong to admin mode. */
export function isAdminPath(path: string): boolean {
  return /^\/(admin|dev)(\/|$)/.test(path)
}

/** Pure rule: admin mode needs an admin principal AND the stored flag. */
export function adminModeActive(isAdmin: boolean, stored: string | null): boolean {
  return isAdmin && stored === '1'
}

export function isAdminMode(): boolean {
  try { return adminModeActive(getMe().principal.is_admin, localStorage.getItem(KEY)) } catch { return false }
}

export function setAdminMode(on: boolean): void {
  try { if (on) localStorage.setItem(KEY, '1'); else localStorage.removeItem(KEY) } catch { /* private mode: the router still derives it per route */ }
}
