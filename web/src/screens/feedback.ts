// Feedback (spec 1b, pilot only): the weekly question with fixed choices and
// an optional short text, and the final survey (6 questions on a 1-5 scale).
// Adults and youth only; children never write free text (the router and the
// API both refuse them).

import './more.css'
import { ApiError, get, post } from '../api'
import { h } from '../dom'
import { t, tOr } from '../i18n'
import { button, withLoading } from '../ui/button'
import { card, notice } from '../ui/card'
import { errorState, skeleton } from '../ui/states'

interface Prompts { weekly_due: boolean; final_due: boolean; choices: string[]; questions: string[] }

const WEEKLY_MAX = 280
const FINAL_MAX = 500

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  let weeklyDone = false
  let finalDone = false
  let prompts: Prompts | null = null

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([60, 300]))
    try {
      prompts = await get<Prompts>('/api/feedback/prompts')
      paint()
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  function paint(): void {
    const p = prompts!
    const parts: HTMLElement[] = []
    if (p.weekly_due && !weeklyDone) parts.push(weeklyForm(p.choices))
    if (p.final_due && !finalDone) parts.push(finalForm(p.questions))
    if (weeklyDone || finalDone) parts.push(thanks())
    if (!parts.length) parts.push(card({ icon: 'messageCircle', title: t('feedback.none.title'), text: t('feedback.none.text'), level: 2 }))
    view.replaceChildren(...parts)
  }

  function thanks(): HTMLElement {
    return notice(h('span', null, h('strong', null, t('feedback.thanks.title')), ' ', t('feedback.thanks.text')), { icon: 'heart', tone: 'kelp' })
  }

  /** Posts the answer; a 409 "already sent" counts as done, other errors are shown in the form. */
  async function send(body: Record<string, unknown>, errBox: HTMLElement, btn: HTMLElement, onDone: () => void): Promise<void> {
    errBox.textContent = ''
    try {
      await withLoading(btn, () => post('/api/feedback', body))
      onDone()
    } catch (err) {
      if (err instanceof ApiError && (err.code === 'feedback_already_sent' || err.code === 'feedback_not_due')) { onDone(); return }
      errBox.textContent = tOr(err instanceof ApiError ? err.messageKey : 'common.error.generic', t('common.error.generic'))
    }
  }

  function textArea(max: number, label: string, hint: string | null): { box: HTMLElement; value: () => string } {
    const ta = h('textarea', { class: 'textarea', maxlength: String(max), id: `fb-${max}`, rows: '4' }) as HTMLTextAreaElement
    const count = h('span', { class: 'field__hint', 'aria-live': 'off' }, t('feedback.counter', { n: 0, max }))
    ta.addEventListener('input', () => { count.textContent = t('feedback.counter', { n: ta.value.length, max }) })
    const box = h('div', { class: 'field' },
      h('label', { class: 'field__label', for: ta.id }, label),
      hint ? h('span', { class: 'field__hint', id: `${ta.id}-hint` }, hint) : null,
      ta, count)
    if (hint) ta.setAttribute('aria-describedby', `${ta.id}-hint`)
    return { box, value: () => ta.value.trim() }
  }

  function weeklyForm(choices: string[]): HTMLElement {
    let choice = ''
    const free = textArea(WEEKLY_MAX, t('feedback.weekly.free'), t('feedback.weekly.hint'))
    const errBox = h('p', { class: 'field__hint fb-error', role: 'alert' })
    const sendBtn = button({ label: t('feedback.send'), disabled: true, block: true, size: 'lg', onClick: () => {
      void send({ kind: 'weekly', choice, free_text: free.value() }, errBox, sendBtn, () => { weeklyDone = true; paint() })
    } }) as HTMLButtonElement
    const group = h('div', { class: 'stack stack--sm', role: 'radiogroup', 'aria-labelledby': 'fb-q' },
      choices.map(c => {
        const b = h('button', { type: 'button', class: 'choice choice--quiet', role: 'radio', 'aria-checked': 'false', onClick: () => {
          choice = c
          group.querySelectorAll('.choice').forEach(x => x.setAttribute('aria-checked', String(x === b)))
          sendBtn.disabled = false
        } }, h('span', { class: 'choice__title' }, t(`feedback.choice.${c}`)))
        return b
      }))
    return h('section', { class: 'stack' },
      h('h1', { class: 'page__title', id: 'fb-q' }, t('feedback.weekly.title')),
      group, free.box, errBox, sendBtn)
  }

  function finalForm(questions: string[]): HTMLElement {
    const scores: Record<string, number> = {}
    const free = textArea(FINAL_MAX, t('feedback.final.free'), t('feedback.weekly.hint'))
    const errBox = h('p', { class: 'field__hint fb-error', role: 'alert' })
    const sendBtn = button({ label: t('feedback.send'), disabled: true, block: true, size: 'lg', onClick: () => {
      void send({ kind: 'final', scores, free_text: free.value() }, errBox, sendBtn, () => { finalDone = true; paint() })
    } }) as HTMLButtonElement
    const check = () => { sendBtn.disabled = questions.some(q => !scores[q]) }
    return h('section', { class: 'stack' },
      h('h1', { class: 'page__title' }, t('feedback.final.title')),
      h('p', { class: 'lead' }, t('feedback.final.lead')),
      questions.map(q => {
        const row = h('div', { class: 'fb-scale', role: 'radiogroup', 'aria-labelledby': `fq-${q}` }, [1, 2, 3, 4, 5].map(n => {
          const b = h('button', { type: 'button', class: 'fb-scale__n', role: 'radio', 'aria-checked': 'false', 'aria-label': String(n), onClick: () => {
            scores[q] = n
            row.querySelectorAll('.fb-scale__n').forEach(x => x.setAttribute('aria-checked', String(x === b)))
            check()
          } }, String(n))
          return b
        }))
        return card({ tone: 'default', class: 'fb-q' },
          h('p', { class: 'fb-q__text', id: `fq-${q}` }, t(`feedback.final.${q}`)),
          row,
          h('div', { class: 'fb-scale__ends caption', 'aria-hidden': 'true' }, h('span', null, t('feedback.final.low')), h('span', null, t('feedback.final.high'))))
      }),
      free.box, errBox, sendBtn)
  }

  void load()
}
