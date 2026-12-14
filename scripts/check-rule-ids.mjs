#!/usr/bin/env node
// Rule-id check (spec 16.3): every rule id defined as a heading in docs/scoring.md (T1-T4, R1-R6
// incl. R2a, S0-S7) must be mentioned in at least one test under api/tests (test name, docstring
// or comment). A plain text search; "test_R2a_..." counts. Node only, no dependencies.
//
// Usage: node scripts/check-rule-ids.mjs

import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, dirname, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const ids = [...readFileSync(join(ROOT, 'docs/scoring.md'), 'utf8').matchAll(/^#{2,4}\s+([TRS]\d+[a-z]?)\b/gm)].map((m) => m[1])

function pyFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name)
    if (name === '__pycache__') return []
    return statSync(p).isDirectory() ? pyFiles(p) : p.endsWith('.py') ? [p] : []
  })
}
const tests = pyFiles(join(ROOT, 'api/tests')).map((f) => [relative(ROOT, f), readFileSync(f, 'utf8')])

if (ids.length === 0) {
  console.error('check-rule-ids: no rule ids found in docs/scoring.md (heading format changed?)')
  process.exit(1)
}
const missing = ids.filter((id) => {
  const re = new RegExp(`(?<![A-Za-z0-9])${id}(?![A-Za-z0-9])`)
  return !tests.some(([, text]) => re.test(text))
})
if (missing.length) {
  console.error(`Rule ids in docs/scoring.md without a test that mentions them: ${missing.join(', ')}`)
  process.exit(1)
}
console.log(`check-rule-ids: all ${ids.length} rule ids have a test (${ids.join(' ')})`)
