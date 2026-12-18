package validate

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestIBAN(t *testing.T) {
	if got, err := IBAN("de89 3704 0044 0532 0130 00"); err != nil || got != "DE89370400440532013000" {
		t.Errorf("got %q %v", got, err)
	}
	for in, want := range map[string]string{
		"":                            "enter",
		"DE89 3704 0044 0532 0130 01": "typo",
		"DE89 3704 0044 0532 0130":    "wrong number",
		"XX89 3704 0044 0532 0130 00": "country",
	} {
		if _, err := IBAN(in); err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%q: want %q, got %v", in, want, err)
		}
	}
}

func TestBank(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"valid":true,"bankData":{"name":"Commerzbank","bic":"COBADEFFXXX"}}`))
	}))
	defer srv.Close()
	saved := OpenIBANBase
	OpenIBANBase = srv.URL + "/validate/"
	defer func() { OpenIBANBase = saved }()
	if name, bic := Bank(context.Background(), "DE89370400440532013000"); name != "Commerzbank" || bic != "COBADEFFXXX" {
		t.Errorf("got %q %q", name, bic)
	}
	OpenIBANBase = ""
	if name, _ := Bank(context.Background(), "DE89370400440532013000"); name != "" {
		t.Error("lookup off must not call out")
	}
	rec := httptest.NewRecorder()
	BankHandler(rec, httptest.NewRequest("GET", "/api/iban/bank?iban=DE00", nil))
	if rec.Code != 400 {
		t.Errorf("bad IBAN → 400, got %d", rec.Code)
	}
}
