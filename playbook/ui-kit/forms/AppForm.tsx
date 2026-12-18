// AppForm — the one form wrapper. Copy to src/components/forms/.
//
// What every form gets for free:
// • Validation timing: first check when you leave a field, then live as you
//   fix it ("reward early, punish late") — mode onTouched.
// • Submit is never silently greyed out: pressing it with problems shows the
//   error summary (focused, announced, linked to each field). It only locks
//   while sending, with a spinner label.
// • Server errors land on their fields (throw FieldErrors from onSubmit).
// • One idempotency key per attempt, reused on retry, so nothing is created twice.
// • Ctrl/Cmd+Enter submits from anywhere in the form.
import { zodResolver } from '@hookform/resolvers/zod'
import { type ReactNode, useRef, useState } from 'react'
import {
  type DefaultValues,
  type FieldErrors as RHFFieldErrors,
  type FieldValues,
  FormProvider,
  type Resolver,
  type UseFormReturn,
  useForm,
} from 'react-hook-form'
import type { z } from 'zod'
import { newIdempotencyKey } from '../lib/idempotency'
import { applyServerErrors, FieldErrors } from '../lib/serverErrors'
import { ErrorSummary, type SummaryItem } from './ErrorSummary'

export function useAppForm<S extends z.ZodType<FieldValues, FieldValues>>(schema: S, defaultValues: DefaultValues<z.input<S>>) {
  return useForm<z.input<S>, unknown, z.output<S>>({
    // zod 4's input/output variance defeats zodResolver's inference through a
    // generic S; the cast restates exactly what zodResolver(schema) returns.
    resolver: zodResolver(schema) as unknown as Resolver<z.input<S>, unknown, z.output<S>>,
    mode: 'onTouched',
    reValidateMode: 'onChange',
    // Focus goes to the error summary (GOV.UK), not the first field — its links
    // take people to each field. RHF's own jump would steal it back.
    shouldFocusError: false,
    defaultValues,
  })
}

function flatten(errors: RHFFieldErrors, prefix = ''): SummaryItem[] {
  return Object.entries(errors).flatMap(([k, v]) => {
    if (!v) return []
    const field = prefix ? `${prefix}.${k}` : k
    if (typeof v === 'object' && 'message' in v && typeof v.message === 'string') {
      return [{ field, message: v.message }]
    }
    return typeof v === 'object' ? flatten(v as RHFFieldErrors, field) : []
  })
}

export function AppForm<TIn extends FieldValues, TOut>({
  form,
  onSubmit,
  children,
  submitLabel,
  pendingLabel = 'Sending…',
  onError,
  className,
}: {
  form: UseFormReturn<TIn, unknown, TOut>
  /** Throw FieldErrors(body) for a server 400; anything else becomes the summary title. */
  onSubmit: (values: TOut, ctx: { idempotencyKey: string }) => Promise<void> | void
  children: ReactNode
  submitLabel: string
  pendingLabel?: string
  onError?: (message: string) => void
  className?: string
}) {
  const summaryRef = useRef<HTMLDivElement>(null)
  const [summary, setSummary] = useState<SummaryItem[]>([])
  const [summaryTitle, setSummaryTitle] = useState<string | undefined>()
  const keyRef = useRef(newIdempotencyKey())
  const { isSubmitting } = form.formState

  const showSummary = (items: SummaryItem[], title?: string) => {
    setSummary(items)
    setSummaryTitle(title)
    requestAnimationFrame(() => summaryRef.current?.focus())
  }

  const submit = form.handleSubmit(
    async (values) => {
      setSummary([])
      try {
        await onSubmit(values, { idempotencyKey: keyRef.current })
        keyRef.current = newIdempotencyKey() // next submission is a new thing
      } catch (e) {
        if (e instanceof FieldErrors) {
          const general = applyServerErrors(form, e.body)
          const items = Object.entries(e.body.fields ?? {}).map(([field, message]) => ({ field, message }))
          showSummary(items, general ?? undefined)
          return
        }
        const message = (e as Error)?.message || 'Something went wrong — try again'
        onError?.(message)
        showSummary([], undefined)
        setSummaryTitle(message)
      }
    },
    (errors) => showSummary(flatten(errors)),
  )

  return (
    <FormProvider {...form}>
      <form
        noValidate
        className={className}
        onSubmit={submit}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
            e.preventDefault()
            void submit()
          }
        }}
      >
        <div className="mb-4 empty:hidden">
          {(summary.length > 0 || summaryTitle) && (
            <ErrorSummary ref={summaryRef} items={summary} title={summaryTitle} />
          )}
        </div>
        {children}
        <button
          type="submit"
          aria-disabled={isSubmitting || undefined}
          disabled={isSubmitting}
          className="mt-6 inline-flex min-h-11 w-full items-center justify-center rounded-md bg-primary px-5 font-medium text-primary-foreground disabled:opacity-70 md:w-auto"
        >
          {isSubmitting ? pendingLabel : submitLabel}
        </button>
      </form>
    </FormProvider>
  )
}
