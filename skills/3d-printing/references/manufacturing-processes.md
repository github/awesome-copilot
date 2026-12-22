# Manufacturing Processes

How plastic, metal, and ceramic parts are made in quantity, the design limits each process sets, and where 3D printing fits in each. Use it to pick a production process early, so the printed prototype already follows its rules (see `plastic-part-design.md` for molded plastic features).

## Plastics

**Injection molding.** Molten resin is forced into a closed steel or aluminum mold, held under pressure while it cools, and ejected. It suits large quantities; the mold is the main cost.

- **Molds.** Hardened steel (heat treated after machining, about 50 to 60 HRC) lasts longest. Pre-hardened steel (about 38 to 45 HRC) costs less and suits lower volumes or large parts. Aluminum costs less again, turns around faster, and cools faster; good grades can run hundreds of thousands of parts, and a coating protects it from glass-filled resins. Beryllium copper inserts pull heat from hot spots.
- **Press size.** Clamp force is about 2 to 8 tons per square inch of the part's projected area, 4 to 5 for most parts. Presses run from under 5 to about 6,000 tons.
- **Cycle.** The mold closes, the resin is injected, holding pressure packs in more resin as it shrinks, the screw prepares the next shot while the part cools, then the mold opens and ejects the part.

**Thermoforming.** A heated plastic sheet is pulled or pressed over a mold and trimmed: cups, trays, blister packs and clamshells in thin sheet; panels, liners, and pallets in thick sheet. Molds are plaster, wood, plastic, or aluminum, and small vacuum formers make samples and prototypes.

**Blow molding.** A hot tube of plastic (the parison), or a molded blank, is inflated inside a mold to make a hollow part: bottles, containers, tanks. Variants are extrusion, injection, and injection stretch blow molding.

**Extrusion.** Melted plastic is pushed through a shaped die into a continuous profile: pipe and tubing, weatherstripping, window frames, film, sheet, and wire insulation. Parts have one constant cross section.

**Urethane casting.** A printed master, finished by hand, is cast into a silicone mold, and polyurethane resin is poured or vacuum-cast into the mold. Silicone molds are soft and wear out faster than metal molds; molds made from high-temperature-cured silicone last up to about 300 to 500 casts, room-temperature-cured ones fewer. One master can make several molds. Keep walls even so the resin fills and cures evenly. It suits tens to hundreds of parts that look and feel like molded ones.

## Metal

**CNC machining.** A cutter removes metal from a block. Design limits (recommended values):

| Feature | Rule |
| --- | --- |
| Pocket depth | At most 4 x its width; deeper than 6 x the tool diameter needs special tools |
| Inside vertical corners | Radius at least 1/3 of the pocket depth (the cutter is round) |
| Pocket floor corners | 0.5 mm, 1 mm, or sharp |
| Walls | At least 0.8 mm in metal, 1.5 mm in plastic |
| Drilled holes | Standard drill sizes; depth up to 4 x the diameter (10 x is typical, 40 x possible) |
| Threads | M6 or larger; thread length 1.5 to 3 x the diameter, plus 1.5 x the diameter unthreaded at the bottom of a blind tapped hole |
| Tolerance | About 0.1 mm as standard, 0.02 mm possible (ISO 2768 medium or fine) |

**Sheet metal.** Flat sheet is cut and bent. Bend radii come from the shop's tooling (common inside radii 0.030, 0.060, 0.090, and 0.120 in). Flanges are at least 4 x the material thickness long. Holes and other features within about 4 x the thickness of a bend can deform when it is bent. Holes are at least the material thickness in diameter.

**Die casting.** Molten aluminum, zinc, or magnesium is forced into a steel die. Zinc and magnesium run in hot-chamber machines and allow thinner walls; aluminum needs cold-chamber machines. Tolerances run about 0.003 to 0.005 in per inch. The dies are costly, so it pays above about 1,000 parts.

**Investment casting.** A pattern is coated in ceramic slurry to build a shell, then melted or burned out (burnout at about 870 to 1095 C), and metal is poured into the shell. Patterns are wax injected into a metal die, or printed: resin from SLA or DLP printers for fine detail, PLA where accuracy matters less. Holes are at least 1.6 mm across and about 1.5 x their diameter deep; sections run from 0.6 to 75 mm.

**Sand casting.** Metal is poured into a mold of bonded sand. The mold and cores can be printed directly in sand instead of packed around a pattern, which skips patternmaking and shortens lead time; printed cores also work in molds made from conventional patterns.

**Metal injection molding (MIM).** Fine metal powder in a wax and polymer binder is injection molded, the binder is removed, and the part is sintered to 96 to 99% density. Parts shrink about 15% in each direction during sintering, so the mold is cut oversize. It suits small, complex parts in quantity (best near 25 mm and 10 g, not over about 20 cm), with walls down to 0.1 mm.

**Metal powder bed fusion (DMLS, SLM).** A laser melts metal powder layer by layer. Faces at 45 degrees or more from the plate support themselves (55 for 316L stainless at one service); unsupported bridges stay at 2 mm or less; walls under 1 mm risk defects; enclosed powder needs escape holes of 2 to 5 mm, more than one per cavity. Supports anchor the part, carry heat to the plate, and are cut or machined off. Parts are usually stress relieved on the plate before removal.

**Metal binder jetting.** A binder glues metal powder, and the part is then sintered in a furnace. Parts shrink as much as 20%, depending on the metal, so models are scaled up by as much as 25%, more in Z. Walls are 0.75 to 25 mm thick (under 2 mm is fragile before sintering), and a wall's height is at most 4 x its width when it is under 1 mm thick, 8 x when thicker. Slots must be at least 0.5 mm wide to clear the powder. Overhangs sag in the furnace unless sintering supports or ceramic setters hold them.

## Ceramics

**Slip casting.** A liquid clay slurry (slip) is poured into a plaster mold; the plaster draws water out and a wall builds up in about 10 to 20 minutes; the rest is poured out, and the piece shrinks slightly and releases as it stiffens. The master that the plaster mold is made from can be printed, and a printed case or block mold can hold the plaster while it sets. Each plaster mold piece must be free of undercuts.

**Pressing.** Ceramic powder is compacted in a die and then fired; it suits flat and simple shapes in quantity.

**Ceramic printing.** Ceramic-filled resin (vat photopolymerization), ceramic paste (extrusion, also called robocasting), and binder jetting all make a "green" part that is debound and then sintered. More ceramic in the resin or paste means less shrinkage and a denser part; defects between layers can crack in debinding, and printed paste should dry slowly and evenly.

**Shrinkage.** Every ceramic shrinks in drying and firing, and the amount depends on the clay body and the firing. Slip-cast ware can dry-shrink as little as 1.5%, against 6 to 8% for stoneware throwing bodies; one maker's clay lost about 10% from forming to final firing. Measure the shrinkage of your own slip or body on a test bar, then scale the master by it.

## 3D Printing in Manufacturing

- **Prototypes and fit checks.** Printed parts with the production design rules, tested before tooling is cut (see `plastic-part-design.md`).
- **Printed mold inserts and bridge tooling.** Resin-printed injection mold inserts, held in a metal frame or a modular mold base, last from hundreds to thousands of shots in easy resins such as PP, PE, and TPE at up to about 250 C, and fewer in PA or PC. Give them 3 to 5 degrees of draft, uniform walls, vents, and walls of the mold itself thicker than 1 to 2 mm; keep the mold under 60 C, and expect longer cooling than in metal. They make short runs and early parts while the steel mold is built.
- **Conformal cooling.** Cooling channels that follow the shape of the cavity or core give more even cooling and shorter cycles. Printing makes channels that a drill cannot.
- **Jigs and fixtures.** A jig controls where a part or tool goes (a drill jig guides the bit); a fixture holds the work. Printed ones are quick to make and shaped to the part.
- **Casting patterns and molds.** Printed resin or PLA patterns for investment casting; printed sand molds and cores for sand casting; printed masters for silicone molds (urethane casting) and plaster molds (slip casting).
- **End-use parts.** Small batches, custom parts, and metal parts with internal channels or lattices that no other process makes, within the limits above.

## Sources

Read on 2026-12-17.

- Plastics: <https://www.3dsystems.com/quickparts/learning-center/injection-molding-basics>, <https://en.wikipedia.org/wiki/Thermoforming>, <https://en.wikipedia.org/wiki/Blow_molding>, <https://en.wikipedia.org/wiki/Plastic_extrusion>, <https://formlabs.com/blog/how-to-make-silicone-molds/>
- Metal: <https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/>, <https://protolabs.com/services/sheet-metal-fabrication/design-guidelines>, <https://www.xometry.com/capabilities/die-casting-services/>, <https://en.wikipedia.org/wiki/Investment_casting>, <https://en.wikipedia.org/wiki/Sand_casting>, <https://en.wikipedia.org/wiki/Metal_injection_molding>, <https://www.protolabs.com/media/bn1dvyuy/pl_3dp_dmls_design_guide_en.pdf>, <https://hlhrapid.com/knowledge/design-guide-metal-3d-printing/>, <https://desktopmetal.com/uploads/81-00239_Rev01_EN_Binder-Jet-Design-Guide.pdf>
- Ceramics: <https://digitalfire.com/glossary/slip+casting>, <https://digitalfire.com/project/coffee+mug+slip+casting+mold+via+3d+printing>, <https://pmc.ncbi.nlm.nih.gov/articles/PMC9508426>
- Printing in manufacturing: <https://formlabs.com/white-papers/low-volume-rapid-injection-molding-with-3d-printed-molds/>, <https://en.wikipedia.org/wiki/Conformal_cooling_channel>, <https://en.wikipedia.org/wiki/Jig_(tool)>, <https://en.wikipedia.org/wiki/Fixture_(tool)>
