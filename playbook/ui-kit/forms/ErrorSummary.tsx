// GOV.UK-style error summary: on a failed submit, a list at the top that takes
// focus, is announced, and links each problem to its field.
import { forwardRef } from 'react'

export interface SummaryItem {
  field: string
  message: string
}

export const ErrorSummary = forwardRef<HTMLDivElement, { items: SummaryItem[]; title?: string }>(
  function ErrorSummary({ items, title }, ref) {
    // a failure with no field to point at (network, server) still shows its message
    if (!items.length && !title) return null
    return (
      <div
        ref={ref}
        role="alert"
        tabIndex={-1}
        aria-labelledby="error-summary-title"
        className="rounded-md border-2 border-destructive p-4 outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <h2 id="error-summary-title" className="mb-2 font-semibold">
          {title ?? 'There is a problem'}
        </h2>
        <ul className="space-y-1">
          {items.map((it) => (
            <li key={it.field}>
              <a
                href={`#${it.field}`}
                className="text-destructive underline underline-offset-2"
                onClick={(e) => {
                  e.preventDefault()
                  const el = document.getElementById(it.field)
                  el?.focus()
                  el?.scrollIntoView({ block: 'center' })
                }}
              >
                {it.message}
              </a>
            </li>
          ))}
        </ul>
      </div>
    )
  },
)
