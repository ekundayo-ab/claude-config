package validate

import (
	"encoding/json"
	"net/http"
)

// FieldErrors collects per-field problems; the browser's applyServerErrors
// (lib/serverErrors.ts) puts each one on its field.
type FieldErrors map[string]string

// Add records err against field when err is non-nil; returns the value for chaining.
func (f FieldErrors) Add(field string, err error) {
	if err != nil {
		f[field] = err.Error()
	}
}

// Write sends 400 {"error": summary, "fields": {...}} and reports whether it
// wrote (true = stop handling). Call after validating every field, so the user
// sees all problems at once, not one per submit.
func (f FieldErrors) Write(w http.ResponseWriter, summary string) bool {
	if len(f) == 0 {
		return false
	}
	if summary == "" {
		summary = "Check the highlighted fields"
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusBadRequest)
	_ = json.NewEncoder(w).Encode(map[string]any{"error": summary, "fields": f})
	return true
}
