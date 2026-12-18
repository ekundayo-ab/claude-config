package validate

import (
	"context"
	"encoding/json"
	"errors"
	"math/big"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// IBAN lengths per country (SEPA + common). Unknown country → rejected.
var ibanLen = map[string]int{
	"AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "EE": 20,
	"ES": 24, "FI": 18, "FR": 27, "GB": 22, "GI": 23, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26,
	"IT": 27, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28,
	"PT": 25, "RO": 24, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "VA": 22, "AE": 23, "TR": 26, "UA": 29,
}

// IBAN normalises (spaces, case) and checks country length + mod-97. Returns
// the electronic form "DE89370400440532013000". Mirrors lib/iban.ts.
func IBAN(s string) (string, error) {
	e := strings.ToUpper(strings.Map(func(r rune) rune {
		if r == ' ' || r == '-' || r == '.' {
			return -1
		}
		return r
	}, s))
	if e == "" {
		return "", errors.New("enter your IBAN")
	}
	if len(e) < 4 {
		return "", errors.New("that IBAN is too short")
	}
	n, ok := ibanLen[e[:2]]
	if !ok {
		return "", errors.New("that IBAN's country isn't supported — check the first two letters")
	}
	if len(e) != n {
		return "", errors.New("that IBAN has the wrong number of characters for its country")
	}
	var digits strings.Builder
	for _, r := range e[4:] + e[:4] {
		switch {
		case r >= '0' && r <= '9':
			digits.WriteRune(r)
		case r >= 'A' && r <= 'Z':
			digits.WriteString(big.NewInt(int64(r - 'A' + 10)).String())
		default:
			return "", errors.New("an IBAN has only letters and numbers")
		}
	}
	v, _ := new(big.Int).SetString(digits.String(), 10)
	if new(big.Int).Mod(v, big.NewInt(97)).Int64() != 1 {
		return "", errors.New("that IBAN has a typo — check it against your bank card or statement")
	}
	return e, nil
}

// OpenIBANBase: free bank lookup (no key) — bank name + BIC for DE/AT/CH/NL/BE/LU/LI. "" = off.
var OpenIBANBase = "https://openiban.com/validate/"

// Bank looks up the bank's name for a valid IBAN ("" if unknown or offline).
func Bank(ctx context.Context, iban string) (name, bic string) {
	if OpenIBANBase == "" {
		return "", "" // lookup turned off: the IBAN never leaves the server
	}
	ctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, OpenIBANBase+url.PathEscape(iban)+"?getBIC=true", nil)
	if err != nil {
		return "", ""
	}
	res, err := http.DefaultClient.Do(req)
	if err != nil || res.StatusCode != 200 {
		return "", ""
	}
	defer res.Body.Close()
	var body struct {
		BankData struct{ Name, Bic string } `json:"bankData"`
	}
	_ = json.NewDecoder(res.Body).Decode(&body)
	return body.BankData.Name, body.BankData.Bic
}

// BankHandler: GET /api/iban/bank?iban=… → {"name": "...", "bic": "..."} for IbanField.
func BankHandler(w http.ResponseWriter, r *http.Request) {
	e, err := IBAN(r.URL.Query().Get("iban"))
	w.Header().Set("Content-Type", "application/json")
	if err != nil {
		w.WriteHeader(http.StatusBadRequest)
		_ = json.NewEncoder(w).Encode(map[string]string{"error": err.Error()})
		return
	}
	name, bic := Bank(r.Context(), e)
	_ = json.NewEncoder(w).Encode(map[string]string{"name": name, "bic": bic})
}
