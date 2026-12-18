package validate

import (
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestFieldErrorsWrite(t *testing.T) {
	f := FieldErrors{}
	f.Add("phone", errors.New("bad phone"))
	f.Add("name", nil)
	rec := httptest.NewRecorder()
	if !f.Write(rec, "") {
		t.Fatal("should write")
	}
	if rec.Code != 400 || !strings.Contains(rec.Body.String(), `"phone":"bad phone"`) || strings.Contains(rec.Body.String(), "name") {
		t.Errorf("got %d %s", rec.Code, rec.Body.String())
	}
	if (FieldErrors{}).Write(httptest.NewRecorder(), "") {
		t.Error("no errors must not write")
	}
}

func TestIdempotentReplays(t *testing.T) {
	var created atomic.Int32
	h := Idempotent(time.Minute, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		n := created.Add(1)
		w.WriteHeader(201)
		_, _ = w.Write([]byte{byte('0' + n)})
	}))
	do := func(key string) *httptest.ResponseRecorder {
		r := httptest.NewRequest("POST", "/api/orders", nil)
		r.Header.Set("Idempotency-Key", key)
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, r)
		return rec
	}
	a, b := do("k1"), do("k1")
	if created.Load() != 1 || b.Code != 201 || b.Body.String() != a.Body.String() || b.Header().Get("Idempotent-Replayed") != "true" {
		t.Errorf("double submit created %d, replay %d %q", created.Load(), b.Code, b.Body.String())
	}
	do("k2")
	if created.Load() != 2 {
		t.Error("a new key must run again")
	}
}
