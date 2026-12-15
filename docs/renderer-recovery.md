# Focused renderer checks

The input list comes from the historical ordinary incomplete CSV and the
Loch Ness and Fashion Show Backstage investigations in docs/validation.
These are individual asset checks, not new totals for the historical library.

| Scene | Evidence from the original assets | Result |
| --- | --- | --- |
| TubbatahaReef | Both d076743e135ac96f and de36d2ba2d7dfc71 have a closed oyster above pearl 169. Encoded child frame 20 exposes 571 pixels before subsequent composition. | Both pass with 67 markers each |
| ch352VeniceofHollandWineandCheese | Unnamed object 66 is the depth-zero, 1280 × 758 plate. Its minimum alpha is 228 and 966,168 pixels are opaque. | Pass with 60 markers |
| ItalyWoodenCarriageInterior | Empty excludes scattered plates 114 and 147 above the native base. | Pass. Complete and solution hashes unchanged |
| LochNess | Water bands persist on sampled frames 29, 140, 180 and 300. Static diagnostic excludes 113, 122, 187 and 188. All three PNG hashes match the archived diagnostic. | Incomplete. The intended runtime appearance remains unresolved |
| FashionShowBackstage | Flip Flop 105 and Feather Boa 148 are beyond opposite stage edges in both Unity and GAF. The root has one frame. | Incomplete |
| PirateTavern | Water jug 118 starts at x 1422.35 on a 1280-wide stage. | Incomplete |
| CamelDance, VermanesGarden, Hollywood Walk of Fame, ICE Castle Park (both variants) | Later background plates cover the diamond, spade, red lights and number 3 respectively. | Incomplete |
| HotelArrival | Suitcase 102 covers manhole 68. | Incomplete |
| Ministry Quarters | Bookmark 72 has at most 5/255 remaining alpha under bg_02. | Incomplete |

The cover rule considers a single moving child sprite directly above a
verified target. It requires a fully hidden initial pose, no masks, actions or
effects, and a substantial exposed area in one encoded frame. The full
scene is then rendered and all clues are checked again. Other instances keep
their original pose choices. The background rule requires a full-size
unnamed, untransformed first plate with near-opaque coverage. These checks
do not establish independent game pixel parity.
