import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AddressField } from '../fields/AddressField'
import { flag, PhoneField } from '../fields/PhoneField'
import { type Place, zPlace } from '../lib/validation'

afterEach(() => vi.restoreAllMocks())

describe('PhoneField', () => {
  function Harness({ onValue }: { onValue: (v: string) => void }) {
    const [v, setV] = useState('')
    return (
      <PhoneField
        id="p"
        value={v}
        pinned={['NG', 'DE']}
        onChange={(x) => {
          setV(x)
          onValue(x)
        }}
      />
    )
  }

  it('formats as you type and emits E.164 for the chosen country', () => {
    const got: string[] = []
    render(<Harness onValue={(v) => got.push(v)} />)
    expect(screen.getByRole('button', { name: /Country: .*\+234/ })).toBeTruthy()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '+234 803 555 1212' } })
    expect(got.at(-1)).toBe('+2348035551212')
  })

  it('switching country is a search, by name or +code, and clears the number', async () => {
    const got: string[] = []
    render(<Harness onValue={(v) => got.push(v)} />)
    fireEvent.click(screen.getByRole('button', { name: /Country:/ }))
    fireEvent.change(await screen.findByRole('combobox', { name: 'Choose a country' }), { target: { value: '+44' } })
    // +44 is shared (UK, Guernsey, Jersey, Isle of Man) — all of them are offered.
    expect((await screen.findAllByRole('option', { name: /\+44/ })).length).toBeGreaterThan(1)
    fireEvent.click(screen.getByRole('option', { name: /United Kingdom/ }))
    expect(screen.getByRole('button', { name: /Country: .*\+44/ })).toBeTruthy()
    expect(got.at(-1)).toBe('')
  })

  it('remembers the last country picked', () => {
    localStorage.setItem('ui-kit.phone.country', 'GB')
    render(<Harness onValue={() => {}} />)
    expect(screen.getByRole('button', { name: /Country: .*\+44/ })).toBeTruthy()
    localStorage.clear()
  })

  it('flag() renders a regional-indicator flag', () => expect(flag('de')).toBe('🇩🇪'))
})

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status })

describe('AddressField', () => {
  function Harness({ onPick, kind }: { onPick: (p: Place | null) => void; kind?: 'area' | 'address' }) {
    const [v, setV] = useState<Place | null>(null)
    return (
      <AddressField
        id="a"
        kind={kind}
        value={v}
        onChange={(p) => {
          setV(p)
          onPick(p)
        }}
      />
    )
  }

  it('suggests from YOUR server after 3 letters, then loads the picked place with the same session', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (u) => {
      const url = String(u)
      if (url.startsWith('/api/places/autocomplete'))
        return json({ suggestions: [{ id: 'P1', main: 'Lekki Phase I', secondary: 'Lagos, Nigeria', source: 'google' }] })
      return json({ label: 'Lekki Phase I, Lagos, Nigeria', city: 'Lagos', countrycode: 'NG', lat: 6.44, lon: 3.47 })
    })
    const picked: (Place | null)[] = []
    render(<Harness kind="area" onPick={(p) => picked.push(p)} />)
    fireEvent.click(screen.getByRole('button', { name: /Start typing a neighbourhood/ }))
    fireEvent.change(await screen.findByRole('combobox', { name: 'Find an area' }), { target: { value: 'Lekki' } })
    fireEvent.click(await screen.findByRole('option', { name: /Lekki Phase I/ }, { timeout: 2000 }))
    await waitFor(() => expect(picked.at(-1)).toMatchObject({ lat: 6.44, countrycode: 'NG' }))
    const [ac, details] = fetchMock.mock.calls.map((c) => new URL(String(c[0]), 'http://x'))
    expect(ac.searchParams.get('kind')).toBe('area')
    expect(details.pathname).toBe('/api/places/details')
    expect(details.searchParams.get('session')).toBe(ac.searchParams.get('session'))
  })

  it("a failed search shows the server's message and a Retry", async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ error: "address search isn't reachable right now" }, 502))
    render(<Harness onPick={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: /Start typing your address/ }))
    fireEvent.change(await screen.findByRole('combobox', { name: 'Find an address' }), { target: { value: 'Karl-Lieb' } })
    expect(await screen.findByRole('button', { name: 'Retry' }, { timeout: 2000 })).toBeTruthy()
    expect(screen.getByText(/isn't reachable right now/)).toBeTruthy()
  })

  it('"Enter it manually" is always offered and yields a valid manual address', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ suggestions: [] }))
    const picked: (Place | null)[] = []
    render(<Harness onPick={(p) => picked.push(p)} />)
    fireEvent.click(screen.getByRole('button', { name: /Start typing your address/ }))
    fireEvent.click(await screen.findByRole('option', { name: 'Enter it manually' }))
    fireEvent.change(screen.getByLabelText('Street'), { target: { value: 'Hauptstr.' } })
    fireEvent.change(screen.getByLabelText('City'), { target: { value: 'Berlin' } })
    fireEvent.change(screen.getByLabelText('Country'), { target: { value: 'Germany' } })
    expect(zPlace.safeParse(picked.at(-1)).success).toBe(true)
    expect(screen.getByLabelText('Postcode').getAttribute('autocomplete')).toBe('postal-code')
  })
})
