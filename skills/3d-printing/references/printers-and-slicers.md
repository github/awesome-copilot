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

The firmware decides which commands a printer accepts. Set the slicer's flavor (PrusaSlicer `gcode_flavor`) to match it. Cura's `RepRap (RepRap)` flavor, written as `;FLAVOR:RepRap`, is for RepRapFirmware, while PrusaSlicer's `reprap` is RepRap/Sprinter, whose G-code Marlin reads. A volumetric flavor writes `E` as filament volume, which the checker does not read, so it fails on any firmware.

- **Marlin** runs on most hobby printers. It accepts the commands in Reading a G-code File. `G29` starts automatic bed leveling and needs a probe set up in the firmware; leave it out of the start G-code of a printer without one. Leave `S` off it: under Unified Bed Leveling, `G29 S` saves the mesh to EEPROM.
- **Klipper** runs on a host computer and drives the printer's board. It runs `G29` only through a macro and prefers its own extended commands. The start G-code often calls a `START_PRINT` macro with the slicer's temperatures as parameters, for example `START_PRINT EXTRUDER_TEMP=[first_layer_temperature] BED_TEMP=[first_layer_bed_temperature]` in PrusaSlicer. PrusaSlicer and other slic3r-based slicers add their own heating commands unless `M140 S0` and `M104 S0` come before the macro call. Object labels for Klipper are `EXCLUDE_OBJECT_DEFINE` commands. Klipper's hosts (Moonraker with Mainsail or Fluidd) and its setup for them are in `print-hosts.md`.
- **RepRapFirmware** (Duet boards) can also set temperatures with `G10`; PrusaSlicer counts `G10` as a temperature command for this flavor. `G29 S1` loads the saved height map; `G29 S0` probes and saves a new one to the SD card, and `G29` runs `mesh.g`, or does the same as `G29 S0` when there is none.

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
start_gcode = G21\nG90\nM190 S[first_layer_bed_temperature]\nM109 S[first_layer_temperature]\nG28\n{if use_relative_e_distances}M83{else}M82{endif}\nG92 E0\n<the printer's purge line, using this extrusion mode>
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
| `G29` | Automatic bed leveling (needs a probe; a macro on Klipper). Some forms save the result: Marlin's `G29 S` and RepRapFirmware's `G29`, `G29 S0`, and `G29 S3` |
| `G21`, `G20` | Units: millimeters, or inches; slicers write millimeters, and Klipper has no inch mode |
| `G90`, `G91` | Absolute or relative positioning; in Marlin they set the extruder mode too, unless `M82` or `M83` follows |
| `M82`, `M83` | Absolute or relative extrusion |
| `G92 E0` | Call the current extruder position zero |
| `G0`, `G1` | Move; with `E`, extrude while moving; `F` is the feed rate in mm/min |
| `G2`, `G3` | Arc moves; some firmware builds and viewers do not handle them |
| `G17`, `G18`, `G19` | Arc plane: XY, ZX, or YZ; slicers write their arcs in XY |
| `M104`, `M109` | Set the nozzle temperature; `M109` also waits for it (on Marlin, `S` waits only while heating, `R` while heating or cooling) |
| `M140`, `M190` | Set the bed temperature; `M190` also waits for it |
| `M106`, `M107` | Part cooling fan on (`S0` to `S255`) and off |
| `M84` | Turn the motors off |
| `M201`, `M203`, `M204`, `M205` | Speed and acceleration limits |
| `M486` | Object labels for cancelling one object (Marlin) |

A start G-code template in PrusaSlicer, with the slicer's own placeholders, heats first and then homes and purges:

```text
G21                                 ; units are millimeters
G90                                 ; absolute positioning
M140 S[first_layer_bed_temperature] ; set the bed temperature
M104 S[first_layer_temperature]     ; set the nozzle temperature
M190 S[first_layer_bed_temperature] ; wait for the bed
M109 S[first_layer_temperature]     ; wait for the nozzle
G28                                 ; home all axes
G92 E0                              ; reset the extruder position
<purge line moves for this printer>
```

## Checking G-code Before Printing

Check every file before handing it over with the skill's `scripts/check-gcode.py` (Python 3, standard library only), and report its output with the file. It reads the file and sends nothing to a printer. Every limit comes from the printer and filament profile; none has a default:

```text
python scripts/check-gcode.py out/plate.gcode --bed 220x220 --max-z 250 --nozzle 190-220 --bed-temp 50-70 --parts 2 --firmware marlin
```

`--firmware` is `marlin` (Marlin and firmware built on it, such as Prusa's), `klipper`, `reprapfirmware`, or `other`. Take it from the printer itself or its maker, never from the file: it decides which commands the script follows and how, and a file could name any flavor. The file's own flavor comments are checked against it instead. A flavor that firmware does not run, or one the script does not know, such as Cura's Griffin or a volumetric flavor, fails the file check; Klipper also takes the Marlin and Smoothieware flavors, as its documentation allows. Use `other` for any other firmware, such as Bambu's: only the commands Marlin, Klipper, and RepRapFirmware share are followed, with the meaning those three give them, and the file's flavor is not checked, except that a volumetric flavor fails. Check by hand that the printer's firmware gives those commands the same meaning.

Each check prints PASS, FAIL, or UNVERIFIED. FAIL means the file must not be printed as it is. UNVERIFIED means the script could not decide, such as a start macro it cannot read or a move it cannot place: check that item by hand, report it, and leave starting to the user. The exit code is 0 when every check passes, 1 on a failure, 3 when only unverified items remain, and 2 when the file cannot be read or an option is wrong. Options for printers that need them (`--help` lists them all):

- `--travel=X0:X1,Y0:Y1` when the printer's stated travel is wider than its bed, such as a purge line at Y-2.
- `--nozzle-standby LO-HI` for a lower nozzle target that the maker's profile uses while nothing extrudes, such as probing at 170 C.
- `--allow CMD,...` for a command checked against the printer's documentation and its maker's profile, such as Prusa's `M862.3`, `M201,M203,M204,M205` once their limits match the printer's profile, or `G2,G3` when the firmware and any viewer handle arcs.
- `--flow PCT,...` for a whole-number `M221` flow from 1 to 32767 that the printer profile's own G-code sets, such as `95` in Prusa's MK3 start G-code. It counts as 100%; any other flow leaves the extrusion after it unverified.
- `--start-macro NAME:NOZZLE_PARAM[:BED_PARAM]` once the macro's definition on the printer has been read: it homes X, Y, and Z, waits for the nozzle at the temperature `NOZZLE_PARAM` passes, and heats the bed to `BED_PARAM`. Name the parameters exactly as the definition reads them, such as `START_PRINT:EXTRUDER_TEMP:BED_TEMP`. Without a nozzle parameter the heating is unverified. Any other parameter in the call that could be a nozzle or bed target (a name with `TEMP`, `EXTRUDER`, `HOTEND`, `NOZZLE`, or `BED` and a value of 30 or more, chamber parameters aside) makes the temperatures unverified. The nozzle the macro waits for is taken to be that of the tool it leaves active; other tools' heating is unknown after it.
- `--plain-homing`, on RepRapFirmware only, once the printer's homing files (`homeall.g`, or `homex.g`, `homey.g`, and `homez.g`) and probe files (`deployprobe.g`, `retractprobe.g`) have been read and do nothing but home and probe. RepRapFirmware runs them for `G28` and for probing (`G29 S0`, `G30`, `M401`, `M402`). Without the option the script reads them as macros it cannot see, so homing, heating, and positions after `G28` are unverified.
- `--plate N` for one plate of a `.gcode.3mf`.
- `--max-mb N` for a file larger than 256 MiB. The limit applies to a plain G-code file, to a `.gcode.3mf` package, and to its plate once unpacked. A file over the limit is not checked: the script stops with a read error instead of filling memory. A `.gcode.3mf` is also refused before it is opened when it lists more than 10000 entries or its directory is larger than 1 MiB, and so is any line longer than 1 MiB.

The checks:

- **The file exists and is not empty.** A slicer can exit without an error and write nothing. Every flavor it names is one `--firmware` runs (not checked with `other`, except that a volumetric flavor fails on any firmware).
- **Homing first.** X, Y, and Z are homed before every move that extrudes. A `G28` with no axis letters homes all three; `G28 X Y` homes only those named; `M84` or `M18` turns the motors off and loses the homing. A move before homing is allowed only when the printer maker's start sequence makes it. On RepRapFirmware, `G28` runs the printer's homing files, so homing counts only with `--plain-homing`. On Klipper, a `[homing_override]` section in `printer.cfg` replaces `G28` with a macro, and a `[gcode_macro]` with `rename_existing` replaces the command it names. The script takes `G28` and every other command it follows to be Klipper's own, so check `printer.cfg` for both.
- **Heat before extruding.** Every move that extrudes comes after an `M109` to a temperature inside the filament's range, and no `M104 S0`, lower standby target, or tool change has undone that wait since. An `M104` alone does not wait; raising or lowering the target within the range keeps the wait. On RepRapFirmware, `G10 P<tool> S<temp>` sets a tool's temperature (with no `P`, the current tool's) and `M116` waits for it: `M116 P1` waits only for tool 1, and an `M116 H` that names heaters is unverified until someone matches the heaters to the tools. Marlin and Klipper do not know `M116`. A firmware unretract (`G11`) feeds filament, so it needs the same ready nozzle. RepRapFirmware takes `R` in place of `S` as the target on `M109`, and on `M104` before 3.6, so the script checks and follows both. On Marlin, `M109 S` waits only while the nozzle heats (`M109 R` also waits for it to cool), so a nozzle left hotter by an earlier job starts at that temperature; the script cannot see the earlier job. The wait must be for the tool that extrudes. `M104` and `M109` with `T` heat that tool without selecting it, except that RepRapFirmware's `M109` selects it, running its tool-change files, when no tool is selected; the script does not see that. The script takes the file to start with tool 0 active and follows each change: `T` on Marlin, `T` on RepRapFirmware (which runs the tool's files unless the line says `P0`), and Klipper's `ACTIVATE_EXTRUDER`, which leaves the heaters alone but starts `E` at 0 and puts the flow back to 100%. Klipper stops the print on an `ACTIVATE_EXTRUDER` whose name is not `extruder` or `extruder1` to `extruder98`, so that fails the command check. After a macro, a Klipper tool change included, which tool is active is unknown. A wait that names no tool still counts for it (`M109 S`, or `M116` after a target that names no tool, such as `G10 S` with no `P`), and a wait for a named tool counts once that tool is selected. A tool selected after a wait that named no tool is unverified until it is waited for, because that wait may have been for another tool. A named tool turned off or set outside the range meanwhile, such as with `M104 T0 S0`, makes a wait for the active tool unverified, because the active tool may be that tool. When a tool is then selected, a target that is off or outside the range counts if the file set it last: the active tool's, set after the tool's own wait, makes the tool unverified, and the tool's own, set after a wait for the active tool, makes it fail.
- **Start macros.** On Klipper the start G-code often calls `START_PRINT` with the temperatures as parameters instead of `G28` and `M109`. Read the macro's definition in `printer.cfg` and any macros it calls: it must home X, Y, and Z and wait for the heaters before the first extrusion, and its `EXTRUDER_TEMP` and `BED_TEMP` values must be inside the filament's range. Note which parameter the definition actually heats with, since the call can pass others it ignores. The `M140 S0` and `M104 S0` before it only stop the slicer's own heating. Until the definition is read, homing and heating are unverified. A macro may also leave relative positioning or a different extrusion mode, so the start G-code states `G90`, `M82` or `M83`, and `G92 E0` again after the call; PrusaSlicer writes `G90` and the extrusion mode after the start G-code. The macro may also set an offset that homing keeps, such as Klipper's `SET_GCODE_OFFSET`, so the moves after it stay unverified, and a `G28` clears only what `G92` set. On Klipper, state the offset after the macro with a `SET_GCODE_OFFSET` that gives X, Y, and Z values, and put a `G28` after the macro, before or after that line. On other firmware the script cannot read the home, tool, and workplace offsets, so the moves after a macro stay unverified to the end of the file; check those offsets on the printer. Any other macro, a tool change that runs one included, has the same effect, and so does a command that moves the coordinate system: babystepping (`M290`), a workplace (`G53` to `G59.3`), a hotend offset (`M218`), a RepRapFirmware `G10` with L, X, Y, or Z (a workplace or tool offset), or, with `--firmware other`, Bambu's Z trim (`G29.1`), with `--allow` or without. The script takes the printer to start the file with no offset, so check the printer for one left from an earlier print, such as a babystep or a Klipper `SET_GCODE_OFFSET` set from its web interface, and for one set by RepRapFirmware's `start.g`, which runs before the file.
- **On the bed.** Follow `G90`, `G91`, and `G92` to know where the head is. Every move, arcs along their whole path, stays inside the bed or the printer's stated travel, and Z stays between 0 and the build height. A move whose position cannot be known, such as a relative move from an unknown position, is unverified. So is every move before the first `G90` or `G91`, because the printer may still be in the relative mode its last job left: neither `G28` nor `M82` sets it. Likewise every move and E move before the first `G21`, except on Klipper, which has no inch mode: the printer may still be in inches (`G20`), and `X20` would then mean 508 mm. PrusaSlicer writes `G21` and `G90` only after the printer's start G-code, so put both at the top of the start G-code. A macro may change the units, so state `G21` again after one, outside Klipper. `G20` fails the command check until it is passed with `--allow`; the script then reads every move as inches until `G21`. On Klipper `G20` fails even then, because Klipper stops the print on it. Arcs are traced only in the XY plane. RepRapFirmware starts every file there; Marlin and Klipper keep the plane their last job left, so on them an arc before `G17` is unverified. On any firmware, so is an arc after a macro, until `G17` comes again, and an arc after `G18` or `G19`. So is a move that extrudes with X, Y, or Z unknown: `G28` and macros leave an axis unknown until a move sets it, so the start G-code moves Z (and X and Y) before the first extrusion. A firmware retract (`G10`, `G11`) may lift Z by an amount set in the firmware, which the script does not read. A move that only extrudes, such as a prime right after `G28`, stays where the nozzle already is. With arcs, put `G17` in the start G-code too, after any macro it calls; on Klipper it needs `[gcode_arcs]`, as the arcs do, and `--allow G17`. Klipper rejects an arc after `G91`, an `R` arc, and one with no `I` or `J` offset (`K` in the other planes), which stops the print, so those fail the command check. An arc whose end is off the circle its start and `I` and `J` give, by more than 0.005 mm and 0.1% of the radius, or by more than 0.5 mm, is unverified: Marlin, Klipper, and RepRapFirmware sweep the start radius and then move straight to the end, which is not the arc the file describes.
- **Temperatures.** Every `M104` and `M109` value is 0, inside the filament maker's nozzle range, or a lower probing or standby target from the maker's profile; every `M140` and `M190` value is 0 or inside the bed range.
- **No setting changes.** Reject commands that alter firmware settings or safety limits, including `M500` (save to EEPROM), `M502` (factory reset), `M303` (PID autotune), `M92` (steps per mm), `M206` and `M428` (home offsets), `M851` (probe offset), `M211` (software endstops), `M997` (firmware update), `M112` (emergency stop), `M410` (quick stop), `M999` (restart), or Klipper's `SAVE_CONFIG`, `RESTART`, and `FIRMWARE_RESTART`. Bed leveling may not save either: on Marlin, and with `--firmware other`, `G29` with `S` fails under any sub-code, because Marlin's Unified Bed Leveling saves the mesh to EEPROM with it (Marlin's other leveling systems give `S` meanings that do not belong in a print file either). RepRapFirmware has no probe that does not save: its `G29`, `G29 S0`, and `G29 S3` write the height map to the SD card, so they fail until passed with `--allow G29`; load a saved map with `G29 S1` instead. `M486` with `C`, `P`, or `U`, which cancels or restores an object, fails too. This list is not exhaustive: verify any other command against the target printer's documented behavior and verified profile; unresolved commands fail this check. The script knows which commands Marlin, Klipper, and RepRapFirmware each run, and follows the list for `--firmware`: a command from another firmware, such as Klipper's `TURN_OFF_HEATERS` on Marlin, fails and has no effect on the other checks until it is checked and passed with `--allow`. A command that moves the coordinate system is the exception: it leaves the offset unknown with `--allow` or without, as the bounds rules say. A line with two commands (`M400 M500`) fails on any firmware: RepRapFirmware runs every command on a line, and the script does not count on other firmware reading the second as a parameter. That includes vendor lines whose parameters look like commands, such as Bambu's `M1006 ... M60` buzzer lines, a command after the quoted text of `M117` on RepRapFirmware (which runs it), and a capital `G` with a number in `M117` or `M118` text on Marlin, quoted or not, which Marlin before 1.1 ran. A parameter the script reads, such as a move's axes, a temperature, or a flow, given twice (`M109 S200 S300`) or with no number (`M104 S`) fails too: firmware differ on which copy counts and on what an empty value means. So does a value that is not one number, such as `F1200:0`, `X1,5`, or `X1 2`: Klipper reads a value up to the next letter and stops the print on one that is not a number, and Marlin reads only its leading digits, so `X1,5` moves to 1. On RepRapFirmware a colon list such as `E0.1:0.2` gives one value for each extruder, which the script does not follow either. On Klipper this also covers `G4`, `M106`, `M204`, `M220`, and the values of `SET_GCODE_OFFSET`. Klipper also stops the print on a move with `F` of 0 or less, and on a `SET_GCODE_OFFSET` with `MOVE=1` whose `MOVE_SPEED` is not above 0, so those fail as well. On every firmware but Klipper, so does one with an `E` right after a number, such as `S95E1` or `S95.E1`: RepRapFirmware and Marlin before 1.1 read it as an exponent, so `M221 S95E1` sets 950%. Keep a space before every `E`, as slicers do. Outside Klipper, a command with a letter, digit, or space outside ASCII fails too: Marlin and RepRapFirmware read bytes, where Python would take a long s for `S` or an Arabic-Indic digit for a number. On Marlin only an `E` followed by a digit, or by a sign and a digit (`S95E-1`), counts, since `strtod` stops at `20E.5`. Older Marlin-based firmware, such as Prusa's for the MK3, finds a command letter anywhere on a line, so a forbidden command fails wherever it stands, on any firmware, and with any sub-code (Marlin runs `M500.1` as `M500`). Klipper runs a G or M command it lacks, such as `M600`, `G29`, or `M486`, only as a `gcode_macro`, even with `--allow`, and changes tools only through macros, so homing, heating, and positions after one, or after a tool change, are unverified, as after any other macro. The same holds for RepRapFirmware's `M98`, its `G29` with no `S` (which runs `mesh.g`), and its tool changes (which run the tool's `tfree`, `tpre`, and `tpost` macros unless the line says `P0`), and for Marlin's `M810` to `M819` run with no arguments. RepRapFirmware also runs files on the printer for `G28` (its homing files) and probing (its probe files), which count as macros unless `--plain-homing` says they were read, and for `G32` (`bed.g`), `M0` and `M1` (`stop.g`, `cancel.g`, `sleep.g`), `M24` (`resume.g`), `M25`, `M226`, and `M600` (`pause.g`), and `M701` to `M703` (the filament's files), which count as macros even with `--allow`. It runs a G or M command it lacks as the file of that name, such as `M1234.g`, if there is one, and the script cannot see what that file does, so it treats such a command as a macro even when `--allow` passes it. The only G and M commands Klipper lacks that the script follows are `G2` and `G3`, and, once passed with `--allow`, `G17` to `G19`, `G10`, `G11`, and `M118`; Klipper's own `[gcode_arcs]`, `[firmware_retraction]`, and `[respond]` sections add them.
- **Extrusion.** `M82` or `M83` states the extrusion mode before every `E` move whose length depends on it, an absolute `E` move comes after a `G92 E` that set where `E` starts, and the total extrusion is positive. A later `M82` or `M83` does not fix an earlier move: the printer may still be in the mode and `E` position of its last job. One prime move right after `G92 E0` is the same length in either mode, so a start G-code that primes before the slicer states the mode passes. A start macro or other command the script cannot read may change both, so state `M82` or `M83` and `G92 E0` again after it; until then, `E` moves that depend on them are unverified. The flow is taken as 100%. An `M221 S<percent>` other than 100 leaves every `E` move after it unverified until `M221 S100` for that extruder (`T` on Marlin, `D` on RepRapFirmware, or a bare `M221` on Klipper). On Marlin and RepRapFirmware, an `M221 S100` with no `T` or `D` puts the active tool's extruders back to 100%, so that tool's moves count again whichever drive an earlier `D` named; other tools' moves stay unverified, because which drives a tool uses is set on the printer. The script tells apart up to 32 such flows; any more may reach any tool, so a tool's moves after them are unverified until an `M221 S100` while that tool is active. The script is this strict about flow because each firmware reads it differently: Marlin as a 16-bit whole number (`S0.5` is 0%, and `S65536` wraps to 0%), RepRapFirmware from 1% up (ignoring `S` below 1) and only on moves that name an axis, and Klipper as one factor for every extruder that a tool change resets. Klipper stops the print on `M221 S0` or less, so that fails the command check. Set the flow with the slicer's extrusion multiplier instead, or pass a whole-number flow that the printer profile's own G-code sets with `--flow`, such as `--flow 95` for Prusa's MK3 start G-code. A flow left by an earlier job or set inside a macro is not seen.
- **Every part present.** Each expected part has moves that extrude inside its own labeled section (`; printing object`, `M486`, Cura's `;MESH:`, Klipper's `EXCLUDE_OBJECT_START`); a label that only declares an object is no proof, and moves after a flow other than 100% leave the part unverified. Extrusion that only refills a retraction in the file is no proof either, so it does not count. Extrusion between a firmware retract (`G10`) and its `G11` leaves the part unverified, because the firmware sets the retracted length. The script does not see retractions inside a macro. Without labels, count separate islands of extrusion on the layers just above the first, leaving out skirts, brims, purge lines, wipe and prime towers, and supports. An island count cannot prove which part is which, so the script reports it as unverified; turn on object labels in the slicer.
- **Report** the layer count, the print height, the highest move, the firmware, the slicer and flavor, the slicer's time and filament estimates, any `G2` or `G3` arcs, any `M221` flow commands, and any `M201` to `M205` limits. Those limits change how the printer moves, so they fail the command check until they are compared with the printer's profile and passed with `--allow`.

## STL and 3MF

- **STL** stores only triangles. It has no units (slicers read millimeters), no colors, and one shape per file. Binary STL is 84 bytes plus 50 bytes per facet; ASCII STL is text and several times larger. Prefer binary.
- **3MF** stores units (millimeters by default), several objects, their placement on the plate, and materials. Slicer settings inside a 3MF are vendor metadata, such as PrusaSlicer's `Metadata/Slic3r_PE.config`, so another slicer ignores them.
- **STEP** keeps exact CAD surfaces for exchange between CAD programs; slicers mesh it on import.

Check every mesh before slicing: every edge shared by exactly two facets with opposite directions (closed and consistently wound), normals pointing out of the material (an outer surface has a positive signed volume; the inner surface of an enclosed cavity a negative one), one shell per part plus one for each enclosed cavity, no facet with zero area (two corners the same point, or all three on one line, which a closed mesh can still hold), and the expected size. The skill's `scripts/check-stl.py` runs these checks on binary and ASCII STL:

```text
python scripts/check-stl.py out/base.stl out/bolt.stl --max-size 220x220x250
python scripts/check-stl.py out/base.stl --size 40x40x15.75
```

`--size` compares one file with its designed size (within `--tol`, 0.1 mm by default), and `--shells N` accepts a part with N separate shells, such as a print-in-place assembly or a part with an enclosed cavity (the cavity counts as a shell). With several files it also prints the gap between them. For a 3MF, check the STL of each part. Each file may be at most 256 MiB (`--max-mb N`) and hold at most 1,000,000 facets (`--max-facets N`; each facet takes up to about 2 KB of memory once loaded). Both limits are checked before the facets are loaded, and a file over either one is not checked: the script stops with a read error instead of filling memory. A coordinate that is not a finite number is also a read error, and so is an ASCII coordinate beyond about 3.4e38, which a slicer reads as infinity. An ASCII STL must be laid out as both PrusaSlicer and Cura read it, or it is a read error that names the line: `solid`, then for each facet `facet normal` with three numbers, `outer loop`, three `vertex` lines of three numbers each, `endloop`, and `endfacet`, then `endsolid`. Each record takes a line of its own, with its keyword in lowercase, and lines end in LF or CRLF. Blank lines, indents, and more than one solid pass. PrusaSlicer counts facets by counting lines, which is why the layout is this strict: two records on one line, or lines that end in CR alone, would make it read too few facets without a warning. It also counts some lines the script lets through: a line of four or more spaces or tabs, an indented `solid` or `endsolid` line, and each further 99 characters of a long line. Six or more of those make PrusaSlicer look for a facet that isn't there, and it refuses the file with an error rather than losing a facet. If PrusaSlicer refuses an ASCII file the script passed, remove those lines. PrusaSlicer also tells binary STL from ASCII by bytes 85 to 212 alone: any byte above 127 there makes the file binary, and none makes it text. So a character that isn't ASCII there, usually in a long solid name, is a read error in an ASCII file. A binary file with no byte above 127 there is a read error too; that comes from facets written with zero normals and round coordinates, so export it again with facet normals.

## Bambu Printers and .gcode.3mf

Bambu printers print a `.gcode.3mf` file: a 3MF package that holds the G-code for each plate at `Metadata/plate_<n>.gcode`. Bambu Studio and OrcaSlicer write it. To check the G-code, read that entry from the package (it is a ZIP file) and run the same checks; `check-gcode.py` reads it from the package itself, with `--plate N` when there is more than one plate, and `--firmware other`, since Bambu printers run Bambu's own firmware.

## Sources

Read on 2026-12-17.

- FDM fits, walls, overhangs, bridges, and holes: <https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135>, <https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/>, <https://www.amf.uzh.ch/dam/jcr:fd1ee024-1a98-488b-89ec-ffd85befa786/Design-Guideline-FDM.pdf>, <https://www.protolabs.com/services/3d-printing/fused-deposition-modeling/>
- Resin, SLS, MJF, and metal: <https://formlabs.com/global/white-papers/form-4-design-guide/>, <https://www.hubs.com/knowledge-base/how-design-parts-sla-3d-printing/>, <https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/>, <https://www.hp.com/us-en/printers/3d-printers/learning-center/how-to-design-3d-print-model.html>, <https://www.protolabs.com/media/bn1dvyuy/pl_3dp_dmls_design_guide_en.pdf>
- Firmware: <https://marlinfw.org/docs/gcode/>, <https://github.com/Klipper3d/klipper/blob/master/docs/G-Codes.md>, <https://github.com/Klipper3d/klipper/blob/master/docs/Slicers.md>
- PrusaSlicer (settings, heat-up order, the `--merge` crash): <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/PrintConfig.cpp>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/GCode.cpp>, <https://github.com/prusa3d/PrusaSlicer/issues/14548>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/resources/profiles/PrusaResearch.ini>
- OrcaSlicer, Bambu Studio, CuraEngine, Simplify3D: <https://github.com/OrcaSlicer/OrcaSlicer/blob/v2.5.4/src/OrcaSlicer.cpp>, <https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage>, <https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Format/bbs_3mf.hpp>, <https://github.com/Ultimaker/CuraEngine/blob/5.14.1/src/communication/CommandLine.cpp>, <https://github.com/Ultimaker/Cura/blob/5.14.1/resources/definitions/fdmprinter.def.json>, <https://simplify3d.com/products/simplify3d-software/release-notes/>
- STL and 3MF: <https://en.wikipedia.org/wiki/STL_(file_format)>, <https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md>, <https://github.com/prusa3d/PrusaSlicer/blob/version_2.9.8/src/libslic3r/Format/3mf.cpp>
