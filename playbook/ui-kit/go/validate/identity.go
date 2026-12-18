package validate

import (
	"bufio"
	"context"
	"crypto/sha1" //nolint:gosec // HIBP's k-anonymity range API is defined over SHA-1 prefixes
	"encoding/hex"
	"errors"
	"fmt"
	"net/http"
	"net/mail"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// FullName mirrors zFullName: one field, any script, 1–200 characters.
func FullName(s string) (string, error) {
	s = strings.TrimSpace(s)
	switch {
	case s == "":
		return "", errors.New("enter your full name")
	case utf8.RuneCountInString(s) > 200:
		return "", errors.New("name is too long")
	case !strings.ContainsFunc(s, unicode.IsLetter):
		return "", errors.New("enter your name using letters")
	}
	return s, nil
}

// Email mirrors zEmail: a parseable address with a dotted domain, domain lowercased.
func Email(s string) (string, error) {
	s = strings.TrimSpace(s)
	a, err := mail.ParseAddress(s)
	at := strings.LastIndex(s, "@")
	if s == "" {
		return "", errors.New("enter your email address")
	}
	if err != nil || a.Address != s || at < 1 || !strings.Contains(s[at+1:], ".") {
		return "", errors.New("enter an email address like name@example.com")
	}
	return s[:at] + "@" + strings.ToLower(s[at+1:]), nil
}

// MemorableDate mirrors zMemorableDate: "YYYY-MM-DD", real, in the past, within ages.
func MemorableDate(iso, label string, minAge, maxAge int, now time.Time) (time.Time, error) {
	t, err := time.Parse("2006-01-02", iso)
	if err != nil {
		return time.Time{}, fmt.Errorf("%s must be a real date", label)
	}
	if t.After(now) {
		return time.Time{}, fmt.Errorf("%s must be in the past", label)
	}
	age := now.Year() - t.Year()
	if now.YearDay() < t.YearDay() {
		age--
	}
	if minAge > 0 && age < minAge {
		return time.Time{}, fmt.Errorf("you must be %d or older", minAge)
	}
	if maxAge > 0 && age > maxAge {
		return time.Time{}, fmt.Errorf("%s must be after %d", label, now.Year()-maxAge)
	}
	return t, nil
}

// HIBPBase is the Have I Been Pwned range API (k-anonymity: only the first 5
// hex chars of the SHA-1 leave the server). Var so tests can point it locally.
var HIBPBase = "https://api.pwnedpasswords.com/range/"

// NewPassword enforces NIST 800-63B: 8–128 characters, no composition rules,
// and never a password known from breaches. If the breach service is down the
// password is allowed (fail open) — availability beats a hard dependency.
func NewPassword(ctx context.Context, pw string) error {
	n := utf8.RuneCountInString(pw)
	switch {
	case n < 8:
		return errors.New("password must be at least 8 characters")
	case n > 128:
		return errors.New("password must be 128 characters or fewer")
	}
	sum := sha1.Sum([]byte(pw)) //nolint:gosec
	h := strings.ToUpper(hex.EncodeToString(sum[:]))
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, HIBPBase+h[:5], nil)
	if err != nil {
		return nil
	}
	req.Header.Set("Add-Padding", "true")
	res, err := http.DefaultClient.Do(req)
	if err != nil || res.StatusCode != 200 {
		return nil
	}
	defer func() { _ = res.Body.Close() }()
	sc := bufio.NewScanner(res.Body)
	for sc.Scan() {
		suffix, count, _ := strings.Cut(sc.Text(), ":")
		if strings.EqualFold(suffix, h[5:]) && strings.TrimSpace(count) != "0" {
			return errors.New("this password has appeared in a data breach — choose a different one (a password manager can make one for you)")
		}
	}
	return nil
}
