// FileDrop — upload like it's 2026. Copy to src/components/fields/.
// • Drag-and-drop, click to browse, PASTE (Ctrl/Cmd+V a screenshot), and the
//   camera on phones (capture). Keyboard reachable.
// • Type + size checked BEFORE upload, with a specific message.
// • Photos compressed in the browser first (browser-image-compression) — a
//   12 MB phone photo becomes ~1 MB, uploads fast on mobile data.
// • Previews with a remove button. For very large files use tus-js-client
//   (resumable) for the actual upload; this field hands you File objects.
import imageCompression from 'browser-image-compression'
import { useCallback, useEffect, useState } from 'react'
import { type FileRejection, useDropzone } from 'react-dropzone'

export interface FileDropProps {
  id: string
  files: File[]
  onChange: (files: File[]) => void
  accept?: Record<string, string[]>
  maxFiles?: number
  maxSizeMB?: number
  /** Shrink images above this size before handing them over (0 = never). */
  compressAboveMB?: number
  camera?: boolean
  label?: string
}

const human = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.ceil(b / 1e3)} KB`)

export function FileDrop({
  id,
  files,
  onChange,
  accept = { 'image/*': [], 'application/pdf': [] },
  maxFiles = 5,
  maxSizeMB = 20,
  compressAboveMB = 1,
  camera = true,
  label = 'Drop files here, paste, or choose',
}: FileDropProps) {
  const [errors, setErrors] = useState<string[]>([])
  const [busy, setBusy] = useState(false)

  const add = useCallback(
    async (incoming: File[]) => {
      setBusy(true)
      const prepared = await Promise.all(
        incoming.map(async (f) =>
          compressAboveMB > 0 && f.type.startsWith('image/') && f.size > compressAboveMB * 1e6
            ? imageCompression(f, { maxSizeMB: compressAboveMB, maxWidthOrHeight: 2560, useWebWorker: true }).catch(() => f)
            : f,
        ),
      )
      setBusy(false)
      onChange([...files, ...prepared].slice(0, maxFiles))
    },
    [files, onChange, maxFiles, compressAboveMB],
  )

  const onDrop = useCallback(
    (ok: File[], rejected: FileRejection[]) => {
      setErrors(
        rejected.map(({ file, errors: es }) =>
          es[0]?.code === 'file-too-large'
            ? `${file.name} is ${human(file.size)} — the limit is ${maxSizeMB} MB`
            : es[0]?.code === 'file-invalid-type'
              ? `${file.name} isn't a supported type`
              : es[0]?.code === 'too-many-files'
                ? `You can add up to ${maxFiles} files`
                : `${file.name}: ${es[0]?.message ?? 'not accepted'}`,
        ),
      )
      if (ok.length) void add(ok)
    },
    [add, maxFiles, maxSizeMB],
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept,
    maxFiles: maxFiles - files.length,
    maxSize: maxSizeMB * 1e6,
  })

  // Paste anywhere on the page while the field is mounted.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const pasted = [...(e.clipboardData?.files ?? [])]
      if (pasted.length) {
        e.preventDefault()
        void add(pasted)
      }
    }
    window.addEventListener('paste', onPaste)
    return () => window.removeEventListener('paste', onPaste)
  }, [add])

  return (
    <div className="grid gap-2">
      <div
        {...getRootProps({
          className: `flex min-h-32 cursor-pointer flex-col items-center justify-center gap-1 rounded-md border-2 border-dashed p-4 text-center outline-none focus-visible:ring-2 focus-visible:ring-ring ${isDragActive ? 'border-primary bg-accent' : 'border-input'}`,
        })}
      >
        <input id={id} {...getInputProps()} {...(camera ? { capture: 'environment' as const } : {})} />
        <span className="font-medium">{busy ? 'Preparing…' : isDragActive ? 'Drop to add' : label}</span>
        <span className="text-sm text-muted-foreground">
          Up to {maxFiles} files, {maxSizeMB} MB each
        </span>
      </div>
      {errors.length > 0 && (
        <ul className="text-sm text-destructive" role="alert">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      {files.length > 0 && (
        <ul className="grid gap-2">
          {files.map((f, i) => (
            <li key={`${f.name}-${f.size}-${f.lastModified}`} className="flex items-center gap-3 rounded-md border p-2">
              {f.type.startsWith('image/') ? (
                <img
                  src={URL.createObjectURL(f)}
                  alt=""
                  width={48}
                  height={48}
                  loading="lazy"
                  className="aspect-square size-12 rounded object-cover"
                />
              ) : (
                <span className="flex size-12 items-center justify-center rounded bg-muted text-xs">PDF</span>
              )}
              <span className="min-w-0 grow truncate text-sm">
                {f.name} <span className="text-muted-foreground">· {human(f.size)}</span>
              </span>
              <button
                type="button"
                className="min-h-11 px-2 text-sm underline md:min-h-0"
                onClick={() => onChange(files.filter((_, j) => j !== i))}
              >
                Remove <span className="sr-only">{f.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
