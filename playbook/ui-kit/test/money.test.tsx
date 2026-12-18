import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CountryField } from '../fields/CountryField'
import { IbanField, maskIban } from '../fields/IbanField'
import { NumberField, parseLocaleNumber } from '../fields/NumberField'

afterEach(() => vi.restoreAllMocks())

describe('IbanField', () => {
  function H() {
    const [v, setV] = useState('')
    return (
      <>
        <IbanField id="iban" value={v} onChange={setV} />
        <output>{v}</output>
      </>
    )
  }
  it('a pasted messy IBAN shows in groups of four, emits the electronic form, and names the bank', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ name: 'Commerzbank' })))
    const { container } = render(<H />)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'de89 3704-0044 0532 0130 00' } })
    expect((screen.getByRole('textbox') as HTMLInputElement).value).toBe('DE89 3704 0044 0532 0130 00')
    expect(container.querySelector('output')?.textContent).toBe('DE89370400440532013000')
    expect(await screen.findByText('✓ Commerzbank')).toBeTruthy()
  })
  it('a typo shows no check mark', () => {
    render(<H />)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'DE89370400440532013001' } })
    expect(screen.queryByText(/✓/)).toBeNull()
  })
  it('maskIban hides the middle', () => expect(maskIban('DE89370400440532013000')).toBe('DE89 •••• •••• •••• •••• 00'))
})

describe('NumberField', () => {
  it.each([
    ['de-DE', '1.234,5', 1234.5],
    ['en-US', '1,234.5', 1234.5],
    ['de-DE', '12', 12],
    ['en-US', '1e5', null],
  ])('%s parses %s → %s', (locale, input, out) => expect(parseLocaleNumber(input, locale)).toBe(out))

  it('formats on blur in the locale and shows the unit; never type=number', () => {
    let last: number | null = null
    render(<NumberField id="w" value={null} onChange={(n) => (last = n)} unit="kg" decimals={1} locale="de-DE" />)
    const input = screen.getByRole('textbox') as HTMLInputElement
    expect(input.type).toBe('text')
    expect(input.getAttribute('inputmode')).toBe('decimal')
    fireEvent.change(input, { target: { value: '1234,5' } })
    fireEvent.blur(input)
    expect(input.value).toBe('1.234,5')
    expect(last).toBe(1234.5)
    expect(screen.getByText('kg')).toBeTruthy()
  })
})

describe('CountryField', () => {
  it('search by name in the browsing language, pinned first', async () => {
    let picked = ''
    render(<CountryField id="c" pinned={['NG', 'DE']} locale="de" onChange={(c) => (picked = c)} />)
    fireEvent.click(screen.getByRole('button', { name: /Choose a country/ }))
    const options = await screen.findAllByRole('option')
    expect(options[0].textContent).toContain('Nigeria')
    fireEvent.change(screen.getByRole('combobox', { name: 'Choose a country' }), { target: { value: 'Frankr' } })
    fireEvent.click(await screen.findByRole('option', { name: /Frankreich/ }))
    await waitFor(() => expect(picked).toBe('FR'))
  })
})
