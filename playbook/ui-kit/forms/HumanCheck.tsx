// HumanCheck — spam protection without a CAPTCHA. Put it inside any public
// form (sign-up, contact). Copy to src/components/forms/.
// • A honeypot field real people never see or reach (off-screen, not
//   display:none, not focusable, no autofill) — bots fill it.
// • A signed timestamp from the server (go/guard TokenHandler): bots post in
//   milliseconds, people take seconds. The server checks both (CheckHuman).
// Send as `website` (honeypot) and `formToken` with the submit.
import { useEffect } from 'react'
import { useFormContext } from 'react-hook-form'

export function HumanCheck({ endpoint = '/api/form-token' }: { endpoint?: string }) {
  const { register, setValue } = useFormContext()
  useEffect(() => {
    let live = true
    fetch(endpoint, { cache: 'no-store' })
      .then((r) => r.json() as Promise<{ token: string }>)
      .then((b) => live && setValue('formToken', b.token))
      .catch(() => {
        /* server will answer "form expired — reload" if it really is missing */
      })
    return () => {
      live = false
    }
  }, [endpoint, setValue])
  return (
    <div aria-hidden="true" className="absolute -left-[10000px] top-auto h-px w-px overflow-hidden">
      <label>
        Leave this empty
        <input type="text" tabIndex={-1} autoComplete="off" {...register('website')} />
      </label>
      <input type="hidden" {...register('formToken')} />
    </div>
  )
}
