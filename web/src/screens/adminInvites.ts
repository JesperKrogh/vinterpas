// Invitations for the pilot: paste or upload addresses (CSV or one per line),
// see each invitation's status and send or withdraw it.

import './more.css'
import { del, get, post } from '../api'
import { h } from '../dom'
import { formatDate, getLocale, t } from '../i18n'
import { button, withLoading } from '../ui/button'
import { card, notice } from '../ui/card'
import { errorState, skeleton } from '../ui/states'
import { toast } from '../ui/toast'
import { confirmSheet } from './confirm'
import { errText } from './adminShared'

type Status = 'pending' | 'sent' | 'used' | 'expired'
interface Invitation { id: string; email: string; status: Status; sent_at: string | null; used_at: string | null; expires_at: string }
interface ListData { invitations: Invitation[]; counts: Record<Status, number> }
interface ImportResult {
  created: number; sent: number; send_failed: number; already_invited: number; already_used: number
  duplicate_in_file: number; invalid_lines: number[]; dev_links?: { email: string; url: string }[]
}

const STATUSES: ('all' | Status)[] = ['all', 'pending', 'sent', 'used', 'expired']

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  const listBox = h('div', { class: 'stack' })
  const resultBox = h('div', { class: 'stack stack--sm' })
  root.append(view)
  let filter: 'all' | Status = 'all'

  const ta = h('textarea', { class: 'textarea', id: 'inv-csv', rows: '5', placeholder: 'name@example.com' }) as HTMLTextAreaElement
  const file = h('input', { type: 'file', accept: '.csv,.txt,text/csv,text/plain', id: 'inv-file', class: 'sr-only' }) as HTMLInputElement
  file.addEventListener('change', async () => { const f = file.files?.[0]; if (f) ta.value = await f.text() })
  const sendNow = h('input', { type: 'checkbox', id: 'inv-send', checked: true }) as HTMLInputElement
  const importBtn = button({ label: t('admin.invites.import'), block: true, icon: 'plus', onClick: () => {
    if (!ta.value.trim()) return
    void withLoading(importBtn, async () => {
      try {
        const r = await post<ImportResult>('/api/admin/invitations/import', { csv: ta.value, send: sendNow.checked, locale: getLocale() })
        ta.value = ''
        showResult(r)
        await loadList()
      } catch (err) { resultBox.replaceChildren(notice(errText(err))) }
    })
  } })

  function showResult(r: ImportResult): void {
    const lines = [t('admin.invites.result.created', { n: r.created })]
    if (r.sent) lines.push(t('admin.invites.result.sent', { n: r.sent }))
    if (r.send_failed) lines.push(t('admin.invites.result.send_failed', { n: r.send_failed }))
    if (r.already_invited) lines.push(t('admin.invites.result.already_invited', { n: r.already_invited }))
    if (r.already_used) lines.push(t('admin.invites.result.already_used', { n: r.already_used }))
    if (r.duplicate_in_file) lines.push(t('admin.invites.result.duplicate', { n: r.duplicate_in_file }))
    if (r.invalid_lines.length) lines.push(t('admin.invites.result.invalid', { lines: r.invalid_lines.join(', ') }))
    resultBox.replaceChildren(
      notice(h('ul', { class: 'adm-notes' }, lines.map(l => h('li', null, l))), { tone: r.send_failed || r.invalid_lines.length ? 'sun' : 'kelp', icon: 'check' }),
      ...(r.dev_links?.length ? [h('details', { class: 'fb-ctx' }, h('summary', null, t('admin.invites.dev_links')),
        h('ul', { class: 'adm-notes' }, r.dev_links.map(l => h('li', null, h('a', { href: l.url, class: 'small' }, l.email)))))] : []))
  }

  async function loadList(): Promise<void> {
    try {
      const d = await get<ListData>('/api/admin/invitations', filter === 'all' ? undefined : { status: filter })
      paintList(d)
    } catch (err) {
      listBox.replaceChildren(errorState(err, () => void loadList()))
    }
  }

  function paintList(d: ListData): void {
    const total = Object.values(d.counts).reduce((a, b) => a + b, 0)
    const seg = h('div', { class: 'segmented adm-seg', role: 'group', 'aria-label': t('admin.invites.filter') }, STATUSES.map(s =>
      h('button', { type: 'button', 'aria-pressed': String(s === filter), onClick: () => { filter = s; void loadList() } },
        `${s === 'all' ? t('admin.invites.all') : t(`admin.invitation_status.${s}`)} ${s === 'all' ? total : d.counts[s]}`)))
    listBox.replaceChildren(seg, d.invitations.length
      ? h('ul', { class: 'list' }, d.invitations.map(row))
      : h('p', { class: 'muted center' }, t('admin.invites.empty')))
  }

  function row(i: Invitation): HTMLElement {
    const chipTone = i.status === 'used' ? 'chip--kelp' : i.status === 'expired' ? 'chip--muted' : i.status === 'sent' ? '' : 'chip--sun'
    const send = (btn: HTMLElement) => withLoading(btn, async () => {
      try {
        const r = await post<{ mail_sent: boolean }>(`/api/admin/invitations/${i.id}/send`, { locale: getLocale() })
        toast(t(r.mail_sent ? 'admin.invites.sent_toast' : 'admin.invites.send_failed_toast'), { tone: r.mail_sent ? 'success' : 'info' })
        await loadList()
      } catch (err) { toast(errText(err)) }
    })
    return h('li', { class: 'list__item adm-inv' },
      h('div', { class: 'list__label' },
        h('span', { class: 'adm-inv__mail' }, i.email),
        h('span', { class: 'caption' }, i.used_at ? t('admin.invites.used_on', { date: formatDate(i.used_at, 'short') }) : i.sent_at ? t('admin.invites.sent_on', { date: formatDate(i.sent_at, 'short') }) : t('admin.invites.not_sent'))),
      h('span', { class: ['chip', chipTone] }, t(`admin.invitation_status.${i.status}`)),
      i.status !== 'used' ? h('div', { class: 'row' },
        button({ label: i.status === 'pending' ? t('admin.invites.send') : t('admin.invites.resend'), size: 'sm', variant: 'secondary', onClick: (ev) => { void send(ev.currentTarget as HTMLElement) } }),
        button({ label: t('admin.invites.remove'), size: 'sm', variant: 'ghost', onClick: () => confirmSheet({
          title: t('admin.invites.remove'), text: t('admin.invites.remove_text', { email: i.email }), confirmLabel: t('admin.invites.remove'),
          onConfirm: async () => { await del(`/api/admin/invitations/${i.id}`); await loadList() } }) })) : null)
  }

  view.append(
    card({ icon: 'plus', title: t('admin.invites.add'), level: 2, text: t('admin.invites.add_text') },
      h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'inv-csv' }, t('admin.invites.paste')), ta),
      h('div', { class: 'row row--wrap' },
        h('label', { class: 'btn btn--secondary btn--sm', for: 'inv-file' }, h('span', null, t('admin.invites.upload'))), file),
      h('label', { class: 'check', for: 'inv-send' }, sendNow, h('span', null, t('admin.invites.send_now'))),
      importBtn, resultBox),
    h('section', { class: 'stack stack--sm' }, h('div', { class: 'section-title' }, h('h2', null, t('admin.invites.list'))), listBox))
  listBox.replaceChildren(skeleton([48, 200]))
  void loadList()
}
