package places

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"

	"uikit/guard"
)

// fakeGoogle + fakePhoton stand in for the real services (no network in tests).
func fakes(t *testing.T, googleStatus int) (*httptest.Server, *httptest.Server, *[]string) {
	t.Helper()
	var calls []string
	g := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls = append(calls, r.Method+" "+r.URL.Path)
		if r.Header.Get("X-Goog-Api-Key") != "test-key" {
			t.Errorf("google called without the server key")
		}
		if googleStatus != 200 {
			w.WriteHeader(googleStatus)
			return
		}
		switch {
		case strings.HasSuffix(r.URL.Path, "places:autocomplete"):
			b, _ := io.ReadAll(r.Body)
			var body map[string]any
			_ = json.Unmarshal(b, &body)
			if body["sessionToken"] != "S1" {
				t.Errorf("session token not forwarded: %v", body)
			}
			_, _ = w.Write([]byte(`{"suggestions":[{"placePrediction":{"placeId":"P1","structuredFormat":{"mainText":{"text":"Karl-Liebknecht-Str. 8"},"secondaryText":{"text":"Berlin, Germany"}}}}]}`))
		case strings.HasPrefix(r.URL.Path, "/v1/places/P1"):
			if fm := r.Header.Get("X-Goog-FieldMask"); strings.Contains(fm, "displayName") || !strings.Contains(fm, "addressComponents") {
				t.Errorf("field mask must stay Essentials-only, got %q", fm)
			}
			_, _ = w.Write([]byte(`{"formattedAddress":"Karl-Liebknecht-Str. 8, 10178 Berlin, Germany","location":{"latitude":52.52,"longitude":13.41},"addressComponents":[{"longText":"8","shortText":"8","types":["street_number"]},{"longText":"Karl-Liebknecht-Straße","shortText":"Karl-Liebknecht-Str.","types":["route"]},{"longText":"10178","shortText":"10178","types":["postal_code"]},{"longText":"Berlin","shortText":"Berlin","types":["locality"]},{"longText":"Germany","shortText":"DE","types":["country"]}]}`))
		}
	}))
	p := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls = append(calls, "photon "+r.URL.Path)
		_, _ = w.Write([]byte(`{"features":[{"geometry":{"coordinates":[3.47,6.44]},"properties":{"type":"city","name":"Lekki Phase I","country":"Nigeria","countrycode":"NG"}},{"geometry":{"coordinates":[2.0,48.0]},"properties":{"type":"city","name":"Paris","countrycode":"FR"}}]}`))
	}))
	t.Cleanup(g.Close)
	t.Cleanup(p.Close)
	return g, p, &calls
}

func svc(g, p *httptest.Server, key string) *Service {
	s := New(key, []string{"NG", "DE"})
	s.Google, s.Photon, s.HTTP = g.URL, p.URL, g.Client()
	return s
}

func get(t *testing.T, h http.Handler, path string, out any) int {
	t.Helper()
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", path, nil))
	if out != nil {
		_ = json.Unmarshal(rec.Body.Bytes(), out)
	}
	return rec.Code
}

func TestGoogleAutocompleteThenDetails(t *testing.T) {
	g, p, _ := fakes(t, 200)
	h := svc(g, p, "test-key").Routes()
	var ac struct{ Suggestions []Suggestion }
	if code := get(t, h, "/api/places/autocomplete?q=Karl-Lieb&session=S1", &ac); code != 200 || len(ac.Suggestions) != 1 || ac.Suggestions[0].Source != "google" {
		t.Fatalf("autocomplete: %d %+v", code, ac)
	}
	var place map[string]any
	get(t, h, "/api/places/details?id=P1&session=S1", &place)
	if place["street"] != "Karl-Liebknecht-Straße" || place["housenumber"] != "8" || place["postcode"] != "10178" ||
		place["city"] != "Berlin" || place["countrycode"] != "DE" || place["lat"] != 52.52 {
		t.Errorf("details mapped wrong: %+v", place)
	}
}

func TestFallsBackToPhotonWhenGoogleRefuses(t *testing.T) {
	g, p, calls := fakes(t, 429)
	h := svc(g, p, "test-key").Routes()
	var ac struct{ Suggestions []Suggestion }
	get(t, h, "/api/places/autocomplete?q=Lekki&kind=area&session=S1", &ac)
	if len(ac.Suggestions) != 1 || ac.Suggestions[0].Main != "Lekki Phase I" || ac.Suggestions[0].Source != "osm" {
		t.Fatalf("photon fallback (FR filtered out): %+v (calls %v)", ac, *calls)
	}
	var place map[string]any
	get(t, h, "/api/places/details?id="+url.QueryEscape(ac.Suggestions[0].ID), &place)
	if place["countrycode"] != "NG" || place["lat"] != 6.44 {
		t.Errorf("osm details: %+v", place)
	}
}

func TestNoKeyUsesPhotonOnly(t *testing.T) {
	g, p, calls := fakes(t, 200)
	get(t, svc(g, p, "").Routes(), "/api/places/autocomplete?q=Lekki", nil)
	for _, c := range *calls {
		if !strings.HasPrefix(c, "photon") {
			t.Errorf("google must not be called without a key: %v", *calls)
		}
	}
}

func TestDailyCapStopsGoogleSpend(t *testing.T) {
	g, p, calls := fakes(t, 200)
	s := svc(g, p, "test-key")
	s.Cap = &guard.DailyCap{Max: 1}
	h := s.Routes()
	get(t, h, "/api/places/autocomplete?q=Karl-Lieb&session=S1", nil)
	get(t, h, "/api/places/autocomplete?q=Karl-Liebk&session=S1", nil)
	google := 0
	for _, c := range *calls {
		if strings.HasPrefix(c, "POST") {
			google++
		}
	}
	if google != 1 {
		t.Errorf("cap of 1: google called %d times (%v)", google, *calls)
	}
}

func TestShortQueryAndBadReverse(t *testing.T) {
	g, p, calls := fakes(t, 200)
	h := svc(g, p, "test-key").Routes()
	var ac struct{ Suggestions []Suggestion }
	get(t, h, "/api/places/autocomplete?q=ab", &ac)
	if len(*calls) != 0 || len(ac.Suggestions) != 0 {
		t.Error("under 3 letters must not call anything")
	}
	if code := get(t, h, "/api/places/reverse?lat=999&lon=1", nil); code != 400 {
		t.Errorf("bad coordinates → 400, got %d", code)
	}
}

func TestFromEnv(t *testing.T) {
	env := map[string]string{"GOOGLE_MAPS_SERVER_KEY": "k", "GOOGLE_MAPS_COUNTRIES": "ng, de", "GOOGLE_MAPS_DAILY_CAP": "500"}
	s := FromEnv(func(k string) string { return env[k] })
	if s.Key != "k" || len(s.Countries) != 2 || s.Countries[0] != "NG" || s.Cap.Max != 500 {
		t.Errorf("FromEnv: %+v", s)
	}
}

// Copied from a live Photon answer (2026-10-20): numbers and an "extent" array sit
// next to the text. The first version expected text only and every real search failed.
func TestPhotonRealAnswerShape(t *testing.T) {
	ph := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[13.3777,52.5163]},
"properties":{"osm_type":"N","osm_id":1000001,"osm_key":"place","osm_value":"house","type":"house","housenumber":"1","street":"Pariser Platz",
"district":"Mitte","city":"Berlin","state":"Berlin","country":"Deutschland","postcode":"10117","countrycode":"DE","extent":[13.37,52.51,13.38,52.52]}}]}`))
	}))
	defer ph.Close()
	s := New("", []string{"DE"})
	s.Photon = ph.URL
	rec := httptest.NewRecorder()
	s.Routes().ServeHTTP(rec, httptest.NewRequest("GET", "/api/places/autocomplete?q=Pariser", nil))
	if rec.Code != 200 || !strings.Contains(rec.Body.String(), `"main":"Pariser Platz 1"`) {
		t.Fatalf("status %d: %s", rec.Code, rec.Body.String())
	}
}
