# Form kit — copy, don't rebuild

Tested form building blocks, validated on BOTH sides. Run here:
`bun install && bun run test && bun run typecheck`; Go: `cd go && go test ./...`;
whole journey in a real browser at 375 and 1280px: `bunx playwright test`.
See it: `bun run demo` → `demo/SignUp.tsx`, a sign-up form built only from kit pieces
(faked server answers in `demo/mocks.ts`, same contracts as the Go handlers, for this kit demo only) — copy its shape.
The forms rule card (`[rule:forms-bulletproof]` / `[rule:input-widgets]` in
`~/.claude/lessons/forms-ux-baseline.md`) says which field gets which widget; this
folder is the widget. Copy each file's test along with it.

## Browser (copy into the app)

| Copy | Into | What it gives you |
|---|---|---|
| `forms/AppForm.tsx` | `src/components/forms/` | `useAppForm(schema, defaults)` + `<AppForm>`: validate on leaving a field, error summary on a failed submit, server errors on their fields, submit disabled only while sending, one idempotency key per attempt, Ctrl/Cmd+Enter |
| `forms/ErrorSummary.tsx` | `src/components/forms/` | "There's a problem" box linking to each field (used by AppForm) |
| `forms/Steps.tsx` | `src/components/forms/` | `useSteps` (Next validates only that step, Back keeps data), `StepProgress`, `CheckAnswers` with Change links |
| `forms/HumanCheck.tsx` | `src/components/forms/` | Honeypot + signed form token — spam protection without a CAPTCHA |
| `forms/useFormDraft.ts` | `src/components/forms/` | Draft saved as they type, restored on return, warns before leaving |
| `fields/PhoneField.tsx` | `src/components/fields/` | Searchable country picker (name or `+code`, pinned, remembers the last one), live formatting, E.164 out |
| `fields/AddressField.tsx` | `src/components/fields/` | Address **or area** autofill through your server's `/api/places`: browser autofill tokens, search, "Use my location", flat/floor line, manual-entry escape hatch; structured `Place` out |
| `fields/CountryField.tsx` | `src/components/fields/` | Searchable in the user's language, pinned countries, ISO code out |
| `fields/EmailField.tsx` | `src/components/fields/` | Typo rescue (`gmial.com` → `gmail.com`), passkey autofill in `signIn` mode |
| `fields/PasswordField.tsx` | `src/components/fields/` | Show/hide, Caps Lock warning, strength meter + advice |
| `fields/MemorableDate.tsx` | `src/components/fields/` | Date of birth as day / month / year boxes with birthday autofill |
| `fields/IbanField.tsx` | `src/components/fields/` | Any pasted IBAN → groups of four, checksum, bank name; `maskIban` |
| `fields/NumberField.tsx` | `src/components/fields/` | Locale-aware numbers (`1.234,5` / `1,234.5`), unit inside the box |
| `fields/FileDrop.tsx` | `src/components/fields/` | Drag-drop, paste, camera; specific size/type errors; photos compressed first |
| `lib/validation.ts` | `src/lib/` | zod: `zPhone`, `zPlace`, `zMoneyCents`, `zFullName`, `zEmail`, `zMemorableDate`, `zNewPassword` |
| `lib/serverErrors.ts`, `lib/idempotency.ts` | `src/lib/` | `{error, fields}` → form errors; `Idempotency-Key` helper |
| `lib/offlineQueue.ts` | `src/lib/` | `submitOrQueue` / `autoFlush` — writes made offline go out when back online |
| `lib/webotp.ts`, `lib/i18n.ts` | `src/lib/` | SMS code auto-fill; `setupFormLocale('de')` for German messages |

Dependencies: `bun add react-hook-form @hookform/resolvers zod cmdk @radix-ui/react-popover react-phone-number-input @zxcvbn-ts/core @zxcvbn-ts/language-common @zxcvbn-ts/language-en ibantools react-dropzone browser-image-compression`.
Date/time: shadcn `calendar` + the scaffold's `DateField`/`TimeField`. Card payments: Stripe Payment Element — never your own card inputs.

## Server (Go — copy into `internal/`)

| Copy | What it gives you |
|---|---|
| `go/validate/` | `Phone`, `OptionalPhone`, `Place.Check`, `FullName`, `Email`, `MemorableDate`, `NewPassword` (NIST + breached-password refusal), `IBAN` + `BankHandler`; `FieldErrors.Write` → 400 `{error, fields}`; `Idempotent(ttl, next)` |
| `go/places/` | `/api/places/{autocomplete,details,reverse}` — Google Places (New) with a server-only key, session tokens, Essentials fields, OpenStreetMap fallback; `places.FromEnv(os.Getenv)` |
| `go/guard/` | `NewLimiter` (per-IP, 429 + Retry-After), `DailyCap`, `TokenHandler` + `CheckHuman` (honeypot + timer), `SameOrigin` (CSRF) |

`go get github.com/nyaruka/phonenumbers`. The Google key, API restrictions and budget
alerts belong in your infrastructure code (Terraform or OpenTofu), with the key
synced into the app's secrets; the app reads `GOOGLE_MAPS_SERVER_KEY`,
`GOOGLE_MAPS_COUNTRIES` (e.g. `NG,DE`) and `GOOGLE_MAPS_DAILY_CAP`.

## The component gallery

One page draws every token and component in every state, so a contrast or a11y test can check them all at once. It lives at `/dev/components` and ships only to dev and test builds, never to prod:

```tsx
// main.tsx or App.tsx: Vite drops the import when the flag is unset, so prod never carries it.
const Components = import.meta.env.VITE_GALLERY === "1" ? lazy(() => import("./pages/dev/Components")) : null;
{Components && <Route path="/dev/components" element={<Components />} />}
```

Set `VITE_GALLERY: "1"` in the dev compose service and on the e2e build. Add `/dev/components` to the a11y spec's page list.

## Wiring

```tsx
const schema = z.object({ name: zFullName, phone: zPhone(), home: zPlace, website: z.string().optional(), formToken: z.string().optional() })
const form = useAppForm(schema, { name: '', phone: '' })
<AppForm form={form} submitLabel="Create account" onSubmit={(v, { idempotencyKey }) => api.signup(v, idempotencyKey)}>
  <Controller name="home" control={form.control} render={({ field, fieldState }) => (
    <AddressField id="home" value={field.value ?? null} onChange={field.onChange}
                  invalid={!!fieldState.error} countries={['NG', 'DE']} />)} />
  <HumanCheck />
</AppForm>
```

```go
places := places.FromEnv(os.Getenv)
mux.Handle("/api/places/", places.Routes())
mux.Handle("GET /api/form-token", guard.TokenHandler(secret))
mux.Handle("POST /api/signup", guard.SameOrigin(guard.NewLimiter(10, 5).Wrap(validate.Idempotent(24*time.Hour, signup))))
// in signup: guard.CheckHuman(...), then validate.* each field into FieldErrors; fe.Write(w, "Check the highlighted fields") on any error
```

## Threat model

- **Google key**: adversary = anyone who copies it to run up the bill. It never reaches the
  browser (server-only, API-restricted in Terraform); per-IP rate limit + `DailyCap` are the
  hard spend stop; budget alerts only warn.
- **What users type into address search**: leaves for Google (or the OpenStreetMap fallback,
  `photon.komoot.io`). Self-host Photon and set `Service.Photon` for anything sensitive.
- **Passwords**: only the first 5 hex chars of the SHA-1 go to Have I Been Pwned (k-anonymity);
  never stored in drafts. **Bots**: honeypot + signed timer + rate limit; **CSRF**: `SameOrigin`.
- **IBAN bank lookup** sends the IBAN to openiban.com — set `validate.OpenIBANBase = ""` to turn
  it off (the field then shows "✓ Valid IBAN" without the bank name).
