package validate

import "testing"

func TestPhone(t *testing.T) {
	for in, want := range map[string]string{
		"+234 803 555 1212": "+2348035551212",
		"+49 151 23456789":  "+4915123456789",
	} {
		if got, err := Phone(in); err != nil || got != want {
			t.Errorf("Phone(%q) = %q, %v; want %q", in, got, err, want)
		}
	}
	for _, bad := range []string{"", "12345", "+234 1", "+49 000 000", "08035551212"} {
		if _, err := Phone(bad); err == nil {
			t.Errorf("Phone(%q) accepted an invalid number", bad)
		}
	}
	if v, err := OptionalPhone("  "); v != "" || err != nil {
		t.Errorf("OptionalPhone(blank) = %q, %v", v, err)
	}
}

func f(v float64) *float64 { return &v }

func TestPlace(t *testing.T) {
	ok := []Place{
		{Label: "Lekki Phase I, Lagos, Nigeria", Lat: f(6.44), Lon: f(3.47), Countrycode: "NG"},
		{Manual: true, Street: "Hauptstr. 1", City: "Berlin", Country: "Germany"},
	}
	for _, p := range ok {
		if err := p.Check(); err != nil {
			t.Errorf("valid place rejected: %+v: %v", p, err)
		}
	}
	bad := []Place{{}, {Label: "typed but never picked"}, {Label: "x", Lat: f(91), Lon: f(1)},
		{Manual: true, Street: "Hauptstr. 1"}}
	for _, p := range bad {
		if p.Check() == nil {
			t.Errorf("invalid place accepted: %+v", p)
		}
	}
}
