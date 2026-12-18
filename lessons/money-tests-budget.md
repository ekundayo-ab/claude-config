---
triggers:
  - '\bfuzz'
  - '\bmutat(e|ion) test'
  - '\bmake mutate\b'
  - '\b(payment|wallet|stripe|webhook|checkout|top-?up|ledger)\b.*\btests?\b'
  - '\btests?\b.*\b(payment|wallet|stripe|webhook|checkout|top-?up|ledger)\b'
---
[rule:money-tests-budget] Code that moves money gets its tests in this order:

1. **Money rules, as plain tests (must have, before launch), each written in the slice that builds its feature** (purchase rules come with purchases). A payment notice with a bad or missing signature is rejected. The same notice delivered twice is processed once (a unique key in the database, so two at once can't both insert). The payment is confirmed with the provider before anything is delivered. A failed delivery refunds the wallet. A balance never goes below zero, even with two purchases at once.
2. **The real adapters and the screens** the first customer needs.
3. **Fuzz tests: short and timed.** 30 seconds per target (`make fuzz` default). Never a long open-ended run while features wait. A crash it finds becomes a saved seed, so it is a test forever after.
4. **Mutation tests: only on the money code (wallet, payments), and only on lines that changed**, once before the first real-money release; a gap found later is fixed before the next release of that money code. Not a gate for every part of the app.

**What blocks a release:** unit tests, money-rule tests, saved fuzz seeds and the 30-second fuzz. **What never does:** long fuzz runs and mutation tests. They run on demand or nightly in the background, and Claude reads only the short list of what they found, not the full output.

Why: these money rules are what payment providers and their guides name as the real failures (double credit, forged notice, delivering before payment). Google runs mutation testing only on changed lines because running it on everything costs more than it finds.

Sources: research.google/pubs/state-of-mutation-testing-at-google
