// Minutes as the app promises them: whole numbers, or a half as "½" ("5½", "13½"), so the
// text matches what the guided timer really adds up to. Locale independent on purpose.

/** 5.5 -> "5½", 9 -> "9", 0.5 -> "½". Other fractions fall back to one decimal. */
export function formatMinutes(n: number): string {
  const whole = Math.floor(n)
  const frac = n - whole
  if (Math.abs(frac) < 1e-9) return String(whole)
  if (Math.abs(frac - 0.5) < 1e-9) return whole === 0 ? '½' : `${whole}½`
  return String(Math.round(n * 10) / 10)
}
