// Validation messages in the user's language. Call once at app start:
//   setupFormLocale(navigator.language)   // "de-DE" → German messages
import { z } from 'zod'

const LOCALES = { de: z.locales.de, en: z.locales.en, fr: z.locales.fr } as const

export function setupFormLocale(lang: string): keyof typeof LOCALES {
  const key = (lang.slice(0, 2).toLowerCase() as keyof typeof LOCALES) in LOCALES
    ? (lang.slice(0, 2).toLowerCase() as keyof typeof LOCALES)
    : 'en'
  z.config(LOCALES[key]())
  return key
}
