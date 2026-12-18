// Zod helpers for the field kit — the CLIENT half of "validate both sides".
// The server half is go/validate.go (same rules). Copy both into the app:
//   web/src/lib/validation.ts   ←  this file
//   internal/validate/validate.go  ←  go/validate.go
import { isValidPhoneNumber, parsePhoneNumber } from 'react-phone-number-input'
import { z } from 'zod'

/** A real, dialable phone number for its country (libphonenumber), stored as
 *  E.164 ("+4915112345678"). `optional` lets an empty field through. */
export function zPhone(opts: { optional?: boolean; message?: string } = {}) {
  const message = opts.message ?? "That isn't a valid phone number for the chosen country"
  const base = z
    .string()
    .trim()
    .refine((v) => opts.optional || v.replace(/^\+\d{1,4}$/, '') !== '', { message: 'Enter your phone number', abort: true })
    .refine((v) => (opts.optional && v === '') || isValidPhoneNumber(v), { message })
    .transform((v) => (v === '' ? '' : parsePhoneNumber(v)?.number ?? v))
  return base
}

/** An address: picked from the autocomplete (coordinates prove the pick) or
 *  entered manually (street, city and country present). Never a half-typed string. */
export const zPlace = z
  .object({
    label: z.string(),
    street: z.string().optional(),
    housenumber: z.string().optional(),
    unit: z.string().max(80).optional(), // flat / floor / c/o — address services never return it
    postcode: z.string().optional(),
    city: z.string().optional(),
    district: z.string().optional(),
    country: z.string().optional(),
    countrycode: z.string().length(2).optional(),
    lat: z.number().min(-90).max(90).optional(),
    lon: z.number().min(-180).max(180).optional(),
    manual: z.boolean().optional(),
  })
  .superRefine((p, ctx) => {
    const picked = p.lat !== undefined && p.lon !== undefined && p.label.trim() !== ''
    const manualOk = p.manual && !!p.street?.trim() && !!p.city?.trim() && !!p.country?.trim()
    if (!picked && !manualOk) {
      ctx.addIssue({
        code: 'custom',
        message: p.manual ? 'Add the street, city and country' : 'Pick an address from the list, or enter it manually',
      })
    }
  })
export type Place = z.infer<typeof zPlace>

/** Integer cents from a localized money string ("1.234,56" / "1,234.56"). */
export function zMoneyCents(opts: { min?: number; max?: number } = {}) {
  return z
    .string()
    .trim()
    .transform((v, ctx) => {
      const cents = parseMoneyToCents(v)
      if (cents === null) {
        ctx.addIssue({ code: 'custom', message: 'Enter an amount like 12,50' })
        return z.NEVER
      }
      return cents
    })
    .refine((c) => c >= (opts.min ?? 0), { message: 'Amount too small' })
    .refine((c) => opts.max === undefined || c <= opts.max, { message: 'Amount too large' })
}

/** "1.234,56" → 123456, "1,234.56" → 123456, "12" → 1200. null if unparseable. */
export function parseMoneyToCents(input: string): number | null {
  const s = input.replace(/[^\d.,-]/g, '')
  if (!/\d/.test(s)) return null
  const lastSep = Math.max(s.lastIndexOf(','), s.lastIndexOf('.'))
  const decimals = lastSep >= 0 && s.length - lastSep - 1 <= 2 ? s.slice(lastSep + 1) : ''
  const whole = (decimals ? s.slice(0, lastSep) : s).replace(/[.,]/g, '')
  const n = Number(whole) * 100 + Number(decimals.padEnd(2, '0') || 0)
  return Number.isFinite(n) ? Math.round(n) : null
}

/** One "Full name" field (W3C: names don't split into first/last everywhere). */
export const zFullName = z
  .string()
  .trim()
  .min(1, 'Enter your full name')
  .max(200, 'Name is too long')
  .refine((v) => /\p{L}/u.test(v), { message: 'Enter your name using letters' })

/** A memorable date typed as day / month / year → "YYYY-MM-DD", with specific errors. */
export function zMemorableDate(opts: { label?: string; minAge?: number; maxAge?: number; now?: Date } = {}) {
  const label = opts.label ?? 'Date of birth'
  return z.string().superRefine((v, ctx) => {
    const [y, m, d] = v.split('-')
    const missing = [!d && 'a day', !m && 'a month', !y && 'a year'].filter(Boolean)
    if (missing.length === 3) return ctx.addIssue({ code: 'custom', message: `Enter your ${label.toLowerCase()}` })
    if (missing.length) return ctx.addIssue({ code: 'custom', message: `${label} must include ${missing.join(' and ')}` })
    if (y.length !== 4) return ctx.addIssue({ code: 'custom', message: 'Year must include 4 numbers' })
    const date = new Date(Date.UTC(+y, +m - 1, +d))
    if (date.getUTCFullYear() !== +y || date.getUTCMonth() !== +m - 1 || date.getUTCDate() !== +d)
      return ctx.addIssue({ code: 'custom', message: `${label} must be a real date` })
    const now = opts.now ?? new Date()
    const age = (now.getTime() - date.getTime()) / (365.2425 * 86400000)
    if (age < 0) return ctx.addIssue({ code: 'custom', message: `${label} must be in the past` })
    if (opts.minAge !== undefined && age < opts.minAge)
      return ctx.addIssue({ code: 'custom', message: `You must be ${opts.minAge} or older` })
    if (opts.maxAge !== undefined && age > opts.maxAge)
      return ctx.addIssue({ code: 'custom', message: `${label} must be after ${now.getUTCFullYear() - opts.maxAge}` })
  })
}

/** Email: trimmed, lowercase domain, a real-looking address. No "confirm email". */
export const zEmail = z
  .string()
  .trim()
  .min(1, 'Enter your email address')
  .email('Enter an email address like name@example.com')
  .transform((v) => {
    const at = v.lastIndexOf('@')
    return `${v.slice(0, at)}@${v.slice(at + 1).toLowerCase()}`
  })

/** New password: NIST — length is what matters (8+), no composition rules, max 128. */
export const zNewPassword = z
  .string()
  .min(1, 'Enter a password')
  .min(8, 'Password must be at least 8 characters')
  .max(128, 'Password must be 128 characters or fewer')
