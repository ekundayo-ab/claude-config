// MemorableDate — dates people KNOW (birth, passport, marriage): three typed
// boxes, never a calendar (GOV.UK). Copy to src/components/fields/.
// Value is ISO "YYYY-MM-DD" (or partial while typing); validate with zMemorableDate.
const box =
  'h-11 rounded-md border border-input bg-background px-3 text-base tabular-nums aria-[invalid=true]:border-destructive md:h-9 md:text-sm'

export function MemorableDate({
  id,
  value = '',
  onChange,
  invalid,
  hint = 'For example, 27 3 2007',
  bday = true,
}: {
  id: string
  value?: string
  onChange: (iso: string) => void
  invalid?: boolean
  hint?: string
  /** Wire the browser's birthday autofill (bday-*). */
  bday?: boolean
}) {
  const [y = '', m = '', d = ''] = value.split('-')
  const set = (part: 'y' | 'm' | 'd', v: string) => {
    const clean = v.replace(/\D/g, '').slice(0, part === 'y' ? 4 : 2)
    const next = { y, m, d, [part]: clean }
    onChange(`${next.y}-${next.m}-${next.d}`)
  }
  return (
    <fieldset aria-describedby={`${id}-hint`} className="grid gap-1">
      <span id={`${id}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </span>
      <div className="flex gap-3">
        <label className="grid gap-1 text-sm">
          Day
          <input id={id} inputMode="numeric" autoComplete={bday ? 'bday-day' : 'off'} aria-invalid={invalid || undefined} className={`${box} w-16`} value={d} onChange={(e) => set('d', e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Month
          <input inputMode="numeric" autoComplete={bday ? 'bday-month' : 'off'} aria-invalid={invalid || undefined} className={`${box} w-16`} value={m} onChange={(e) => set('m', e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Year
          <input inputMode="numeric" autoComplete={bday ? 'bday-year' : 'off'} aria-invalid={invalid || undefined} className={`${box} w-24`} value={y} onChange={(e) => set('y', e.target.value)} />
        </label>
      </div>
    </fieldset>
  )
}
