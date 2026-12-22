# Glossary

Terms across 3D printing, slicing, CAD, fasteners, molding, and production, in alphabetical order.

| Term | Meaning |
| --- | --- |
| 3MF | A mesh file format that stores units (millimeters by default), several objects, their placement on the plate, and materials; slicers add their settings as metadata. |
| A side | The mold half fixed to the stationary platen. It holds the sprue bushing, so the melt enters on this side, and it is usually the cavity side that forms the outside, cosmetic faces. Whether it is the "upper" half depends on how the mold is mounted. |
| Absolute and relative extrusion | Whether each `E` value in G-code is a position (`M82`) or a distance from the last move (`M83`). |
| Angle pin (horn pin) | A slanted pin that pushes a slide out as the mold opens and back as it closes. |
| Arc fitting | A slicer option that replaces short straight moves with `G2` and `G3` arcs; some firmware and viewers do not handle arcs. |
| B side | The moving mold half. It holds the cores, ejector pins, and side actions, and forms the inside of a cosmetic part. |
| Bed leveling | Setting the bed parallel to the nozzle's path, by hand or with a probe (`G29`). |
| Bed-slinger | An FDM printer whose bed moves in one horizontal axis. |
| Binder jetting | Printing that glues powder (metal, sand, or ceramic) with a liquid binder; metal parts are then sintered and shrink. |
| Boss | A round post on a molded part that takes a screw, insert, or pin, or locates another part. |
| Bridge | A printed span between two supports with nothing under it; it sags if it is too long. |
| Bridge tooling | A short-life mold (printed or aluminum) that makes early parts while the production mold is built. |
| Brim | Extra first-layer lines around a part's base that help it stay on the bed. |
| Bumpoff | A small, rounded undercut that the part flexes past as it ejects, with no moving mold parts. |
| Cavity | The hollow in the mold that the part fills; also used for the A half that forms the outside of the part. |
| Clearance hole | A hole the screw passes through without engaging; ISO 273 gives fine, medium, and coarse sizes. |
| Clip tower | A mounting post on the hidden side of a molded panel that takes a retaining clip. |
| Conformal cooling | Mold cooling channels that follow the shape of the cavity or core, often made by metal printing. |
| Core | The mold part that forms the inside of a hollow part, normally on the B side. |
| Core out | Hollowing a thick section so the wall stays near the nominal wall. |
| CoreXY | An FDM motion system where two belts move the head in X and Y and the bed moves only in Z. |
| Counterbore | A flat-bottomed recess that sinks a screw head below the surface. |
| Countersink | A conical recess for a flat-head screw, or a chamfer at a hole's edge. |
| Debinding | Removing the binder from a molded or printed powder part before sintering. |
| Diametral clearance | The difference between hole and pin (or nut and bolt) diameters; the gap on each side is half of it. |
| Doghouse | A small molded box with an entry slot on the back of a panel that holds a clip or pin. |
| Draft | A taper on faces that slide against the mold, so the part ejects without dragging. |
| Ejector pin | A pin in the B side that pushes the part out of the mold. |
| Elephant's foot | A first layer squeezed wider than the layers above it, which narrows holes at the bed. |
| Engagement | The length of thread that a screw has in the part or nut. |
| FDM (FFF) | Fused deposition modeling (fused filament fabrication): a hot nozzle lays down melted plastic filament. |
| Fillet | A rounded inside or outside edge. |
| Firmware flavor | The G-code dialect a printer's firmware accepts (Marlin, Klipper, RepRapFirmware). |
| Fixture | A device that holds the work in place for machining, assembly, or inspection. |
| Flash | A thin fin of resin that leaks into a gap at the parting line. |
| G-code | The line-by-line commands (moves, temperatures, fans) that a slicer writes for one printer. |
| Gate | The opening where melt enters the mold cavity (edge, sub, hot tip, direct). |
| Gibs | Replaceable wear and bearing strips that a mold or die slide runs on. Sometimes misspelled "gibbs". |
| Green part | A printed or molded powder part still held together by binder, before sintering. |
| Gusset | A triangular rib that braces a wall or boss to a floor. |
| Hand load (pickout) | A loose mold insert that is ejected with the part and put back by hand each cycle. |
| Heat-set insert | A knurled metal thread pressed into a hole with heat so the plastic melts around it. |
| Heel | The block that holds a slide forward against injection pressure while the mold is closed. |
| Homing | Moving each axis to its end switch so the printer knows where it is (`G28`). |
| Infill | The internal fill pattern of a printed part, inside its perimeters. |
| Investment casting | Casting metal into a ceramic shell built around a pattern that is then melted or burned out. |
| Jig | A tool that controls where a part or a tool goes, such as a drill guide. |
| Knit line (weld line) | A weak line where two melt fronts meet, often behind a hole. |
| Layer height | The thickness of each printed layer. |
| Lifter | A mold part that forms an undercut from inside the part and moves clear of it as the part ejects. |
| Line of draw | The direction the mold halves pull apart; faces along it need draft. |
| Locator | A pin or boss that positions a mating part. |
| Major diameter | The largest diameter of a thread: the screw's crest, the nut's root. |
| Manifold (watertight) | A mesh in which every edge joins exactly two faces, so it encloses a volume. |
| mDNS (`.local` name) | Multicast DNS: a computer on the local network announces a name such as `octopi.local`, so other computers reach it without knowing its IP address. When a name does not resolve, use the IP address from the router. |
| Metal injection molding (MIM) | Molding metal powder in a binder, then debinding and sintering the part. |
| Minor diameter | The smallest diameter of a thread: the screw's root, the nut's crest. |
| Naked edge | An edge used by only one face, leaving a hole in a surface or mesh. |
| Nominal wall | The main wall thickness of a molded part, from which ribs and bosses are sized. |
| Normal | The direction a mesh face points; every normal points outward on a correct mesh. |
| Nut pocket (nut trap) | A hexagonal recess that holds a nut in a printed part. |
| Object labels | Comments or commands a slicer writes around each object's moves (`; printing object`, `M486`, `EXCLUDE_OBJECT_START`), so a host or the firmware can cancel one object and keep printing the others. |
| Overhang | A face that leans out past the layer below; past about 45 to 60 degrees from vertical it needs support. |
| Parting line | The line on the part where the mold halves meet. |
| Perimeter (wall) | An outline loop printed around each layer; the number of perimeters sets the wall's strength. |
| Pitch | The distance from one thread crest to the next, in millimeters for metric threads. |
| Print host (print server) | Software between the slicer and the printer, such as OctoPrint, or Moonraker with Mainsail or Fluidd for Klipper, that stores G-code, sends it to the printer, and shows progress in a browser. |
| Print-in-place | Parts that print already assembled, with gaps that let them move off the bed. |
| Purge (prime) line | A line extruded at the start of a print to fill the nozzle before the part begins. |
| Raft | A printed base under a part that it peels off after printing. |
| Retraction | Pulling filament back before a travel move, so the nozzle does not ooze. |
| Rib | A thin wall that stiffens a molded part without thickening its wall. |
| Runner | The channel that carries melt from the sprue to the gates. |
| Shrink rate | How much a resin shrinks as it cools, in inches per inch; the mold is cut larger by it. |
| Shutoff | Where the two mold halves touch through the part to form a through hole. |
| Side action (slide) | A mold part that moves sideways to form an undercut and retracts before ejection. |
| Sink | A dimple over a thick section that shrank as it cooled. |
| Sintering | Heating a powder part below melting so the particles fuse; the part shrinks. |
| Skirt | A loop printed around the parts on the first layer, away from them, to start the flow. |
| SLA, MSLA | Resin printing that cures liquid resin with a laser (SLA) or a masked screen (MSLA). |
| Slicer | Software that turns a mesh and a printer profile into G-code. |
| Slip casting | Pouring liquid clay into a plaster mold that draws water from it to build a wall. |
| SLS, MJF | Powder bed processes that fuse nylon powder with a laser (SLS) or with a fusing agent and heat (MJF). |
| Snap fit | A joint where a flexible hook deflects and springs back behind a catch. |
| Sprue | The channel from the machine nozzle to the runner. |
| SSH | Secure Shell: a command line on another computer over the network (`ssh <user>@<host>`). Print host computers accept it for reading logs, copying files, and changing settings. |
| Steel safe | Leaving extra steel where a dimension may need correcting, since removing steel is easier than adding it. |
| STEP | A CAD exchange format with exact surfaces, not a mesh. |
| STL | A mesh file of triangles with no units, colors, or placement; binary STL is smaller than ASCII. |
| Support | Printed material that holds up overhangs and is removed afterwards. |
| Tap drill | The drill size for a hole that will be tapped with a thread. |
| Thread-forming screw | A screw that forms its thread by displacing plastic in a plain hole. |
| Topological naming problem | In parametric CAD, features attached to faces by name can jump to other faces when the model changes. |
| TPI | Threads per inch, for inch threads. |
| UNC, UNF, UNS | Unified inch thread series: coarse, fine, and special. |
| Undercut | A feature that blocks the part from leaving the mold along the line of draw. |
| Vestige | The small stub left where the gate was cut from the part. |
| Warp | A part bending or twisting as uneven areas cool and shrink at different times. |
