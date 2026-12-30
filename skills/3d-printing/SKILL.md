---
name: 3d-printing
description: 'Design 3D-printable parts and assemblies, and model them in FreeCAD, Blender, SketchUp, SOLIDWORKS, Autodesk Inventor, Rhino, OpenSCAD, or other CAD software. Use when asked to model a part for printing; size clearances for parts that assemble or move right off the print bed; add clearance holes, tapped or printed threads, heat-set inserts, nut traps, or screw bosses for UNC, UNF, or ISO metric fasteners; export STL, 3MF, or STEP; check a mesh; slice one or more models into a print-ready G-code file with a slicer command line; set up, reach, or upload to a print host such as OctoPrint, or Klipper with Moonraker, Mainsail, or Fluidd; or choose a printer, slicer, material, or process (FDM, resin, SLS, metal). Also covers molded plastic part features (nominal wall, ribs, gussets, bosses, snap fits, doghouses, locators, clip towers) and taking printed prototypes to injection molding, metal, or ceramic production. Bundles STL models of common molded features from consumer products and electronics.'
---

# 3D Printing

Design parts that print, fit, and fasten, model them in the CAD program at hand, and turn them into G-code that is checked for one named printer before anyone prints it. The same rules carry a printed prototype toward injection molding, metal, or ceramic production.

## When to Use This Skill

- Model a part, a set of parts, or an enclosure for 3D printing, in a CAD program or from code.
- Size gaps so parts slide, turn, snap, or press together straight off the print bed.
- Add a hole for a fastener: clearance hole, heat-set insert, tapped hole, printed thread, nut pocket, or screw boss.
- Export STL or 3MF, check a mesh, or slice one or more models into one G-code file.
- Choose a process, printer, slicer, or material, or read a G-code file.
- Choose or set up a print host (OctoPrint, Klipper with Moonraker and Mainsail or Fluidd, PrusaLink, Duet Web Control), match the G-code to it, or upload a checked file to OctoPrint or Moonraker.
- Design a prototype that will later be injection molded, cast, machined, or fired.

## Workflow

1. **Requirements.** Ask for what is missing: what the part does, the parts it mates with, loads and temperatures, quantity, the process and printer (bed size, nozzle, firmware), the material, and the user's CAD program. G-code works only on the printer it was made for, so never guess the printer.
2. **Process.** FDM for most prototypes and fixtures; resin (SLA, MSLA) for fine detail; SLS or MJF for nylon parts that need no supports; metal powder bed fusion for metal parts. Each process sets its own gaps and minimum sizes.
3. **Sizes.** Take fits, holes, and fastener sizes from the tables here and in the references. Keep standard values as published.
4. **Model.** Use the user's CAD program (see Modeling Route by Program). Work in millimeters. Model each part as one closed solid.
5. **Export.** Binary STL or 3MF in millimeters for printing; STEP for exchange with other CAD programs. STL has no units; 3MF stores units and can hold several placed parts.
6. **Check the mesh** with `scripts/check-stl.py`: closed (every edge shared by exactly two faces), normals outward (a cavity's inner surface faces into the cavity), one shell per part with no two shells touching or crossing and no shell crossing itself, no face with zero area, the size as designed, inside the build volume.
   For mating parts, measure critical features on the exported STL. `--size` checks the bounding box. Two holes on the same Y at X = −20.04 and +20.04 mm each sit within 0.05 mm of their nominal positions (−20 and +20 mm), yet their 40.08 mm spacing fails a 40 ± 0.05 mm requirement. If the spacing is wrong, correct the model and export again. Report any dimension you cannot verify.
7. **Slice.** Run a slicer from its command line with the printer's profile. Use a previously nonexistent output path for each run and require that this invocation creates a non-empty file before checking it; an old G-code file must not stand in for a failed slice. Several parts can share one plate and one G-code file.
8. **Check the G-code** with `scripts/check-gcode.py`, which runs the list in Slicing to G-code, then hand the file to the person with its output. When the user asks, upload it to their print host with the start option off, and start it only as Print Hosts allows.

Safety rules:

- Never send G-code commands to a printer. Upload a checked file to a print host only when the user asks, with the start option off, and call only the host calls listed in `references/print-hosts.md`. Start a print only when the user's own instructions say to print that file on that printer and every item in that file's Starting a Print holds; otherwise a person starts it.
- Never write part G-code by hand. G-code drives heaters and motors; only a slicer with the printer's profile makes it.
- Never invent temperatures or add commands that change firmware settings. Temperatures come from the printer and filament profile.

## Fits and Clearances

Gaps are between two surfaces. A pin in a hole has the gap on both sides, so the hole diameter is the pin diameter plus twice the gap.

| Process | Moving and print-in-place parts (mm) | Other fits (mm) | Thinnest wall (mm) | Holes and openings (mm) |
| --- | --- | --- | --- | --- |
| FDM, 0.4 mm nozzle | At least 0.3 (Prusa); 0.5 (University of Zurich guide) | No general value; print a test | One perimeter, about 0.45, does not print; 0.8 recommended | Features and holes at least 2.0 |
| SLA | 0.5 (Hubs); 0.4 on a Formlabs Form 4 | Assembly 0.2, push fit 0.1 (Hubs) | Not given | Drain holes at least 3.5 |
| SLS, PA12 | Running clearance 0.3 | Not given | 0.8 | Escape holes at least 3.5 |
| MJF | Print-in-place at least 0.7, or 0.3 when walls are under 3 | Assembled after printing 0.4 | Not given | Not given |

On FDM printers:

- Vertical holes print undersized by an amount that depends on the printer, material, and settings. For a hole that matters, print a test coupon with the same settings and measure it. Then model the hole larger by the shortfall, or set the slicer's hole compensation: `xy_hole_compensation` in OrcaSlicer, `hole_xy_offset` in Cura. PrusaSlicer's `xy_size_compensation` grows or shrinks the whole outline, so it changes outside sizes too. For a critical hole, print it undersized and drill it to size.
- The first layer spreads (elephant's foot), which narrows holes at the bed and makes mating faces bind. Chamfer the bed edge of holes and mating faces, or set `elefant_foot_compensation` (PrusaSlicer and OrcaSlicer spell it that way) or a negative `xy_offset_layer_0` (Cura).
- Curved surfaces export as facets and can print as polygons. Export with a fine enough mesh that round holes and pins stay round.

## Holes and Fasteners in Printed Parts

| Method | Use it when | Size it (mm unless marked) |
| --- | --- | --- |
| Clearance hole | The screw passes through this part | ISO 273 fine, medium, coarse: M3 3.2, 3.4, 3.6; M4 4.3, 4.5, 4.8; M5 5.3, 5.5, 5.8. FDM holes print small, so start from medium. Inch: close or free drill, such as #27 (0.1440 in) or #25 (0.1495 in) for #6 |
| Heat-set insert | Metal threads that survive many assemblies | Hole from the insert maker's sheet. CNC Kitchen M3: hole 4.0, wall around it at least 1.6, blind depth at least the insert length plus 1 |
| Tapped hole | A few assemblies; tap after printing | Tap drill: M3 2.5, M4 3.3, M5 4.2, M6 5.0. Print enough perimeters that the tap cuts solid plastic |
| Printed thread | Large coarse threads: caps, knobs, fit tests | M8 or larger with a 0.4 mm nozzle; see the next section |
| Hex nut pocket | Strong metal threads without an insert tool | ISO 4032 across flats plus the gap on each side (M3 5.5, M4 7.0, M5 8.0), depth at least the nut height (M3 2.4, M4 3.2, M5 4.7) |
| Thread-forming screw into a boss | Molded-style parts with few reassemblies | Pilot hole about 0.8 x d (0.70 to 0.85 x d by resin), boss outside diameter about 2 x d, engagement at least 2 x d, a counterbore at the top so the boss does not crack |

A socket head cap screw (ISO 4762) counterbore is the head diameter plus twice the gap, at least the head height deep (heads: M3 5.5 x 3, M4 7.0 x 4, M5 8.5 x 5). Tables from M2 to M16 and #0 to 1-1/2 inch are in `references/fasteners-and-threads.md`.

## Printing a Bolt and a Threaded Hole

The pattern for any printed thread pair, such as a bolt and a base block with a threaded hole:

- **Size.** Threads under about M5 do not print well with a 0.4 mm nozzle. Use M8 or larger with the coarse pitch: M8 x 1.25, M10 x 1.5, M12 x 1.75.
- **Clearance.** Choose a diametral clearance and split it between the parts. Start at 0.6 mm: the bolt 0.3 mm under nominal and the hole 0.3 mm over. That leaves 0.3 mm on each side measured radially, but only about 0.15 mm measured square to the 60-degree flanks. The FreeCAD Fasteners workbench 3D-printer defaults (screw 0.99 d - 0.05, nut 1.03 d + 0.10) come to 0.63 mm at M12. It is a starting value for a fit test; loosen it if the test binds.
- **Orientation.** For a fit test, stand the bolt on its head so the thread is round all the way around. For a bolt that carries load, print it lying down on a flat cut along one side: bolts printed standing break along the layers, and in one hobby torque test a screw printed lying down held about twice the torque of the best one printed standing. Lay the base flat with its hole vertical.
- **Ends.** Countersink both ends of the threaded hole (the bed side clears elephant's foot, the top guides the bolt in), and chamfer the bolt tip.
- **Length.** Make thread lengths a whole number of turns, a multiple of the pitch, so the swept thread ends cleanly.
- **Plate.** Put both parts on z = 0 with room between them (the tested script uses 10 mm), on one plate, and slice them into one G-code file.

`references/cad-software.md` holds a tested FreeCAD script that builds an M12 bolt and base this way, checks both solids, and writes one STL per part and a 3MF plate. Its lessons apply in any CAD program:

- Fuse the thread ridge to the core with a small tolerance (a fuzzy fuse).
- Check every boolean result for validity and a single solid. A cut can fail at one exact size; nudge the chamfer by 0.05 mm and try again.
- Measure the exported mesh, not the solid's bounding box, which can be loose around swept surfaces.

FreeCAD's PartDesign Hole can also model the internal thread: `ThreadType = "ISOMetricProfile"`, `ThreadSize = "M12x1.75"`, `ModelThread = True`, `UseCustomThreadClearance = True`, and `CustomThreadClearance` (diametral, mm).

## Orientation and Placement

- FDM parts are weaker across layers than along them. Orient a part so its main load runs along the layers: snap arms and hooks lie along the bed, and pegs that take side loads lie down.
- Overhangs up to 45 to 60 degrees from vertical print without supports, depending on part cooling and nozzle size. Steeper faces need supports, a chamfer, or another orientation.
- Bridges sag unless they are under about 5 mm. A horizontal hole has an overhanging top; a teardrop or diamond-shaped top prints without supports.

## Parts That Assemble or Move off the Bed

- **Print-in-place hinges and captive parts.** Keep the process gap (FDM at least 0.3 mm) between every pair of moving surfaces, including at the first layer, where elephant's foot can fuse them. Keep supports out of the gaps. Test the gap with a small coupon before printing a large assembly.
- **Snap fits.** For a straight cantilever of constant section, the strain at the root is epsilon = 1.5 y t / L^2 (y deflection, t thickness at the root, L arm length). Keep it under the resin's allowable strain for one brief deflection from the resin maker (molded PC 4%, PC/ABS 2.5% in Bayer's guide), and use about 60% of that for a snap that is used again and again. Print the arm with its length along the bed, never standing up, so its bending stress runs along the layers; an arm printed standing (along Z) gets half the allowable strain.
- **Locators.** A pin or boss on one part and a socket on the other align the parts before fasteners go in. Give the pin the sliding gap for the process.
- **Enclosures.** A lip on the lid and a groove in the base locate the lid; standoffs hold a circuit board off the floor.

## Modeling Route by Program

| Program (version) | How an agent drives it | Export for printing | Gotcha |
| --- | --- | --- | --- |
| FreeCAD 1.1 (26.3 is current) | Python, run headless with `freecadcmd script.py` | `Mesh.export([objs], "part.stl")`, or `.3mf` for several parts; `MeshPart.meshFromShape` sets mesh fineness | A boolean can fail at one exact size: check `isValid()` and the solid count. `Shape.BoundBox` can be loose; measure the mesh. `freecadcmd` exits 0 even when the script fails, so check the output files. API depth: the freecad-scripts skill |
| Blender 5.3 | bpy, headless with `blender -b --factory-startup --python-exit-code 1 -P script.py` | `bpy.ops.wm.stl_export` (4.1 and later) | With `scale_length = 0.001` and millimeters, keep `use_scene_unit=False` on export, or the file comes out 1000 times too small. Meshes must be closed; the 3D Print Toolbox extension checks them |
| SketchUp 2027 | Ruby API inside the app (`Entities#add_face`, `Face#pushpull`); lengths are inches, so write `5.mm` | Built-in STL export, or `Model#export` with `:units` and `:format` | Faces with edges under about 1/1000 inch do not form: edit a scaled-up copy of the component, then delete the copy. Check solids with `ComponentDefinition#manifold?` |
| SOLIDWORKS 2027 | VBA macros (`.swp`) or VSTA | STL (binary, deviation and angle tolerance) or 3MF | Hole Wizard threads are cosmetic only; a printed thread needs the Thread feature. STL output moves to positive space unless told not to (`swSTLDontTranslateToPositive`) |
| Autodesk Inventor 2027 | iLogic (VB.NET) or the API | STL with resolution settings; 3D Print environment; no 3MF export in its help | The Thread feature is cosmetic only, so a printed thread must be modeled as geometry. Export through the STL translator with explicit units |
| Rhino 8 and 9 | Python 3 (`rhinoscriptsyntax`, RhinoCommon); run a file with `_-ScriptEditor _R "<path>"` | STL (binary, mesh settings) or 3MF through Export | `FileStl.Write` exports every object in the document, selected or not: write from a headless document that holds only the part. Check for closed polysurfaces (`_ShowEdges`, `_Check`). Scripting depth: the rhino3d-scripts skill |
| OpenSCAD | `.scad` code: `openscad -o part.stl -D 'size=12' part.scad` | Add `--export-format binstl`, because ASCII STL is the default | 2026.11 builds default to the Manifold backend (`--backend`) |
| CadQuery, build123d | Python | `cq.exporters.export(shape, "part.stl")`; `export_stl(part, "part.stl")` | Default mesh tolerances differ (CadQuery 0.1, build123d 0.001); lower them for small round features |

The FreeCAD (1.1.0), Blender (5.3.1), and Rhino (8.38) routes were run; the others come from each program's documentation and API reference. For a program not listed, find its scripting route and export settings in its own documentation and check the mesh the same way. Lists of programs: [List of 3D modeling software](https://en.wikipedia.org/wiki/List_of_3D_modeling_software) and [Comparison of computer-aided design software](https://en.wikipedia.org/wiki/Comparison_of_computer-aided_design_software).

## Slicing to G-code

Slice from the command line with a profile for the printer and filament. Before loading a supplied PrusaSlicer, OrcaSlicer, or Bambu Studio profile, inspect its effective `post_process` setting (inherited values included) and clear it in a working copy: these commands execute local programs after slicing, before the G-code check. Do not run profile-supplied post-processing scripts. The profile sets the bed size, nozzle, temperatures, and start and end G-code. Ask the user for their profile, or for the printer details to write one (a template is in `references/printers-and-slicers.md`). The start G-code must wait for the nozzle (`M109`) before it draws a purge line. A printer that probes the bed with its nozzle usually probes at a lower nozzle temperature and heats fully afterwards; keep the order its maker's profile uses.

| Slicer | Several parts into one G-code file |
| --- | --- |
| PrusaSlicer 2.9 | `prusa-slicer-console.exe --export-gcode --merge --dont-arrange --center 100,100 --load printer-pla.ini --output plate.gcode base.stl bolt.stl` (`prusa-slicer` outside Windows). `--center X,Y` puts the middle of the group's bounding box at X,Y, normally the middle of the bed (100,100 on a 200 x 200 mm bed). Version 2.9 crashes on `--merge` without `--dont-arrange`, so place the parts in CAD and center the group with `--center`. It exits with code 0 and writes nothing when the parts are off the bed |
| OrcaSlicer 2.5, Bambu Studio | `orca-slicer --load-settings "machine.json;process.json" --load-filaments filament.json --arrange 1 --slice 0 --outputdir out base.stl bolt.stl` writes `out/plate_1.gcode`; inputs always merge into one plate. `bambu-studio` takes the same options; Bambu printers take `.gcode.3mf` |
| CuraEngine 5 | `CuraEngine slice -j machine.def.json -l part.stl -o part.gcode`; the definition needs its whole `inherits` chain, and there is no auto-arrange, so place each model with `-s mesh_position_x=...` after its `-l` |
| Simplify3D | No command line; the person slices in the app |

Check every G-code file before handing it over. `scripts/check-gcode.py` runs every check below and prints PASS, FAIL, or UNVERIFIED for each, with every limit taken from the printer and filament profile:

```text
python scripts/check-gcode.py plate.gcode --bed 220x220 --max-z 250 --nozzle 190-220 --bed-temp 50-70 --parts 2 --firmware marlin
```

Report its output with the file. A FAIL means the file must not be printed as it is. An UNVERIFIED item, such as a start macro the script cannot read, is checked by hand, and starting is left to the user. Take `--firmware` (`marlin`, `klipper`, `reprapfirmware`, or `other` for any other firmware, such as Bambu's) from the printer or its maker, never from the file; a flavor in the file that firmware does not run fails. Pass `--allow` or `--start-macro` only for a command or macro checked against the printer's documentation, `--macro-checked` only once every start macro, and every macro it calls, sets no target outside the ranges and runs no forbidden command, `--home-inside` only once the printer's configuration shows that homing leaves the head inside the bed or `--travel`, `--cold-start` only once the printer's current temperatures are no higher than the ranges, `--pid-waits` only once Klipper's `printer.cfg` shows `control: pid`, `--plain-homing` only once RepRapFirmware's homing and probe files have been read and only home and probe, `--round-bed` only once the printer's configuration shows a round bed, `--extruders` only as the printer profile's number of nozzles, and `--max-dwell` only for `G4` pauses that the printer profile's own G-code makes, such as a heat soak; `references/printers-and-slicers.md` explains every option.

- The file exists and is not empty. Verify that the target printer's homing sequence homes every required axis before printing moves: an unqualified `G28` homes all axes, while axis-specific `G28` commands home only the named axes. Allow pre-homing moves only when they are part of the printer maker's documented safe sequence. RepRapFirmware's `G28` runs the printer's homing files, which the script reads as a macro unless `--plain-homing` is passed. On Klipper, check `printer.cfg` for a `[homing_override]` or a `[gcode_macro]` with `rename_existing`: the script takes `G28` and the other commands it follows to be Klipper's own.
- An `M109` (wait for the nozzle) to the filament's temperature comes before the first extruding move, and an `M190` (wait for the bed) does too unless the profile has no heated bed (`--bed-temp 0-0`). `M109 S` and `M190 S` wait only while heating, so a heater still hot from the last job is not caught: read the printer's temperatures from its display or print host and pass `--cold-start` only when they are no higher than the ranges, or use `M109 R` and `M190 R` on Marlin and RepRapFirmware.
- On Klipper, inspect the target printer's active `START_PRINT` definition and any macros it calls. Verify that the supplied parameters match those definitions, that the required axes are homed and heater waits complete before extrusion, and that the call precedes extrusion. If the definitions cannot be verified, report homing/heating as unverified and leave starting to the user. Pass the macro as `--start-macro NAME:NOZZLE_PARAM[:BED_PARAM]`, with the parameter names the definition actually heats with.
- Resolve physical X, Y, and Z positions through both `G90` and `G91`, accounting for coordinate offsets introduced by `G92`. Until the file sets `G90` or `G91`, and after a macro, the positioning mode is unknown. So are the units until `G21` (millimeters), except on Klipper, which has no inch mode: put `G21` and `G90` at the top of the start G-code. A `G28` clears only the offset `G92` set. Any macro, a start macro included, may set an offset that homing keeps, and so may a command that moves the coordinate system (`M290`, `G53` to `G59.3`, `M218`), so the moves after it stay unverified: on Klipper until a `SET_GCODE_OFFSET` with the X, Y, and Z values and a `G28` after the macro, and on other firmware to the end of the file. The script takes the printer to start the file with no offset, so check the printer for one left from an earlier print, such as a babystep, or set by RepRapFirmware's `start.g`. Arcs are checked only in the XY plane: after `G17`, or from the start on RepRapFirmware, which starts every file there. Any other arc is unverified, such as one after a macro, `G18`, or `G19`. Check every move against the lower and upper limits of the printer's stated travel/build volume, using bed bounds where no wider travel is documented; report unresolved motion as unverified. On a round bed, such as a delta's, pass `--round-bed` with the square around it: every move end, and the farthest point of every arc, must lie inside the circle.
- Validate hotend (`M104`, `M109`) and bed (`M140`, `M190`) targets in command order against the verified printer/filament profile and hardware limits, allowing 0 (off) and documented lower probing or standby targets. Before each extrusion, require the active nozzle's printing-range target and a completed nozzle wait not invalidated by a later shutdown or target/tool change that requires reheating; lower nozzle probing or standby targets are valid only during non-extruding phases. The wait must be for the active tool. The script follows `T` and Klipper's `ACTIVATE_EXTRUDER`, but which tool is active is unknown at the start of the file and after a macro, a Klipper tool change included. Until the file selects a tool, a wait that names no tool counts (after a macro, only one that also cools: `M109 R`, or on Klipper an `M109` with `--pid-waits`), and a wait for a named tool counts once the file selects that tool (`M109 T0`, then `T0`). A tool selected after a wait that named no tool needs a new wait, and a named tool turned off meanwhile (`M104 T0 S0`) makes a wait for the active tool unverified. The file must end with every heater it set back at 0 (`M104 S0` and `M140 S0`, or Klipper's `TURN_OFF_HEATERS`): a heater left on stays hot after the print until the printer's idle timeout, if it has one, turns it off, so the script fails it. On RepRapFirmware a tool in standby, as a tool becomes when another is selected, is held at its standby temperature, so a standby temperature set with `G10 P<tool> R<temp>` must also end at 0 (`G10 P1 R0`) on every tool but the one still active. A macro may heat a nozzle the file never names, so after one every nozzle must end off: Klipper's `TURN_OFF_HEATERS`, or each of the `--extruders` nozzles the printer has turned off; otherwise the temps check is unverified.
- Bed-leveling compensation is off: the file sets `M420 S0` after its last `G28`, `G29`, or `G80` (Marlin), or `--bed-leveling-off` says the printer's compensation is off. Without either, Z is unverified from the first move, because a saved mesh or leveling state changes the physical Z of each move.
- No command that changes firmware settings or stops the machine: `M500`, `M502`, `M303`, `M92`, `M206`, `M428`, `M851`, `M211`, `M997`, `M112`, `M410`, `M999`, or Klipper's `SAVE_CONFIG`, `RESTART`, and `FIRMWARE_RESTART`. Any other command not checked against the printer's documentation and its maker's profile fails too, including one from another firmware, such as Klipper's `TURN_OFF_HEATERS` in a Marlin file. A forbidden command fails wherever it stands on a line, and a line holding two commands fails. Marlin runs a sub-code of most commands as the command itself, so on Marlin an allowed `M104.1 S300` is checked as `M104 S300`; with `other`, an M command's sub-code is read as a macro the script cannot see. Bed leveling that saves fails too: Marlin's `G29 S` (EEPROM under Unified Bed Leveling) always, and RepRapFirmware's `G29`, `G29 S0`, and `G29 S3` (the height map on the SD card) until passed with `--allow G29`. On Marlin, and with `other`, a lowercase command or parameter letter fails: Marlin reads only capitals unless it was built with `GCODE_CASE_INSENSITIVE`, so `M109 s200 R300` heats to 300 C. `G4` pauses that add up to more than `--max-dwell` (30 minutes unless given) are unverified, because no firmware limits a pause and the heaters stay as the file left them.
- The extrusion mode is set (`M82` or `M83`) before every `E` move that depends on it, and again after a start macro; absolute extrusion starts from a `G92 E`; and the total extrusion is positive. The printer keeps the flow of its last job or its own menu, and a macro may set any flow, so the extrusion is unverified until `M221 S100` in the start G-code (and again after a macro). An `M221` flow other than 100% leaves the extrusion after it unverified, unless the printer profile's own G-code sets it and it is passed with `--flow`.
- Every expected part has actual extrusion toolpaths. Use object labels (`; printing object`, `M486`, `;MESH:`, `EXCLUDE_OBJECT_DEFINE`) to identify distinct objects, then verify extruding moves within each object's labeled sections; declarations or repeated labels alone are not proof, and neither is extrusion that only refills a retraction. Without usable labels, verify the expected parts' separate extrusion islands on layers just above the first where every part is still printing, excluding skirts, purge lines, and other auxiliary toolpaths.
- No `G2` or `G3` arcs unless the firmware and any viewer handle them (PrusaSlicer `arc_fitting = disabled` is the default), and `G17` before them.
- Report the layer count, maximum Z, and the slicer's time and filament estimates.

## Print Hosts

A print host (OctoPrint, or Klipper with Moonraker and Mainsail or Fluidd) stores G-code, sends it to the printer, and shows progress in a browser on any computer on the local network. The details are in `references/print-hosts.md`.

- Reach a host by its `.local` name (`octopi.local`, `mainsailos.local`) or the IP address from the router, in a browser or over SSH; the computer needs no cable to the printer. Keep hosts off the open internet.
- Match the slicer to the host: flavor `klipper` with PrusaSlicer's label style `firmware` for Klipper (writes `EXCLUDE_OBJECT_DEFINE`; needs `[exclude_object]`), and label style `octoprint` for OctoPrint's Cancel Objects plugin on a Marlin printer.
- OctoPrint 2.0 reaches printers through connectors (serial over USB, plus Moonraker and Bambu plugins), and calls the printer's own storage `printer`, not `sdcard`.
- PrusaSlicer's command line cannot upload. Upload with the host's HTTP API through an SSH tunnel or over HTTPS that checks the host's certificate, never plain `http://` across the network (OctoPrint `POST /api/files/local`, Moonraker `POST /server/files/upload`, each with `print=false` and the key from an environment variable), or copy the file over SSH into the host's G-code folder (`~/printer_data/gcodes/` for Klipper, `~/.octoprint/watched/` for OctoPrint) under a new file name, never while the printer is printing.
- Reading status is safe (OctoPrint `GET /api/job`, Moonraker `GET /printer/objects/query?print_stats`). Start a print only as Starting a Print in `references/print-hosts.md` allows. Pause, resume, or cancel only when the user asks; never move, heat, send G-code, connect the printer, switch power, or restart the firmware or a service.

## From Prototype to Production

Print prototypes with the rules of the production process, even where the printer does not need them, so the part that is tested is the part that gets made.

- **Injection molding.** Uniform nominal wall (mostly 2 to 4 mm), thickness changes no steeper than about 3 to 1, draft on faces along the line of draw (0.5 degrees minimum, 2 for most faces, 3 at shut-offs, plus 1.5 degrees per 0.025 mm of texture depth), ribs 40 to 60% of the wall and at most 3 times the wall tall, bosses tied to walls with ribs or gussets, inside radii at least half the wall, and outside radii equal to the inside radius plus the wall. Most resins shrink 0.004 to 0.021 in/in, so the mold is cut oversize. Clamp force runs about 2 to 8 tons per square inch of projected area.
- **Metal.** CNC machining and sheet metal for small runs; die casting, investment casting, metal injection molding, and metal printing for others. Metal powder bed fusion: faces at 45 degrees or more support themselves, walls under 1 mm are risky, unsupported bridges stay at 2 mm or less, and powder escape holes are 2 to 5 mm.
- **Ceramics.** Slip casting in plaster molds taken from a printed master, pressing, or printing ceramic directly. Ceramic parts shrink as they dry and fire, so scale the model by the shrink figure from the material maker.
- **Printing in production.** Prototypes and fit checks, printed mold inserts for short runs, conformal cooling channels in metal-printed inserts, jigs and fixtures, patterns for investment and sand casting, printed sand molds, and small batches of end-use parts.

## Assets

STL models of molded features as they appear in consumer products and electronics, in millimeters, each lying in its print orientation. Sizes follow the rules in the references; the rule behind each one is in the asset table of `references/plastic-part-design.md`.

| File | What it shows (main dimensions, mm) |
| --- | --- |
| [wall-with-ribs.stl](assets/wall-with-ribs.stl) | Nominal wall with two ribs and a connecting rib tied into a side wall: floor 60 x 40 x 2.0; ribs 1.0 thick, 5.0 tall, 0.5 base radius, 10.0 apart; side wall 10.0 tall |
| [screw-boss-gusseted.stl](assets/screw-boss-gusseted.stl) | Boss for a 2.5 mm thread-forming screw with three gussets and a connecting rib to the side wall: wall 2.5; pilot 2.0, boss 5.0 outside, 12.0 tall; gussets 5.0 deep x 10.0 tall x 1.25; rib 1.25 x 7.5 tall; counterbore 2.5 |
| [heat-set-insert-boss.stl](assets/heat-set-insert-boss.stl) | Boss for an M3 x 5.7 heat-set insert in a printed part: hole 4.0, 6.7 deep; boss 7.2 outside, 8.0 tall; floor 2.0 |
| [corner-gusset-bracket.stl](assets/corner-gusset-bracket.stl) | L bracket with inside and outside radii, two gussets, and M3 holes: legs 25 long, 30 wide, 2.0 thick; radii 1.0 inside, 3.0 outside; gussets 4.0 deep x 8.0 tall x 1.0; holes 3.4 |
| [snap-fit-hook.stl](assets/snap-fit-hook.stl) | Cantilever snap hook, printed on its side with the arm along the bed, so its bending stress runs along the layers: arm 15.0 long, 1.5 thick, 6.0 wide; undercut 1.0; 30-degree lead-in |
| [snap-fit-catch.stl](assets/snap-fit-catch.stl) | Window the hook catches in: wall 2.0; window 6.6 x 3.5 |
| [doghouse.stl](assets/doghouse.stl) | Doghouse on a panel for a clip or pin, with an entry slot; prints standing, so it needs no supports: panel 40 x 30 x 2.0; walls, ceiling, and end wall 1.2; inside 9.0 wide x 4.0 deep x 12.0 long; slot 4.0 wide x 8.0 |
| [clip-tower.stl](assets/clip-tower.stl) | Hollow clip tower on the hidden side of a panel, with a slot for a retaining clip: panel 40 x 40 x 2.0; tower 14.0 x 10.0, 12.0 tall; walls and top 1.2; slot 8.0 x 4.0 |
| [locator-pin.stl](assets/locator-pin.stl) | Cored locator pin: pin 4.0 outside, cored 1.6, 6.0 tall, 0.5 tip chamfer; plate 2.0 |
| [locator-socket.stl](assets/locator-socket.stl) | Socket boss for the locator pin: hole 4.6 through; boss 7.0 outside, 6.0 tall; 0.5 lead-in; plate 2.0 |
| [pcb-standoffs.stl](assets/pcb-standoffs.stl) | Enclosure floor with four circuit board standoffs for 2.5 mm thread-forming screws: floor 70 x 50 x 2.5; standoffs 5.0 outside, pilot 2.0, 6.0 tall, on 60 x 40 centers; counterbore 2.5 |
| [lid-lip.stl](assets/lid-lip.stl) | Lid with a lip that fits the base's groove; prints top face down: 50 x 40 x 2.0; lip 1.0 wide x 2.0 tall |
| [base-groove.stl](assets/base-groove.stl) | Open box with a groove in a thickened rim: 50 x 40 x 15; wall and floor 2.0; corner radii 3.0 outside, 1.0 inside; rim 3.6 wide with a 45-degree underside; groove 1.6 wide x 2.5 deep |
| [hex-nut-pocket.stl](assets/hex-nut-pocket.stl) | M3 nut pocket over a clearance hole: block 16 x 16 x 8; pocket 6.1 across flats, 3.0 deep; hole 3.4 |
| [print-in-place-hinge.stl](assets/print-in-place-hinge.stl) | Two leaves and a captive pin that print assembled; prints standing: knuckles 7.0 across; pin 3.0 in a 3.6 bore; 45-degree knuckle faces; leaves 25 x 2.0; 18.85 tall |

## Scripts

Python 3, standard library only. Each reads files and sends nothing to a printer; `--help` lists the options.

- [check-gcode.py](scripts/check-gcode.py): the G-code checks in Slicing to G-code, for a G-code file or one plate of a `.gcode.3mf`.
- [test_checkers.py](tests/test_checkers.py): regression tests for both checkers and their exit codes. Run them from the skill folder with `python -B -m unittest discover -s tests` after changing either script.
- [check-stl.py](scripts/check-stl.py): the mesh checks (closed, manifold with one fan of facets at every vertex, outward, one shell per part with no two touching or crossing and none crossing itself, no zero-area facets, size), for binary or ASCII STL. An ASCII file must follow the STL layout line by line, as PrusaSlicer and Cura read it, or it is a read error.

## References

- [fasteners-and-threads.md](references/fasteners-and-threads.md): inch and metric thread tables, clearance holes, tap drills, nuts, cap screws, heat-set inserts, thread-forming screws, printed thread geometry, and fastener types.
- [printers-and-slicers.md](references/printers-and-slicers.md): printer processes, firmware flavors, slicer command lines, reading and checking G-code, and STL versus 3MF.
- [print-hosts.md](references/print-hosts.md): print hosts and print servers (OctoPrint, Klipper with Moonraker, Mainsail, and Fluidd, and others), reaching them on the local network (names, ports, SSH), host folders and services, ways to get a file to the printer, the slicer flavor and object labels each needs, Klipper setup, slicer upload settings, the API calls an agent may make, and when it may start a print.
- [cad-software.md](references/cad-software.md): modeling route, export settings, and checks for each program, and the tested FreeCAD bolt and base script.
- [plastic-part-design.md](references/plastic-part-design.md): molded part features with sizing rules, injection molding basics and defects, and the asset table with dimensions.
- [manufacturing-processes.md](references/manufacturing-processes.md): plastic, metal, and ceramic processes and where printing fits in each.
- [glossary.md](references/glossary.md): terms across printing, CAD, slicing, fasteners, and molding.

Each reference except the glossary ends with the sources of its figures.
