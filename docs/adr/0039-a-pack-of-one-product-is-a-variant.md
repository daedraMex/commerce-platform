---
status: accepted
---

# A pack of one product is a variant; a pack of different products is a bundle

Keychains and squishies sell as pieces and as sealed packs from day one, and a pack is printed and sold as one unit. A pack of a single product is therefore one more variant of that product, with its own SKU, price and stock: a piece, a half dozen, a dozen, or a mixed pack. The category's option schema carries a reserved `presentation` option whose values say how many pieces the pack holds, and a mixed pack uses the reserved `MIX` value on exactly one other option (colors or characters) with every other option fixed. A pack that mixes different products cannot be a variant of one product, so it is a `Bundle` assembled from `BundleItem`s; the starter kit and a box of keychains from several series are bundles, not packs.

Opening a sealed pack is not a sale: it is the inventory's Open box movement, one pack out and its pieces in, distributed across the piece variants of the mixed option. The pieces inside a closed pack are not labeled; their piece labels are printed when the pack is opened. The pack's own 2x1" label uses the normal label link, never the short one.

## Considered Options

- All packs as `Bundle`s: rejected. A sealed pack of one product would hold no stock of its own and would deduct pieces, so the shop could not count or sell sealed packs as the units it receives.
- Packs as separate products: rejected. A dozen is not another design; it would duplicate attributes, photos and the category, and a new character would need a new product for every presentation.
- Packs as variants, bundles only for different products: chosen.

## Consequences

- A variant's SKU includes its presentation and, when mixed, the `MIX` value; the SKU is printed and never changes, so the option codes are decided before the first label.
- A pack has its own stock, counted in packs; only opening it creates its pieces.
- A mixed pack's exact distribution is resolved when it is opened, not stored per printed SKU: Quetzal proposes an even split over the active piece variants of the mixed option and the staff corrects it before confirming.
- The roadmap's pack language changes: same-product packs, including mixed ones, are variants; `Bundle` stays for packs of different products.
