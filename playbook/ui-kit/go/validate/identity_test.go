package validate

import (
	"context"
	"crypto/sha1" //nolint:gosec
	"encoding/hex"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestFullName(t *testing.T) {
	for _, ok := range []string{"Ada Lovelace", "Chukwuemeka Okafor-Adeyemi", "李小龙", "  Ana  "} {
		if _, err := FullName(ok); err != nil {
			t.Errorf("%q rejected: %v", ok, err)
		}
	}
	for _, bad := range []string{"", "   ", "12345", strings.Repeat("a", 201)} {
		if _, err := FullName(bad); err == nil {
			t.Errorf("%q accepted", bad)
		}
	}
}

func TestEmail(t *testing.T) {
	if got, err := Email(" Ada@Example.COM "); err != nil || got != "Ada@example.com" {
		t.Errorf("got %q %v", got, err)
	}
	for _, bad := range []string{"", "ada", "ada@localhost", "Ada <ada@x.com>"} {
		if _, err := Email(bad); err == nil {
			t.Errorf("%q accepted", bad)
		}
	}
}

func TestMemorableDate(t *testing.T) {
	now := time.Date(2026, 10, 13, 0, 0, 0, 0, time.UTC)
	if _, err := MemorableDate("2007-03-27", "Date of birth", 18, 120, now); err != nil {
		t.Errorf("valid DOB rejected: %v", err)
	}
	for in, want := range map[string]string{
		"2007-02-30": "real date", "2030-01-01": "in the past", "2010-01-01": "18 or older", "1890-01-01": "must be after",
	} {
		if _, err := MemorableDate(in, "Date of birth", 18, 120, now); err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%s: want %q, got %v", in, want, err)
		}
	}
}

func TestNewPasswordBreachCheck(t *testing.T) {
	breached := "password123"
	sum := sha1.Sum([]byte(breached)) //nolint:gosec
	h := strings.ToUpper(hex.EncodeToString(sum[:]))
	var asked string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		asked = r.URL.Path
		_, _ = fmt.Fprintf(w, "0018A45C4D1DEF81644B54AB7F969B88D65:1\r\n%s:24230577\r\n", h[5:])
	}))
	defer srv.Close()
	saved := HIBPBase
	HIBPBase = srv.URL + "/range/"
	defer func() { HIBPBase = saved }()

	if err := NewPassword(context.Background(), breached); err == nil || !strings.Contains(err.Error(), "breach") {
		t.Errorf("breached password accepted: %v", err)
	}
	if asked != "/range/"+h[:5] {
		t.Errorf("only the 5-char prefix may leave the server, sent %q", asked)
	}
	if err := NewPassword(context.Background(), "correct horse battery staple"); err != nil {
		t.Errorf("good password rejected: %v", err)
	}
	if err := NewPassword(context.Background(), "short"); err == nil {
		t.Error("7 chars accepted")
	}
	HIBPBase = "http://127.0.0.1:1/range/" // service down → fail open
	if err := NewPassword(context.Background(), "a fine long passphrase"); err != nil {
		t.Errorf("breach service down must not block sign-up: %v", err)
	}
}
