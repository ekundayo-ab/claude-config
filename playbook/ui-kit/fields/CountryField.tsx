// CountryField — searchable country picker. Copy to src/components/fields/.
// Type the name in any language you browse in, or the ISO code; your
// audience's countries pinned on top; default from the browser's region.
// Value: ISO 3166-1 alpha-2 ("DE"). autocomplete country for browser autofill.
import * as Popover from '@radix-ui/react-popover'
import { Command } from 'cmdk'
import { useMemo, useState } from 'react'
import { getCountries } from 'react-phone-number-input'
import { flag } from './PhoneField'

export function CountryField({
  id,
  value,
  onChange,
  invalid,
  pinned = [],
  locale,
}: {
  id: string
  value?: string
  onChange: (cc: string) => void
  invalid?: boolean
  pinned?: string[]
  locale?: string
}) {
  const [open, setOpen] = useState(false)
  const lang = locale ?? (typeof navigator !== 'undefined' ? navigator.language : 'en')
  const name = useMemo(() => {
    const dn = new Intl.DisplayNames([lang], { type: 'region' })
    return (cc: string) => dn.of(cc) ?? cc
  }, [lang])
  const all = useMemo(() => (getCountries() as string[]).slice().sort((a, b) => name(a).localeCompare(name(b))), [name])
  const item = (cc: string) => (
    <Command.Item
      key={cc}
      value={`${name(cc)} ${cc}`}
      onSelect={() => {
        onChange(cc)
        setOpen(false)
      }}
      className="flex min-h-11 cursor-pointer items-center gap-3 rounded-sm px-3 text-base aria-selected:bg-accent md:min-h-9 md:text-sm"
    >
      <span aria-hidden>{flag(cc)}</span>
      {name(cc)}
    </Command.Item>
  )
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger
        id={id}
        type="button"
        aria-invalid={invalid || undefined}
        className="flex h-11 w-full items-center gap-2 rounded-md border border-input bg-background px-3 text-left text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
      >
        {value ? (
          <>
            <span aria-hidden>{flag(value)}</span>
            {name(value)}
          </>
        ) : (
          <span className="text-muted-foreground">Choose a country…</span>
        )}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="start" sideOffset={4} className="z-50 w-72 rounded-md border bg-popover p-1 shadow-md">
          <Command label="Choose a country">
            <Command.Input
              placeholder="Search countries…"
              autoComplete="country-name"
              className="h-11 w-full border-b bg-transparent px-3 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring md:h-9 md:text-sm"
            />
            <Command.List className="max-h-72 overflow-y-auto">
              <Command.Empty className="px-3 py-2 text-sm text-muted-foreground">No such country</Command.Empty>
              {pinned.length > 0 && <Command.Group heading="Your countries">{pinned.map(item)}</Command.Group>}
              <Command.Group heading={pinned.length ? 'All countries' : undefined}>
                {all.filter((c) => !pinned.includes(c)).map(item)}
              </Command.Group>
            </Command.List>
          </Command>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
