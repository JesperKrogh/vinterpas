// Pure helper for content/pas.json warm-up/stretch blocks. Kept free of DOM and i18n imports,
// because trainSteps.ts (imported directly by the Playwright suite) depends on it.

import type { L10n, PhaseBlock } from './pasContent'

/** The steps of a warm-up/stretch block, or null while the content still has the old one-text form. */
export function phaseBlock(v: PhaseBlock | L10n | undefined): PhaseBlock | null {
  return v && 'steps' in v && Array.isArray(v.steps) && v.steps.length ? v : null
}
