# Design before code

How screens are designed before they are coded (ADR-0043).

## The rule

No new screen or screen redesign is coded before its Figma design exists. The design delivers two
frames for every screen: the **phone version at 390 px first**, then the **desktop version at
1440 px**. A code ticket cites the frame names in its body and declares the design ticket under
`Blocked by:`. The owner checks the finished screen against the mock.

Design tickets are human work and are not marked ready for the night factory, which cannot open
Figma and works only from what the ticket text says.

## Figma files

- Quetzal (staff console): "Quetzal — Mocks" — https://www.figma.com/design/9bbRD3zcygZ3djpOMKdjH4/
- Storefront: "Chirgo Store — Storefront" — https://www.figma.com/design/TFgCsrqFvYzDuAVHk8C1XH/
  (pages "Producto (#388)", "Portada (#386)" and "Sección (#387)", plus "Componentes y tokens"
  and "Logo y assets"). Each design ticket names the frames it delivers.

## Quetzal en escritorio

In Quetzal on desktop, the console fills the window height: the sidebar and the top bar stay fixed,
and only the main area scrolls vertically. Desktop frames in Figma are 1440 × 1024 with the scroll
behavior set to "Main".

## Design ticket checklist

- [ ] The Figma file and frame names are in the ticket body, for both 390 px and 1440 px.
- [ ] The phone frame comes first and holds the essential content and actions on its own.
- [ ] The desktop frame is a later layout of the same content, not a separate design.
- [ ] The ticket describes each screen in writing: title, content, states (empty, error, no
      permission, loading), buttons and where each goes, using `GLOSSARY.md` terms.
- [ ] It uses the theme and components already defined (`#370`, `#371`) or says which new
      component must be created.
- [ ] The code ticket that depends on it cites the frame names and lists it under `Blocked by:`.

## Code ticket evidence

Every code ticket for a screen attaches screenshots at 390 px and 1440 px with the Figma frame name
next to each, no console errors and no horizontal scroll (the same evidence #370 and #372 ask for).
