---
status: accepted
---

# No new screen is coded before its Figma design, phone frame first

A new screen or a screen redesign is designed in Figma before any code ticket for it exists. For
every screen the design ticket delivers two frames: the phone version at 390 px first, then the
desktop version at 1440 px. Code tickets cite the frame names and declare the design ticket in
`Blocked by:`; the owner validates the result against the mock.

The rule exists because the night factory cannot open Figma: it implements only what the ticket
text says, so the frames and their written description must exist before the code ticket can be
written. Designing phone first forces the small screen to hold the essential content and actions
before desktop adds layout. Design tickets are human work, not ready for the night factory.

## Consequences

- The workflow details and the checklist live in `docs/design.md`.
- New storefront screens (`/chirgo`, `/chirgo/<section>`, `/chirgo/p/<slug>`) and any new Quetzal
  screen get their own Figma design tickets ahead of the code tickets that depend on them.
- A code ticket that has no design ticket and no Figma frame is not ready for implementation.
- Existing screens already specified from the "Quetzal — Mocks" Figma file (#320 series) are
  already covered by this rule.
