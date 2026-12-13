// Small helpers shared by the admin screens.

import { ApiError } from '../api'
import { h } from '../dom'
import { t, tOr } from '../i18n'

export interface TourRow { id: string; key: string; name_da: string; name_en: string; start_date: string; end_date: string; is_pilot: boolean }

/** Tour name in the current language. */
export function tourName(row: { name_da: string; name_en: string }, locale: string): string {
  return locale === 'en' ? row.name_en : row.name_da
}

/** A friendly text for a failed call. */
export function errText(err: unknown): string {
  return tOr(err instanceof ApiError ? err.messageKey : 'common.error.generic', t('common.error.generic'))
}

export function pct(share: number | null | undefined): string {
  return share === null || share === undefined ? '–' : `${Math.round(share * 100)} %`
}

/** A labelled <select>; calls onChange with the chosen value. */
export function select(label: string, options: { value: string; label: string }[], value: string, onChange: (v: string) => void): HTMLElement {
  const sel = h('select', { class: 'select', id: `sel-${label}` }, options.map(o => h('option', { value: o.value, selected: o.value === value }, o.label))) as HTMLSelectElement
  sel.addEventListener('change', () => onChange(sel.value))
  return h('div', { class: 'field' }, h('label', { class: 'field__label', for: sel.id }, label), sel)
}
