#!/usr/bin/env node
// i18n check (ADR-012, spec 9: "CI fails when keys are missing"). Node only, no dependencies.
//
// Fails (exit 1) when:
//   1. a locale file exists for one language but not the other,
//   2. a key exists in locales/da/*.json but not in locales/en/*.json, or the other way round,
//   3. a key used in code is missing in either language:
//        web/src/**/*.ts   t('area.key') / t("area.key")
//        api/vinterpas/**/*.py   t(locale, "area.key"), and ApiError(…, "code") → errors.<code>
//   4. a value is empty or a file is not valid JSON.
// Keys built at runtime (template strings, f-strings) can't be checked and are skipped.
// Format (same as web/src/i18n.ts and api/vinterpas/i18n.py): the file name is the area and the first
// key segment; nested objects or dotted keys inside; a file may wrap itself in {"<area>": {...}}.
//
// Usage: node scripts/check-i18n.mjs [--quiet]

import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs'
import { join, relative, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const LANGS = ['da', 'en']
const quiet = process.argv.includes('--quiet')
const problems = []

function flatten(prefix, value, out) {
  if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
    for (const [k, v] of Object.entries(value)) flatten(prefix ? `${prefix}.${k}` : k, v, out)
  } else {
    out[prefix] = value
  }
}

function loadLocale(lang) {
  const dir = join(ROOT, 'locales', lang)
  const keys = new Map() // key -> file
  const files = existsSync(dir) ? readdirSync(dir).filter((f) => f.endsWith('.json')).sort() : []
  for (const file of files) {
    const area = file.slice(0, -5)
    let body
    try {
      body = JSON.parse(readFileSync(join(dir, file), 'utf8'))
    } catch (e) {
      problems.push(`locales/${lang}/${file}: invalid JSON (${e.message})`)
      continue
    }
    if (body && typeof body === 'object' && !Array.isArray(body)) {
      const top = Object.keys(body)
      if (top.length === 1 && top[0] === area && typeof body[area] === 'object') body = body[area]
    }
    const flat = {}
    flatten('', body, flat)
    for (const [k, v] of Object.entries(flat)) {
      const key = k.startsWith(`${area}.`) ? k : `${area}.${k}`
      if (typeof v !== 'string' || v.trim() === '') problems.push(`locales/${lang}/${file}: "${key}" is empty or not text`)
      keys.set(key, file)
    }
  }
  return { files, keys }
}

const locales = Object.fromEntries(LANGS.map((l) => [l, loadLocale(l)]))

// 1. Files present in only one language.
for (const a of LANGS) {
  for (const b of LANGS) {
    if (a === b) continue
    for (const f of locales[a].files) {
      if (!locales[b].files.includes(f)) problems.push(`locales/${a}/${f} has no locales/${b}/${f}`)
    }
  }
}

// 2. Keys present in only one language.
for (const a of LANGS) {
  for (const b of LANGS) {
    if (a === b) continue
    for (const [key, file] of locales[a].keys) {
      if (!locales[b].keys.has(key)) problems.push(`"${key}" (locales/${a}/${file}) is missing in ${b}`)
    }
  }
}

// 3. Keys used in code.
function walk(dir, exts, out = []) {
  if (!existsSync(dir)) return out
  for (const name of readdirSync(dir)) {
    if (name === 'node_modules' || name === 'dist' || name.startsWith('.')) continue
    const p = join(dir, name)
    const st = statSync(p)
    if (st.isDirectory()) walk(p, exts, out)
    else if (exts.some((e) => name.endsWith(e))) out.push(p)
  }
  return out
}

const KEY = String.raw`([a-z][a-z0-9_]*\.[A-Za-z0-9_.\-]*[A-Za-z0-9_])`
const patterns = [
  { files: walk(join(ROOT, 'web', 'src'), ['.ts']), re: new RegExp(String.raw`\bt\(\s*['"]${KEY}['"]`, 'g'), map: (m) => m[1] },
  { files: walk(join(ROOT, 'api', 'vinterpas'), ['.py']), re: new RegExp(String.raw`\bt\(\s*[^,()]+,\s*['"]${KEY}['"]`, 'g'), map: (m) => m[1] },
  {
    files: walk(join(ROOT, 'api', 'vinterpas'), ['.py']),
    re: /ApiError\(\s*\d{3}\s*,\s*["']([a-z][a-z0-9_]*)["']/g,
    map: (m) => `errors.${m[1]}`,
  },
]

const has = (lang, key) =>
  locales[lang].keys.has(key) || (locales[lang].keys.has(`${key}.one`) && locales[lang].keys.has(`${key}.other`))

let used = 0
for (const { files, re, map } of patterns) {
  for (const file of files) {
    // Blank out comment lines (keeping line numbers), so examples in comments don't count.
    const commentLine = file.endsWith('.py') ? /^\s*#/ : /^\s*(\/\/|\/?\*)/
    const text = readFileSync(file, 'utf8')
      .split('\n')
      .map((l) => (commentLine.test(l) ? '' : l))
      .join('\n')
    for (const m of text.matchAll(re)) {
      used++
      const key = map(m)
      const line = text.slice(0, m.index).split('\n').length
      for (const lang of LANGS) {
        if (!has(lang, key)) problems.push(`${relative(ROOT, file)}:${line} uses "${key}", missing in ${lang}`)
      }
    }
  }
}

const unique = [...new Set(problems)]
if (unique.length) {
  console.error(`i18n check failed (${unique.length} problem${unique.length === 1 ? '' : 's'}):`)
  for (const p of unique) console.error(`  - ${p}`)
  process.exit(1)
}
if (!quiet) {
  console.log(`i18n ok: ${locales.da.keys.size} keys in da/en, ${locales.da.files.length} files, ${used} usages checked`)
}
