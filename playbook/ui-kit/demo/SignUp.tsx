// Demo: a sign-up form built only from kit pieces — the shape every app's
// public form should take. Exercised by e2e/signup.spec.ts at 375 and 1280px.
import { isValidIBAN } from 'ibantools'
import { type ReactNode, useState } from 'react'
import { Controller } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { AddressField } from '../fields/AddressField'
import { EmailField } from '../fields/EmailField'
import { IbanField } from '../fields/IbanField'
import { MemorableDate } from '../fields/MemorableDate'
import { PasswordField } from '../fields/PasswordField'
import { PhoneField } from '../fields/PhoneField'
import { AppForm, useAppForm } from '../forms/AppForm'
import { HumanCheck } from '../forms/HumanCheck'
import { IDEMPOTENCY_HEADER } from '../lib/idempotency'
import { FieldErrors } from '../lib/serverErrors'
import { zEmail, zFullName, zMemorableDate, zNewPassword, zPhone, zPlace } from '../lib/validation'

const schema = z.object({
  name: zFullName,
  email: zEmail,
  password: zNewPassword,
  phone: zPhone(),
  dob: zMemorableDate({ minAge: 18, maxAge: 120 }),
  home: zPlace.nullable().refine((v) => v !== null, { message: 'Enter your home address' }),
  iban: z
    .string()
    .min(1, 'Enter your IBAN')
    .refine((v) => isValidIBAN(v), { message: 'That IBAN has a typo — check it against your bank card' }),
  website: z.string().optional(),
  formToken: z.string().optional(),
})

function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      {error && (
        <p id={`${id}-error`} className="text-sm font-medium text-destructive">
          {error}
        </p>
      )}
      {children}
    </div>
  )
}

export function SignUp() {
  const [done, setDone] = useState(false)
  const form = useAppForm(schema, { name: '', email: '', password: '', phone: '', dob: '', home: null, iban: '' })
  const err = (k: keyof z.input<typeof schema>) => form.formState.errors[k]?.message as string | undefined

  if (done)
    return (
      <main className="mx-auto grid min-h-dvh max-w-md content-center gap-4 p-4">
        <h1 className="text-2xl font-semibold">Account created</h1>
        <p>We sent a confirmation code to {form.getValues('email')}.</p>
        <a href="#verify" className="inline-flex h-11 items-center justify-center rounded-md bg-primary px-4 font-medium text-primary-foreground">
          Enter the code
        </a>
      </main>
    )

  return (
    <main className="mx-auto min-h-dvh max-w-md p-4 pb-24 md:py-12">
      <h1 className="mb-6 text-2xl font-semibold">Create your account</h1>
      <AppForm
        form={form}
        submitLabel="Create account"
        pendingLabel="Creating account…"
        onError={(message) => toast.error(message)}
        className="grid gap-5"
        onSubmit={async (values, { idempotencyKey }) => {
          const res = await fetch('/api/signup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', [IDEMPOTENCY_HEADER]: idempotencyKey },
            body: JSON.stringify(values),
          })
          if (res.status === 400) throw new FieldErrors(await res.json())
          if (!res.ok) throw new Error('Sign-up failed — check your connection and press Create account again')
          toast.success('Account created — check your email for the code')
          setDone(true)
        }}
      >
        <Field id="name" label="Full name" error={err('name')}>
          <input
            id="name"
            autoComplete="name"
            aria-invalid={!!err('name') || undefined}
            className="h-11 rounded-md border border-input bg-background px-3 text-base aria-[invalid=true]:border-destructive md:h-9 md:text-sm"
            {...form.register('name')}
          />
        </Field>
        <Controller
          name="email"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="email" label="Email" hint="We'll send a code to confirm it" error={fieldState.error?.message}>
              <EmailField id="email" value={field.value} onChange={field.onChange} onBlur={field.onBlur} invalid={!!fieldState.error} />
            </Field>
          )}
        />
        <Controller
          name="password"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="password" label="Password" hint="At least 8 characters — a phrase is easiest" error={fieldState.error?.message}>
              <PasswordField
                id="password"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                invalid={!!fieldState.error}
                userInputs={[form.watch('name'), form.watch('email')]}
              />
            </Field>
          )}
        />
        <Controller
          name="phone"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="phone" label="Mobile number" error={fieldState.error?.message}>
              <PhoneField
                id="phone"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                invalid={!!fieldState.error}
                pinned={['NG', 'DE']}
                defaultCountry="DE"
              />
            </Field>
          )}
        />
        <Controller
          name="dob"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="dob" label="Date of birth" error={fieldState.error?.message}>
              <MemorableDate id="dob" value={field.value} onChange={field.onChange} invalid={!!fieldState.error} />
            </Field>
          )}
        />
        <Controller
          name="home"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="home" label="Home address" error={fieldState.error?.message}>
              <AddressField id="home" value={field.value ?? null} onChange={field.onChange} invalid={!!fieldState.error} />
            </Field>
          )}
        />
        <Controller
          name="iban"
          control={form.control}
          render={({ field, fieldState }) => (
            <Field id="iban" label="IBAN for payouts" error={fieldState.error?.message}>
              <IbanField id="iban" value={field.value} onChange={field.onChange} onBlur={field.onBlur} invalid={!!fieldState.error} />
            </Field>
          )}
        />
        <HumanCheck />
      </AppForm>
    </main>
  )
}
