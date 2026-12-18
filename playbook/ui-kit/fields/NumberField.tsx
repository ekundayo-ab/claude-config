// NumberField — numbers typed and shown the user's way, with the unit beside
// them. Copy to src/components/fields/.
// • type=text + inputMode=decimal/numeric (never type=number: scroll-wheel
//   edits, "e" accepted, locale commas rejected).
// • "1.234,5" in German / "1,234.5" in English both parse; formatted on blur.
// • Unit shown inside the box (kg, km, €, min) — never in the label alone.
import { useState } from 'react'

/** Parse a number the way the locale writes it; null if it isn't one. */
export function parseLocaleNumber(input: string, locale: string): number | null {
  const parts = new Intl.NumberFormat(locale).formatToParts(12345.6)
  const group = parts.find((p) => p.type === 'group')?.value ?? ','
  const decimal = parts.find((p) => p.type === 'decimal')?.value ?? '.'
  const s = input.trim().replaceAll(group, '').replaceAll(' ', '').replaceAll(' ', '').replace(decimal, '.')
  if (!/^-?\d*\.?\d+$/.test(s)) return null
  return Number(s)
}

export function NumberField({
  id,
  value,
  onChange,
  onBlur,
  invalid,
  unit,
  decimals = 0,
  locale,
}: {
  id: string
  value: number | null
  onChange: (n: number | null) => void
  onBlur?: () => void
  invalid?: boolean
  unit?: string
  decimals?: number
  locale?: string
}) {
  const lang = locale ?? (typeof navigator !== 'undefined' ? navigator.language : 'en')
  const fmt = (n: number | null) =>
    n === null ? '' : new Intl.NumberFormat(lang, { maximumFractionDigits: decimals }).format(n)
  const [text, setText] = useState(fmt(value))
  return (
    <div className="relative">
      <input
        id={id}
        type="text"
        inputMode={decimals > 0 ? 'decimal' : 'numeric'}
        autoComplete="off"
        aria-invalid={invalid || undefined}
        className={`h-11 w-full rounded-md border border-input bg-background px-3 text-base tabular-nums aria-[invalid=true]:border-destructive md:h-9 md:text-sm ${unit ? 'pr-14' : ''}`}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          onChange(e.target.value.trim() === '' ? null : parseLocaleNumber(e.target.value, lang))
        }}
        onBlur={() => {
          const n = parseLocaleNumber(text, lang)
          if (n !== null) setText(fmt(n))
          onBlur?.()
        }}
      />
      {unit && (
        <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">
          {unit}
        </span>
      )}
    </div>
  )
}
