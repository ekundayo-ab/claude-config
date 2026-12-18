---
triggers:
  - '\b(form|forms|input|field|fields|textbox|text field)\b'
  - '\b(validat|invalid|required field|error message)\b'
  - '\b(submit|submission|sign ?up|sign ?in|log ?in|login|register|registration)\b'
  - '\b(checkout|wizard|stepper|multi-?step|onboarding|data entry)\b'
  - '\b(picker|dropdown|combobox|autocomplete|otp|passkey|honeypot|captcha|iban|sepa)\b'
  - '\b(date|time|datetime|calendar|booking|appointment|pickup|drop-?off|birthday|dob|phone|address|upload|password|currency|price|amount|quantity|card|payment|email|country)\b.{0,30}\b(field|input|picker|form|box|select|entry|step)s?\b'
  - '\b(enter|type|pick|choose|select)s? (a|the|their|your) (date|time|phone|address|email|password|amount|country|card)\b'
---
[rule:forms-bulletproof] Forms are make-or-break — build them bulletproof every time, no exceptions, and never reinvent what the stack already solves.

LIBRARY (locked, not reinvention): react-hook-form + zod + @hookform/resolvers + shadcn `<Form>`. Use the scaffold's `<AppForm>`/`useZodForm` primitive — never hand-roll a `<form>` + useState, never add formik/final-form. Selects/dialogs/comboboxes IN forms = shadcn (Radix), never native `<select>` or a custom overlay (they ship focus-trap + aria-modal + Escape/restore-focus you'd otherwise get wrong).

VALIDATE BOTH SIDES, ALWAYS: client zod (instant inline feedback) AND server (the real gatekeeper — never trust the client). Same rules, derived from the one OpenAPI contract; on a Go backend the handler must reject bad input with 400 before using it.

BAKED-IN UX (the shadcn `<Form>` + `<AppForm>` give most of this — don't drop it):
- Submit is NEVER disabled for being invalid (people can't learn what's wrong from a dead button) — on submit, an error summary at the top links to each field and focus moves there. Disabled ONLY while sending, with a pending state; one idempotency key per attempt so a double-submit or retry can't create two (AppForm does all of this).
- Validate on leaving a field, re-validate as they fix it — never shout while they're still typing (`mode: onTouched`).
- Per-field inline errors wired for a11y (label assoc, aria-invalid, aria-describedby — shadcn Form does this). Messages say how to fix it ("Enter a date of birth in the past"), in the user's language (`setupFormLocale`).
- Server rejections land ON the field (`{error, fields}` → `applyServerErrors`), not only in a toast.
- Mutation failure → toast (sonner); success → toast or inline confirmation. Loading + empty + error states are designed.
- Multi-step: `useSteps` — "Step 2 of 4", Next validates only that step, Back keeps everything, a `CheckAnswers` page with Change links before the real submit. Destructive actions confirm via a shadcn Dialog. Optimistic updates only where safe to roll back.

ERGONOMICS: fewest fields, sensible defaults pre-filled, sane input types/inputmode, auto-advance on single-choice where it saves a tap. The look comes from the `ui-mocks` skill.

[rule:input-widgets] EVERY field gets the best-in-class widget for its DATA TYPE — decided before writing it, never a plain text box by default. A date typed into a text input is a bug, not a style choice. Look up each field here:

| Data | Widget (adopt, don't build) | Must-haves |
|---|---|---|
| Date | shadcn `Calendar` (react-day-picker) in `Popover`, trigger shows the formatted date | Typeable too; quick presets (Today / Tomorrow / next Mon); disable impossible dates (past pickups, end<start); locale format via date-fns; week starts Monday for de |
| Date range | `Calendar mode="range"`, 2 months on desktop, 1 on mobile | Presets (next 7 days, this weekend); one control, not two unrelated fields |
| Time | Time-slot `Combobox` (cmdk) in 15-min steps, typeable ("14", "2pm" → 14:00) | 24h for de; only bookable slots shown; default = next sensible slot |
| Date + time | Date picker + time slot side by side → ONE value | Store UTC ISO, show local; show the timezone when users can be in different ones; display "Tomorrow, 14:00" |
| Date of birth / dates people KNOW (passport, marriage) | **Kit `MemorableDate`**: day / month / year boxes, `bday-*` autofill — NEVER a calendar | Specific errors (`zMemorableDate`: "must include a month", "must be a real date", min age) ↔ Go `MemorableDate` |
| Duration / quantity | Stepper (−/+) or chips for common values | min/max enforced, `inputMode="numeric"` |
| Free-typed number / measure | **Kit `NumberField`** — `type="text"` + inputMode, never `type="number"` (scroll-wheel edits, accepts "e") | Parses the locale's way ("1.234,5" de / "1,234.5" en), formats on blur, unit inside the box |
| Money | Currency input, `Intl.NumberFormat` on blur | `inputMode="decimal"`, `,` decimal for de; integer cents in the API |
| Card payment | **Stripe Payment Element** (or Checkout) — never your own card number/CVC inputs | Card data never touches your page or server (PCI SAQ-A); wallets, SEPA, 3-D Secure free; amounts in integer cents |
| IBAN | **Kit `IbanField`** | Any pasted shape → groups of four; checksum before submit; bank name shown (go `BankHandler`); masked when shown back; Go `IBAN()` mod-97 |
| Phone | **Kit `PhoneField`** (libphonenumber): searchable country picker, your countries pinned | E.164 stored; **validated in the browser (`zPhone()`) AND on the server (`validate.Phone()`)** — formatting alone is not validation |
| Address / place / area | **Kit `AddressField`** → your server's `/api/places` (**go `places`**: Google Places with a server-only key, session tokens, Essentials fields, per-visitor limit + hard daily cap, OpenStreetMap fallback). `kind="address"` or `kind="area"` | Nobody types an address: browser autofill tokens, search, "Use my location", flat/floor line, and a manual-entry escape hatch; structured `Place` (`zPlace` ↔ `Place.Check()`). Key + billing guard in your infrastructure code (Terraform or OpenTofu) |
| Country | **Kit `CountryField`** — searchable in the user's language, your countries pinned | ISO alpha-2 stored |
| Choice ≤5 | `RadioGroup` / `ToggleGroup` (segmented), all options visible | Pre-selected default; auto-advance where it saves a tap |
| Choice 6–15 | shadcn `Select` | — |
| Choice >15 / searchable / multi | `Combobox` (cmdk), chips for multi | Type-to-filter, recent/frequent first |
| Yes/no | `Switch` (applies instantly) / `Checkbox` (part of a submit) | Never a yes/no dropdown |
| File / photo | **Kit `FileDrop`** (react-dropzone) + paste + camera on mobile | Specific type/size errors before upload; photos compressed in the browser; previews + Remove; tus for huge files |
| One-time code | shadcn `InputOTP` | `autoComplete="one-time-code"`, SMS auto-fill (`listenForSmsCode`, WebOTP), auto-submits when full |
| Name | ONE "Full name" field (`zFullName`, any script) + optional "What should we call you?" | Split given/family only when a legal form needs it — then `given-name`/`family-name` autofill |
| Password | **Kit `PasswordField`** | Show/hide (no confirm field), Caps Lock warning, strength meter + advice; NIST rules only (8–128, no "1 symbol"); server refuses breached passwords (go `NewPassword` → HIBP k-anonymity) |
| Email | **Kit `EmailField`** | Typo rescue (gmial.com → gmail.com), no "confirm email" — confirm with a code; `zEmail` ↔ go `Email` |
| Long text | Auto-growing `Textarea` | Counter only when near a limit |

SIGN-IN: offer passkeys (WebAuthn) first — the email box carries `autocomplete="username webauthn"` (EmailField `signIn`) so saved passkeys appear; email-first, then password or a code; never "username OR email" ambiguity; error never says which half was wrong.

ABUSE, every public form (no CAPTCHA): `HumanCheck` (hidden honeypot + signed timer) ↔ go `guard.CheckHuman`; `guard.SameOrigin` (CSRF) + per-IP `guard.NewLimiter` on the POST; `guard.DailyCap` on anything that costs money.

FORM-LEVEL, every form: `autoComplete` on every field; first field focused; Enter submits (Cmd+Enter in textareas); on a failed submit, focus jumps to the first invalid field; labels above fields, never placeholder-as-label; mark the rare OPTIONAL field, not every required one; inputs ≥16px on mobile (no iOS zoom); sticky primary action on mobile; long forms autosave a draft (`useFormDraft`, never the password/card) and warn before leaving with unsaved changes; writes that can wait queue offline (`submitOrQueue`).

**Copy, don't rebuild:** `~/.claude/playbook/ui-kit/` (README = the index) — `forms/` AppForm, ErrorSummary, Steps, HumanCheck, useFormDraft; `fields/` Phone, Address, Country, Email, Password, MemorableDate, Iban, Number, FileDrop; `lib/` validation (zod), serverErrors, idempotency, offlineQueue, webotp, i18n; `go/` validate (phone, place, name, email, DOB, password+HIBP, IBAN), places (Google proxy), guard (rate limit, cap, honeypot, CSRF). Each has tests — copy the test too.

Not in the table → find the mature OSS widget (shadcn registry, Radix, react-aria) before touching `<Input>`. Enforced on every repo by the `ux_baseline.py` commit check — one rule source: `~/.claude/lint-checks-library/stack-conformance/ux_baseline.py`.
