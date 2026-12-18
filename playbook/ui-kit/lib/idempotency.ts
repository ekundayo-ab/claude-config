// One key per submit ATTEMPT, reused on retry until it succeeds, so a double
// tap or a retry after a timeout can never create the thing twice. The server
// half is go/idempotency.go (send it as the Idempotency-Key header).
export const IDEMPOTENCY_HEADER = 'Idempotency-Key'

export function newIdempotencyKey(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
}
