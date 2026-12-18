// AddressField — nobody types an address. Copy to src/components/fields/.
//
// Order of help, fastest first:
//  1. Browser autofill: the search box is `street-address`, and the manual
//     fields carry their tokens, so a saved address fills in one tap.
//  2. Search: 3+ letters → suggestions from YOUR server (/api/places, see
//     go/places): Google Places with session tokens, OpenStreetMap fallback.
//     kind="area" suggests neighbourhoods / districts / cities instead.
//  3. "Use my location": device position → nearest address.
//  4. "Enter it manually": always available, never a dead end.
// After a pick, the only thing left to type is the optional flat / floor line.
// The value is a structured Place (zPlace) — validate again on the server.
import * as Popover from '@radix-ui/react-popover'
import { Command } from 'cmdk'
import { useEffect, useRef, useState } from 'react'
import { newIdempotencyKey } from '../lib/idempotency'
import type { Place } from '../lib/validation'

type Kind = 'address' | 'area'
interface Suggestion {
  id: string
  main: string
  secondary: string
  source: 'google' | 'osm'
}

function useDebounced<T>(v: T, ms: number): T {
  const [d, setD] = useState(v)
  useEffect(() => {
    const t = setTimeout(() => setD(v), ms)
    return () => clearTimeout(t)
  }, [v, ms])
  return d
}

const inputCls =
  'h-11 w-full min-w-0 rounded-md border border-input bg-background px-3 text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm'

async function getJSON<T>(url: string): Promise<T> {
  const res = await fetch(url)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((body as { error?: string }).error ?? 'Address search failed')
  return body as T
}

export function AddressField({
  id,
  value,
  onChange,
  invalid,
  kind = 'address',
  endpoint = '/api/places',
  placeholder,
}: {
  id: string
  value: Place | null
  onChange: (p: Place | null) => void
  invalid?: boolean
  kind?: Kind
  /** Your server's places proxy (go/places). */
  endpoint?: string
  placeholder?: string
}) {
  const [open, setOpen] = useState(false)
  const [manual, setManual] = useState(false)
  const [q, setQ] = useState('')
  const query = useDebounced(q.trim(), 200)
  const [results, setResults] = useState<Suggestion[]>([])
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle')
  const [errorText, setErrorText] = useState('')
  const [locating, setLocating] = useState(false)
  const session = useRef(newIdempotencyKey()) // one billing session per search
  const reqId = useRef(0)
  const lang = (typeof navigator !== 'undefined' ? navigator.language : 'en').slice(0, 2)

  const search = async (text: string) => {
    if (text.length < 3) {
      setResults([])
      setState('idle')
      return
    }
    const mine = ++reqId.current
    setState('loading')
    try {
      const u = `${endpoint}/autocomplete?${new URLSearchParams({ q: text, kind, lang, session: session.current })}`
      const body = await getJSON<{ suggestions: Suggestion[] }>(u)
      if (mine !== reqId.current) return // a newer keystroke won
      setResults(body.suggestions)
      setState('idle')
    } catch (e) {
      if (mine !== reqId.current) return
      setErrorText((e as Error).message)
      setState('error')
    }
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: re-run only on the debounced query
  useEffect(() => {
    void search(query)
  }, [query])

  const pick = async (s: Suggestion) => {
    setState('loading')
    try {
      const u = `${endpoint}/details?${new URLSearchParams({ id: s.id, session: session.current })}`
      const place = await getJSON<Place>(u)
      onChange({ ...place, unit: value?.unit })
      setOpen(false)
      setQ('')
      setState('idle')
      session.current = newIdempotencyKey() // the session ends with the pick
    } catch (e) {
      setErrorText((e as Error).message)
      setState('error')
    }
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) return
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      async ({ coords }) => {
        try {
          const u = `${endpoint}/reverse?${new URLSearchParams({ lat: String(coords.latitude), lon: String(coords.longitude) })}`
          onChange(await getJSON<Place>(u))
        } catch (e) {
          setErrorText((e as Error).message)
          setState('error')
        } finally {
          setLocating(false)
        }
      },
      () => setLocating(false),
      { enableHighAccuracy: false, timeout: 10_000 },
    )
  }

  const setPart = (part: keyof Place, v: string) => {
    const base: Place = value?.manual ? value : { label: '', manual: true, unit: value?.unit }
    const next: Place = { ...base, [part]: v, manual: true, lat: undefined, lon: undefined }
    next.label = [`${next.street ?? ''} ${next.housenumber ?? ''}`.trim(), `${next.postcode ?? ''} ${next.city ?? ''}`.trim(), next.country]
      .filter(Boolean)
      .join(', ')
    onChange(next)
  }

  if (manual) {
    return (
      <fieldset className="grid gap-2">
        <legend className="sr-only">Address</legend>
        <div className="grid grid-cols-[1fr_6rem] gap-2">
          <input id={id} aria-label="Street" autoComplete="address-line1" className={inputCls} value={value?.street ?? ''} onChange={(e) => setPart('street', e.target.value)} />
          <input aria-label="Number" autoComplete="address-line2" className={inputCls} value={value?.housenumber ?? ''} onChange={(e) => setPart('housenumber', e.target.value)} />
        </div>
        <input aria-label="Flat, floor, c/o (optional)" autoComplete="address-line3" className={inputCls} value={value?.unit ?? ''} onChange={(e) => setPart('unit', e.target.value)} />
        <div className="grid grid-cols-[7rem_1fr] gap-2">
          <input aria-label="Postcode" autoComplete="postal-code" inputMode="text" className={inputCls} value={value?.postcode ?? ''} onChange={(e) => setPart('postcode', e.target.value)} />
          <input aria-label="City" autoComplete="address-level2" className={inputCls} value={value?.city ?? ''} onChange={(e) => setPart('city', e.target.value)} />
        </div>
        <input aria-label="Country" autoComplete="country-name" className={inputCls} value={value?.country ?? ''} onChange={(e) => setPart('country', e.target.value)} />
        <button type="button" className="min-h-11 justify-self-start text-sm underline md:min-h-0" onClick={() => setManual(false)}>
          Search for the address instead
        </button>
      </fieldset>
    )
  }

  return (
    <div className="grid gap-2">
      <div className="flex gap-2">
        <Popover.Root open={open} onOpenChange={setOpen}>
          <Popover.Trigger
            id={id}
            type="button"
            aria-invalid={invalid || undefined}
            className="flex h-11 w-full min-w-0 items-center rounded-md border border-input bg-background px-3 text-left text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
          >
            <span className={value?.label ? 'truncate' : 'truncate text-muted-foreground'}>
              {value?.label || placeholder || (kind === 'area' ? 'Start typing a neighbourhood or city…' : 'Start typing your address…')}
            </span>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="start"
              sideOffset={4}
              className="z-50 w-[var(--radix-popover-trigger-width)] min-w-72 rounded-md border bg-popover p-1 text-popover-foreground shadow-md"
            >
              <Command shouldFilter={false} label={kind === 'area' ? 'Find an area' : 'Find an address'}>
                <Command.Input
                  value={q}
                  onValueChange={setQ}
                  placeholder={kind === 'area' ? 'Neighbourhood or city…' : 'Street and number…'}
                  autoComplete={kind === 'area' ? 'address-level2' : 'street-address'}
                  className="h-11 w-full border-b bg-transparent px-3 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring md:h-9 md:text-sm"
                />
                <Command.List className="max-h-72 overflow-y-auto">
                  {state === 'loading' && (
                    <Command.Loading>
                      <div className="space-y-2 p-3" aria-label="searching">
                        <div className="h-4 w-3/4 animate-pulse rounded bg-muted motion-reduce:animate-none" />
                        <div className="h-4 w-1/2 animate-pulse rounded bg-muted motion-reduce:animate-none" />
                      </div>
                    </Command.Loading>
                  )}
                  {state === 'error' && (
                    <div className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
                      <span>{errorText || "Address search isn't reachable right now."}</span>
                      <button type="button" className="min-h-11 underline md:min-h-0" onClick={() => void search(q.trim())}>
                        Retry
                      </button>
                    </div>
                  )}
                  {state === 'idle' && q.trim().length >= 3 && results.length === 0 && (
                    <Command.Empty className="px-3 py-2 text-sm text-muted-foreground">
                      Nothing found — try the street name only, or enter it manually.
                    </Command.Empty>
                  )}
                  {state === 'idle' && q.trim().length < 3 && (
                    <div className="px-3 py-2 text-sm text-muted-foreground">Type 3 or more letters</div>
                  )}
                  {results.map((s) => (
                    <Command.Item
                      key={s.id}
                      value={s.id}
                      onSelect={() => void pick(s)}
                      className="flex min-h-11 cursor-pointer flex-col justify-center rounded-sm px-3 py-1 aria-selected:bg-accent md:min-h-9"
                    >
                      <span className="text-base md:text-sm">{s.main}</span>
                      {s.secondary && <span className="text-sm text-muted-foreground">{s.secondary}</span>}
                    </Command.Item>
                  ))}
                  <Command.Item
                    value="__manual__"
                    onSelect={() => {
                      setManual(true)
                      setOpen(false)
                    }}
                    className="flex min-h-11 cursor-pointer items-center rounded-sm px-3 text-sm underline aria-selected:bg-accent md:min-h-9"
                  >
                    Enter it manually
                  </Command.Item>
                </Command.List>
              </Command>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
        <button
          type="button"
          onClick={useMyLocation}
          disabled={locating}
          aria-label="Use my location"
          title="Use my location"
          className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-input md:h-9 md:w-9"
        >
          {locating ? '…' : '⌖'}
        </button>
      </div>
      {kind === 'address' && value?.label && (
        <input
          aria-label="Flat, floor, c/o (optional)"
          placeholder="Flat, floor, c/o (optional)"
          autoComplete="address-line2"
          className={inputCls}
          value={value.unit ?? ''}
          onChange={(e) => onChange({ ...value, unit: e.target.value })}
        />
      )}
    </div>
  )
}
