// "Min uge" (spec 4.12): the child's own two buoys, streak and måleuger, a big Log pas
// button and a row of the family's avatars (a dot = has sailed this week).

import type { Params } from '../router'
import { mountHome } from './homeShared'

export function render(root: HTMLElement, _params: Params): () => void {
  return mountHome(root, 'child')
}
