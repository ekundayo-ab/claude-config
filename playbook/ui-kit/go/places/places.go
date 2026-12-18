// Package places is the server side of the AddressField: the browser never
// sees a Google key. Copy to internal/places/ and mount:
//
//	p := places.New(os.Getenv("GOOGLE_MAPS_SERVER_KEY"), []string{"NG", "DE"})
//	mux.Handle("/api/places/", p.Routes())
//
// Google Places (New) first — Autocomplete with a session token, then Place
// Details for Essentials-tier address fields only (the cheapest tier). Falls
// back to Photon/OpenStreetMap when there's no key, Google refuses, or the
// daily cap is reached — the field keeps working, it never dead-ends.
// Every client is rate-limited, and DailyCap is the hard spending stop.
package places

import (
	"bytes"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"uikit/guard"
	"uikit/validate"
)

// Suggestion is one row of the dropdown.
type Suggestion struct {
	ID        string `json:"id"` // google place id, or "osm:<base64 place>"
	Main      string `json:"main"`
	Secondary string `json:"secondary"`
	Source    string `json:"source"` // "google" | "osm"
}

type Service struct {
	Key       string
	Countries []string
	Google    string // base URL, overridable in tests
	Geocode   string
	Photon    string
	HTTP      *http.Client
	Limit     *guard.Limiter
	Cap       *guard.DailyCap
}

func New(key string, countries []string) *Service {
	return &Service{
		Key: key, Countries: countries,
		Google:  "https://places.googleapis.com",
		Geocode: "https://maps.googleapis.com",
		Photon:  "https://photon.komoot.io",
		HTTP:    &http.Client{Timeout: 5 * time.Second},
		Limit:   guard.NewLimiter(120, 40),   // ~2 req/s per visitor, bursts while typing
		Cap:     &guard.DailyCap{Max: 20000}, // set from GOOGLE_MAPS_DAILY_CAP
	}
}

func (s *Service) Routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/places/autocomplete", s.autocomplete)
	mux.HandleFunc("GET /api/places/details", s.details)
	mux.HandleFunc("GET /api/places/reverse", s.reverse)
	return s.Limit.Wrap(mux)
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func (s *Service) useGoogle() bool { return s.Key != "" && s.Cap.Take() }

// ---------------------------------------------------------------- autocomplete

func (s *Service) autocomplete(w http.ResponseWriter, r *http.Request) {
	q := strings.TrimSpace(r.URL.Query().Get("q"))
	if len([]rune(q)) < 3 {
		writeJSON(w, 200, map[string]any{"suggestions": []Suggestion{}})
		return
	}
	kind := r.URL.Query().Get("kind") // "address" (default) | "area"
	lang := r.URL.Query().Get("lang")
	if s.useGoogle() {
		if out, err := s.googleAutocomplete(q, kind, lang, r.URL.Query().Get("session")); err == nil {
			writeJSON(w, 200, map[string]any{"suggestions": out})
			return
		}
	}
	out, err := s.photonSearch(q, kind, lang)
	if err != nil {
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": "address search isn't reachable right now — try again, or enter the address manually"})
		return
	}
	writeJSON(w, 200, map[string]any{"suggestions": out})
}

func (s *Service) googleAutocomplete(q, kind, lang, session string) ([]Suggestion, error) {
	body := map[string]any{"input": q, "includedRegionCodes": lower(s.Countries)}
	if session != "" {
		body["sessionToken"] = session
	}
	if lang != "" {
		body["languageCode"] = lang
	}
	if kind == "area" {
		body["includedPrimaryTypes"] = []string{"(regions)"}
	}
	var res struct {
		Suggestions []struct {
			PlacePrediction struct {
				PlaceID          string `json:"placeId"`
				StructuredFormat struct {
					MainText      struct{ Text string } `json:"mainText"`
					SecondaryText struct{ Text string } `json:"secondaryText"`
				} `json:"structuredFormat"`
			} `json:"placePrediction"`
		} `json:"suggestions"`
	}
	if err := s.googleDo("POST", s.Google+"/v1/places:autocomplete", "", body, &res); err != nil {
		return nil, err
	}
	out := []Suggestion{}
	for _, sg := range res.Suggestions {
		p := sg.PlacePrediction
		if p.PlaceID == "" {
			continue
		}
		out = append(out, Suggestion{ID: p.PlaceID, Main: p.StructuredFormat.MainText.Text,
			Secondary: p.StructuredFormat.SecondaryText.Text, Source: "google"})
	}
	return out, nil
}

// ---------------------------------------------------------------- details

func (s *Service) details(w http.ResponseWriter, r *http.Request) {
	id := r.URL.Query().Get("id")
	if rest, ok := strings.CutPrefix(id, "osm:"); ok { // Photon suggestions carry their place
		raw, err := base64.RawURLEncoding.DecodeString(rest)
		var p validate.Place
		if err != nil || json.Unmarshal(raw, &p) != nil {
			writeJSON(w, 400, map[string]string{"error": "pick the address from the list again"})
			return
		}
		writeJSON(w, 200, p)
		return
	}
	if id == "" || s.Key == "" {
		writeJSON(w, 400, map[string]string{"error": "pick the address from the list again"})
		return
	}
	var res googlePlace
	u := s.Google + "/v1/places/" + url.PathEscape(id)
	if sess := r.URL.Query().Get("session"); sess != "" {
		u += "?sessionToken=" + url.QueryEscape(sess)
	}
	// Essentials-tier fields only: address + coordinates. displayName would be Pro.
	if err := s.googleDo("GET", u, "addressComponents,formattedAddress,location", nil, &res); err != nil {
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": "couldn't load that address — try again, or enter it manually"})
		return
	}
	writeJSON(w, 200, res.place())
}

type googlePlace struct {
	FormattedAddress  string `json:"formattedAddress"`
	AddressComponents []struct {
		LongText  string   `json:"longText"`
		ShortText string   `json:"shortText"`
		Types     []string `json:"types"`
	} `json:"addressComponents"`
	Location struct {
		Latitude  float64 `json:"latitude"`
		Longitude float64 `json:"longitude"`
	} `json:"location"`
}

func (g googlePlace) place() validate.Place {
	lat, lon := g.Location.Latitude, g.Location.Longitude
	p := validate.Place{Label: g.FormattedAddress, Lat: &lat, Lon: &lon}
	for _, c := range g.AddressComponents {
		for _, t := range c.Types {
			switch t {
			case "route":
				p.Street = c.LongText
			case "street_number":
				p.Housenumber = c.LongText
			case "postal_code":
				p.Postcode = c.LongText
			case "locality", "postal_town":
				p.City = c.LongText
			case "sublocality", "sublocality_level_1", "neighborhood":
				if p.District == "" {
					p.District = c.LongText
				}
			case "country":
				p.Country, p.Countrycode = c.LongText, c.ShortText
			}
		}
	}
	return p
}

// ---------------------------------------------------------------- reverse ("use my location")

func (s *Service) reverse(w http.ResponseWriter, r *http.Request) {
	lat, err1 := strconv.ParseFloat(r.URL.Query().Get("lat"), 64)
	lon, err2 := strconv.ParseFloat(r.URL.Query().Get("lon"), 64)
	if err1 != nil || err2 != nil || lat < -90 || lat > 90 || lon < -180 || lon > 180 {
		writeJSON(w, 400, map[string]string{"error": "no usable location from this device — search the address instead"})
		return
	}
	if s.useGoogle() {
		var res struct {
			Results []struct {
				FormattedAddress  string `json:"formatted_address"`
				AddressComponents []struct {
					LongName  string   `json:"long_name"`
					ShortName string   `json:"short_name"`
					Types     []string `json:"types"`
				} `json:"address_components"`
			} `json:"results"`
		}
		u := fmt.Sprintf("%s/maps/api/geocode/json?latlng=%f,%f&key=%s", s.Geocode, lat, lon, url.QueryEscape(s.Key))
		if err := s.getJSON(u, &res); err == nil && len(res.Results) > 0 {
			g := googlePlace{FormattedAddress: res.Results[0].FormattedAddress}
			g.Location.Latitude, g.Location.Longitude = lat, lon
			for _, c := range res.Results[0].AddressComponents {
				g.AddressComponents = append(g.AddressComponents, struct {
					LongText  string   `json:"longText"`
					ShortText string   `json:"shortText"`
					Types     []string `json:"types"`
				}{c.LongName, c.ShortName, c.Types})
			}
			writeJSON(w, 200, g.place())
			return
		}
	}
	var res photonResult
	if err := s.getJSON(fmt.Sprintf("%s/reverse?lat=%f&lon=%f", s.Photon, lat, lon), &res); err != nil || len(res.Features) == 0 {
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": "couldn't find an address here — search it instead"})
		return
	}
	writeJSON(w, 200, res.Features[0].place())
}

// ---------------------------------------------------------------- Photon fallback

type photonResult struct {
	Features []photonFeature `json:"features"`
}

type photonFeature struct {
	Geometry   struct{ Coordinates [2]float64 } `json:"geometry"`
	Properties photonProps                      `json:"properties"`
}

// photonProps keeps the text properties. Real answers also carry numbers (osm_id)
// and arrays (extent); decoding those into strings failed every live search.
type photonProps map[string]string

func (p *photonProps) UnmarshalJSON(b []byte) error {
	var raw map[string]any
	if err := json.Unmarshal(b, &raw); err != nil {
		return err
	}
	*p = photonProps{}
	for k, v := range raw {
		if s, ok := v.(string); ok {
			(*p)[k] = s
		}
	}
	return nil
}

func (f photonFeature) place() validate.Place {
	p := f.Properties
	street := p["street"]
	if street == "" && p["type"] == "street" {
		street = p["name"]
	}
	city := p["city"]
	if city == "" && p["type"] == "city" {
		city = p["name"]
	}
	district := p["district"]
	if district == "" && (p["type"] == "district" || p["type"] == "locality") {
		district = p["name"]
	}
	parts := []string{}
	if p["type"] != "house" && p["type"] != "street" && p["name"] != "" {
		parts = append(parts, p["name"])
	}
	if l := strings.TrimSpace(street + " " + p["housenumber"]); l != "" {
		parts = append(parts, l)
	}
	if l := strings.TrimSpace(p["postcode"] + " " + city); l != "" && l != p["name"] {
		parts = append(parts, l)
	}
	if p["country"] != "" {
		parts = append(parts, p["country"])
	}
	return validate.Place{Label: strings.Join(parts, ", "), Street: street, Housenumber: p["housenumber"],
		Postcode: p["postcode"], City: city, District: district, Country: p["country"],
		Countrycode: strings.ToUpper(p["countrycode"]), Lat: &f.Geometry.Coordinates[1], Lon: &f.Geometry.Coordinates[0]}
}

func (s *Service) photonSearch(q, kind, lang string) ([]Suggestion, error) {
	v := url.Values{"q": {q}, "limit": {"8"}}
	if lang == "de" || lang == "en" || lang == "fr" {
		v.Set("lang", lang)
	}
	layers := []string{"house", "street"}
	if kind == "area" {
		layers = []string{"locality", "district", "city", "county"}
	}
	for _, l := range layers {
		v.Add("layer", l)
	}
	var res photonResult
	if err := s.getJSON(s.Photon+"/api/?"+v.Encode(), &res); err != nil {
		return nil, err
	}
	out := []Suggestion{}
	for _, f := range res.Features {
		cc := strings.ToUpper(f.Properties["countrycode"])
		if len(s.Countries) > 0 && !contains(s.Countries, cc) {
			continue
		}
		p := f.place()
		raw, _ := json.Marshal(p)
		main, secondary, _ := strings.Cut(p.Label, ", ")
		out = append(out, Suggestion{ID: "osm:" + base64.RawURLEncoding.EncodeToString(raw), Main: main, Secondary: secondary, Source: "osm"})
	}
	return out, nil
}

// ---------------------------------------------------------------- http

func (s *Service) googleDo(method, u, fieldMask string, body any, out any) error {
	var rd *bytes.Reader
	if body != nil {
		b, _ := json.Marshal(body)
		rd = bytes.NewReader(b)
	} else {
		rd = bytes.NewReader(nil)
	}
	req, err := http.NewRequest(method, u, rd)
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Goog-Api-Key", s.Key)
	if fieldMask != "" {
		req.Header.Set("X-Goog-FieldMask", fieldMask)
	}
	res, err := s.HTTP.Do(req)
	if err != nil {
		return err
	}
	defer func() { _ = res.Body.Close() }()
	if res.StatusCode != 200 {
		return fmt.Errorf("google %s: %d", u, res.StatusCode)
	}
	return json.NewDecoder(res.Body).Decode(out)
}

func (s *Service) getJSON(u string, out any) error {
	res, err := s.HTTP.Get(u)
	if err != nil {
		return err
	}
	defer func() { _ = res.Body.Close() }()
	if res.StatusCode != 200 {
		return fmt.Errorf("%s: %d", u, res.StatusCode)
	}
	return json.NewDecoder(res.Body).Decode(out)
}

func lower(ss []string) []string {
	out := make([]string, len(ss))
	for i, s := range ss {
		out[i] = strings.ToLower(s)
	}
	return out
}

func contains(ss []string, s string) bool {
	for _, x := range ss {
		if strings.EqualFold(x, s) {
			return true
		}
	}
	return false
}

// FromEnv builds the service from the app's environment:
//
//	GOOGLE_MAPS_SERVER_KEY   from the app's secret store; empty → OpenStreetMap only
//	GOOGLE_MAPS_COUNTRIES    e.g. "NG,DE" (suggestions limited to these)
//	GOOGLE_MAPS_DAILY_CAP    hard ceiling on Google calls per UTC day (default 20000)
func FromEnv(getenv func(string) string) *Service {
	var countries []string
	for _, c := range strings.Split(getenv("GOOGLE_MAPS_COUNTRIES"), ",") {
		if c = strings.TrimSpace(c); c != "" {
			countries = append(countries, strings.ToUpper(c))
		}
	}
	s := New(getenv("GOOGLE_MAPS_SERVER_KEY"), countries)
	if n, err := strconv.Atoi(getenv("GOOGLE_MAPS_DAILY_CAP")); err == nil && n > 0 {
		s.Cap.Max = n
	}
	return s
}
