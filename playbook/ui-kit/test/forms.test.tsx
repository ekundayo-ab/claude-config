import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useEffect } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { z } from 'zod'
import { AppForm, useAppForm } from '../forms/AppForm'
import { HumanCheck } from '../forms/HumanCheck'
import { useFormDraft } from '../forms/useFormDraft'
import { setupFormLocale } from '../lib/i18n'
import { FieldErrors } from '../lib/serverErrors'
import { zPhone } from '../lib/validation'

const schema = z.object({
  name: z.string().min(1, 'Enter your full name'),
  phone: zPhone(),
})

function Demo({ onSubmit }: { onSubmit: (v: unknown, ctx: { idempotencyKey: string }) => Promise<void> }) {
  const form = useAppForm(schema, { name: '', phone: '' })
  return (
    <AppForm form={form} onSubmit={onSubmit} submitLabel="Create account" pendingLabel="Creating…">
      <label htmlFor="name">Full name</label>
      <input id="name" autoComplete="name" {...form.register('name')} />
      <label htmlFor="phone">Phone</label>
      <input id="phone" autoComplete="tel" {...form.register('phone')} />
    </AppForm>
  )
}

describe('AppForm', () => {
  it('submit is never silently disabled — pressing it shows a focused, linked error summary', async () => {
    const onSubmit = vi.fn(async () => {})
    render(<Demo onSubmit={onSubmit} />)
    const submit = screen.getByRole('button', { name: 'Create account' })
    expect((submit as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(submit)
    const summary = await screen.findByRole('alert')
    expect(summary.textContent).toContain('Enter your full name')
    expect(screen.getByRole('link', { name: 'Enter your full name' }).getAttribute('href')).toBe('#name')
    await waitFor(() => expect(document.activeElement).toBe(summary))
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('server field errors land on the field and in the summary', async () => {
    const onSubmit = vi.fn(async () => {
      throw new FieldErrors({ error: 'Check the highlighted fields', fields: { phone: 'That number is already registered' } })
    })
    render(<Demo onSubmit={onSubmit} />)
    fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'Ada Lovelace' } })
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '+4915123456789' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    const summary = await screen.findByRole('alert')
    expect(summary.textContent).toContain('Check the highlighted fields')
    expect(summary.textContent).toContain('That number is already registered')
  })

  it('one idempotency key per attempt: a retry after failure reuses it, success rotates it', async () => {
    const keys: string[] = []
    let fail = true
    const onSubmit = vi.fn(async (_v: unknown, { idempotencyKey }: { idempotencyKey: string }) => {
      keys.push(idempotencyKey)
      if (fail) throw new Error('Network error')
    })
    render(<Demo onSubmit={onSubmit} />)
    fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'Ada' } })
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '+4915123456789' } })
    const submit = screen.getByRole('button', { name: 'Create account' })
    fireEvent.click(submit)
    await waitFor(() => expect(keys).toHaveLength(1))
    fail = false
    fireEvent.click(submit)
    await waitFor(() => expect(keys).toHaveLength(2))
    fireEvent.click(submit)
    await waitFor(() => expect(keys).toHaveLength(3))
    expect(keys[1]).toBe(keys[0])
    expect(keys[2]).not.toBe(keys[1])
  })

  it('Ctrl/Cmd+Enter submits from inside a field', async () => {
    const onSubmit = vi.fn(async () => {})
    render(<Demo onSubmit={onSubmit} />)
    fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'Ada' } })
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '+4915123456789' } })
    fireEvent.keyDown(screen.getByLabelText('Phone'), { key: 'Enter', metaKey: true })
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  })
})

describe('useFormDraft', () => {
  function Drafty({ onStatus }: { onStatus: (s: string) => void }) {
    const form = useAppForm(schema, { name: '', phone: '' })
    const { status } = useFormDraft(form, 'signup', { delay: 10, exclude: ['phone'] })
    useEffect(() => {
      onStatus(status)
    }, [status, onStatus])
    return <input aria-label="Full name" {...form.register('name')} />
  }

  it('saves as you type, restores after a reload, never stores excluded fields', async () => {
    localStorage.clear()
    const statuses: string[] = []
    const first = render(<Drafty onStatus={(s) => statuses.push(s)} />)
    fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'Grace Hopper' } })
    await waitFor(() => expect(statuses).toContain('saved'))
    expect(JSON.parse(localStorage.getItem('draft:signup') ?? '{}')).toEqual({ name: 'Grace Hopper' })
    first.unmount()
    render(<Drafty onStatus={() => {}} />)
    await waitFor(() => expect((screen.getByLabelText('Full name') as HTMLInputElement).value).toBe('Grace Hopper'))
  })
})

describe('setupFormLocale', () => {
  it('German messages for a German browser', () => {
    expect(setupFormLocale('de-DE')).toBe('de')
    const msg = z.string().min(3).safeParse('a').error?.issues[0].message ?? ''
    expect(msg).toMatch(/zu klein|mindestens|Zeichen/i)
    act(() => {
      setupFormLocale('en')
    })
  })
})

describe('HumanCheck', () => {
  it('fetches a fresh form token and hides the honeypot from people and screen readers', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ token: 'T123' })))
    let values: Record<string, unknown> = {}
    function Form() {
      const form = useAppForm(z.object({ website: z.string().optional(), formToken: z.string().optional() }), {})
      return (
        <AppForm form={form} submitLabel="Send" onSubmit={async (v) => {
          values = v as Record<string, unknown>
        }}>
          <HumanCheck />
        </AppForm>
      )
    }
    const { container } = render(<Form />)
    const honeypot = container.querySelector('input[name="website"]') as HTMLInputElement
    expect(honeypot.tabIndex).toBe(-1)
    expect(honeypot.closest('[aria-hidden="true"]')).toBeTruthy()
    await waitFor(() => expect((container.querySelector('input[name="formToken"]') as HTMLInputElement).value).toBe('T123'))
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(values).toMatchObject({ formToken: 'T123', website: '' }))
  })
})
