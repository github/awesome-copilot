# Printers and Slicers

How printers differ, how a slicer turns models into G-code for one printer, and how to read and check that G-code before it is printed. G-code runs correctly only on the printer and filament it was sliced for.

## Printer Processes

| Process | How it builds | What it means for design |
| --- | --- | --- |
| FDM, bed-slinger | Hot nozzle lays plastic; the bed moves in Y, the head in X and Z | Tall, narrow parts are shaken by the moving bed: give them a wide base or a brim. Layers are the weak direction |
| FDM, CoreXY | The head moves in X and Y, the bed steps down in Z | Same design rules as any FDM printer; usually faster |
| Resin (SLA, MSLA) | Light cures liquid resin a layer at a time; parts are washed and cured after printing | Fine detail and smooth surfaces. Hollow parts need drain holes, at least 3.5 mm. Supports leave marks on the faces they touch |
| SLS | A laser fuses nylon powder; the loose powder holds the part up | No supports. Hollow parts need powder escape holes, at least 3.5 mm |
| MJF | A fusing agent and infrared heat fuse nylon powder | No supports; larger gaps for print-in-place parts than SLS |
| Metal powder bed fusion (DMLS, SLM) | A laser melts metal powder | Supports anchor overhangs and carry heat away, and are cut or machined off. Faces at 45 degrees or more from the plate support themselves |
| Binder jetting | A binder glues powder (metal or sand) | Metal parts are sintered afterwards; printed sand molds are used for metal casting |

Fit, wall, and hole figures for each process are in the Fits and Clearances table of `SKILL.md`.

## Firmware Flavors

The firmware decides which commands a printer accepts. Set the slicer's flavor (PrusaSlicer `gcode_flavor`) to match it.

- **Marlin** runs on most hobby printers. It accepts the commands in Reading a G-code File. `G29` starts automatic bed leveling and needs a probe set up in the firmware; leave it out of the start G-code of a printer without one.
- **Klipper** runs on a host computer and drives the printer's board. It runs `G29` only through a macro and prefers its own extended commands. The start G-code often calls a `START_PRINT` macro with the slicer's temperatures as parameters, for example `START_PRINT EXTRUDER_TEMP=[first_layer_temperature] BED_TEMP=[first_layer_bed_temperature]` in PrusaSlicer. PrusaSlicer and other slic3r-based slicers add their own heating commands unless `M140 S0` and `M104 S0` come before the macro call. Object labels for Klipper are `EXCLUDE_OBJECT_DEFINE` commands. Klipper's hosts (Moonraker with Mainsail or Fluidd) and its setup for them are in `print-hosts.md`.
- **RepRapFirmware** (Duet boards) can also set temperatures with `G10`; PrusaSlicer counts `G10` as a temperature command for this flavor.

Why G-code is printer-specific: bed size and origin, the build height, the firmware's commands, the nozzle and filament diameters, the temperatures, and the start G-code (homing, leveling, purge line) all differ between printers. A file made for another printer can move the head past the bed, home the wrong way, or heat the wrong amount.

## Slicer Command Lines

| Slicer (version) | Executable | Settings input | Several models into one file |
| --- | --- | --- | --- |
| PrusaSlicer 2.9.8 | `prusa-slicer-console.exe` on Windows, `prusa-slicer` elsewhere | `--load <file.ini>`, repeatable; named presets need `--datadir` | `--merge --dont-arrange` (see below) |
| OrcaSlicer 2.5.4 | `orca-slicer` | `--load-settings "machine.json;process.json"` and `--load-filaments <filament.json>` | Always merges the inputs into one plate |
| Bambu Studio 2.9 | `bambu-studio` | Same options as OrcaSlicer | Same as OrcaSlicer |
| CuraEngine 5.14 | `CuraEngine` | `-j <machine.def.json>` with its whole `inherits` chain and extruder definitions; reads `default_value` entries (`--force-read-nondefault` falls back to `value`) | Each `-l <model>` is placed by the `-s mesh_position_x`, `mesh_position_y`, `mesh_position_z` settings that follow it; there is no auto-arrange |
| Simplify3D | None | Profiles export as XML (`.fff`) | Slice in the app |

Only the PrusaSlicer command lines were run; the others come from each slicer's source code and documentation.

### PrusaSlicer

This command ran on PrusaSlicer 2.9.8 for Windows. It places two models, as they were positioned in CAD, centered on a 200 x 200 mm bed (PrusaSlicer's default bed), in one G-code file:

```text
prusa-slicer-console.exe --export-gcode --merge --dont-arrange --center 100,100 --load profiles/printer-pla.ini --output out/plate.gcode models/base.stl models/bolt.stl
```

- **Always add `--dont-arrange` to `--merge`.** In 2.9.x, `--merge` alone crashes with no message and no output, even with one model ([PrusaSlicer issue 14548](https://github.com/prusa3d/PrusaSlicer/issues/14548), fixed in 3.0 by the maintainers' account). With `--dont-arrange`, the models keep the positions they were exported with, so export every part from one CAD file in one coordinate frame, with a gap between parts. `--center X,Y` then puts the middle of the group's bounding box at X,Y, normally the middle of the bed.
- **Without `--merge`, each model is sliced on its own.** With one `--output`, the last model overwrites the first, so the file holds only one part.
- **Check that the file exists.** When the parts lie outside the bed, PrusaSlicer prints "All objects are outside of the print volume." and exits with code 0 without writing G-code.
- **A 3MF keeps its placement.** `--export-gcode --center X,Y --load <ini> --output <file> plate.3mf` slices every object in the 3MF.
- **Put the heat-up commands in the start G-code.** When the start G-code has no temperature commands, PrusaSlicer waits for the bed, sets the nozzle without waiting, runs the start G-code, and only then waits for the nozzle. A purge line in the start G-code then runs with a cold nozzle. Put `M190 S[first_layer_bed_temperature]` and `M109 S[first_layer_temperature]` in the start G-code before the purge line; PrusaSlicer then adds no heating commands of its own (`autoemit_temperature_commands`). A printer that probes the bed with its nozzle (`G29`) usually probes at a lower nozzle temperature to stop oozing, as Prusa's own profiles do. Their MINI profile, for example: nozzle to 170 C and bed to temperature (`M104 S170`, `M140`, `M109 R170`, `M190`), home (`G28`), probe (`G29`), nozzle to full temperature (`M109`), then the purge line, which starts at Y-2, just off the bed.
- `arc_fitting = disabled` (the default) keeps `G2` and `G3` arcs out of the file. `gcode_label_objects = octoprint` labels each object with `; printing object` comments; `firmware` writes the firmware's own label commands. Which style works depends on the print host and firmware (`print-hosts.md`).
- `complete_objects = 1` prints each object to the top before starting the next, which saves the others if one fails; it needs `extruder_clearance_radius` and `extruder_clearance_height` set for the printer.
- `machine_limits_usage` defaults to `time_estimate_only`, so the speed and acceleration limits are used for the time estimate and not written to the file.
- `--help-fff` lists every setting with its default; check each key against it before writing a settings file.

A settings file holds only the keys that differ from the defaults. A template, with each `<...>` taken from the printer and filament maker or the user's own slicer profile:

```ini
# printer-pla.ini for PrusaSlicer; keys not listed use the defaults
bed_shape = 0x0,<X>x0,<X>x<Y>,0x<Y>
max_print_height = <build height>
nozzle_diameter = <nozzle>
filament_diameter = <filament>
gcode_flavor = <marlin2, klipper, reprapfirmware, ...>
temperature = <nozzle C>
first_layer_temperature = <nozzle C>
bed_temperature = <bed C>
first_layer_bed_temperature = <bed C>
retract_length = <mm>
retract_speed = <mm/s>
use_relative_e_distances = <0 or 1>
arc_fitting = disabled
gcode_label_objects = <octoprint or firmware; see print-hosts.md>
start_gcode = M190 S[first_layer_bed_temperature]\nM109 S[first_layer_temperature]\nG28\n<the printer's purge line>
end_gcode = <the printer's end script>
```

### OrcaSlicer and Bambu Studio

```text
orca-slicer --load-settings "machine.json;process.json" --load-filaments filament.json --arrange 1 --slice 0 --outputdir out models/base.stl models/bolt.stl
```

This writes `out/plate_1.gcode`. Export the machine, process, and filament settings from the app as JSON files. Bambu Studio takes the same options. Bambu printers take a `.gcode.3mf` file rather than plain G-code (see the last section).

### CuraEngine

`CuraEngine slice -j <machine.def.json> -l <model.stl> -o <out.gcode>` slices one model. The definition file must resolve its whole `inherits` chain, and only `default_value` entries are read unless `--force-read-nondefault` comes first, which falls back to `value`. For several models, give each `-l` and follow it with `-s mesh_position_x=<mm>`, `-s mesh_position_y=<mm>`, and `-s mesh_position_z=<mm>`; CuraEngine does not arrange them. Cura's app is easier when a person can run it.

### Simplify3D

Simplify3D has no command line in any version; its only hook is a post-processing command that runs after the app slices. To slice with its settings from a command line, copy the machine values from its profile (bed size, nozzle and filament diameter, temperatures, retraction, extrusion mode, and the starting and ending scripts) into another slicer's settings, and keep the order of its heat-up commands.

## Several Parts in One G-code File

1. Model all parts in one CAD file, each lying in its print orientation on z = 0, with a gap between them, inside the bed.
2. Export one STL per part from that file, in the same coordinate frame, or one 3MF with every part placed.
3. Slice them together: PrusaSlicer `--merge --dont-arrange --center X,Y`, OrcaSlicer or Bambu Studio by listing the models, or CuraEngine with one `-l` and its `mesh_position` settings per part.
4. Turn on object labels, so the file shows each part and a person can cancel one part at the printer.
5. Check the file (next sections) and confirm every part is in it.

## Reading a G-code File

Each line is one command and its parameters; text after `;` is a comment. A file has a start block (heating, homing, purge line), the layers, and an end block (heaters off, head away, motors off).

| Command | Meaning |
| --- | --- |
| `G28` | Home the axes; `G28 X0` homes X only |
| `G29` | Automatic bed leveling (needs a probe; a macro on Klipper) |
| `G90`, `G91` | Absolute or relative positioning; in Marlin they set the extruder mode too, unless `M82` or `M83` follows |
| `M82`, `M83` | Absolute or relative extrusion |
| `G92 E0` | Call the current extruder position zero |
| `G0`, `G1` | Move; with `E`, extrude while moving; `F` is the feed rate in mm/min |
| `G2`, `G3` | Arc moves; some firmware builds and viewers do not handle them |
| `M104`, `M109` | Set the nozzle temperature; `M109` also waits for it |
| `M140`, `M190` | Set the bed temperature; `M190` also waits for it |
| `M106`, `M107` | Part cooling fan on (`S0` to `S255`) and off |
| `M84` | Turn the motors off |
| `M201`, `M203`, `M204`, `M205` | Speed and acceleration limits |
| `M486` | Object labels for cancelling one object (Marlin) |

A start G-code template in PrusaSlicer, with the slicer's own placeholders, heats first and then homes and purges:

```text
M140 S[first_layer_bed_temperature] ; set the bed temperature
M104 S[first_layer_temperature]     ; set the nozzle temperature
M190 S[first_layer_bed_temperature] ; wait for the bed
M109 S[first_layer_temperature]     ; wait for the nozzle
G28                                 ; home all axes
G92 E0                              ; reset the extruder position
<purge line moves for this printer>
```

## Checking G-code Before Printing

Check every file before handing it over, and report the results with the file. A script that reads the file line by line can do every check.

- **The file exists and is not empty.** A slicer can exit without an error and write nothing.
- **Homing first.** `G28` comes before the first move that extrudes.
- **Heat before extruding.** An `M109` to a temperature inside the filament's range comes before the first move that extrudes. An `M104` alone does not wait.
- **Start macros.** On Klipper the start G-code often calls `START_PRINT` with the temperatures as parameters instead of `G28` and `M109`. Then check that the macro runs before the first extrusion and that its `EXTRUDER_TEMP` and `BED_TEMP` values are inside the filament's range; the `M140 S0` and `M104 S0` before it only stop the slicer's own heating.
- **On the bed.** Follow `G90`, `G91`, and `G92` to know where the head is. In absolute mode, every X and Y stays inside the bed or the printer's stated travel, and Z never exceeds the build height.
- **Temperatures.** Every `M104` and `M109` value is 0 or inside the filament maker's nozzle range; every `M140` and `M190` value is 0 or inside the bed range.
- **No setting changes.** Reject commands that alter firmware settings or safety limits, including `M500` (save to EEPROM), `M502` (factory reset), `M303` (PID autotune), `M92` (steps per mm), `M206` and `M428` (home offsets), `M851` (probe offset), `M211` (software endstops), `M997` (firmware update), `M112` (emergency stop), or Klipper's `SAVE_CONFIG`. This list is not exhaustive: verify any other command against the target printer's documented behavior and verified profile; unresolved commands fail this check.
- **Extrusion.** `M82` or `M83` states the extrusion mode, and the total extrusion is positive.
- **Every part present.** Count the object labels (`; printing object`, `M486`, Cura's `;MESH:`, Klipper's `EXCLUDE_OBJECT_DEFINE`). Without labels, count separate islands of extrusion on the layers above the first; the skirt and purge line sit on or under the first layer.
- **Report** the layer count, the print height, the highest move, the slicer and flavor, the slicer's time and filament estimates, any `G2` or `G3` arcs, and any `M201` to `M205` limits.

## STL and 3MF

- **STL** stores only triangles. It has no units (slicers read millimeters), no colors, and one shape per file. Binary STL is 84 bytes plus 50 bytes per facet; ASCII STL is text and several times larger. Prefer binary.
- **3MF** stores units (millimeters by default), several objects, their placement on the plate, and materials. Slicer settings inside a 3MF are vendor metadata, such as PrusaSlicer's `Metadata/Slic3r_PE.config`, so another slicer ignores them.
- **STEP** keeps exact CAD surfaces for exchange between CAD programs; slicers mesh it on import.

Check every mesh before slicing: every edge shared by exactly two facets with opposite directions (closed and consistently wound), a positive signed volume (normals outward), one shell per part, and the expected size.

## Bambu Printers and .gcode.3mf

Bambu printers print a `.gcode.3mf` file: a 3MF package that holds the G-code for each plate at `Metadata/plate_<n>.gcode`. Bambu Studio and OrcaSlicer write it. To check the G-code, read that entry from the package (it is a ZIP file) and run the same checks.

## Sources

Read on 2026-12-17.

- FDM fits, walls, overhangs, bridges, and holes: <https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135>, <https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/>, <https://www.amf.uzh.ch/dam/jcr:fd1ee024-1a98-488b-89ec-ffd85befa786/Design-Guideline-FDM.pdf>, <https://www.protolabs.com/services/3d-printing/fused-deposition-modeling/>
- Resin, SLS, MJF, and metal: <https://formlabs.com/global/white-papers/form-4-design-guide/>, <https://www.hubs.com/knowledge-base/how-design-parts-sla-3d-printing/>, <https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/>, <https://www.hp.com/us-en/printers/3d-printers/learning-center/how-to-design-3d-print-model.html>, <https://www.protolabs.com/media/bn1dvyuy/pl_3dp_dmls_design_guide_en.pdf>
- Firmware: <https://marlinfw.org/docs/gcode/>, <https://github.com/Klipper3d/klipper/blob/master/docs/G-Codes.md>, <https://github.com/Klipper3d/klipper/blob/master/docs/Slicers.md>
- PrusaSlicer (settings, heat-up order, the `--merge` crash): <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/PrintConfig.cpp>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/GCode.cpp>, <https://github.com/prusa3d/PrusaSlicer/issues/14548>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/resources/profiles/PrusaResearch.ini>
- OrcaSlicer, Bambu Studio, CuraEngine, Simplify3D: <https://github.com/OrcaSlicer/OrcaSlicer/blob/v2.5.4/src/OrcaSlicer.cpp>, <https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage>, <https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Format/bbs_3mf.hpp>, <https://github.com/Ultimaker/CuraEngine/blob/5.14.1/src/communication/CommandLine.cpp>, <https://github.com/Ultimaker/Cura/blob/5.14.1/resources/definitions/fdmprinter.def.json>, <https://simplify3d.com/products/simplify3d-software/release-notes/>
- STL and 3MF: <https://en.wikipedia.org/wiki/STL_(file_format)>, <https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/Format/3mf.cpp>
