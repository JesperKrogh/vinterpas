// Freeze the app clock in the first pilot week, so the flows run inside Ven Rundt with seed data.
import { PILOT_NOW, setClock } from './helpers'

export default async function globalSetup(): Promise<void> {
  await setClock(PILOT_NOW)
}
