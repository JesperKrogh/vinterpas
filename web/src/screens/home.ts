// Home ("Denne uge") for a guardian: one small buoy per sailor, the big buoys for the
// chosen sailor, Log pas, streak / måleuger / joker, the route and the crew.
// A young person (15+) gets the "Min uge" layout, because they only see themselves.

import type { Params } from '../router'
import { getMe } from '../state'
import { mountHome } from './homeShared'

export function render(root: HTMLElement, _params: Params): () => void {
  return mountHome(root, getMe().principal.kind === 'youth' ? 'child' : 'parent')
}
