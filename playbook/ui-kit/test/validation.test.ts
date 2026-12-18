import { describe, expect, it } from 'vitest'
import { parseMoneyToCents, zPhone, zPlace } from '../lib/validation'

describe('zPhone', () => {
  it('accepts a real number and normalises to E.164', () => {
    expect(zPhone().parse('+234 803 555 1212')).toBe('+2348035551212')
    expect(zPhone().safeParse('').error?.issues[0].message).toBe('Enter your phone number')
    expect(zPhone().safeParse('+49').error?.issues[0].message).toBe('Enter your phone number')
    expect(zPhone().safeParse('+49 123').error?.issues[0].message).toBe("That isn't a valid phone number for the chosen country")
  })
  it('rejects numbers that are not valid for their country', () => {
    expect(zPhone().safeParse('+234 1').success).toBe(false)
    expect(zPhone().safeParse('12345').success).toBe(false)
  })
  it('optional lets blank through, nothing else', () => {
    expect(zPhone({ optional: true }).parse('')).toBe('')
    expect(zPhone({ optional: true }).safeParse('+49 1').success).toBe(false)
  })
})

describe('zPlace', () => {
  it('a picked place needs coordinates — a typed-and-abandoned string is not a place', () => {
    expect(zPlace.safeParse({ label: 'somewhere' }).success).toBe(false)
    expect(zPlace.safeParse({ label: 'Mitte, Berlin', lat: 52.52, lon: 13.4 }).success).toBe(true)
  })
  it('a manual address needs street, city and country', () => {
    expect(zPlace.safeParse({ label: '', manual: true, street: 'Hauptstr. 1' }).success).toBe(false)
    expect(zPlace.safeParse({ label: '', manual: true, street: 'Hauptstr. 1', city: 'Berlin', country: 'DE' }).success).toBe(true)
  })
})

describe('parseMoneyToCents', () => {
  it.each([
    ['1.234,56', 123456],
    ['1,234.56', 123456],
    ['12', 1200],
    ['12,5', 1250],
    ['€ 7,99', 799],
    ['abc', null],
  ])('%s → %s', (input, cents) => expect(parseMoneyToCents(input)).toBe(cents))
})
