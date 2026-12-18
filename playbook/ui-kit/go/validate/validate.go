// Package validate is the SERVER half of the field kit's "validate both
// sides" — the same rules as lib/validation.ts. Copy to internal/validate/ and
// call from every handler BEFORE using the input; reject with 400 + the
// returned message.
package validate

import (
	"errors"
	"strings"

	"github.com/nyaruka/phonenumbers"
)

// Phone returns the number in E.164 when it is a real, dialable number for its
// country (libphonenumber — the same metadata the browser used), else an error
// the client can show verbatim. Input must carry its +country code, as the
// PhoneField sends it.
func Phone(s string) (string, error) {
	s = strings.TrimSpace(s)
	if s == "" {
		return "", errors.New("enter a phone number")
	}
	n, err := phonenumbers.Parse(s, "ZZ") // "ZZ": no default region — the +code must be present
	if err != nil || !phonenumbers.IsValidNumber(n) {
		return "", errors.New("that isn't a valid phone number for its country")
	}
	return phonenumbers.Format(n, phonenumbers.E164), nil
}

// OptionalPhone accepts empty (field left blank) or a valid number.
func OptionalPhone(s string) (string, error) {
	if strings.TrimSpace(s) == "" {
		return "", nil
	}
	return Phone(s)
}

// Place mirrors zPlace: picked from the autocomplete (label + coordinates) or
// entered manually (Manual + street, city, country).
type Place struct {
	Label       string   `json:"label"`
	Street      string   `json:"street,omitempty"`
	Housenumber string   `json:"housenumber,omitempty"`
	Unit        string   `json:"unit,omitempty"` // flat / floor / c/o — Google never returns it
	Postcode    string   `json:"postcode,omitempty"`
	City        string   `json:"city,omitempty"`
	District    string   `json:"district,omitempty"`
	Country     string   `json:"country,omitempty"`
	Countrycode string   `json:"countrycode,omitempty"`
	Lat         *float64 `json:"lat,omitempty"`
	Lon         *float64 `json:"lon,omitempty"`
	Manual      bool     `json:"manual,omitempty"`
}

// Check reports what's wrong with a submitted place, or nil.
func (p Place) Check() error {
	blank := func(s string) bool { return strings.TrimSpace(s) == "" }
	switch {
	case len(p.Unit) > 80:
		return errors.New("keep the flat / floor line under 80 characters")
	case p.Countrycode != "" && len(p.Countrycode) != 2:
		return errors.New("bad country code")
	case p.Manual:
		if blank(p.Street) || blank(p.City) || blank(p.Country) {
			return errors.New("add the street, city and country")
		}
		return nil
	case blank(p.Label) || p.Lat == nil || p.Lon == nil:
		return errors.New("pick an address from the list, or enter it manually")
	case *p.Lat < -90 || *p.Lat > 90 || *p.Lon < -180 || *p.Lon > 180:
		return errors.New("that address has no valid location — pick it from the list again")
	}
	return nil
}
