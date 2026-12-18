// EmailField — right keyboard, autofill, typo rescue. Copy to src/components/fields/.
// • "ada@gmial.com" → "Did you mean ada@gmail.com?" (one tap fixes it).
// • signIn: autocomplete="username webauthn" so saved passkeys offer themselves.
// • No "confirm email" field, ever — confirm by sending a code instead.
import { useMemo } from 'react'

const DOMAINS = [
  'gmail.com', 'googlemail.com', 'yahoo.com', 'yahoo.de', 'outlook.com', 'outlook.de', 'hotmail.com', 'hotmail.de',
  'live.com', 'icloud.com', 'me.com', 'aol.com', 'proton.me', 'protonmail.com', 'gmx.de', 'gmx.net', 'web.de',
  't-online.de', 'freenet.de', 'posteo.de', 'mailbox.org',
]

function distance(a: string, b: string): number {
  const dp = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)])
  for (let j = 1; j <= b.length; j++) dp[0][j] = j
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
  return dp[a.length][b.length]
}

/** A likely-intended address for a mistyped popular domain, else null. */
export function suggestEmail(email: string): string | null {
  const at = email.lastIndexOf('@')
  if (at < 1) return null
  const domain = email.slice(at + 1).toLowerCase()
  if (!domain.includes('.') || DOMAINS.includes(domain)) return null
  let best: [string, number] | null = null
  for (const d of DOMAINS) {
    const n = distance(domain, d)
    if (n <= 2 && (!best || n < best[1])) best = [d, n]
  }
  return best ? `${email.slice(0, at)}@${best[0]}` : null
}

export function EmailField({
  id,
  value = '',
  onChange,
  onBlur,
  invalid,
  signIn = false,
}: {
  id: string
  value?: string
  onChange: (v: string) => void
  onBlur?: () => void
  invalid?: boolean
  signIn?: boolean
}) {
  const fix = useMemo(() => suggestEmail(value.trim()), [value])
  return (
    <div className="grid gap-1">
      <input
        id={id}
        type="email"
        inputMode="email"
        autoComplete={signIn ? 'username webauthn' : 'email'}
        autoCapitalize="none"
        spellCheck={false}
        aria-invalid={invalid || undefined}
        className="h-11 w-full rounded-md border border-input bg-background px-3 text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => {
          onChange(value.trim())
          onBlur?.()
        }}
      />
      {fix && (
        <p className="text-sm" role="status">
          Did you mean{' '}
          <button type="button" className="min-h-11 font-medium underline md:min-h-0" onClick={() => onChange(fix)}>
            {fix}
          </button>
          ?
        </p>
      )}
    </div>
  )
}
