package guard

import (
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestLimiter(t *testing.T) {
	l := NewLimiter(60, 2)
	// each call uses up a token: two pass, the third is refused
	if got := []bool{l.Allow("a"), l.Allow("a"), l.Allow("a")}; !got[0] || !got[1] || got[2] {
		t.Errorf("burst of 2 then refuse, got %v", got)
	}
	if !l.Allow("b") {
		t.Error("limits are per client")
	}
	rec := httptest.NewRecorder()
	h := NewLimiter(1, 1).Wrap(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {}))
	r := httptest.NewRequest("POST", "/", nil)
	h.ServeHTTP(httptest.NewRecorder(), r)
	h.ServeHTTP(rec, r)
	if rec.Code != 429 || rec.Header().Get("Retry-After") == "" {
		t.Errorf("want 429 + Retry-After, got %d", rec.Code)
	}
}

func TestDailyCap(t *testing.T) {
	c := &DailyCap{Max: 2}
	if got := []bool{c.Take(), c.Take(), c.Take()}; !got[0] || !got[1] || got[2] {
		t.Errorf("cap of 2 per day, got %v", got)
	}
}

func TestCheckHuman(t *testing.T) {
	s := []byte("secret")
	t0 := time.Now()
	tok := FormToken(s, t0)
	cases := []struct {
		name     string
		token    string
		honeypot string
		at       time.Time
		want     error
	}{
		{"human after 8s", tok, "", t0.Add(8 * time.Second), nil},
		{"bot fills honeypot", tok, "http://spam", t0.Add(8 * time.Second), ErrBot},
		{"bot posts instantly", tok, "", t0.Add(500 * time.Millisecond), ErrTooFast},
		{"forged token", FormToken([]byte("other"), t0), "", t0.Add(8 * time.Second), ErrBot},
		{"stale form", tok, "", t0.Add(3 * time.Hour), ErrExpired},
	}
	for _, c := range cases {
		if got := CheckHuman(s, c.token, c.honeypot, 3*time.Second, 2*time.Hour, c.at); !errors.Is(got, c.want) {
			t.Errorf("%s: got %v want %v", c.name, got, c.want)
		}
	}
}

func TestSameOrigin(t *testing.T) {
	h := SameOrigin(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {}))
	try := func(method, site, origin string) int {
		r := httptest.NewRequest(method, "http://app.home.arpa/api/x", nil)
		if site != "" {
			r.Header.Set("Sec-Fetch-Site", site)
		}
		if origin != "" {
			r.Header.Set("Origin", origin)
		}
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, r)
		return rec.Code
	}
	if try("POST", "same-origin", "") != 200 || try("GET", "cross-site", "") != 200 {
		t.Error("same-origin POST and any GET pass")
	}
	if try("POST", "cross-site", "https://evil.example") != 403 {
		t.Error("cross-site POST must be refused")
	}
	if try("POST", "", "https://evil.example") != 403 || try("POST", "", "https://app.home.arpa") != 200 {
		t.Error("Origin fallback when Sec-Fetch-Site is absent")
	}
}

func TestTokenHandler(t *testing.T) {
	rec := httptest.NewRecorder()
	TokenHandler([]byte("s"))(rec, httptest.NewRequest("GET", "/api/form-token", nil))
	if rec.Code != 200 || rec.Header().Get("Cache-Control") != "no-store" || !strings.Contains(rec.Body.String(), `"token":"`) {
		t.Errorf("got %d %q", rec.Code, rec.Body.String())
	}
}

func TestClientIPIgnoresSpoofedHops(t *testing.T) {
	for _, xff := range []string{"1.1.1.1, 203.0.113.9", "8.8.8.8, 9.9.9.9, 203.0.113.9", "203.0.113.9"} {
		r := httptest.NewRequest("GET", "/", nil)
		r.Header.Set("X-Forwarded-For", xff)
		if got := ClientIP(r); got != "203.0.113.9" {
			t.Fatalf("%q: got %s, want the proxy-appended 203.0.113.9", xff, got)
		}
	}
}
