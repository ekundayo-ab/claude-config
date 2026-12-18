---
triggers:
  - 'mock backend|mock api|mock server|fake (backend|api|server)|stub (out )?(the )?api'
  - '\bmsw\b|mock service worker|mswjs'
  - 'walk (through )?the (whole|full|entire) flow|clickable prototype|as if the (whole )?app'
  - 'json-server|mirage ?js|wiremock'
---
MOCK BACKEND — no pretend server in the app. MSW lives only inside tests.

THE CLICK-THROUGH IS THE DESIGN PAGE. Before the design pick, the user clicks through
all 3 directions on the app's `/dev/design/explore` (ui-mocks skill). After the pick, every
screen is drawn and approved on its `/dev/design/canvas` before its code. Both use
hard-coded sample data, never a server, so the app never gets a pretend server, mock
API routes or a `VITE_MOCKS` switch: each would be every server call written twice,
drifting from the real one.

DEV RUNS THE REAL SERVER. From the first screen the app talks to its real server at
`<app>.home.arpa`, with the dev database filled by a seed command that generates
the data (never prod data). The full flow is walked by an automated user-flow test.

TESTS. `msw` intercepts `fetch` at the network layer, so components have no
`if (MOCK)` branch. Use it inside Vitest (`setupServer`) and Playwright to fake:
- an outside service (payment provider, SMS gateway, a partner API);
- a failure or a slow answer the real server can't produce on demand.
Keep the handlers in `src/test/` or `src/mocks/`, imported only by tests.
Browser tests that need the fake in the page start MSW's worker from `main.tsx`
behind one build switch (MSW's `enableMocking()` pattern), and only the
Playwright config turns it on:
  if (import.meta.env.VITE_MOCK_API === "1") { await (await import("@/mocks/browser")).worker.start(); }
  // playwright.config.ts webServer: env: { VITE_MOCK_API: "1" }
Dev, `compose.dev.yml` and prod never set that switch, so the app you click always
talks to the real server (example: `web/src/main.tsx`). Where an OpenAPI spec
exists, type the handlers against it (`openapi-msw`) so a fake can't drift from
the contract.

NEVER A SIDE SERVER. json-server / Prism / WireMock / Mirage each spin a separate
process on a side port.
