// PasswordField — copy to src/components/fields/.
// • Show/hide toggle; paste and password managers always allowed.
// • Caps Lock warning while typing.
// • mode="new": strength meter + concrete advice (zxcvbn), autocomplete
//   new-password so managers offer a generated one. Breached passwords are
//   refused by the SERVER (go/validate NewPassword → Have I Been Pwned k-anonymity).
// • mode="current": autocomplete current-password, no meter.
// Never put a password in a draft (useFormDraft exclude) or a URL.
import { ZxcvbnFactory } from '@zxcvbn-ts/core'
import * as common from '@zxcvbn-ts/language-common'
import * as en from '@zxcvbn-ts/language-en'
import { useMemo, useState } from 'react'

const zxcvbn = new ZxcvbnFactory({
  dictionary: { ...common.dictionary, ...en.dictionary },
  graphs: common.adjacencyGraphs,
  translations: en.translations,
})

const LABELS = ['Very weak', 'Weak', 'Okay', 'Strong', 'Very strong'] as const

export function PasswordField({
  id,
  value = '',
  onChange,
  onBlur,
  invalid,
  mode = 'new',
  userInputs = [],
}: {
  id: string
  value?: string
  onChange: (v: string) => void
  onBlur?: () => void
  invalid?: boolean
  mode?: 'new' | 'current'
  /** Name, email… — a password containing them is weaker. */
  userInputs?: string[]
}) {
  const [visible, setVisible] = useState(false)
  const [caps, setCaps] = useState(false)
  const strength = useMemo(
    () => (mode === 'new' && value ? zxcvbn.check(value, userInputs.filter(Boolean)) : null),
    [mode, value, userInputs],
  )
  const onKey = (e: React.KeyboardEvent) => setCaps(e.getModifierState?.('CapsLock') ?? false)

  return (
    <div className="grid gap-1">
      <div className="flex gap-2">
        <input
          id={id}
          type={visible ? 'text' : 'password'}
          autoComplete={mode === 'new' ? 'new-password' : 'current-password'}
          autoCapitalize="none"
          spellCheck={false}
          aria-invalid={invalid || undefined}
          aria-describedby={`${id}-meta`}
          className="h-11 w-full min-w-0 rounded-md border border-input bg-background px-3 text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKey}
          onKeyUp={onKey}
          onBlur={() => {
            setCaps(false)
            onBlur?.()
          }}
        />
        <button
          type="button"
          aria-pressed={visible}
          aria-controls={id}
          onClick={() => setVisible((v) => !v)}
          className="h-11 shrink-0 rounded-md border border-input px-3 text-sm md:h-9"
        >
          {visible ? 'Hide' : 'Show'}
        </button>
      </div>
      <div id={`${id}-meta`} className="grid gap-1 text-sm" aria-live="polite">
        {caps && <p className="font-medium">Caps Lock is on</p>}
        {strength && (
          <>
            <div className="flex gap-1" aria-hidden="true">
              {[0, 1, 2, 3].map((i) => (
                <span key={i} className={`h-1.5 flex-1 rounded ${i < strength.score ? 'bg-primary' : 'bg-muted'}`} />
              ))}
            </div>
            <p>
              {LABELS[strength.score]}
              {strength.feedback.warning ? ` — ${strength.feedback.warning}` : ''}
              {strength.score < 3 && strength.feedback.suggestions[0] ? `. ${strength.feedback.suggestions[0]}` : ''}
            </p>
          </>
        )}
      </div>
    </div>
  )
}
