// Multi-step forms — copy to src/components/forms/.
// • useSteps: Next validates ONLY the current step's fields and can't advance
//   past a problem; Back never loses data (one form, many steps).
// • StepProgress: "Step 2 of 4 — Address", announced on change.
// • CheckAnswers: GOV.UK "Check your answers" — every answer with a Change
//   link that jumps straight to its step, then the real submit.
import type { FieldValues, Path, UseFormReturn } from 'react-hook-form'
import { useState } from 'react'

export interface Step<T extends FieldValues> {
  title: string
  fields: Path<T>[]
}

export function useSteps<T extends FieldValues, TOut>(form: UseFormReturn<T, unknown, TOut>, steps: Step<T>[]) {
  const [index, setIndex] = useState(0)
  const isReview = index === steps.length
  return {
    index,
    step: steps[index],
    isReview,
    total: steps.length,
    next: async () => {
      const ok = await form.trigger(steps[index].fields, { shouldFocus: true })
      if (ok) setIndex((i) => Math.min(i + 1, steps.length))
      return ok
    },
    back: () => setIndex((i) => Math.max(i - 1, 0)),
    goTo: (i: number) => setIndex(i),
  }
}

export function StepProgress({ index, total, title }: { index: number; total: number; title: string }) {
  return (
    <p className="text-sm text-muted-foreground" aria-live="polite">
      Step {Math.min(index + 1, total)} of {total}
      {title ? ` — ${title}` : ''}
    </p>
  )
}

export interface Answer {
  label: string
  value: string
  step: number
}

export function CheckAnswers({ answers, onChange, title = 'Check your answers' }: {
  answers: Answer[]
  onChange: (step: number) => void
  title?: string
}) {
  return (
    <section aria-labelledby="check-answers">
      <h2 id="check-answers" className="mb-3 text-lg font-semibold">
        {title}
      </h2>
      <dl className="divide-y rounded-md border">
        {answers.map((a) => (
          <div key={a.label} className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 p-3 md:grid-cols-[12rem_1fr_auto]">
            <dt className="font-medium">{a.label}</dt>
            <dd className="col-span-2 row-start-2 break-words text-muted-foreground md:col-span-1 md:row-start-auto">
              {a.value || 'Not provided'}
            </dd>
            <dd className="col-start-2 row-start-1 md:col-start-auto md:row-start-auto">
              <button type="button" className="min-h-11 underline md:min-h-0" onClick={() => onChange(a.step)}>
                Change <span className="sr-only">{a.label.toLowerCase()}</span>
              </button>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
