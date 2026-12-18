// SMS one-time codes fill themselves on phones (WebOTP). The SMS must end with
// "@your.domain #123456". Pair with shadcn InputOTP (autoComplete="one-time-code",
// which also covers iOS's suggestion bar). Returns a cancel function.
export function listenForSmsCode(onCode: (code: string) => void): () => void {
  const ac = new AbortController()
  const creds = navigator.credentials as unknown as {
    get?: (o: { otp: { transport: string[] }; signal: AbortSignal }) => Promise<{ code?: string } | null>
  }
  if (!('OTPCredential' in window) || !creds.get) return () => {}
  creds
    .get({ otp: { transport: ['sms'] }, signal: ac.signal })
    .then((c) => c?.code && onCode(c.code))
    .catch(() => {
      /* aborted or unsupported: the user types it */
    })
  return () => ac.abort()
}
