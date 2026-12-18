// Offline submit queue — a submit made without a connection is kept and sent
// when the network returns (with its idempotency key, so a resend is safe).
// Copy to src/lib/. Use for writes that can wait (feedback, drafts, logs) —
// not for payments or anything the user must see confirmed right now.
export interface Queued {
  url: string
  body: unknown
  idempotencyKey: string
  at: number
}

const KEY = 'offline-queue'
const read = (): Queued[] => {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '[]') as Queued[]
  } catch {
    return []
  }
}
const write = (q: Queued[]) => localStorage.setItem(KEY, JSON.stringify(q))

/** POST now if online; otherwise queue it. Returns 'sent' | 'queued'. */
export async function submitOrQueue(url: string, body: unknown, idempotencyKey: string): Promise<'sent' | 'queued'> {
  if (navigator.onLine) {
    try {
      const res = await send({ url, body, idempotencyKey, at: Date.now() })
      if (res.ok) return 'sent'
      if (res.status < 500) throw new Error(`HTTP ${res.status}`) // a real refusal, not a network problem
    } catch (e) {
      if (!(e instanceof TypeError)) throw e // TypeError = network down mid-request → queue
    }
  }
  write([...read(), { url, body, idempotencyKey, at: Date.now() }])
  return 'queued'
}

function send(q: Queued) {
  return fetch(q.url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': q.idempotencyKey },
    body: JSON.stringify(q.body),
  })
}

/** Send everything queued; keeps what still fails. Returns how many went out. */
export async function flushQueue(): Promise<number> {
  const left: Queued[] = []
  let sent = 0
  for (const q of read()) {
    try {
      const res = await send(q)
      if (res.ok || res.status < 500) sent++ // delivered (or refused for good: drop it)
      else left.push(q)
    } catch {
      left.push(q)
    }
  }
  write(left)
  return sent
}

/** Flush whenever the browser comes back online. Returns an unsubscribe. */
export function autoFlush(onSent?: (n: number) => void): () => void {
  const go = () => void flushQueue().then((n) => n && onSent?.(n))
  window.addEventListener('online', go)
  if (navigator.onLine) go()
  return () => window.removeEventListener('online', go)
}

export const queuedCount = () => read().length
