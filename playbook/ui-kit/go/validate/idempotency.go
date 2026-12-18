package validate

import (
	"bytes"
	"net/http"
	"sync"
	"time"
)

// Idempotent replays the first response for a repeated Idempotency-Key, so a
// double tap or a retry after a timeout never creates the thing twice. Wrap
// every create/charge/send handler. A repeat that arrives while the first is
// still running gets 409 "already processing". In-memory, per process; use a
// shared store (Postgres/Redis) behind several replicas.
func Idempotent(ttl time.Duration, next http.Handler) http.Handler {
	type entry struct {
		done   bool
		status int
		header http.Header
		body   []byte
		at     time.Time
	}
	var mu sync.Mutex
	seen := map[string]*entry{}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		key := r.Header.Get("Idempotency-Key")
		if key == "" || r.Method == http.MethodGet {
			next.ServeHTTP(w, r)
			return
		}
		key = r.Method + " " + r.URL.Path + " " + key
		mu.Lock()
		for k, e := range seen { // lazy expiry
			if time.Since(e.at) > ttl {
				delete(seen, k)
			}
		}
		if e, ok := seen[key]; ok {
			mu.Unlock()
			if !e.done {
				http.Error(w, "this request is already being processed", http.StatusConflict)
				return
			}
			for k, v := range e.header {
				w.Header()[k] = v
			}
			w.Header().Set("Idempotent-Replayed", "true")
			w.WriteHeader(e.status)
			_, _ = w.Write(e.body)
			return
		}
		e := &entry{at: time.Now()}
		seen[key] = e
		mu.Unlock()

		rec := &recorder{ResponseWriter: w, status: http.StatusOK}
		next.ServeHTTP(rec, r)
		mu.Lock()
		if rec.status >= 500 { // a failure may be retried for real
			delete(seen, key)
		} else {
			e.done, e.status, e.header, e.body = true, rec.status, w.Header().Clone(), rec.buf.Bytes()
		}
		mu.Unlock()
	})
}

type recorder struct {
	http.ResponseWriter
	status int
	buf    bytes.Buffer
}

func (r *recorder) WriteHeader(s int) { r.status = s; r.ResponseWriter.WriteHeader(s) }
func (r *recorder) Write(b []byte) (int, error) {
	r.buf.Write(b)
	return r.ResponseWriter.Write(b)
}
