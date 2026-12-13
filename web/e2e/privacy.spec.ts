// Privacy (spec 12 and 15): logged in as family X, no API answer contains family Y's names or ids.
// pytest checks this on every route (api/tests/integration/test_privacy.py); this is the
// end-to-end version through the real stack, also with a real child device.
import { expect, test } from '@playwright/test'
import { apiAs } from './helpers'

// Familien Berg (parent-bo): its name, its sailors and their seed ids.
const BERG = ['Familien Berg', 'Noah', 'Freja', 'Alma',
  'f0000000-0000-4000-8000-000000000002', 'b0000000-0000-4000-8000-000000000012', 'b0000000-0000-4000-8000-000000000013']
const PATHS = ['/api/me', '/api/home', '/api/chart', '/api/badges', '/api/sessions', '/api/feedback/prompts', '/api/family']

for (const persona of ['parent-anna', 'child-ida']) {
  test(`${persona} sees nothing of another family`, async () => {
    const api = await apiAs(persona)
    for (const path of PATHS) {
      const res = await api.get(path)
      if (res.status() === 403) continue // a child may not open feedback or family settings
      expect(res.status(), path).toBe(200)
      const text = await res.text()
      for (const needle of BERG) expect(text, `${path} shows ${needle}`).not.toContain(needle)
    }
    await api.dispose()
  })
}

test('a child cannot reach family settings, export or admin', async () => {
  const api = await apiAs('child-ida')
  for (const path of ['/api/family', '/api/family/export?format=json', '/api/admin/pilot']) {
    expect((await api.get(path)).status(), path).toBe(403)
  }
  await api.dispose()
})
