// IbanField — copy to src/components/fields/.
// • Pasted or typed any way ("de89 3704-0044…") → shown in groups of four.
// • Checksum checked as soon as it's complete (typos caught before submit);
//   the bank's name appears so people know it's right (go/validate BankHandler).
// • Value handed to the form is the electronic form "DE89370400440532013000".
// Show it masked elsewhere (maskIban): "DE89 •••• •••• •••• •••• 00".
import { electronicFormatIBAN, friendlyFormatIBAN, isValidIBAN } from 'ibantools'
import { useEffect, useState } from 'react'

export const maskIban = (iban: string) => {
  const e = electronicFormatIBAN(iban) ?? ''
  return e.length > 6 ? `${e.slice(0, 4)} •••• •••• •••• •••• ${e.slice(-2)}` : e
}

export function IbanField({
  id,
  value = '',
  onChange,
  onBlur,
  invalid,
  bankEndpoint = '/api/iban/bank',
}: {
  id: string
  value?: string
  onChange: (electronic: string) => void
  onBlur?: () => void
  invalid?: boolean
  bankEndpoint?: string | null
}) {
  const electronic = electronicFormatIBAN(value) ?? ''
  const valid = isValidIBAN(electronic)
  const [bank, setBank] = useState('')
  useEffect(() => {
    setBank('')
    if (!valid || !bankEndpoint) return
    let live = true
    fetch(`${bankEndpoint}?iban=${encodeURIComponent(electronic)}`)
      .then((r) => (r.ok ? (r.json() as Promise<{ name?: string }>) : { name: '' }))
      .then((b) => live && setBank(b.name ?? ''))
      .catch(() => {})
    return () => {
      live = false
    }
  }, [valid, electronic, bankEndpoint])

  return (
    <div className="grid gap-1">
      <input
        id={id}
        inputMode="text"
        autoCapitalize="characters"
        autoComplete="off"
        spellCheck={false}
        aria-invalid={invalid || undefined}
        aria-describedby={`${id}-bank`}
        className="h-11 w-full rounded-md border border-input bg-background px-3 font-mono text-base tracking-wide aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
        value={friendlyFormatIBAN(electronic) ?? electronic}
        onChange={(e) => onChange(electronicFormatIBAN(e.target.value) ?? '')}
        onBlur={onBlur}
      />
      <p id={`${id}-bank`} className="min-h-5 text-sm text-muted-foreground" aria-live="polite">
        {valid ? (bank ? `✓ ${bank}` : '✓ Valid IBAN') : ''}
      </p>
    </div>
  )
}
