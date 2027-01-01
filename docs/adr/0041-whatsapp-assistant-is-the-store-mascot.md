---
status: accepted
---

# The WhatsApp assistant presents itself as the store's mascot, not a person or a generic assistant

Each store's WhatsApp sales assistant presents itself as that store's **store mascot**: a character with a name and a personality, not a human name pretending to be a person and not a generic "assistant". A customer writes without pressure, at any hour and at her own pace, without feeling she is bothering someone; at Ghosty we saw that people are comfortable writing to a bot at 1 a.m. or answering in dribs and drabs. This replaces the earlier idea of giving the assistant a person's name and not saying it is an AI.

The mascot is the persona of the sales agent (`@ventas`), not a separate agent: it uses the same conversation, tools and rules. It is validated first in one store as a two-to-three week pilot measuring the response to the first message, the conversations that reach Apartado/Pagado, and the requests to talk to a person. If it works, it is rolled out to the other stores, each with its own mascot. The assistant hands the conversation to a person during business hours (Monday to Saturday, 10:00–19:00) for large wholesale or complaints.

## Considered Options

- A person's name and never saying it is an AI: rejected. It misleads the customer and turns uncomfortable the moment a human has to step in.
- A transparent "assistant" with no character: rejected. It reads as generic support and does not create the low-pressure, any-hour relationship the pilot is meant to test.
- A different mascot per conversation: rejected. The store's mascot is one character shared across its conversations and channels.

## Consequences

- The mascot's name and personality belong to the store, not to code; each store has its own.
- The business hours start as a fixed policy (Monday to Saturday, 10:00–19:00); per-store hours become store data when the schedule is modeled.
- The handoff to a human stays part of the sales agent's contract: after the handoff the agent is silent (GLOSSARY.md, Handoff).
- ROADMAP.md Phase 10 carries the pilot metrics; they decide whether the mascot is extended to every store.

## Amendment (2026-12-29)

Our business now runs one store, Chirgo Store, with sections inside it (ADR-0042), so its WhatsApp
assistant has a single number, a single conversation board and a single order list. Timmy, the
kitten, is Chirgo's store mascot.

## Amendment (2027-01-01)

Timmy answers every WhatsApp conversation, whatever section the customer comes from, so customers
always talk to one character and are never confused about who is answering. The prefilled
"Hola, vengo de <section>" message from a section's button only tells Timmy what the customer is
looking for. Each section has one of Timmy's friends as its section character, shown on its page,
its empty and error states and its social posts, never as a voice in a conversation: Kiko, a fox,
for Kitsune; Pistache, a bear cub, for Charmy; Copito, a penguin, for Abrigadita; and Bolita, a
hamster, for Pamika. Kawaii uses Timmy himself. This replaces the section mascots answering as
themselves in the 2026-12-29 amendment. The Quetzal board shows the originating section on each
card with a filter by section. For the SaaS, each store still has
its own number and its own store mascot.
