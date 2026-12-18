// PhoneField — the kit's phone input. Copy to src/components/fields/.
//
// • Country: a searchable picker (type "nig" or "+234"), your audience's
//   countries pinned on top, default from the browser's locale.
// • Number: libphonenumber formats as you type, opens the phone keypad, and
//   hands the form E.164 ("+2348035551212").
// • Validation is NOT here — it's zPhone() in the form schema (client) and
//   ValidPhone() on the server (go/validate.go). Both, always.
import * as Popover from '@radix-ui/react-popover'
import { Command } from 'cmdk'
import { useMemo, useState } from 'react'
import type { Country } from 'react-phone-number-input'
import { getCountries, getCountryCallingCode } from 'react-phone-number-input'
import PhoneInput from 'react-phone-number-input/input'

const LAST_KEY = 'ui-kit.phone.country'

export const flag = (cc: string) =>
  String.fromCodePoint(...[...cc.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))

/** Region from the browser locale ("de-DE" → DE), if libphonenumber knows it. */
export function localeCountry(fallback: Country = 'DE'): Country {
  const region = (typeof navigator !== 'undefined' ? navigator.language : '').split('-')[1]?.toUpperCase()
  return region && (getCountries() as string[]).includes(region) ? (region as Country) : fallback
}

export function PhoneField({
  id,
  value,
  onChange,
  onBlur,
  invalid,
  pinned = [],
  defaultCountry,
  locale,
}: {
  id: string
  value?: string
  onChange: (e164: string) => void
  onBlur?: () => void
  invalid?: boolean
  /** Shown first, e.g. ['NG', 'DE'] for an audience in two countries. */
  pinned?: Country[]
  defaultCountry?: Country
  locale?: string
}) {
  // Last pick is remembered (per browser), else your first pinned country, else the locale's.
  const [country, setCountryState] = useState<Country>(() => {
    const last = typeof localStorage !== 'undefined' ? localStorage.getItem(LAST_KEY) : null
    return (last && (getCountries() as string[]).includes(last) ? (last as Country) : null) ??
      defaultCountry ?? pinned[0] ?? localeCountry()
  })
  const setCountry = (cc: Country) => {
    setCountryState(cc)
    try {
      localStorage.setItem(LAST_KEY, cc)
    } catch {
      /* private mode: just don't remember */
    }
  }
  const [open, setOpen] = useState(false)
  const names = useMemo(() => {
    const dn = new Intl.DisplayNames([locale ?? (typeof navigator !== 'undefined' ? navigator.language : 'en')], {
      type: 'region',
    })
    return (cc: string) => dn.of(cc) ?? cc
  }, [locale])
  const all = useMemo(
    () => getCountries().slice().sort((a, b) => names(a).localeCompare(names(b))),
    [names],
  )
  const rest = all.filter((c) => !pinned.includes(c))

  const item = (cc: Country) => (
    <Command.Item
      key={cc}
      value={`${names(cc)} +${getCountryCallingCode(cc)} ${cc}`}
      onSelect={() => {
        setCountry(cc)
        setOpen(false)
        onChange('') // a number typed for another country isn't this one's
      }}
      className="flex min-h-11 cursor-pointer items-center gap-3 rounded-sm px-3 text-base aria-selected:bg-accent md:min-h-9 md:text-sm"
    >
      <span aria-hidden>{flag(cc)}</span>
      <span className="grow">{names(cc)}</span>
      <span className="text-muted-foreground tabular-nums">+{getCountryCallingCode(cc)}</span>
    </Command.Item>
  )

  return (
    <div className="flex gap-2">
      <Popover.Root open={open} onOpenChange={setOpen}>
        <Popover.Trigger
          type="button"
          aria-label={`Country: ${names(country)} (+${getCountryCallingCode(country)})`}
          className="inline-flex h-11 shrink-0 items-center gap-2 rounded-md border border-input bg-background px-3 text-base md:h-9 md:text-sm"
        >
          <span aria-hidden>{flag(country)}</span>
          {/* the code itself shows once, at the start of the number box */}
          <span aria-hidden className="text-muted-foreground">▾</span>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content
            align="start"
            sideOffset={4}
            className="z-50 w-72 rounded-md border bg-popover p-1 text-popover-foreground shadow-md"
          >
            <Command label="Choose a country">
              <Command.Input
                placeholder="Country or +code…"
                className="h-11 w-full border-b bg-transparent px-3 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring md:h-9 md:text-sm"
              />
              <Command.List className="max-h-72 overflow-y-auto">
                <Command.Empty className="px-3 py-2 text-sm text-muted-foreground">No such country</Command.Empty>
                {pinned.length > 0 && <Command.Group heading="Your countries">{pinned.map(item)}</Command.Group>}
                <Command.Group heading={pinned.length ? 'All countries' : undefined}>{rest.map(item)}</Command.Group>
              </Command.List>
            </Command>
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
      <PhoneInput
        id={id}
        country={country}
        international
        withCountryCallingCode
        value={value || undefined}
        onChange={(v) => onChange(v ?? '')}
        onBlur={onBlur}
        autoComplete="tel"
        inputMode="tel"
        aria-invalid={invalid || undefined}
        className="h-11 w-full min-w-0 rounded-md border border-input bg-background px-3 text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
      />
    </div>
  )
}
