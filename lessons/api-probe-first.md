---
triggers:
  - '\b(script|client|wrapper|integration)\b.*\bapi\b'
  - '\bagainst (the|a|an|this|their)\b.*\b(api|endpoint|service)\b'
  - '\b(request|response) (body|payload|schema)\b'
  - '\bapi (endpoint|integration|call)\b'
  - '\b(portal|website|web ?app|site)\b.*\b(login|log in|logged in|signed in|fetch|download|automat)'
  - '\b(xsrf|csrf|403|401|forbidden|refused)\b'
  - '\bnothing (is )?happen'
---
[rule:api-probe-first] Before writing any script against a live API, PROBE the actual running endpoint first (curl/httpie/SDK repl) and read what it requires/returns. Don't model request bodies off docs, a similar-looking service, another version, or recollection — sibling APIs in the same product family differ field-to-field version-to-version. Untested API scripts cause fix-round churn that erodes trust.

DRIVING SOMEONE ELSE'S WEB APP (portal, SPA, its private API) — learned on a portal automation, 2026-10-16 (six "fixed" rounds, each failing live at the next step):
1. READ ITS OWN CLIENT CODE FIRST. Fetch the site's JS bundle and copy the exact contract its app uses: endpoint, method, body, every header, and WHERE each token comes from (one government portal: XSRF token from `<meta _xcsrf>`, not the XSRF-TOKEN cookie — found in one grep after hours of guessing). Never infer auth/CSRF from a cookie name or from "how Spring usually does it".
2. TRACE THE LIVE PATH BEFORE THE FIRST LIVE RUN: log status codes per request (codes only, nothing personal) on the real path, so one live attempt answers "where did it stop". Read that trace before proposing anything; a hypothesis that doesn't explain every logged line is wrong.
3. STAND-INS COPY EVIDENCE, NOT BELIEF: make the fake refuse/answer exactly as the real one did (from the trace + bundle), confirm the old code goes RED against it, then fix. A green suite against a fake proves nothing about the real site.
4. "FIXED" MEANS SEEN LIVE: never say fixed/working after only fake-green; say "fixed against the stand-in, live run pending" — and give the user a fallback that does what they would do by hand (read the rows they see, open, download).
