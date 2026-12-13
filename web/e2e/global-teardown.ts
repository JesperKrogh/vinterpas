// Give the clock back to FAKE_NOW / real time, so the local stack is as it was before the tests.
import { setClock } from './helpers'

export default async function globalTeardown(): Promise<void> {
  await setClock(null)
}
