// The server is the gatekeeper; when it says no, the message belongs on the
// field it's about. Contract (go/formerr.go writes it):
//   HTTP 400  {"error": "Check the highlighted fields", "fields": {"phone": "…"}}
import type { FieldValues, Path, UseFormReturn } from 'react-hook-form'

export interface FieldErrorBody {
  error?: string
  fields?: Record<string, string>
}

/** Put each server field error on its field. Returns the general message (or
 *  null) for a toast / the error summary. */
export function applyServerErrors<T extends FieldValues, TOut>(
  form: UseFormReturn<T, unknown, TOut>,
  body: FieldErrorBody,
): string | null {
  const fields = Object.entries(body.fields ?? {})
  for (const [i, [name, message]] of fields.entries()) {
    form.setError(name as Path<T>, { type: 'server', message }, { shouldFocus: i === 0 })
  }
  return body.error ?? (fields.length ? null : 'Something went wrong — try again')
}

/** Thrown by a submit handler to hand the server's field errors to AppForm. */
export class FieldErrors extends Error {
  readonly body: FieldErrorBody
  constructor(body: FieldErrorBody) {
    super(body.error ?? 'validation failed')
    this.body = body
  }
}
