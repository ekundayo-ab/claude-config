// Package guard protects form endpoints without CAPTCHAs: per-client rate
// limits, a hidden honeypot field + a signed "how long did they take" token,
// and a same-origin check against cross-site form posts (CSRF). Copy to
// internal/guard/. Wire: mux.Handle("POST /api/signup", guard.SameOrigin(rl.Wrap(h))).
package guard

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"errors"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"
)

// ---------------------------------------------------------------- rate limit

// Limiter is a token bucket per client (IP). Rate = tokens per second, Burst =
// bucket size. Over the limit → 429 with Retry-After.
type Limiter struct {
	Rate  float64
	Burst float64
	mu    sync.Mutex
	b     map[string]*bucket
}

type bucket struct {
	tokens float64
	last   time.Time
}

func NewLimiter(perMinute, burst int) *Limiter {
	return &Limiter{Rate: float64(perMinute) / 60, Burst: float64(burst), b: map[string]*bucket{}}
}

// Allow reports whether client may proceed now.
func (l *Limiter) Allow(client string) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := time.Now()
	bk, ok := l.b[client]
	if !ok {
		bk = &bucket{tokens: l.Burst, last: now}
		l.b[client] = bk
	}
	bk.tokens = min(l.Burst, bk.tokens+now.Sub(bk.last).Seconds()*l.Rate)
	bk.last = now
	if bk.tokens < 1 {
		return false
	}
	bk.tokens--
	return true
}

// Wrap applies the limit per client IP.
func (l *Limiter) Wrap(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !l.Allow(ClientIP(r)) {
			w.Header().Set("Retry-After", "30")
			http.Error(w, "too many requests — wait 30 seconds and try again", http.StatusTooManyRequests)
			return
		}
		next.ServeHTTP(w, r)
	})
}

// ClientIP: the LAST X-Forwarded-For entry — the one our own edge proxy
// appended — else RemoteAddr. Never the first entry: the client writes that
// itself, so trusting it lets anyone dodge a rate limit with a fake IP per request.
func ClientIP(r *http.Request) string {
	if xf := r.Header.Get("X-Forwarded-For"); xf != "" {
		hops := strings.Split(xf, ",")
		return strings.TrimSpace(hops[len(hops)-1])
	}
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

// ---------------------------------------------------------------- daily cap

// DailyCap is a hard ceiling on calls per UTC day (e.g. paid Google requests):
// spend can never run away, whatever a budget alert says.
type DailyCap struct {
	Max   int
	mu    sync.Mutex
	day   string
	count int
}

// Take reports whether one more call fits under today's cap.
func (c *DailyCap) Take() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	d := time.Now().UTC().Format("2006-01-02")
	if d != c.day {
		c.day, c.count = d, 0
	}
	if c.Max > 0 && c.count >= c.Max {
		return false
	}
	c.count++
	return true
}

// ---------------------------------------------------------------- honeypot + timer

// FormToken is issued when the form renders (GET /api/form-token) and sent back
// on submit: an HMAC-signed timestamp. Humans take seconds; bots post instantly.
func FormToken(secret []byte, now time.Time) string {
	var b [8]byte
	binary.BigEndian.PutUint64(b[:], uint64(now.Unix()))
	mac := hmac.New(sha256.New, secret)
	mac.Write(b[:])
	return base64.RawURLEncoding.EncodeToString(append(b[:], mac.Sum(nil)...))
}

var (
	ErrBot     = errors.New("submission rejected")
	ErrTooFast = errors.New("that was too quick — please check the form and send it again")
	ErrExpired = errors.New("the form expired — reload the page and send it again")
)

// CheckHuman: honeypot must be empty, the token genuine, and the form open
// between minAge and maxAge. Return ErrBot silently as 400 (don't teach bots).
func CheckHuman(secret []byte, token, honeypot string, minAge, maxAge time.Duration, now time.Time) error {
	if strings.TrimSpace(honeypot) != "" {
		return ErrBot
	}
	raw, err := base64.RawURLEncoding.DecodeString(token)
	if err != nil || len(raw) != 8+sha256.Size {
		return ErrBot
	}
	mac := hmac.New(sha256.New, secret)
	mac.Write(raw[:8])
	if !hmac.Equal(mac.Sum(nil), raw[8:]) {
		return ErrBot
	}
	age := now.Sub(time.Unix(int64(binary.BigEndian.Uint64(raw[:8])), 0))
	switch {
	case age < minAge:
		return ErrTooFast
	case age > maxAge:
		return ErrExpired
	}
	return nil
}

// ---------------------------------------------------------------- same origin

// SameOrigin refuses state-changing requests sent from another site (CSRF),
// using the browser's Sec-Fetch-Site / Origin headers. GET/HEAD pass.
func SameOrigin(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodGet || r.Method == http.MethodHead || r.Method == http.MethodOptions {
			next.ServeHTTP(w, r)
			return
		}
		site := r.Header.Get("Sec-Fetch-Site")
		origin := r.Header.Get("Origin")
		ok := site == "same-origin" || site == "none" ||
			(site == "" && (origin == "" || strings.TrimPrefix(strings.TrimPrefix(origin, "https://"), "http://") == r.Host))
		if !ok {
			http.Error(w, "cross-site request refused — submit the form from this site", http.StatusForbidden)
			return
		}
		next.ServeHTTP(w, r)
	})
}

// TokenHandler serves GET /api/form-token → {"token": "..."} for HumanCheck.
func TokenHandler(secret []byte) http.HandlerFunc {
	return func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store") // a cached token would look instantly "too fast"
		_, _ = w.Write([]byte(`{"token":"` + FormToken(secret, time.Now()) + `"}`))
	}
}
