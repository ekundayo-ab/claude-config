import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { z } from 'zod'
import { FileDrop } from '../fields/FileDrop'
import { useAppForm } from '../forms/AppForm'
import { CheckAnswers, StepProgress, useSteps } from '../forms/Steps'
import { autoFlush, queuedCount, submitOrQueue } from '../lib/offlineQueue'

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

describe('useSteps + StepProgress + CheckAnswers', () => {
  const schema = z.object({ name: z.string().min(1, 'Enter your full name'), city: z.string().min(1, 'Enter your city') })
  function Wizard() {
    const form = useAppForm(schema, { name: '', city: '' })
    const s = useSteps(form, [
      { title: 'You', fields: ['name'] },
      { title: 'Where', fields: ['city'] },
    ])
    const v = form.watch()
    return (
      <div>
        <StepProgress index={s.index} total={s.total} title={s.isReview ? '' : s.step.title} />
        {s.index === 0 && <input aria-label="Full name" {...form.register('name')} />}
        {s.index === 1 && <input aria-label="City" {...form.register('city')} />}
        {form.formState.errors.name && <p>{form.formState.errors.name.message}</p>}
        {s.isReview ? (
          <CheckAnswers
            answers={[
              { label: 'Full name', value: v.name, step: 0 },
              { label: 'City', value: v.city, step: 1 },
            ]}
            onChange={s.goTo}
          />
        ) : (
          <>
            <button type="button" onClick={() => void s.next()}>Continue</button>
            {s.index > 0 && <button type="button" onClick={s.back}>Back</button>}
          </>
        )}
      </div>
    )
  }

  it("can't advance past a problem; Back keeps data; review links jump to the step", async () => {
    render(<Wizard />)
    expect(screen.getByText('Step 1 of 2 — You')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByText('Enter your full name')).toBeTruthy()
    expect(screen.getByText('Step 1 of 2 — You')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'Ada' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await screen.findByText('Step 2 of 2 — Where')
    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(((await screen.findByLabelText('Full name')) as HTMLInputElement).value).toBe('Ada')

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    fireEvent.change(await screen.findByLabelText('City'), { target: { value: 'Lagos' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByRole('heading', { name: 'Check your answers' })).toBeTruthy()
    expect(screen.getByText('Lagos')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Change city' }))
    expect(((await screen.findByLabelText('City')) as HTMLInputElement).value).toBe('Lagos')
  })
})

describe('offline queue', () => {
  it('queues while offline, sends with the same idempotency key when back online', async () => {
    const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    expect(await submitOrQueue('/api/feedback', { text: 'hi' }, 'K1')).toBe('queued')
    expect(queuedCount()).toBe(1)
    online.mockReturnValue(true)
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 201 }))
    const sent: number[] = []
    const stop = autoFlush((n) => sent.push(n))
    await waitFor(() => expect(sent).toEqual([1]))
    expect(queuedCount()).toBe(0)
    expect((fetchMock.mock.calls[0][1] as RequestInit).headers).toMatchObject({ 'Idempotency-Key': 'K1' })
    stop()
  })
  it('a real refusal (4xx) is not queued — it is an error to show', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 400 }))
    await expect(submitOrQueue('/api/x', {}, 'K2')).rejects.toThrow('HTTP 400')
    expect(queuedCount()).toBe(0)
  })
})

describe('FileDrop', () => {
  it('rejects a too-large file with a specific message', async () => {
    const changed: File[][] = []
    const { container } = render(<FileDrop id="f" files={[]} onChange={(f) => changed.push(f)} maxSizeMB={1} />)
    const big = new File([new Uint8Array(2_000_000)], 'scan.pdf', { type: 'application/pdf' })
    fireEvent.change(container.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [big] } })
    expect(await screen.findByText(/scan\.pdf is 2\.0 MB — the limit is 1 MB/)).toBeTruthy()
    expect(changed).toHaveLength(0)
  })
  it('accepts a PDF and lists it with a Remove button', async () => {
    let files: File[] = []
    const { container, rerender } = render(<FileDrop id="f" files={files} onChange={(f) => (files = f)} />)
    const pdf = new File(['%PDF'], 'contract.pdf', { type: 'application/pdf' })
    fireEvent.change(container.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [pdf] } })
    await waitFor(() => expect(files).toHaveLength(1))
    rerender(<FileDrop id="f" files={files} onChange={(f) => (files = f)} />)
    expect(screen.getByRole('button', { name: 'Remove contract.pdf' })).toBeTruthy()
  })
})
