import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { EmailField, suggestEmail } from '../fields/EmailField'
import { MemorableDate } from '../fields/MemorableDate'
import { PasswordField } from '../fields/PasswordField'
import { zEmail, zFullName, zMemorableDate, zNewPassword } from '../lib/validation'

describe('MemorableDate', () => {
  function H() {
    const [v, setV] = useState('')
    return (
      <>
        <MemorableDate id="dob" value={v} onChange={setV} />
        <output>{v}</output>
      </>
    )
  }
  it('three numeric boxes with birthday autofill → ISO date; no calendar', () => {
    const { container } = render(<H />)
    fireEvent.change(screen.getByLabelText('Day'), { target: { value: '27' } })
    fireEvent.change(screen.getByLabelText('Month'), { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Year'), { target: { value: '2007' } })
    expect(container.querySelector('output')?.textContent).toBe('2007-3-27')
    expect(screen.getByLabelText('Day').getAttribute('autocomplete')).toBe('bday-day')
    expect(screen.getByLabelText('Year').getAttribute('inputmode')).toBe('numeric')
    expect(container.querySelector('[role="grid"], [role="dialog"]')).toBeNull()
  })
  it('specific errors, not "invalid date"', () => {
    const now = new Date('2026-10-13')
    const msg = (v: string) => zMemorableDate({ minAge: 18, now }).safeParse(v).error?.issues[0].message
    expect(msg('2007--27')).toBe('Date of birth must include a month')
    expect(msg('2007-2-30')).toBe('Date of birth must be a real date')
    expect(msg('2010-1-1')).toBe('You must be 18 or older')
    expect(msg('07-3-27')).toBe('Year must include 4 numbers')
    expect(zMemorableDate({ now }).safeParse('2007-3-27').success).toBe(true)
  })
})

describe('EmailField', () => {
  it('suggests the likely domain and fixes it in one tap', () => {
    expect(suggestEmail('ada@gmial.com')).toBe('ada@gmail.com')
    expect(suggestEmail('ada@gmx.dee')).toBe('ada@gmx.de')
    expect(suggestEmail('ada@gmail.com')).toBeNull()
    expect(suggestEmail('ada@mycompany.io')).toBeNull()
    function H() {
      const [v, setV] = useState('ada@hotmial.com')
      return <EmailField id="e" value={v} onChange={setV} />
    }
    render(<H />)
    fireEvent.click(screen.getByRole('button', { name: 'ada@hotmail.com' }))
    expect((screen.getByRole('textbox') as HTMLInputElement).value).toBe('ada@hotmail.com')
  })
  it('sign-in mode offers saved passkeys (username webauthn)', () => {
    render(<EmailField id="e" signIn onChange={() => {}} />)
    expect(screen.getByRole('textbox').getAttribute('autocomplete')).toBe('username webauthn')
  })
  it('zEmail trims and lowercases only the domain', () => {
    expect(zEmail.parse('  Ada@Example.COM ')).toBe('Ada@example.com')
    expect(zEmail.safeParse('ada@').success).toBe(false)
  })
})

describe('PasswordField', () => {
  function H({ mode }: { mode?: 'new' | 'current' }) {
    const [v, setV] = useState('')
    return <PasswordField id="pw" value={v} onChange={setV} mode={mode} />
  }
  it('show/hide toggles visibility; new-password autofill', () => {
    const { container } = render(<H />)
    const input = container.querySelector('#pw') as HTMLInputElement
    expect(input.type).toBe('password')
    expect(input.getAttribute('autocomplete')).toBe('new-password')
    fireEvent.click(screen.getByRole('button', { name: 'Show' }))
    expect(input.type).toBe('text')
  })
  it('strength meter rates a weak and a strong password', () => {
    const { container } = render(<H />)
    const input = container.querySelector('#pw') as HTMLInputElement
    fireEvent.change(input, { target: { value: 'password' } })
    expect(container.textContent).toMatch(/Very weak|Weak/)
    fireEvent.change(input, { target: { value: 'violet-kettle-orbit-marmalade-91' } })
    expect(container.textContent).toMatch(/Strong|Very strong/)
  })
  it('warns when Caps Lock is on', () => {
    const { container } = render(<H mode="current" />)
    const input = container.querySelector('#pw') as HTMLInputElement
    expect(input.getAttribute('autocomplete')).toBe('current-password')
    fireEvent.keyDown(input, { key: 'A', modifierCapsLock: true })
    expect(screen.getByText('Caps Lock is on')).toBeTruthy()
    fireEvent.keyUp(input, { key: 'a', modifierCapsLock: false })
    expect(screen.queryByText('Caps Lock is on')).toBeNull()
  })
})

describe('schemas', () => {
  it('zFullName accepts any script, one field', () => {
    expect(zFullName.safeParse('李小龙').success).toBe(true)
    expect(zFullName.safeParse('Chukwuemeka Okafor-Adeyemi').success).toBe(true)
    expect(zFullName.safeParse('123').success).toBe(false)
  })
  it('zNewPassword: length rules only (NIST)', () => {
    expect(zNewPassword.safeParse('short').success).toBe(false)
    expect(zNewPassword.safeParse('').error?.issues[0].message).toBe('Enter a password')
    expect(zNewPassword.safeParse('alllowercaseislong').success).toBe(true)
  })
})
