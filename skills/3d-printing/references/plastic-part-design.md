# Plastic Part Design

Rules for the features of molded plastic parts, as they appear in consumer products and electronics: what each feature does, how to size it, and what goes wrong without the rule. A printed prototype that follows these rules can move to injection molding without a redesign. Sizes are given as a share of the nominal wall where the sources give them that way.

## Nominal Wall

The nominal wall is the thickness most of the part has; every other feature is sized from it.

| Resin | Wall range (in) | Wall range (mm) |
| --- | --- | --- |
| ABS | 0.045 to 0.140 | 1.14 to 3.56 |
| Acetal (POM) | 0.030 to 0.120 | 0.76 to 3.05 |
| Acrylic (PMMA) | 0.025 to 0.500 | 0.64 to 12.70 |
| Nylon (PA) | 0.030 to 0.115 | 0.76 to 2.92 |
| Polycarbonate (PC) | 0.040 to 0.150 | 1.02 to 3.81 |
| Polyethylene (PE) | 0.030 to 0.200 | 0.76 to 5.08 |
| Polypropylene (PP) | 0.035 to 0.150 | 0.89 to 3.81 |
| Polystyrene (PS) | 0.035 to 0.150 | 0.89 to 3.81 |

- Most molded walls are 2 to 4 mm; thin-wall molding goes down to 0.5 mm. A thinner wall uses less resin and cools faster, so it costs less per part.
- Keep the wall uniform. Where thick meets thin, the thick section is still cooling and shrinking after the thin one has set, which warps, twists, or cracks the part at the joint.
- When the thickness must change, make the change gradual, about 3 to 1 (a taper three times as long as the step), and keep the variation within 10% for high-shrink resins.
- Core out thick sections instead of filling them: hollow the inside and leave the nominal wall, with crossed ribs inside if it needs strength.

## Ribs and Connecting Ribs

A rib is a thin blade that stiffens a wall or supports a boss without thickening the wall. A connecting rib ties a boss to a side wall.

- Thickness 40 to 60% of the wall, never more than 2/3 of it. A thicker rib makes a thick spot where it meets the wall, and the far face sinks.
- Height at most 3 x the wall. Taller ribs are hard to fill and to eject.
- Spacing at least 2 x the wall, so the steel between ribs is not too thin to cool.
- A radius of 25 to 50% of the wall at the base, to spread stress without adding much mass.
- Ribs and bosses stay at or under 60% of the wall to avoid sink on the opposite face.

## Strengthening Gussets

A gusset is a triangular rib that braces a wall or boss against the floor.

- About 2 x the wall deep (along the floor), 4 x the wall tall, and 0.5 x the wall thick.
- Without it, a tall wall or boss flexes at its root and cracks there.

## Bosses

A boss is a round post that takes a screw, insert, or pin, or locates another part.

- Boss wall 40 to 60% of the adjoining wall. A boss as thick as the wall leaves a thick spot and sinks.
- Outside diameter about 2 x the inside diameter; for thread-forming screws use the pilot hole and outside diameter for the resin in `fasteners-and-threads.md`.
- Height under 3 x the outside diameter.
- Tie a boss to a nearby side wall with a connecting rib or gussets, instead of merging it into the wall: merging makes a thick section that sinks and voids.
- Core the boss through or deep enough that its wall stays near the nominal wall.

## Holes

- A hole along the line of draw is formed by a core pin and needs no side action. Through holes are formed where a core pin meets the other mold half (a shutoff).
- A hole across the line of draw is an undercut: it needs a side action, or the part needs a redesign so the hole opens along the draw (see Injection Molding Basics).
- Holes and windows break up the flow; the melt fronts that meet behind them leave knit lines, which are weaker. Keep holes out of areas that carry load where possible.

## Fillet Radii

- Inside radius at least 0.5 x the wall.
- Outside radius = inside radius + wall, so the corner keeps the nominal wall.
- Sharp corners and abrupt transitions lock stress into the part as it cools, which shows up later as warp, sink, cracking, or early failure. Radii also help the melt flow and the part eject.

## Draft

Draft is a taper on faces that slide against the mold as the part ejects.

- At least 0.5 degrees on faces along the line of draw; 2 degrees for most faces; 3 degrees at shutoffs and on lightly textured faces; 5 degrees or more for heavier textures.
- Texture on faces along the draw needs extra draft: about 1.5 degrees per 0.001 in (0.025 mm) of texture depth. Faces at an angle away from the draw need none.
- Without draft, faces drag and scuff on ejection, and the part can stick in the mold.

## Snap Fits

A cantilever snap is an arm with a hook that bends as the parts go together and springs back behind a catch.

- **Strain.** For a straight arm of constant section, the strain at the root is epsilon = 1.5 y t / L^2, where y is the deflection (the hook's undercut), t the thickness at the root, and L the arm length. Tapering the arm toward the tip spreads the strain along it.
- **Allowable strain, molded.** For one brief snap, partially crystalline resins (PP, PE, POM, PA, PBT) can be strained almost to their yield point, amorphous resins (PC, ABS, PS) to about 70% of their yield strain, and glass-filled resins to about half their elongation at break; take the yield strain from the resin's data sheet. Bayer's guide gives 4% for unfilled PC and 2.5% for a PC/ABS blend.
- **Repeated use.** For a snap that is opened and closed often, use about 60% of the one-time figure.
- **Printed parts.** Fictiv lists printed PLA at 4 to 8% and advises halving the allowable strain for a Z-axis cantilever, an arm printed standing up. Print the arm with its length along the bed, so its bending stress runs along the layers.
- **Catch.** The catch is a window or ledge on the other part. Its edge and the hook's back face decide how hard the snap is to undo.

## Doghouses

A doghouse is a small box molded on the inside of a panel together with it: a floor (the panel), a ceiling, two side walls, and an end wall, with an entry slot. A pin or clip slides in through the slot and is held there, and the panel is then pushed onto a hole in the mating part, such as a door's sheet metal. The ceiling and walls usually form an undercut, so the mold needs a lifter or slide to release it.

## Locators

A locator is a boss or pin that positions a mating part in a hole on the other part. To fix a part in the plane, use one round pin in a round hole for position and a second pin in a slot, or a diamond-shaped pin, for the angle. Two round pins in two round holes over-constrain the part: the spacing tolerance makes them fight each other.

## Clip Towers

A clip tower is a mounting extension on the hidden (Class B) side of a molded panel that takes a retaining clip, so the panel clips to a frame or another panel with no visible fastener. Pointing it along the line of draw keeps it free of side actions; it adds thickness behind the panel while leaving only a small mark on the visible face.

## Injection Molding Basics

**Mold halves.** The A half (A side) is fixed to the stationary platen, holds the sprue bushing, is usually called the cavity side, and forms the outside (cosmetic) faces; it seldom has moving parts. The B half moves; it holds the cores, the ejector pins, and the side actions, and forms the inside of a cosmetic part. "Upper" and "lower" depend on how the mold is mounted.

**Line of draw and parting line.** The line of draw is the direction the halves pull apart. The parting line is where the halves meet on the part; every part has one, and it can follow a complex surface around the part's outline. Lines also appear where side actions, inserts, and shutoffs meet. The melt flows toward the parting line, because air vents there.

**Undercuts.** A feature that blocks the part from leaving along the line of draw is an undercut: a side hole, a hook, a window. Ways to deal with one, cheapest first:

- Turn the part, or move the parting line so it passes through the undercut.
- A telescoping (sliding) shutoff: steel from one half reaches through the part to the other, which forms clip and hook features with no moving mold parts; give the sliding faces at least 3 degrees of draft.
- A bumpoff: the part flexes off a small, well-rounded undercut on ejection; suits soft resins such as LDPE, TPE, and TPU.
- A side action: a slide driven by an angle pin and held closed by a heel; it moves out sideways before ejection. A lifter does the same from inside the part. Each adds mold cost and a line on the part.
- A hand-loaded insert (pickout): ejected with the part and put back by hand each cycle; fine for prototypes.
- Drill or machine the feature after molding, which can cost less than a complex mold.

**Gates.** The gate is where the melt enters the cavity. Gates are trimmed automatically when the mold opens or by hand afterwards.

| Gate | Where it fits | Mark it leaves |
| --- | --- | --- |
| Edge gate | The most common; flat parts with medium or thick walls | A scar on the parting line |
| Sub (tunnel) gate | Trimmed automatically by the ejector pins; can be placed away from the parting line | A pin-sized scar |
| Hot tip gate | Hot runner molds only; the top of round or conical parts | A small raised nub |
| Direct (sprue) gate | Trimmed by hand; one large round part per mold; low molded-in stress | A large scar |

Put the gate at the thickest section, so it can pack the part and avoid voids and sink; away from cores and pins; where its stress and mark do not matter; and where the flow path to the far end is short. A large part may need a second gate.

**Sink.** A thick section cools from the outside in; its center shrinks last and pulls the surface down into a dimple. It also happens behind ribs, bosses, and corners where they meet the wall. Keep ribs and bosses at 60% of the wall or less, core out thick areas, and use texture to hide minor sink.

**Warp.** Uneven walls and uneven mold cooling make parts of the part shrink at different times, so it bows or twists.

**Shrink.** Every resin shrinks as it cools, from about 0.001 to 0.060 in/in, most between 0.004 and 0.021 in/in. The mold is cut larger by the resin's shrink rate, and critical dimensions are left "steel safe" so they can be corrected by removing steel after the first shots.

**Clamp force.** About 2 to 8 tons per square inch of the part's projected area, 4 to 5 for most parts; stiffer resins need more.

## Common Molding Defects

| Defect | What it looks like | Main causes |
| --- | --- | --- |
| Blister | A raised or layered patch on the surface | Mold or resin too hot; poor cooling or a failed heater |
| Burn mark | Dark brown or black spots, usually far from the gate | Air trapped with no vent; injecting too fast |
| Color streak | A local change of color | Colorant not mixed in, or the colorant ran out |
| Delamination | Thin flaky layers in the wall | Two resins that do not bond mixed together; the part is weak |
| Flash | A thin fin past the part's edge | Damaged mold, too much resin or speed, too little clamp force, or dirt on the shutoff |
| Embedded particle | A speck of burnt or foreign material | Dirty mold, resin, or barrel; too much shear heat |
| Flow marks | Wavy lines of a different shade | Injecting too slowly, so the melt cools on the way |
| Jetting | A snake-like mark from a jet of melt | Gate or runner shape; injecting too fast |
| Degradation | Discolored or brittle resin | Wet resin, or the barrel too hot |
| Sink mark | A dimple over a thick area | Holding pressure or time too low; cooling too short |
| Short shot | The part is not fully formed | Too little resin, or injection speed or pressure too low |
| Splay | Silver streaks fanning from the gate | Moisture in the resin; dry it properly |
| Stringing | A thread of resin carried into the next part | Nozzle too hot; the gate has not frozen |
| Void | A bubble inside a thick section | Holding pressure too low; the mold halves out of line |
| Knit (weld) line | A line where two melt fronts met | Melt or mold too cold, so the fronts do not fuse |
| Warp | The part is bent or twisted | Cooling too short, resin too hot, or the mold cooled unevenly |

## Designing a Printed Prototype for Molding

When a printed part stands in for a future molded part, model it as the molded part:

- Keep the nominal wall, the rib and boss shares, the gussets, and the radii, even though a printer could make the part solid. A solid printed prototype is stiffer than the molded part will be, so a test passes that the molded part fails.
- Add draft and pick a line of draw and parting line now. Features that need side actions show up early, while they are cheap to change.
- Use thread-forming screw bosses, inserts, or snap fits sized for the production resin, then check them in the printed material with its own limits (printed snap arms bend best along the layers).
- Print the cosmetic (A side) faces facing up or vertical, so layer marks do not hide sink or flow problems you would want to see.

## Asset Table

The STL files in `assets/`, in millimeters, each lying in its print orientation on z = 0. They were built in FreeCAD from the rules in this file and in `fasteners-and-threads.md` (nominal wall 2.0 unless noted), and every file is a closed mesh. Draft is left off so the faces stay square for measuring; add it when the part goes to a mold.

| File | What it shows | Main dimensions (mm) | Rule it follows |
| --- | --- | --- | --- |
| `wall-with-ribs.stl` | Nominal wall with two ribs and a connecting rib tied into a side wall | Floor 60 x 40 x 2.0; ribs 1.0 thick, 5.0 tall, 0.5 base radius, 10.0 apart; side wall 10.0 tall | Ribs 50% of the wall, 2.5 x the wall tall (at most 3 x), base radius 25% of the wall, spacing 5 x the wall (at least 2 x) |
| `screw-boss-gusseted.stl` | Boss for a 2.5 mm thread-forming screw with three gussets and a connecting rib to the side wall | Wall 2.5; pilot 2.0, boss 5.0 outside, 12.0 tall; gussets 5.0 deep x 10.0 tall x 1.25; rib 1.25 x 7.5 tall; counterbore 2.5 | Pilot 0.8 x d, outside 2 x d, screw-in 2 x d (ABS row); boss wall 1.5 = 60% of the wall; height under 3 x the outside; gussets 2, 4, and 0.5 x the wall |
| `heat-set-insert-boss.stl` | Boss for an M3 x 5.7 heat-set insert in a printed part | Hole 4.0, 6.7 deep; boss 7.2 outside, 8.0 tall; floor 2.0 | CNC Kitchen sheet: hole 4.0, wall at least 1.6, blind hole at least L + 1. A molded boss would take an ultrasonic insert and the 40 to 60% wall rule |
| `corner-gusset-bracket.stl` | L bracket with inside and outside radii, two gussets, and M3 holes | Legs 25 long, 30 wide, 2.0 thick; radii 1.0 inside, 3.0 outside; gussets 4.0 deep x 8.0 tall x 1.0; holes 3.4 | Inside radius 0.5 x the wall; outside = inside + wall; gussets 2, 4, and 0.5 x the wall; ISO 273 medium M3 holes |
| `snap-fit-hook.stl` | Cantilever snap hook, printed on its side with the arm along the bed, so its bending stress runs along the layers | Arm 15.0 long, 1.5 thick, 6.0 wide; undercut 1.0; 30-degree lead-in | Root strain 1.5 y t / L^2 = 1.0%, under the one-time and repeated-use limits for PC, PC/ABS, and printed PLA |
| `snap-fit-catch.stl` | Window the hook catches in | Wall 2.0; window 6.6 x 3.5 | Hook width plus the 0.3 FDM gap on each side |
| `doghouse.stl` | Doghouse on a panel for a clip or pin, with an entry slot; prints standing, so it needs no supports | Panel 40 x 30 x 2.0; walls, ceiling, and end wall 1.2; inside 9.0 wide x 4.0 deep x 12.0 long; slot 4.0 wide x 8.0 | Walls 60% of the panel wall |
| `clip-tower.stl` | Hollow clip tower on the hidden side of a panel, with a slot for a retaining clip | Panel 40 x 40 x 2.0; tower 14.0 x 10.0, 12.0 tall; walls and top 1.2; slot 8.0 x 4.0 | Walls 60% of the wall; points along the line of draw, so no side action |
| `locator-pin.stl` | Cored locator pin | Pin 4.0 outside, cored 1.6, 6.0 tall, 0.5 tip chamfer; plate 2.0 | Pin wall 1.2 = 60% of the wall; height under 3 x the outside |
| `locator-socket.stl` | Socket boss for the locator pin | Hole 4.6 through; boss 7.0 outside, 6.0 tall; 0.5 lead-in; plate 2.0 | Pin plus the 0.3 FDM gap on each side; boss wall 60% of the wall |
| `pcb-standoffs.stl` | Enclosure floor with four circuit board standoffs for 2.5 mm thread-forming screws | Floor 70 x 50 x 2.5; standoffs 5.0 outside, pilot 2.0, 6.0 tall, on 60 x 40 centers; counterbore 2.5 | As the screw boss (ABS row); boss wall 60% of the wall |
| `lid-lip.stl` | Lid with a lip that fits the base's groove; prints top face down | 50 x 40 x 2.0; lip 1.0 wide x 2.0 tall | Groove width less the 0.3 FDM gap on each side; 0.5 clear of the groove bottom |
| `base-groove.stl` | Open box with a groove in a thickened rim | 50 x 40 x 15; wall and floor 2.0; corner radii 3.0 outside, 1.0 inside; rim 3.6 wide with a 45-degree underside; groove 1.6 wide x 2.5 deep | Radius rule at the corners; groove flanks 1.0 (50% of the wall); the 45-degree underside makes the thickness change gradual and prints without supports |
| `hex-nut-pocket.stl` | M3 nut pocket over a clearance hole | Block 16 x 16 x 8; pocket 6.1 across flats, 3.0 deep; hole 3.4 | ISO 4032 M3 nut (5.5 across flats, 2.4 high) plus the 0.3 FDM gap on each side; ISO 273 medium hole |
| `print-in-place-hinge.stl` | Two leaves and a captive pin that print assembled; prints standing | Knuckles 7.0 across; pin 3.0 in a 3.6 bore; 45-degree knuckle faces; leaves 25 x 2.0; 18.85 tall | 0.3 FDM gap between every pair of moving surfaces; 45-degree faces print without supports |

## Sources

Read on 2026-12-17.

- Walls, ribs, gussets, bosses, radii, and draft: <https://protolabs.com/services/injection-molding/plastic-injection-molding/design-guidelines>, <https://www.protolabs.com/resources/design-tips/injection-molding-basics/>, <https://www.protolabs.com/resources/design-tips/plastic-boss-design-on-molded-parts/>, <https://www.protolabs.com/resources/design-tips/cutting-corners-on-injection-molded-parts/>, <https://xcentricmold.com/?p=2330>, <https://www.fictiv.com/articles/draft-and-texture-in-plastic-injection-molded-parts>
- Snap fits: <https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf>, <https://www.fictiv.com/articles/how-to-design-snap-fit-components>
- Doghouses, clip towers, and locators: <https://patents.google.com/patent/US7178855>, <https://patents.google.com/patent/US9802552>, <https://patents.google.com/patent/US8889246>, <https://www.carrlane.com/engineering-resources/technical-information/manual-workholding/locating-devices/locating-pins>, <https://us.misumi-ec.com/blog/locating-pin-alignment-concerns/>
- Molds, gates, undercuts, defects, and terms: <https://www.3dsystems.com/quickparts/learning-center/injection-molding-basics>, <https://www.protolabs.com/resources/manufacturing-glossary/>, <https://www.protolabs.com/resources/design-tips/6-ways-to-achieve-undercut-success-in-molded-parts/>, <https://en.wikipedia.org/wiki/Injection_moulding>, <https://patents.google.com/patent/US5922367>, <https://www.mcmaster.com/products/gibs/>
