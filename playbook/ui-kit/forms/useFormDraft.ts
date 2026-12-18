// useFormDraft — nothing typed is ever lost. Copy to src/components/forms/.
//
// • Saves the form's values to localStorage as you type (debounced) and
//   restores them on the next visit, after a refresh, or after a crash.
// • status drives a quiet "Saved" indicator; clear() after a successful submit.
// • Warns before leaving the page while there are unsaved changes.
// Never use it for passwords, card data or one-time codes (exclude them).
import { useEffect, useRef, useState } from 'react'
import type { FieldValues, Path, PathValue, UseFormReturn } from 'react-hook-form'

export type DraftStatus = 'idle' | 'saving' | 'saved' | 'restored'

export function useFormDraft<T extends FieldValues>(
  form: UseFormReturn<T>,
  key: string,
  { exclude = [], delay = 600 }: { exclude?: string[]; delay?: number } = {},
) {
  const storageKey = `draft:${key}`
  const [status, setStatus] = useState<DraftStatus>('idle')
  const restored = useRef(false)
  // A new array each render must not restart the effects (it cancelled every save).
  const excludeRef = useRef(exclude)
  excludeRef.current = exclude

  // Restore once.
  useEffect(() => {
    if (restored.current) return
    restored.current = true
    try {
      const raw = localStorage.getItem(storageKey)
      if (!raw) return
      const saved = JSON.parse(raw) as Record<string, unknown>
      for (const [k, v] of Object.entries(saved)) {
        if (!excludeRef.current.includes(k)) form.setValue(k as Path<T>, v as PathValue<T, Path<T>>, { shouldDirty: true })
      }
      setStatus('restored')
    } catch {
      /* corrupt or private mode: start fresh */
    }
  }, [form, storageKey])

  // Save as they type.
  useEffect(() => {
    let t: ReturnType<typeof setTimeout> | undefined
    const sub = form.watch((values) => {
      setStatus('saving')
      clearTimeout(t)
      t = setTimeout(() => {
        try {
          const copy = { ...values } as Record<string, unknown>
          for (const k of excludeRef.current) delete copy[k]
          localStorage.setItem(storageKey, JSON.stringify(copy))
          setStatus('saved')
        } catch {
          setStatus('idle')
        }
      }, delay)
    })
    return () => {
      clearTimeout(t)
      sub.unsubscribe()
    }
  }, [form, storageKey, delay])

  // Warn before leaving with unsaved changes.
  const dirty = form.formState.isDirty
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  return {
    status,
    clear: () => {
      localStorage.removeItem(storageKey)
      setStatus('idle')
    },
  }
}
