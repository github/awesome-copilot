#!/usr/bin/env python3
"""Check a sliced G-code file before anyone prints it.

FILE is a G-code file, or a Bambu .gcode.3mf (add --plate N when it holds several
plates). Take every limit from the printer and filament maker or the user's verified
profile; none has a default. --firmware names the printer's firmware, as the printer
or its maker states it: it decides which commands the script follows and how, and the
file's own flavor comments are only checked against it.

Each check prints PASS, FAIL, or UNVERIFIED (the script cannot decide: check it by
hand, and report it with the file):

  file       the file has extruding moves, and every flavor it names (gcode_flavor,
             ;FLAVOR:) is one --firmware runs: its own, or Marlin's or Smoothieware's
             on Klipper, as Klipper's documentation allows (not checked with
             --firmware other). Cura's ;FLAVOR:RepRap is RepRapFirmware; PrusaSlicer's
             gcode_flavor = reprap is RepRap/Sprinter, whose G-code Marlin reads. A
             volumetric flavor, whose E values are filament volume, fails on any
             --firmware
  home       X, Y, and Z are homed before every extruding move. Klipper's G28, and
             every command the script follows, is taken to be Klipper's own: a
             [homing_override] section, or a gcode_macro with rename_existing, makes
             it a macro the script cannot see
  heat       every extruding move runs at a nozzle target inside --nozzle, after a
             wait (M109, M116 in a RepRapFirmware file, or a --start-macro with its
             nozzle parameter named) that no later shutdown, standby target, or tool
             change has undone; so does a firmware unretract (G11). When the low end
             of --bed-temp is above 0, the bed needs the same: a target inside
             --bed-temp and a wait (M190, M116, or the macro's bed parameter) that no
             later M140 S0, TURN_OFF_HEATERS, or target outside the range has undone.
             A range from 0, such as 0-0, is an unheated profile and needs no bed
             wait. A heater may start hotter than its range: from the printer's last
             job, after a target above the range, or after a macro. Then only a wait
             that also cools counts: M109 R and M190 R on Marlin, R or M116 on
             RepRapFirmware, and on Klipper any M109, M190, or macro wait once
             --pid-waits says printer.cfg uses control: pid. M109 S and M190 S, and
             Klipper's waits under bang-bang control, wait only while heating and
             leave it unverified. --cold-start says the printer starts no hotter
             than the ranges, which covers the last job but not a target above the
             range or a macro. The wait is for the active tool. The script follows
             T on Marlin and RepRapFirmware and Klipper's ACTIVATE_EXTRUDER (a
             change starts E at 0 and puts the flow back to 100%), but which tool
             is active is unknown at the start of the file and after a macro, a
             Klipper tool change included. Until the file selects one, a wait that
             names no tool still counts (M109 R, or M116 after a target that names
             none), a wait for a named tool counts once that tool is selected
             (M109 T0, then T0), and a tool selected after a wait that named none
             is unverified until it is waited for. A named tool turned
             off or set outside --nozzle meanwhile makes a wait for the active tool
             unverified, as the active tool may be that tool. On selecting a tool, a
             target off or outside --nozzle counts if the file set it last: the active
             tool's makes the tool unverified, its own makes it fail
  bounds     every move, arcs included, resolves to a position inside the bed (or
             --travel) and 0 to --max-z. --bed WxH puts the bed's origin at its
             front-left corner; give X0:X1,Y0:Y1 for any other origin. With
             --round-bed, as on a delta, the bed is the circle inside the --bed
             square and --travel the circle inside its own: every move end, and
             the farthest point of every arc, must lie inside the circle. G28 and
             probing leave the head where the printer chose, so a move from there is
             unverified unless --home-inside says that lies inside the limits.
             Bed-leveling compensation can change Z: unless the file turns it off
             with M420 S0 after its last G28, G29, or G80 (Marlin), or
             --bed-leveling-off says the printer has it off, every move from the
             first one on is unverified. A move before G90 or G91, or after a macro,
             cannot be placed: the printer may still be in relative mode. Nor can a
             move before G21 outside Klipper (which has no inch mode): the printer
             may still be in inches. G20, given with --allow, is followed as inches.
             An arc whose end is off the circle its start and center give, by more
             than 0.005 mm and 0.1% of the radius or by more than 0.5 mm, is
             unverified: the firmware sweeps the start radius and then moves
             straight to the end, which is not the arc the file describes.
             Arcs are traced only in the XY plane: after G17, or from the start on
             RepRapFirmware, which starts every file there. Any other arc is
             unverified, such as one after a macro, G18, or G19. So is an extruding
             move that starts or ends with X, Y, or Z unknown, since the filament
             goes down along its whole path: G28 and macros leave an axis unknown
             until a move sets it, and a move that sets it starts from wherever the
             head was. An E-only move extrudes where the nozzle is. A G command the
             script does not model, allowed or not, such as Marlin's G5 spline or
             G12 nozzle clean, may move the head anywhere: that line is unverified,
             and the position is unknown after it. With --travel wider than the
             bed, extrusion inside a labeled object, supports and brims included,
             must still stay on the bed; only moves outside the objects, such as a
             purge line, may use the wider travel. A firmware retract
             (G10, G11) may lift Z by a firmware setting the script does not read.
             G28 clears only the offset G92 set. Any macro, a --start-macro
             included, may set one that homing keeps, so moves after it stay
             unverified: on Klipper until a SET_GCODE_OFFSET with X, Y, and Z
             values and a G28 after the macro, and on other firmware to the end
             of the file. A command that moves the coordinate system has the same
             effect: M290, G53 to G59.3, M218, RepRapFirmware's G10 with L, X, Y,
             or Z, or, with --firmware other, G29.1. The printer is taken to start the
             file with no offset: one left from an earlier print, such as a
             babystep, or set by RepRapFirmware's start.g, which runs before the
             file, is not seen
  temps      every nozzle target is 0 or inside --nozzle or --nozzle-standby; every
             bed target is 0 or inside --bed-temp; a start macro's temperatures are
             read only from the parameters --start-macro names, and any others it
             may set are unverified until --macro-checked says its definition, and
             every macro it calls, were read. The file must end with every heater it
             set at 0: one still above 0 stays hot after the print until the
             printer's idle timeout, if it has one, turns it off, so it fails. A
             heater a macro may have set, with no M104 S0, M140 S0, or
             TURN_OFF_HEATERS after it, is unverified, and so is a nozzle set while
             the active tool was unknown when only named tools were turned off later.
             On RepRapFirmware a tool in standby, as a tool becomes when another is
             selected, is held at its standby target: one that G10 R set must end at
             0 too (G10 P1 R0), on every tool but the one still active. A macro may
             heat a nozzle the file never names, so after one the end state is
             unverified until Klipper's TURN_OFF_HEATERS, or until the file turns off
             each of the --extruders nozzles the printer has
  commands   nothing that changes firmware settings or stops the machine, and every
             other command is one --firmware runs (the script's Marlin, Klipper, and
             RepRapFirmware lists) or one given with --allow. Marlin reads a
             sub-code only for G38, G53 to G59, and G92 and runs any other as its
             command, so there a sub-code given with --allow (M104.1) is checked
             and followed as that command: M104.1 S300 fails as M104 S300 does.
             With --firmware other, an M command's sub-code counts as a macro the
             script cannot read. A start macro's own commands are unverified until
             --macro-checked. A line that names a tool the printer does not have,
             by --extruders (T1, M104 T1, or ACTIVATE_EXTRUDER EXTRUDER=extruder1 on
             a printer with one nozzle), fails, since Klipper stops the print on it
             and Marlin and RepRapFirmware skip it; with no --extruders, a tool past
             0 is unverified. A forbidden command
             fails wherever it stands on a line, and a line holding more than one
             command fails. That includes a command after the quoted text of M117
             and the other text commands on RepRapFirmware, which runs it, and a
             capital G with a number in M117 or M118 text on Marlin and other firmware,
             quoted or not, which Marlin before 1.1 ran. So does a parameter the script
             reads (a move's axes, a temperature, a flow) given twice or with no
             number, since firmware differ on which copy counts and on what an empty
             value means, or with a value that is not one number (F1200:0, X1,5,
             X1 2), which Klipper stops the print on (as it does in G4, M106, M204,
             M220, and SET_GCODE_OFFSET) and Marlin reads only the leading digits
             of (a colon list such as E0.1:0.2 gives RepRapFirmware one value for
             each extruder, which the script does not follow either); and, on any
             firmware but Klipper, one with an E right
             after a number (S95E1, S95.E1), which RepRapFirmware and Marlin before
             1.1 read as an exponent (950); on Marlin, only an E followed by a
             digit, or by a sign and a digit (S95E-1), counts. G20 needs --allow,
             and Klipper rejects it in any case. Klipper also rejects an arc after
             G91, an R arc, one with no offset in its plane, and an
             ACTIVATE_EXTRUDER that names no extruder (extruder, extruder1 to
             extruder98), a move with F of 0 or less, and a SET_GCODE_OFFSET
             MOVE=1 whose MOVE_SPEED is not above 0, which stop the print, so
             those fail too. So does any value outside the limits Klipper's
             source sets on the commands the script accepts (G4 P below 0, M106 S
             below 0, M204 and M220 S of 0 or less, SET_VELOCITY_LIMIT,
             SET_PRESSURE_ADVANCE ADVANCE below 0 or SMOOTH_TIME above 0.2, and
             SET_PRINT_STATS_INFO layers that are not whole numbers from 0), or one
             that is not a finite number; an extended command with a word that has
             no = or an unclosed quote, which Klipper calls malformed;
             EXCLUDE_OBJECT_START with no NAME; and EXCLUDE_OBJECT_DEFINE with a
             CENTER or POLYGON that is not JSON, which shuts Klipper down. A
             negative G4 fails on any firmware: Marlin reads G4 P-1 as about 49
             days with the heaters on. G4 pauses that add up to more than
             --max-dwell seconds (1800 unless given) are unverified, since no
             firmware limits a pause and the heaters stay as the file left them.
             On Marlin and other firmware, a lowercase command or parameter
             letter fails: Marlin reads only capitals unless built with
             GCODE_CASE_INSENSITIVE, so M109 s200 R300 heats to 300 C. Outside
             Klipper, a command with a letter, digit, or space outside ASCII fails
             too: the firmware reads
             bytes, where Python would take a long s for S or an Arabic-Indic digit
             for a number.
             M486 with C, P, or U, which cancels or restores an object, fails too.
             Bed leveling may not save: on Marlin and other firmware, G29 with S,
             under any sub-code, is forbidden (Marlin's Unified Bed Leveling saves
             the mesh to EEPROM with it), and RepRapFirmware's G29, G29 S0, and
             G29 S3, which save the height map to the SD card, need --allow G29. In
             a Klipper file, a G or M command Klipper lacks, and a tool change, run
             only as macros, even with --allow (except G2, G3, G10, G11, G17-G19,
             and M118, which Klipper's own config sections add), so the script stops
             trusting homing, heat, and positions after them, as it does after
             RepRapFirmware's M98, its G29 with no S (mesh.g), and its tool changes,
             and after Marlin's M810-M819. RepRapFirmware also runs files on the
             printer for G28 (its homing files) and for probing (G29 S0, G30,
             M401, M402: deployprobe.g and retractprobe.g), which count as macros
             unless --plain-homing says they were read and only home and probe,
             and for G32, M0, M1, M24, M25, M226, M600, and M701 to M703, which
             count as macros even with --allow. It runs a G or M command it lacks
             as the file of that name (such as M1234.g) if there is one, which the
             script cannot see, so such a command counts as a macro even with
             --allow.
  extrusion  every E move comes after the M82 or M83 it depends on, an absolute E
             move after a G92 E that set the position it starts from, and net
             extrusion is positive. A command the script cannot read, such as a
             start macro, may change both: E moves that depend on them afterwards
             are unverified until the file states them again. So is an E move
             before the units are known (G21, as for bounds). The flow has to be
             stated too: the printer keeps the flow of its last job or its own
             menu, and a macro may set any, so an E move is unverified until an
             M221 S100 reaches its extruder (with --extruders 1, the active tool is
             tool 0 whether or not the file names it). An E move after an M221 S
             other than 100 is likewise unverified until M221 S100 for that
             extruder (T on Marlin, D on RepRapFirmware, or a bare M221 on
             Klipper). On Marlin and RepRapFirmware an M221 S100 with no T
             or D puts the active tool's extruders back to 100%, so that tool's
             moves count again whichever drive an earlier D named; other tools'
             moves stay unverified, since which drives a tool uses is the printer's
             setting. Past 32 such flows, the rest are not told apart: they may
             reach any tool, until an M221 S100 while that tool is active. Each
             firmware reads the value differently (Marlin as a 16-bit whole
             number, RepRapFirmware from 1% up, ignoring S below 1, Klipper as
             one factor that a tool change resets). A
             whole-number flow that the printer profile's own G-code sets, passed
             with --flow (95 in Prusa's MK3 start G-code), counts as 100.
             Klipper stops the print on M221 S0 or less, which fails the command
             check.
  parts      exactly --parts labeled objects have extruding moves in their own
             sections; without labels, that many islands of extrusion on the layers
             just above the first. Skirts, brims, purge lines, wipe and prime towers,
             and supports do not count. Nor does extrusion that only refills a
             retraction in the file: it is no proof that a part prints. Extrusion
             between a firmware retract (G10) and its G11 leaves the part
             unverified, since the firmware sets the length. Retractions inside a
             macro are not seen

Limits, so that a damaged or hostile file cannot exhaust memory or time: the file,
a .gcode.3mf package, and its plate once decompressed may each hold at most --max-mb
MiB (256 by default); a .gcode.3mf may list at most 10000 entries in a central
directory of at most 1 MiB, checked before the package is opened; a line longer
than 1 MiB is a read error; an arc longer than 10 m is reported as UNVERIFIED
instead of being sampled; arcs are checked against the limits from their extreme
points, and sampled only when they extrude on a layer kept for island counting,
with the samples counted in its work; and island counting stops, as UNVERIFIED,
after a fixed amount of work.

Standard library only. It reads the file and never sends anything to a printer.
Exit code 0 when every check passes, 1 when any fails, 3 when none fails but some
are unverified, and 2 on a usage or read error.
"""

import argparse
import collections
import contextlib
import hashlib
import io
import json
import math
import os
import re
import shlex
import stat
import struct
import sys
import traceback
import zipfile
import zlib

FORBIDDEN = {
    "M500": "save settings to EEPROM",
    "M502": "factory reset",
    "M303": "PID autotune",
    "M92": "set steps per mm",
    "M206": "set home offsets",
    "M428": "set home offsets here",
    "M851": "set probe offset",
    "M211": "software endstops",
    "M997": "firmware update",
    "M112": "emergency stop",
    "M410": "quick stop",
    "M999": "restart the firmware",
    "SAVE_CONFIG": "Klipper save config",
    "RESTART": "Klipper host restart",
    "FIRMWARE_RESTART": "Klipper firmware restart",
    "G29 S": "Marlin's Unified Bed Leveling saves the mesh to EEPROM with S",
}
# Commands slicers write that change no saved setting or safety limit, by the firmware
# that runs them itself (Klipper without optional config sections). The script follows
# the ones that move, home, heat, or label; the others it only lets through. A command
# outside the --firmware set fails the command check and is not followed until it is
# checked against the printer and passed with --allow: Marlin does not run Klipper's
# TURN_OFF_HEATERS, so a Marlin file that relies on it leaves the heaters on. M73 and
# M117 need a display module on Klipper, which otherwise ignores them harmlessly.
COMMON = {
    "G0", "G1", "G4", "G21", "G28", "G90", "G91", "G92", "M18", "M73", "M82", "M83", "M84",
    "M104", "M105", "M106", "M107", "M109", "M114", "M115", "M117", "M140", "M190", "M220",
    "M221", "M400",
}
NATIVE = {
    "marlin": COMMON | {
        "G10", "G11", "G17", "G29", "G80", "M17", "M75", "M76", "M77", "M118", "M201", "M203",
        "M204", "M205", "M300", "M420", "M486", "M900"},
    "klipper": COMMON | {
        "M204", "EXCLUDE_OBJECT_DEFINE", "EXCLUDE_OBJECT_START", "EXCLUDE_OBJECT_END",
        "SET_PRINT_STATS_INFO", "SET_PRESSURE_ADVANCE", "SET_VELOCITY_LIMIT", "TURN_OFF_HEATERS",
        "SET_GCODE_OFFSET", "ACTIVATE_EXTRUDER"},
    "rrf": COMMON | {
        "G10", "G11", "G17", "G29", "M17", "M116", "M118", "M201", "M203", "M204", "M205",
        "M300", "M486", "M572"},
    None: COMMON,  # --firmware other: a firmware the script has no list for
}
# Commands that move the coordinate system: babystepping (M290), workplaces (G53 to
# G59.3), and hotend offsets (M218); RepRapFirmware's G10 with L, X, Y, or Z; and with
# --firmware other, Bambu's Z trim (G29.1).
# The script does not model them, so after one, passed with --allow or not, the offset
# is unknown.
SHIFTS_COORDINATES = {"M290", "G53", "G54", "G55", "G56", "G57", "G58", "G59", "M218"}
KNOWN = set().union(*NATIVE.values()) | {"G2", "G3", "G18", "G19", "G20"}  # every command the script can follow
# Marlin reads a sub-code only for G38, G53 to G59, and G92 (G92.1 zeroes the workspace
# offset, G92.9 sets the position) and runs any other command's sub-code as the command
# itself. The script models G29 and G80 sub-codes apart, as probing.
MARLIN_SUBCODES = {"G29", "G80", "G92"}
# G and M commands that Klipper's own config sections add: [gcode_arcs] (with G2 and G3),
# [firmware_retraction], and [respond]. Klipper runs any other G or M command it lacks
# only as a gcode_macro, so even with --allow the script follows nothing it does.
KLIPPER_MODULES = {"G10", "G11", "G17", "G18", "G19", "M118"}
# --firmware values, and the slicer flavors each runs. Klipper's documentation says the
# Marlin flavor works well with it, and so does Smoothieware's; Cura has no Klipper flavor.
FIRMWARES = {"marlin": "marlin", "klipper": "klipper", "reprapfirmware": "rrf", "other": None}
FLAVORS_FOR = {"marlin": {"marlin"}, "klipper": {"klipper", "marlin", "smoothie"}, "rrf": {"rrf"}}
# RepRapFirmware runs a file on the printer for each of these, which may do anything.
# G28 runs its homing files (homeall.g, or homex.g, homey.g, and homez.g), and probing
# (G30, M401, M402, and G29 S0) runs the probe's deployprobe.g and retractprobe.g; with
# --plain-homing those were read and only home and probe. The rest run the files named.
RRF_FILES = {"G32": "bed.g", "M0": "stop.g", "M1": "sleep.g", "M24": "resume.g", "M25": "pause.g",
             "M226": "pause.g", "M600": "filament-change.g or pause.g", "M701": "load.g",
             "M702": "unload.g", "M703": "the filament's config.g"}
RRF_PROBES = {"G30", "M401", "M402"}
FILE_RUNS = ("(homing files)", "(probe files)")
# RepRapFirmware's G29 S values that only load or clear a height map. S0 probes and saves
# the map to the SD card, S3 saves it to a named file, and G29 with no S runs mesh.g, or
# acts as S0 when there is none.
RRF_G29_READS = {1.0, 2.0, 4.0}
# Machine limits change how the printer moves: they pass only with --allow, once they
# match the printer's profile, even on the firmware that runs them.
LIMITS = {"M201", "M203", "M204", "M205", "SET_VELOCITY_LIMIT"}
# Commands whose words are free text to the end of the line (Marlin and Klipper also
# read M118 that way; RepRapFirmware wants its text quoted), and those that take a T
# word as a parameter rather than as a tool change, for finding a second command.
TEXT_CMDS = {"M23", "M28", "M30", "M32", "M36", "M117"}
# The parameters whose values the script reads, by command. Given twice, or with no
# number, they read differently on each firmware (the first or the last copy; 0, an
# error, or no change), so such a line is not read and fails the command check.
VALUE_WORDS = dict.fromkeys(("G0", "G1", "G2", "G3"), "XYZEIJRP")
VALUE_WORDS.update({"G92": "XYZE", "G10": "PSR", "M104": "STRI", "M109": "STRI", "M140": "SRI",
                    "M190": "SRI", "M116": "P", "M221": "STD", "G4": "PS", "M220": "S", "M420": "S"})
T_PARAM_CMDS = {"M104", "M109", "M204", "M205", "M221", "M486", "M900"}
# Klipper commands that read their parameters as numbers, beyond those the script reads.
KLIPPER_NUMERIC = {"G4", "M73", "M106", "M204", "M220"}
# The limits Klipper's source sets on the parameters of the commands the script accepts:
# gcmd.get_float or get_int with minval, maxval, above, or below. Klipper stops the print
# on a value outside them, or on one its parser (float or int) cannot read. Each limit is
# (parser, minval, maxval, above, below). M204 reads P and T only when S is not given;
# ACCEL_TO_DECEL is gone from current Klipper, which ignores it, but older Klipper stops on
# a value of 0 or less. M221 S, SET_GCODE_OFFSET, and heater targets are checked elsewhere.
KLIPPER_LIMITS = {
    "G4": {"P": (float, 0, None, None, None)},
    "M73": {"P": (float, None, None, None, None)},
    "M104": {"T": (int, 0, None, None, None)},
    "M109": {"T": (int, 0, None, None, None)},
    "M106": {"S": (float, 0, None, None, None)},
    "M204": {k: (float, None, None, 0, None) for k in "SPT"},
    "M220": {"S": (float, None, None, 0, None)},
    "SET_VELOCITY_LIMIT": {"VELOCITY": (float, None, None, 0, None), "ACCEL": (float, None, None, 0, None),
                           "SQUARE_CORNER_VELOCITY": (float, 0, None, None, None),
                           "MINIMUM_CRUISE_RATIO": (float, 0, None, None, 1),
                           "ACCEL_TO_DECEL": (float, None, None, 0, None)},
    "SET_PRESSURE_ADVANCE": {"ADVANCE": (float, 0, None, None, None),
                             "SMOOTH_TIME": (float, 0, 0.2, None, None)},
    "SET_PRINT_STATS_INFO": {"TOTAL_LAYER": (int, 0, None, None, None),
                             "CURRENT_LAYER": (int, 0, None, None, None)},
}
AUX_FEATURES = ("skirt", "brim", "wipe", "prime", "purge", "support", "custom")
# A start macro parameter the user did not name is taken for a possible heater target
# when its name looks like one and its value could heat something; chamber parameters
# and values such as NOZZLE_DIAMETER=0.4 or BED_MESH=1 are left alone.
TEMP_PARAM = re.compile(r"TEMP|BED|EXTRUDER|HOTEND|NOZZLE")
HEATER_FLOOR = 30.0
STYLE_NAMES = {
    "comment": "'; printing object' labels",
    "label id": "'unique label id' labels",
    "m486": "M486 labels",
    "klipper": "EXCLUDE_OBJECT labels",
    "mesh": "';MESH:' labels",
}
EPS = 1e-3
MAX_MB = 256              # default size budget, MiB
MAX_LINE = 1 << 20        # longest line read at once, bytes
MAX_ZIP_ENTRIES = 10000   # entries a .gcode.3mf may list
MAX_ZIP_DIR = 1 << 20     # size of its central directory, bytes
MAX_ARC_MM = 10000        # longest arc sampled, mm
MAX_DWELL = 1800          # default --max-dwell: the most the G4 pauses may add up to, s
MAX_TOOL = 255            # highest tool number followed
# What each firmware does with a tool number past --extruders.
NO_TOOL = {
    "klipper": "Klipper stops the print on an extruder it does not have",
    "marlin": "Marlin skips a command for an extruder it does not have, so the file and the printer no "
              "longer agree on the tool",
    "rrf": "RepRapFirmware reports an error and skips a command for a tool it does not have",
    None: "the firmware may stop the print or skip the command",
}
START_OVER = "from the printer's last job"  # why a heater may start hotter than its range
MAX_FLOWS = 32            # flows (M221) told apart; more share one entry that reaches every tool
KEPT_FLOW = ("no M221 S100 before it, so the printer may still hold the flow of its last job or its own "
             "menu (put M221 S100 in the start G-code)")
MAX_NAMES = 5000          # labeled objects kept per label style
MAX_UNKNOWN = 64          # unknown command names kept
INCH = 25.4               # mm per inch, for files in G20 units
# Commands Klipper rejects with an error, which stops the print.
KLIPPER_STOPS = {
    "G20": "Klipper has no inch mode: it rejects G20, which stops the print",
    "M221 S0 or less": "Klipper stops the print on a flow of 0 or less",
    # Klipper's [gcode_arcs] raises an error on these arcs, which stops the print.
    "G2/G3 in relative mode": "Klipper rejects an arc after G91, which stops the print",
    "G2/G3 with R": "Klipper has no R arcs: it rejects them, which stops the print",
    "G2/G3 with no offset": "Klipper rejects an arc with no I, J, or K offset in its plane, which stops the print",
    "ACTIVATE_EXTRUDER with an unknown name": "Klipper names its extruders extruder, extruder1, extruder2, and "
                                              "so on, and rejects any other name, which stops the print",
    "a value that is not one number": "Klipper reads a value up to the next letter (or, after NAME=, the next "
                                      "space) and stops the print on one that is not a number, such as F1200:0",
    "a malformed extended command": "Klipper reads an extended command's parameters as NAME=VALUE, split as a "
                                    "shell would split them, and stops the print on a word with no = or on an "
                                    "unclosed quote",
}
LENGTH_WORDS = "XYZEIJR"  # move and G92 words given in the file's units
KEEP = 4                  # failing lines kept for each report
KEPT_LAYERS = 11          # lowest layers kept for island counting
CELL = 1.0                # island raster cell, mm
RASTER_BUDGET = 20000000  # raster steps before island counting stops
CODE = re.compile(r"([GMT])0*(\d+(?:\.\d+)?)", re.I)
WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
# A parameter with one whole number, or none: what WHOLE.sub leaves behind is a value that
# runs on past its number, such as F1200:0, X1,5, X1.2.3, or X1 2.
WHOLE = re.compile(r"[A-Z]\s*(?:[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?![\d.]))?")
PARAM = re.compile(r'\b(\w+)=("[^"]*"|\S+)')
INFO = (
    ("slicer", r"generated (?:by|with) (.+?)(?: on \d{4}-.*)?$"),
    ("slicer", r"Generated with (.+)$"),
    ("time", r"estimated printing time \(normal mode\) = (.+)$"),
    ("time", r"TIME:(\d+)$"),
    ("time", r".*total estimated time: ([^;]+)"),
    ("filament", r"filament used \[mm\] = (.+)$"),
    ("filament", r"Filament used: (.+)$"),
    ("printer_profile", r"printer_settings_id = (.*)$"),
    ("print_profile", r"print_settings_id = (.*)$"),
    ("filament_profile", r"filament_settings_id = (.*)$"),
)


class ReadError(Exception):
    """The file cannot be read within the limits."""


class Tally:
    """A count and the first few entries: enough to report, and bounded for any file."""

    def __init__(self):
        self.count, self.items = 0, []

    def add(self, item):
        self.count += 1
        if len(self.items) < KEEP:
            self.items.append(item)

    def __bool__(self):
        return self.count > 0

    @property
    def first(self):
        return self.items[0]


def parse_range(text):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*", text)
    if not m or float(m.group(1)) > float(m.group(2)):
        raise argparse.ArgumentTypeError("expected LOW-HIGH in C, such as 190-220")
    return float(m.group(1)), float(m.group(2))


def parse_bed(text):
    """The bed's X and Y bounds: WxH for a bed whose origin is its front-left corner, or the
    bounds themselves, X0:X1,Y0:Y1, for any other origin, such as a delta's center."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)\s*", text)
    if m:
        return (0.0, float(m.group(1))), (0.0, float(m.group(2)))
    try:
        return parse_travel(text)
    except argparse.ArgumentTypeError:
        raise argparse.ArgumentTypeError("expected WxH in mm for a bed whose origin is its front-left corner, "
                                         "such as 220x220, or its bounds X0:X1,Y0:Y1, such as "
                                         "--bed=-110:110,-110:110 for a bed centered on the origin")


def parse_travel(text):
    num = r"\s*(-?\d+(?:\.\d+)?)\s*"
    m = re.fullmatch(num + ":" + num + "," + num + ":" + num, text)
    if not m:
        raise argparse.ArgumentTypeError("expected X0:X1,Y0:Y1 in mm, such as --travel=-2:222,-3:222")
    x0, x1, y0, y1 = (float(g) for g in m.groups())
    if x0 >= x1 or y0 >= y1:
        raise argparse.ArgumentTypeError("each travel range must run from low to high")
    return (x0, x1), (y0, y1)


def parse_names(text):
    return [n.strip().upper() for n in text.split(",") if n.strip()]


def flavor_family(name, cura=False):
    """The firmware a slicer flavor is written for, or None for one the script does
    not know (Cura's Griffin among them) or that writes E as filament volume. Cura
    names RepRapFirmware ;FLAVOR:RepRap; PrusaSlicer's "reprap" is RepRap/Sprinter."""
    low = name.lower()
    if "volumetric" in low:
        return None
    if "reprapfirmware" in low or "reprap (reprap)" in low or (cura and low == "reprap"):
        return "rrf"
    if "klipper" in low:
        return "klipper"
    if "marlin" in low or "sprinter" in low or low == "reprap":  # PrusaSlicer's "reprap" is RepRap/Sprinter
        return "marlin"
    if "smoothie" in low:
        return "smoothie"
    return None


def base_code(code):
    """A G or M code without its sub-code: Marlin runs M500.1 as M500."""
    return code.split(".", 1)[0]


def parse_macros(text):
    """NAME[:NOZZLE_PARAM[:BED_PARAM]], comma-separated: a start macro and the exact
    parameters its definition reads for the nozzle and bed temperatures."""
    out = []
    for item in text.split(","):
        parts = [p.strip().upper() for p in item.split(":")]
        if parts == [""]:
            continue
        if len(parts) > 3 or not parts[0] or not all(re.fullmatch(r"[A-Z0-9_.]*", p) for p in parts):
            raise argparse.ArgumentTypeError(
                "expected NAME[:NOZZLE_PARAM[:BED_PARAM]], such as START_PRINT:EXTRUDER_TEMP:BED_TEMP")
        parts += [""] * (3 - len(parts))
        out.append((parts[0], parts[1] or None, parts[2] or None))
    return out


def parse_flows(text):
    """Comma-separated whole-number M221 flows from 1 to 32767, such as 95."""
    out = []
    for part in text.split(","):
        part = part.strip()
        # Marlin reads M221 S as a 16-bit number, so a larger flow wraps around.
        if not re.fullmatch(r"[0-9]{1,5}", part) or not 1 <= int(part) <= 32767:
            raise argparse.ArgumentTypeError("expected whole-number percentages from 1 to 32767, such as 95")
        out.append(float(part))
    return out


def positive_mm(text):
    try:
        v = float(text)
    except ValueError:
        v = float("nan")
    if not (math.isfinite(v) and v > 0):
        raise argparse.ArgumentTypeError("expected a size in mm above 0, such as 250")
    return v


def positive_int(text):
    if not re.fullmatch(r"\s*\d+\s*", text) or int(text) < 1:
        raise argparse.ArgumentTypeError("expected a whole number of 1 or more")
    return int(text)


def seconds(text):
    try:
        v = float(text)
    except ValueError:
        v = float("nan")
    if not (math.isfinite(v) and v >= 0):
        raise argparse.ArgumentTypeError("expected a time in seconds from 0, such as 1800")
    return v


def fmt(v):
    return ("%.2f" % (v + 0.0)).rstrip("0").rstrip(".")


def shown(text):
    """The text with control, format, and other unprintable characters escaped,
    so a file name or error cannot rewrite the report on a terminal."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def clip(text, n=200):
    text = shown(text)
    return text if len(text) <= n else text[:n - 3] + "..."


def label_key(name):
    """The key a labeled object is counted under: its shown name, shortened, and a digest
    of the full name, so two labels never merge because their shown names match."""
    return clip(name), hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def within(v, rng):
    return rng[0] - EPS <= v <= rng[1] + EPS


def is_layer_marker(comment):
    return comment in ("LAYER_CHANGE", "CHANGE_LAYER") or re.fullmatch(r"LAYER:-?\d+", comment) is not None


def arc_geometry(x0, y0, x1, y1, cx, cy, clockwise):
    """Radius, start angle, direction, sweep, and the extreme points in X and Y of an
    arc, found without sampling it."""
    r = math.hypot(x0 - cx, y0 - cy)
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    sign = -1.0 if clockwise else 1.0
    sweep = (sign * (a1 - a0)) % (2 * math.pi)
    if sweep < 1e-9:
        sweep = 2 * math.pi  # start and end coincide: a full circle
    extremes = []
    for k in range(4):
        ang = k * math.pi / 2
        if (sign * (ang - a0)) % (2 * math.pi) <= sweep:
            extremes.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return r, a0, sign, sweep, extremes


def arc_radius_ok(r0, r1):
    """Whether an arc's end lies on the circle its start and center give. Marlin,
    Klipper, and RepRapFirmware do not check: they sweep the start radius to the end's
    angle and finish with a straight move. The script allows what slicers' rounding
    leaves, with grbl's tolerance: 0.005 mm, or up to 0.5 mm when that is within 0.1%
    of the radius."""
    d = abs(r1 - r0)
    return d <= 0.005 or (d <= 0.5 and d <= 0.001 * r0)


def arc_points(cx, cy, r, a0, sign, sweep, x1, y1):
    """Points about 1 mm apart along an arc; the caller keeps r * sweep under MAX_ARC_MM."""
    n = max(4, int(r * sweep))
    return [(cx + r * math.cos(a0 + sign * sweep * i / n), cy + r * math.sin(a0 + sign * sweep * i / n))
            for i in range(n)] + [(x1, y1)]


def arc_far(cx, cy, r, a0, sign, sweep, ox, oy):
    """The point of an arc farthest from (ox, oy), or None when that is one of its ends,
    which are checked as the ends of moves (every point is, around a center on (ox, oy))."""
    if math.hypot(cx - ox, cy - oy) < EPS:
        return None
    ang = math.atan2(cy - oy, cx - ox)
    if (sign * (ang - a0)) % (2 * math.pi) <= sweep:
        return cx + r * math.cos(ang), cy + r * math.sin(ang)
    return None


def circle_in(area):
    """The center and radius of the circle inside a square area, ((X0, X1), (Y0, Y1))."""
    (x0, x1), (y0, y1) = area
    return (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2


def duration(s):
    """Seconds as a person reads them: 90 s, 30 min, 2 h, 49.71 days."""
    for unit, size in (("days", 86400), ("h", 3600), ("min", 60)):
        if s >= size * (2 if unit == "days" else 1):
            return "%s %s" % (fmt(s / size), unit)
    return "%s s" % fmt(s)


def islands(cells, min_size=5.0):
    """Connected groups of raster cells (8 neighbours). Returns the size of each group
    that is at least min_size mm across."""
    seen, sizes = set(), []
    for start in cells:
        if start in seen:
            continue
        seen.add(start)
        stack, xs, ys = [start], [], []
        while stack:
            cx, cy = stack.pop()
            xs.append(cx)
            ys.append(cy)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (cx + dx, cy + dy)
                    if nb in cells and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        size = max(max(xs) - min(xs), max(ys) - min(ys)) * CELL + CELL
        if size >= min_size:
            sizes.append(size)
    return sorted(sizes, reverse=True)


def zip_directory(fh, size):
    """Return the entry count and central-directory size a ZIP's end records claim.
    They are found the way zipfile finds them (an end record with no comment last in
    the file, else the last signature in the final 64 KiB, then any ZIP64 record its
    locator points to), so both can be bounded before zipfile reads the directory.
    Where two readings are possible, the larger counts are returned."""
    tail_len = min(size, (1 << 16) + 22)
    fh.seek(size - tail_len)
    tail = fh.read(tail_len)
    at = len(tail) - 22
    if not (at >= 0 and tail[at:at + 4] == b"PK\x05\x06" and tail[-2:] == b"\0\0"):
        at = tail.rfind(b"PK\x05\x06")
        if at < 0 or at + 22 > len(tail):
            raise ReadError("not a ZIP package: no end of central directory record")
    entries, dir_size = struct.unpack_from("<HI", tail, at + 10)
    end = size - len(tail) + at
    if end >= 20:
        fh.seek(end - 20)
        locator = fh.read(20)
        if locator[:4] == b"PK\x06\x07":
            for where in {end - 20 - 56, struct.unpack_from("<Q", locator, 8)[0]}:
                if 0 <= where <= size - 56:
                    fh.seek(where)
                    record = fh.read(56)
                    if record[:4] == b"PK\x06\x06":
                        on_disk, total, size64 = struct.unpack_from("<QQQ", record, 24)
                        entries, dir_size = max(entries, on_disk, total), max(dir_size, size64)
    return entries, dir_size


def open_gcode(path, plate, budget):
    """Return a label and a function that opens the G-code as a binary stream. The size
    budget is checked here against the file size or the ZIP entry's stated size, and
    again in read_lines() against the bytes actually read. A ZIP's directory is bounded
    before zipfile loads it."""
    over = "%s is over the %d MiB size budget; raise --max-mb if the file is genuine"
    if zipfile.is_zipfile(path):
        size = os.path.getsize(path)
        if size > budget:
            raise ReadError(over % ("the package", budget >> 20))
        with open(path, "rb") as fh:
            entries, dir_size = zip_directory(fh, size)
        if entries > MAX_ZIP_ENTRIES or dir_size > MAX_ZIP_DIR:
            raise ReadError("the package lists %d %s in a %d KiB directory, over the limit "
                            "of %d entries and %d KiB for a .gcode.3mf"
                            % (entries, "entry" if entries == 1 else "entries", dir_size >> 10,
                               MAX_ZIP_ENTRIES, MAX_ZIP_DIR >> 10))
        with zipfile.ZipFile(path) as zf:
            plates = sorted((n for n in zf.namelist() if re.fullmatch(r"Metadata/plate_[0-9]{1,9}\.gcode", n)),
                            key=lambda n: int(re.search(r"([0-9]+)\.gcode$", n).group(1)))
            if not plates:
                raise ReadError("a 3MF package with no Metadata/plate_<n>.gcode; slice it to .gcode.3mf first")
            if plate is None and len(set(plates)) > 1:
                raise ReadError("%d plates (%s); choose one with --plate N"
                                % (len(plates), clip(", ".join(plates))))
            name = plates[0] if plate is None else "Metadata/plate_%d.gcode" % plate
            if plates.count(name) > 1:
                raise ReadError("duplicate plate entry: %s" % name)
            if name not in plates:
                raise ReadError("no %s; the package holds %s" % (name, clip(", ".join(plates))))
            if zf.getinfo(name).file_size > budget:
                raise ReadError(over % (name + " uncompressed", budget >> 20))

        @contextlib.contextmanager
        def opener():
            with zipfile.ZipFile(path) as zf:
                entry = zf.getinfo(name)
                if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ReadError("plate entries must use stored or DEFLATE compression")
                with zf.open(entry) as fh:
                    yield fh
        return "%s (%s)" % (path, name), opener

    with open(path, "rb") as fh:
        info = os.fstat(fh.fileno())
        if stat.S_ISREG(info.st_mode):
            data = None
            if info.st_size > budget:
                raise ReadError(over % ("the file", budget >> 20))
            head = fh.read(4)
        else:
            # A pipe or device states no size and can be read only once, and the check reads
            # the file twice: keep it, within the budget.
            data = fh.read(budget + 1)
            if len(data) > budget:
                raise ReadError(over % ("the input", budget >> 20))
            head = data[:4]
    if head == b"GCDE":
        raise ReadError("binary G-code (.bgcode); export plain G-code (PrusaSlicer binary_gcode = 0) to check it")

    @contextlib.contextmanager
    def opener():
        if data is not None:
            yield io.BytesIO(data)
            return
        with open(path, "rb") as fh:
            yield fh
    return path, opener


def read_lines(opener, budget):
    """Yield the decoded lines, stopping with a ReadError once more than `budget` bytes
    have been read, whatever the ZIP entry said about its size."""
    total = 0
    with opener() as fh:
        while True:
            chunk = fh.readline(MAX_LINE + 1)
            if len(chunk) > MAX_LINE:
                raise ReadError("physical line exceeds the 1 MiB line limit")
            if not chunk:
                return
            if total == 0 and chunk.startswith(b"\xef\xbb\xbf") and chunk[3:].lstrip(b" \t")[:1] in (b";", b"\r", b"\n", b""):
                chunk = chunk[3:]  # a byte order mark before a comment: firmware ignores that line either way
            if b"\r" in chunk.rstrip(b"\r\n"):
                raise ReadError("embedded carriage return: use LF or CRLF command terminators")
            total += len(chunk)
            if total > budget:
                raise ReadError("more than %d MiB once decompressed, over the size budget (--max-mb)" % (budget >> 20))
            if b"\x00" in chunk:
                raise ReadError("embedded NUL byte in G-code")
            yield chunk.decode("utf-8", errors="replace").rstrip("\r\n")


def limit_error(limit, text):
    """What Klipper says of one parameter value, or None when it accepts it."""
    kind, lo, hi, above, below = limit
    try:
        v = kind(text)
    except ValueError:
        return "is not %s" % ("a whole number" if kind is int else "a number")
    if not math.isfinite(v):
        return "is not a finite number"  # nan passes Klipper's tests, but no command means it
    for bound, bad, how in ((lo, lambda b: v < b, "must have minimum of"), (hi, lambda b: v > b, "must have maximum of"),
                            (above, lambda b: v <= b, "must be above"), (below, lambda b: v >= b, "must be below")):
        if bound is not None and bad(bound):
            return "%s %s" % (how, fmt(bound))
    return None


def is_number(text, kind):
    """Whether Klipper's parser (float() or int()) reads text as a number."""
    try:
        kind(text)
        return True
    except ValueError:
        return False


def check(read, a):
    noz, bed_rng, standby = a.nozzle, a.bed_temp, a.nozzle_standby
    xr, yr = a.travel if a.travel else a.bed
    limit = {"X": xr, "Y": yr, "Z": (0.0, a.max_z)}
    # --travel lets moves outside the objects, such as a purge line, leave the bed; the
    # extrusion of a labeled object must stay on the bed itself.
    bed_xy = {"X": a.bed[0], "Y": a.bed[1]}
    # A round bed, such as a delta's, is the circle inside the --bed square, and the head
    # may reach the circle inside the --travel square outside the objects.
    reach = circle_in((xr, yr)) if getattr(a, "round_bed", False) else None
    bed_circle = circle_in(a.bed) if reach else None
    max_dwell = getattr(a, "max_dwell", MAX_DWELL)
    # Axes whose position is unknown only because homing or probing left the head there: a
    # point inside the printer's travel, which --home-inside says lies inside the limits.
    home_left = set()
    allow = {n for group in a.allow for n in group}
    # name -> (nozzle parameter, bed parameter), each None when not given
    macros = {name: (nozzle_p, bed_p) for group in a.start_macro for name, nozzle_p, bed_p in group}

    # The firmware comes from the user, never from the file: a file could name any flavor
    # to choose the rules it is read by. Its flavor comments (at the end of PrusaSlicer
    # files) must each be one that firmware runs, and layer markers decide what counts as
    # the purge line, so read both first.
    dialect = FIRMWARES[a.firmware]
    rrf = dialect == "rrf"
    e_rule = {"rrf": "m8x"}.get(dialect, dialect)
    native = NATIVE[dialect]
    flavor, has_markers, wrong_flavor = None, False, Tally()
    for no, raw in enumerate(read(), 1):
        s = raw.strip()
        if s.startswith(";"):
            c = s[1:].strip()
            m = re.match(r"(gcode_flavor = |FLAVOR:)(.+)$", c)
            if m:
                name = clip(m.group(2).strip())
                flavor = flavor or name
                family = flavor_family(name, m.group(1) == "FLAVOR:")
                if "volumetric" in name.lower() or (dialect is not None and family not in FLAVORS_FOR[dialect]):
                    wrong_flavor.add((no, name))
            has_markers = has_markers or is_layer_marker(c)

    homed = dict.fromkeys("XYZ", False)       # True, False, or None (unknown after a macro)
    pos = dict.fromkeys("XYZ", None)          # physical position, None until known
    # X and Y in the file's own coordinates. Only the parts check uses them: an unknown
    # offset moves a whole path without changing whether it is a path.
    file_xy = dict.fromkeys("XY")
    # Physical minus logical position, in two parts, each None when unknown. G92 sets
    # the shift, and G28 clears it. Homing keeps the other part: Klipper's
    # SET_GCODE_OFFSET, and the home, tool, and workplace offsets of other firmware.
    # The file is taken to start with neither; a macro or tool change may set either.
    shift = dict.fromkeys("XYZ", 0.0)
    shift_why = dict.fromkeys("XYZ", "")
    kept = dict.fromkeys("XYZ", 0.0)
    kept_why = dict.fromkeys("XYZ", "")
    offset = dict.fromkeys("XYZ", 0.0)        # their sum, None when either is unknown
    offset_why = dict.fromkeys("XYZ", "")     # why it is unknown
    # XYZ positioning: True after G90, False after G91, None until the file sets it (the
    # printer may still hold the mode its last job left) and after a macro.
    abs_xyz, m83, marlin_rel = None, False, False
    # Units: "mm" after G21, "inch" after G20, None until the file sets them (the printer
    # may still hold its last job's units) and after a macro. Klipper has no inch mode.
    units = "mm" if dialect == "klipper" else None
    # Why the positioning mode and the units are unknown, for the moves that depend on them.
    xyz_why = "no G90 or G91 before it, so it may be relative (start the file with G90)"
    units_why = "no G21 before it, so it may be in inches (start the file with G21)"
    # Arc plane: "XY" after G17, "ZX" after G18, "YZ" after G19, None until the file sets
    # it and after a macro. RepRapFirmware starts every print file in the XY plane; Marlin
    # and Klipper keep the plane the last job left.
    plane = "XY" if rrf else None
    plane_why = "no G17 before it, so the printer may still be in another arc plane (start the file with G17)"
    e_pos = {"marlin": 0.0, "klipper": 0.0, "m8x": 0.0}
    e_mode_cmd, net_e, ambiguous_e = None, 0.0, Tally()
    # Why the extrusion mode and the E position are not known, or None when they are:
    # (status, reason). The file has to set both before an E move that depends on them.
    e_mode_why = ("FAIL", "no M82 or M83 before it")
    e_pos_why = ("FAIL", "absolute E with no G92 E before it to set where E starts")
    e_unset, e_unseen = Tally(), Tally()
    # Flow (M221): the tools (or RepRapFirmware drives) the file has set to a flow other
    # than 100%, each with where; Klipper's single factor is "all". "kept" is the flow
    # the file has not set: every firmware keeps its last job's flow, or one set from
    # its own menu, and a macro may set any flow. An M221 S100 reaches it per tool.
    odd_flow, flow_cmds = {"kept": KEPT_FLOW}, 0
    # Tools whose E moves an odd flow no longer reaches. Marlin and RepRapFirmware apply
    # an M221 with no T or D to the extruders of the active tool, so S100 that way puts
    # every drive that tool uses back to 100%, whichever drive an earlier M221 D named.
    # Which drives a tool uses is the printer's setting, so other tools stay unverified.
    flow_cleared = {"kept": set()}
    # flow_issue's answer for each tool, until the flow state changes: without it every E
    # move would scan every flow the file has set, up to one for each of 256 tools.
    flow_memo = {}

    def flow_issue(t):
        if t not in flow_memo:
            flow_memo[t] = flow_scan(t)
        return flow_memo[t]

    def flow_scan(t):
        for key, msg in odd_flow.items():
            # Marlin keeps a flow for each extruder, so one known tool's flow does not reach
            # another's moves. A flow set while the active tool was unknown may reach any.
            if (dialect == "marlin" and t is not None and key.startswith("tool ")
                    and not key.startswith("tool ?") and key != "tool %d" % t):
                continue
            cleared = flow_cleared.get(key, ())
            # On a printer with one nozzle, the active tool is tool 0 whether or not it is named.
            if t not in cleared and not (a.extruders == 1 and t in (None, 0) and {None, 0} & cleared):
                return msg
        return None

    def flow_unknown(key, no):
        """After a macro the script cannot read, any tool may print at any flow."""
        odd_flow["kept"] = ("after %s at line %d, which may change the flow (state M221 S100 after it)"
                            % (clip(key, 40), no))
        flow_cleared["kept"] = set()
        flow_memo.clear()

    def missing_tool(t, no, shown):
        """Why a line that names tool t fails, when --extruders says the printer has no tool
        t; None otherwise. With no --extruders, a tool past 0 leaves the line unverified."""
        if t == 0 or (a.extruders and t < a.extruders):
            return None
        if a.extruders:
            return "the printer has %s (--extruders), and %s" % (plural(a.extruders, "nozzle"), NO_TOOL[dialect])
        cmd_unseen.add((no, "%s names T%d, which a printer with one nozzle does not have (pass --extruders with "
                            "the printer's number of nozzles)" % (shown, t)))
        return None

    def tool_key(t):
        """The flow key of tool t, or of the active tool while its number is unknown."""
        return "tool %d" % t if t is not None else "tool ?%d" % active_since
    # Filament each extruder owes from retraction: a later positive E move first refills
    # it, and only what goes beyond counts as fresh extrusion for objects and islands.
    # A firmware retract (G10) owes a length the script does not know, until G11.
    owed, fw_retracted = {}, set()
    unrastered = 0  # extruding moves the island count could not place on the bed
    normal_flows = {100.0} | {f for group in a.flow for f in group}
    flow_unseen = Tally()                     # E moves after a flow the script does not follow
    stores = Tally()                          # RepRapFirmware G29 forms that save the height map
    # The active tool, or None until the file selects it or after a macro.
    # tools[None] represents whichever tool is active; a wait without T reaches it.
    active, active_since, active_why = None, 0, "at the start of the file"
    tools = {None: {"target": None, "ready": False, "why": "no nozzle wait (M109) before it"}}
    first_wait = None
    # Why each heater may be hotter than the top of its range, or "": from the printer's last
    # job (unless --cold-start), after a target above the range, or after a macro. A wait that
    # only heats does not bring it back (M109 S and M190 S on Marlin and RepRapFirmware, and
    # Klipper's waits, which hold a hotter heater only under control: pid); M109 R, M190 R,
    # and RepRapFirmware's M116 wait both ways. A tool not yet seen takes over_default.
    over_default = "" if getattr(a, "cold_start", False) else START_OVER
    # Klipper's M109 and M190 wait both ways under control: pid, which --pid-waits declares.
    pid = dialect == "klipper" and getattr(a, "pid_waits", False)
    # A wait that holds after a macro: Klipper has no M109 R.
    wait_both = "M109 S" if dialect == "klipper" else "M109 R"
    # The bed, held to --bed-temp as each tool is to --nozzle. A range from 0, such as 0-0,
    # is an unheated profile, which needs no wait.
    bed_needed = bed_rng[0] > 0
    bed = {"target": None, "ready": False, "why": "no bed wait (M190) before it", "over": over_default,
           "first": None}
    heat_opaque = None  # (line, name) of the last macro that may set heaters the script cannot see
    unseen = None  # (line, name) of a macro that may heat tools the file never names, until all are off
    idle = {}  # RepRapFirmware standby targets: tool -> [target, line], the target None after a macro
    bed_idle = [0.0, None]  # RepRapFirmware's standby bed target (M140 R): [target, line], None after a macro
    # Bed-leveling compensation is known to be off only after M420 S0, and any G28, G29, G80, or
    # macro may turn it on (Marlin's G28 can restore saved leveling). comp_unsure is the first move
    # made while it may be on: its Z may be raised or lowered by a correction the script does not model.
    comp_off, comp_unsure = a.bed_leveling_off, None
    first_extrude, extruding_moves, line_count = None, 0, 0
    home_events, home_fail, home_unknown = [], None, None
    prehome, last_prehome = Tally(), None
    heat_fail, heat_unverified = Tally(), Tally()
    g11_fail = g11_unverified = False         # a G11 unretract is among those moves
    unresolved, oob = Tally(), Tally()
    lo = dict.fromkeys("XYZ", float("inf"))
    hi = dict.fromkeys("XYZ", float("-inf"))
    z_print = float("-inf")
    temps = {"nozzle": set(), "bed": set()}
    bad_temps, temps_unverified, forbidden = Tally(), Tally(), Tally()
    cmd_unseen = Tally()  # commands run where the script cannot see them, such as inside a start macro
    limit_why = {}  # why each out-of-range value fails, by its forbidden key
    unknown = collections.OrderedDict()
    limit_cmds = arcs = layer_markers = 0
    dwell_total, dwell_longest = 0.0, None   # G4 pauses in seconds; (line, seconds, text)
    styles = collections.OrderedDict()
    m486_names, m486_last, names_over = {}, None, False
    feature, in_layers = None, not has_markers
    layers, z_levels = {}, set()              # lowest layers: z -> raster cells
    raster_work, raster_over = 0, False
    info = {}

    def note_unknown(key, no):
        key = clip(key, 40)
        if key not in unknown and len(unknown) >= MAX_UNKNOWN:
            key = "other commands"
        unknown.setdefault(key, [no, 0])[1] += 1

    def declare(style, name):
        nonlocal names_over
        st = styles.setdefault(style, {"current": None, "objects": collections.OrderedDict(), "unplaced": {}})
        if name is not None:
            name = label_key(name) if isinstance(name, str) else name
            if name not in st["objects"]:
                if len(st["objects"]) >= MAX_NAMES:
                    names_over = True
                    return st, None
                st["objects"][name] = 0.0
        return st, name

    def section(style, name):
        st, name = declare(style, name)
        st["current"] = name

    def note_temp(kind, v):
        if len(temps[kind]) < 32:
            temps[kind].add(v)

    def nozzle_ok(v):
        return v == 0 or within(v, noz) or (standby is not None and within(v, standby))

    def heat_only(cmd, no, what, top, over):
        """Why a wait that only heats leaves a heater that may be hotter unverified."""
        if dialect == "klipper":
            how = ["pass --pid-waits once printer.cfg shows control: pid for it"]
        elif cmd in ("M109", "M190"):
            how = ["wait with %s R" % cmd]
        else:
            how = []
        if over == START_OVER:
            how.append("pass --cold-start if the printer starts no hotter than that")
        return ("%s at line %d waits only while the %s heats, and it may be hotter than %s C %s (%s)" % (
            cmd, no, what, fmt(top), over, ", or ".join(how) or "read the macro's definition"))

    def set_nozzle(t, v, wait, no, cmd, both=False):
        nonlocal first_wait
        note_temp("nozzle", v)
        if not nozzle_ok(v):
            bad_temps.add((no, cmd, "nozzle %s C is outside %s-%s" % (fmt(v), fmt(noz[0]), fmt(noz[1]))))
        st = tools.setdefault(t, {"target": None, "ready": False, "why": ""})
        st["target"], st["at"], st["cmd"] = v, no, cmd
        st.setdefault("over", over_default)
        if v > noz[1]:
            st["over"] = "after %s S%s at line %d" % (cmd, fmt(v), no)
        elif wait and both and v:
            st["over"] = ""
        if t is not None and active is None:
            p = tools[None]
            if wait and within(v, noz):
                named_wait(t, no, cmd)
            elif not within(v, noz) and p["ready"] is True:
                # The active tool may be t, so a target that is off or out of range may reach it.
                p["ready"], p["why"] = None, (
                    "%s at line %d set T%d to %s C, and the active tool, unknown %s, may be T%d (wait with "
                    "%s after it)" % (cmd, no, t, fmt(v), active_why, t, wait_both))
        st.pop("heat_only", None)
        if v == 0:
            st["ready"], st["why"] = False, "the nozzle was turned off (%s S0 at line %d)" % (cmd, no)
        elif not within(v, noz):
            st["ready"], st["why"] = False, "the nozzle target is %s C (%s at line %d), not a printing temperature" % (fmt(v), cmd, no)
        elif wait and st["over"]:
            # A wait that only heats: the nozzle reached the target, but may be above it.
            st["ready"], st["why"], st["heat_only"] = None, heat_only(cmd, no, "nozzle", noz[1], st["over"]), no
        elif wait:
            st["ready"], st["why"] = True, ""
            first_wait = first_wait or (no, cmd, v)
        elif st["ready"] is False:
            st["why"] = "%s S%s at line %d sets the nozzle target without waiting for it" % (cmd, fmt(v), no)

    def wait_current(t, no, cmd):
        nonlocal first_wait
        st = tools.setdefault(t, {"target": None, "ready": False, "why": ""})
        if st["target"] is not None and within(st["target"], noz):
            st["over"] = ""  # RepRapFirmware's M116 waits for a hotter heater to cool too
            st["ready"], st["why"] = True, ""
            first_wait = first_wait or (no, cmd, st["target"])
            if t is not None and active is None:
                named_wait(t, no, cmd)

    def named_wait(t, no, cmd):
        """A wait for tool t while the active tool is unknown: it reaches the active tool only
        if that is t."""
        p = tools[None]
        if p["ready"] is not True:
            how = ("ACTIVATE_EXTRUDER EXTRUDER=extruder%s" % (t or "") if dialect == "klipper" else "T%d" % t)
            p["ready"], p["why"] = None, (
                "%s at line %d waited for T%d, but which tool is active is unknown %s (select it with %s after "
                "the wait, or wait with %s)" % (cmd, no, t, active_why, how, wait_both))

    def set_bed(v, no, cmd, wait=False, both=False):
        note_temp("bed", v)
        if v != 0 and not within(v, bed_rng):
            bad_temps.add((no, cmd, "bed %s C is outside %s-%s" % (fmt(v), fmt(bed_rng[0]), fmt(bed_rng[1]))))
        bed["target"], bed["at"], bed["cmd"] = v, no, cmd
        if v > bed_rng[1]:
            bed["over"] = "after %s S%s at line %d" % (cmd, fmt(v), no)
        elif wait and both and v:
            bed["over"] = ""
        if v == 0:
            bed["ready"], bed["why"] = False, "the bed was turned off (%s S0 at line %d)" % (cmd, no)
        elif not within(v, bed_rng):
            bed["ready"], bed["why"] = False, "the bed target is %s C (%s at line %d), not inside %s-%s" % (
                fmt(v), cmd, no, fmt(bed_rng[0]), fmt(bed_rng[1]))
        elif wait and bed["over"]:
            bed["ready"], bed["why"] = None, heat_only(cmd, no, "bed", bed_rng[1], bed["over"])
        elif wait:
            bed["ready"], bed["why"] = True, ""
            bed["first"] = bed["first"] or (no, cmd, v)
        elif bed["ready"] is False:
            bed["why"] = "%s S%s at line %d sets the bed target without waiting for it" % (cmd, fmt(v), no)

    def standby_bed(v, no):
        """RepRapFirmware's standby bed target (M140 R): the bed stays at it after the file ends
        unless the file sets it back to 0, and it is range-checked as the active target is."""
        if v != 0 and not within(v, bed_rng):
            bad_temps.add((no, "M140", "bed standby %s C is outside %s-%s" % (fmt(v), fmt(bed_rng[0]), fmt(bed_rng[1]))))
        bed_idle[:] = [v, no]

    def select(t, no, standby=True, why="", name=None):
        """Make tool t the active one, or, with None, an active tool whose number the script
        does not know. A known change to another tool needs a new wait (standby) unless the
        firmware leaves the heaters alone, as Klipper's ACTIVATE_EXTRUDER does."""
        nonlocal active, active_since, active_why
        if t is None:
            active_why = why
            if active is not None:
                # The tool that was active may still be: its retraction carries over.
                owed[None] = owed.get(active, 0.0)
                if active in fw_retracted:
                    fw_retracted.add(None)
                else:
                    fw_retracted.discard(None)
            tools.setdefault(None, {"target": None, "ready": None, "why": ""})
            # Flows set for earlier unknown tools merge into one entry, so macros cannot grow
            # the flow state. An M221 S100 adds its tool to every entry there is, so an older
            # entry's set of tools cleared holds each newer one's: the entry with the fewest
            # holds what all of them share, and its line still reaches every other tool.
            earlier = [key for key in odd_flow if key.startswith("tool ?")]
            if len(earlier) > 1 or (earlier and earlier[0] != "tool ?"):
                keep = min(earlier, key=lambda key: len(flow_cleared.get(key, ())))
                kept_msg, kept_set = odd_flow[keep], flow_cleared.get(keep, set())
                for key in earlier:
                    del odd_flow[key]
                    flow_cleared.pop(key, None)
                odd_flow["tool ?"], flow_cleared["tool ?"] = kept_msg, kept_set
            for cleared in flow_cleared.values():  # an M221 S100 reached the tool that was active
                cleared.discard(None)
            flow_memo.clear()
            active, active_since = None, no
            return
        if active is None:
            # The tool that was active may have been t, or another one.
            p = tools[None]
            new = t not in tools  # never named before, so it may be the tool everything so far reached
            st = tools.setdefault(t, {"target": None, "ready": False, "why": "no nozzle wait for T%d before it" % t})
            own_later = st.get("at", 0) > p.get("at", 0)
            # Whichever target the file set last stands, as the active tool may be t. A later
            # printing temperature for the active tool leaves t ready either way.
            if st["ready"] is True and p["target"] is not None and not within(p["target"], noz) and not own_later:
                st["ready"], st["why"] = None, (
                    "%s at line %d: the file set the active tool to %s C before selecting T%d, and that tool "
                    "may have been T%d" % (name or "T%d" % t, no, fmt(p["target"]), t, t))
            elif st["ready"] is not True and (p["ready"] is True or (p["ready"] is None and p.get("heat_only"))) and not (
                    st["ready"] is False and st["target"] is not None and not within(st["target"], noz) and own_later):
                st["ready"], st["why"] = None, (
                    "%s at line %d: the nozzle wait before it was for the active tool, which may not have been "
                    "T%d (wait again after selecting it)" % (name or "T%d" % t, no, t))
            elif new and p["ready"] is None:
                st["ready"], st["why"] = None, p["why"] or (
                    "%s at line %d: the nozzle state before it was for the active tool, which may not have been "
                    "T%d" % (name or "T%d" % t, no, t))
            owed[t] = max(owed.get(t, 0.0), owed.get(None, 0.0))
            if None in fw_retracted:
                fw_retracted.add(t)
        elif t != active:
            if standby:
                st = tools.setdefault(t, {"target": None, "ready": None, "why": ""})
                st["ready"] = None
                st["why"] = ("tool change to T%d at line %d: a new nozzle wait is needed because the tool may "
                             "have cooled to standby" % (t, no))
            else:
                tools.setdefault(t, {"target": None, "ready": False, "why": "no nozzle wait for T%d before it" % t})
        active = t

    def on_bed(x, y):
        return (None not in (x, y) and within(x, limit["X"]) and within(y, limit["Y"])
                and (reach is None or off_circle(x, y, reach) <= EPS))

    def off_circle(x, y, circle):
        """How far a point lies outside a circle (center X, center Y, radius): 0 or less inside."""
        cx, cy, r = circle
        return math.hypot(x - cx, y - cy) - r

    def outside_reach(no, x, y, what=""):
        """Fail a point outside a round bed's reach."""
        miss = off_circle(x, y, reach)
        if miss <= EPS:
            return False
        oob.add((no, "%sX%s Y%s, %s mm outside radius %s around X%s Y%s" % (
            what, fmt(x), fmt(y), fmt(miss), fmt(reach[2]), fmt(reach[0]), fmt(reach[1]))))
        return True

    def raster(z, segments):
        """Add extrusion to the island raster, keeping only the lowest layers and
        stopping once the work budget is spent."""
        nonlocal raster_work, raster_over
        if not raster_keeps(z):
            return
        if z not in layers:
            if len(layers) >= KEPT_LAYERS:
                del layers[max(layers)]
            layers[z] = set()
        cells = layers[z]
        for x0, y0, x1, y1 in segments:
            n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) / (CELL / 2)) + 1)
            raster_work += n
            if raster_work > RASTER_BUDGET:
                raster_over = True
                return
            for i in range(n + 1):
                t = i / n
                cells.add((int((x0 + (x1 - x0) * t) // CELL), int((y0 + (y1 - y0) * t) // CELL)))

    def raster_keeps(z):
        """Whether raster() would add extrusion at height z, without changing anything."""
        return not raster_over and (z in layers or len(layers) < KEPT_LAYERS or z < max(layers))

    def raster_arc(z, x0, y0, arc, x1, y1):
        """Sample an extruding arc into the island raster. The samples count toward the
        raster's work budget, and none are taken for a layer the raster would not keep,
        so no number of arcs can make the check sample without end."""
        nonlocal raster_work, raster_over
        if not raster_keeps(z):
            return
        cx, cy, r, a0, sign, sweep = arc
        raster_work += max(4, int(r * sweep)) + 1
        if raster_work > RASTER_BUDGET:
            raster_over = True
            return
        pts = [(x0, y0)] + arc_points(cx, cy, r, a0, sign, sweep, x1, y1)
        raster(z, [(p[0], p[1], q[0], q[1]) for p, q in zip(pts, pts[1:])])

    def settle(ax):
        if shift[ax] is None or kept[ax] is None:
            offset[ax] = None
            offset_why[ax] = shift_why[ax] if shift[ax] is None else kept_why[ax]
        else:
            offset[ax], offset_why[ax] = shift[ax] + kept[ax], ""

    def offsets_unknown(key, no, why=None):
        """A macro or tool change may set an offset that homing keeps."""
        why = why or ("after %s at line %d, which may set an offset that homing keeps (only a "
               "SET_GCODE_OFFSET with X, Y, and Z values and a G28, both after it, make the "
               "offset known again)" if dialect == "klipper" else
               "after %s at line %d, which may set a home, tool, or workplace offset that "
               "homing keeps (check the printer's offsets by hand)") % (clip(key, 40), no)
        for ax in "XYZ":
            shift[ax] = kept[ax] = None
            shift_why[ax] = kept_why[ax] = why
            settle(ax)

    def unreadable(key, no):
        """A macro or another command whose moves, heating, modes, and tool the script cannot see."""
        nonlocal abs_xyz, units, plane, xyz_why, units_why, plane_why, e_mode_why, e_pos_why, over_default
        nonlocal heat_opaque, unseen, comp_off
        heat_opaque = unseen = (no, clip(key, 40))
        comp_off = False
        if rrf:
            bed_idle[:] = [None, no]
        flow_unknown(key, no)
        unresolved.add((no, "%s may move axes inside an unreadable macro" % clip(key, 40)))
        temps_unverified.add((no, "%s may change heater targets inside an unreadable macro" % clip(key, 40)))
        select(None, no, why="after %s at line %d" % (clip(key, 40), no))
        pos.update(dict.fromkeys("XYZ"))
        file_xy.update(dict.fromkeys("XY"))
        home_left.clear()
        offsets_unknown(key, no, (
            "after %s at line %d, which the script cannot read (read them, and pass --plain-homing if they "
            "only home and probe)" % (key, no)) if key.endswith(FILE_RUNS) else None)
        abs_xyz, plane = None, None
        xyz_why = "after %s at line %d, which may leave relative positioning (state G90 after it)" % (clip(key, 40), no)
        plane_why = "after %s at line %d, which may change the arc plane (state G17 after it)" % (clip(key, 40), no)
        if dialect != "klipper":
            units = None
            units_why = "after %s at line %d, which may switch to inches (state G21 after it)" % (clip(key, 40), no)
        for ax in "XYZ":
            homed[ax] = None
        if len(home_events) < 8:
            home_events.append((no, clip(key, 40)))
        over_default = "after %s at line %d" % (clip(key, 40), no)
        for st in tools.values():
            st["target"] = None
            st["ready"], st["why"] = None, "after %s at line %d, which this script cannot read" % (clip(key, 40), no)
            st.pop("heat_only", None)
            st["over"] = over_default
        bed.update(target=None, ready=None, over=over_default,
                   why="after %s at line %d, which this script cannot read" % (clip(key, 40), no))
        for st in idle.values():
            st[0] = None
        e_mode_why = e_pos_why = ("UNVERIFIED", "after %s at line %d, which this script cannot read and may "
                                  "change the extrusion mode and E position" % (clip(key, 40), no))

    for no, raw in enumerate(read(), 1):
        line_count = no
        s = raw.strip()
        if (dialect != "klipper" and s and not s.startswith(";")
                and any(c not in " \t" for c in raw[:len(raw) - len(raw.lstrip())])):
            note_unknown("unsupported leading whitespace", no)
            continue
        if not s:
            continue
        if s.startswith(";"):
            c = s[1:].strip()
            if is_layer_marker(c):
                layer_markers += 1
                in_layers = True
            m = re.match(r"(?:TYPE|FEATURE):\s*(.+)$", c)
            if m:
                feature = clip(m.group(1).strip().lower())
            m = re.match(r"start printing object, unique label id:\s*(\d+)", c)
            if m:
                section("label id", "label id " + m.group(1))
            elif c.startswith("stop printing object, unique label id"):
                section("label id", None)
            elif re.match(r"printing object .+", c):
                section("comment", c[len("printing object "):].strip())
            elif c.startswith("stop printing object"):
                section("comment", None)
            m = re.match(r"MESH:(.+)$", c)
            if m:
                section("mesh", None if m.group(1).strip() == "NONMESH" else m.group(1).strip())
            for key, pat in INFO:
                m = re.match(pat, c)
                if m and key not in info and m.group(1).strip() not in ("", '""'):
                    info[key] = clip(m.group(1).strip())
            continue

        # Marlin may strip semicolon comments even inside quoted strings.
        end = s.find(";")
        if end < 0:
            end = len(s)
        elif dialect != "marlin" and '"' in s[:end]:
            quoted, end = False, len(s)
            for at, char in enumerate(s):
                if char == '"':
                    quoted = not quoted
                elif char == ";" and not quoted:
                    end = at
                    break
        code = s[:end].strip()
        if dialect in ("marlin", None) and re.match(r"^n\d", code):
            note_unknown("lowercase line-number prefix", no)
            continue
        code = re.sub(r"^N\d+\s*", "", code, flags=re.I)
        code = re.sub(r"\*\d+$", "", code).strip()
        if not code:
            continue
        m = CODE.match(code)
        variant = None  # a Marlin sub-code read as its command, such as M104.1
        if m:
            # Marlin reads only capital letters unless built with GCODE_CASE_INSENSITIVE:
            # it skips m104, and M109 s200 R300 heats to 300 C. Klipper and RepRapFirmware
            # read either case.
            if dialect in ("marlin", None) and m.group(1) != m.group(1).upper():
                note_unknown("lowercase command letter", no)
                continue
            number = m.group(0)[1:] if dialect == "klipper" else m.group(2)
            cmd = m.group(1).upper() + number
            rest = code[m.end():]
            if (dialect == "marlin" and "." in cmd and cmd[0] in "GM" and base_code(cmd) in NATIVE["marlin"]
                    and base_code(cmd) not in MARLIN_SUBCODES):
                # Marlin runs M104.1 S300 as M104 S300, so its parameters are checked and its
                # effects followed as that command's; it still needs --allow.
                variant, cmd = cmd, base_code(cmd)
            if (dialect in ("marlin", None) and base_code(cmd) in KNOWN and cmd not in TEXT_CMDS
                    and cmd not in ("M118", "M486") and re.search("[a-z]", rest)):
                note_unknown("lowercase parameter letter", no)
                continue
            if cmd not in TEXT_CMDS and cmd != "M118" and ("(" in rest or ")" in rest):
                note_unknown("parenthesized syntax", no)
                continue
            if cmd not in TEXT_CMDS and cmd != "M118" and ("{" in rest or "}" in rest):
                note_unknown("expression-valued parameters", no)
                continue
            if (dialect != "klipper" and cmd not in TEXT_CMDS and cmd not in ("M118", "M486")
                    and re.search(r"[^\x00-\x7f]", rest)
                    and any(c > "\x7f" and (c.isdecimal() or c.isspace() or re.search("[A-Z]", c.upper()))
                            for c in rest)):
                # Marlin and RepRapFirmware read bytes: a long s is no S to them, nor an
                # Arabic-Indic digit a number, though Python's upper(), float(), and \s read
                # them so. Klipper reads lines as Python does.
                note_unknown("letters, digits, or spaces outside ASCII", no)
                continue
            if (dialect == "rrf" and cmd in ("G10", "M104", "M109")
                    and re.search(r"[SR]\s*[-+]?(?:\d+(?:\.\d*)?|\.\d+)\s*:", rest, re.I)):
                note_unknown("array-valued heater targets", no)
                continue
            value_words = VALUE_WORDS.get(cmd, "")
            if dialect == "klipper":
                value_words += {"G0": "F", "G1": "F", "G2": "F", "G3": "F",
                                "G4": "P", "M73": "P", "M106": "S", "M204": "SPT", "M220": "S"}.get(cmd, "")
            if value_words:
                # Quoted text counts too: RepRapFirmware reads the first copy outside quotes.
                given = [(k, v) for k, v in re.findall(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))?", rest.upper())
                         if k in value_words]
                # RepRapFirmware skips an E right after a digit and reads 3.E2 as 300;
                # Marlin before 1.1 reads 20E1 as 200 (strtod) but stops at 20E.5;
                # Klipper splits parameters on letters.
                exponent = r"\d\.?E[-+]?\d" if dialect == "marlin" else r"\d\.?E"
                if dialect != "klipper" and re.search(exponent, rest.upper()):
                    note_unknown("E right after a number (an exponent)", no)
                    continue
                if any(not v for _, v in given) or len(given) != len({k for k, _ in given}):
                    note_unknown("a parameter twice or without a number", no)
                    continue
            if rrf and '"' in rest and (cmd in VALUE_WORDS or cmd == "G28"):
                note_unknown("quoted parameters in numeric or homing command", no)
                continue
            if ((cmd in VALUE_WORDS or (dialect == "klipper" and cmd in KLIPPER_NUMERIC))
                    and WHOLE.sub("", rest.upper()).strip()):
                # Klipper reads a value up to the next letter and stops the print on one that is
                # not a number; Marlin reads its leading digits (strtof), so X1,5 moves to 1.
                # Either way the line does not say what it seems to.
                if dialect == "klipper":
                    forbidden.add((no, "a value that is not one number"))
                else:
                    note_unknown("a value that is not one number", no)
                continue
            words = {k: float(v) for k, v in WORD.findall(rest.upper())}
            if not all(math.isfinite(v) for v in words.values()):
                note_unknown("number out of range", no)
                continue
            params = {}
            # RepRapFirmware runs every G, M, and T command on a line. Marlin 2 and
            # Klipper read later letters as parameters of the first, but older
            # Marlin-based firmware (Prusa's for the MK3 among them) finds a command
            # letter anywhere in the line. So a forbidden command fails wherever it
            # stands, and a line holding a second command is rejected before any of
            # it is read.
            scan = re.sub(r'"[^"]*"', "", rest.upper())
            if dialect in ("marlin", None):
                scan += " " + " ".join("G" + n for n in re.findall(r"G\s*\+?(\d+(?:\.\d+)?)", rest))
            if cmd == "M118" and dialect in ("marlin", None) and re.search(r"action\s*:", rest, re.I):
                note_unknown("M118 host action", no)
                continue
            if cmd in TEXT_CMDS or (cmd == "M118" and dialect in ("marlin", "klipper")):
                # The rest of the line is text, except that RepRapFirmware runs what
                # follows a quoted string, and Marlin before 1.1 ran a G command from a
                # capital G anywhere in a line (strchr, which tells case), M117 and M118
                # text included, quoted or not.
                if rrf and '"' in rest:
                    pass  # retain commands outside the quoted message
                elif dialect in ("marlin", None):
                    # Legacy Marlin treats G without a numeric suffix as G0 too.
                    scan = (" ".join("G" + n for n in re.findall(r"G\s*\+?(\d+(?:\.\d+)?)", rest))
                            or ("G0" if "G" in rest else ""))
                else:
                    scan = ""
            elif cmd == "M486":
                if not rrf:
                    scan = scan.split("A", 1)[0]  # an unquoted object name runs to the end of the line
                if dialect in ("marlin", None):
                    scan += " " + " ".join("G" + n for n in re.findall(r"G\s*\+?(\d+(?:\.\d+)?)", rest))
            more = [c + n.lstrip("+")
                    for c, n in re.findall(r"([GMT])\s*([+-]?\d+(?:\.\d+)?)(?![\d._])", scan)
                    if c != "T" or cmd not in T_PARAM_CMDS]
            if dialect in ("marlin", None) and "G" in rest:
                more.append("G0")  # Legacy Marlin also treats a bare G as G0.
            for c in more:
                if base_code(c) in FORBIDDEN:
                    forbidden.add((no, base_code(c)))
            if more:
                if base_code(cmd) in FORBIDDEN:
                    forbidden.add((no, base_code(cmd)))
                note_unknown("several commands on one line", no)
                continue
        else:
            cmd = code.split()[0].upper()
            rest = code[len(cmd):]
            words = {}
            if dialect == "klipper" and "'" in rest:
                note_unknown("single-quoted extended parameters", no)
                unreadable(cmd, no)
                continue
            if dialect == "klipper":
                # Klipper splits an extended command's parameters as a shell would (shlex,
                # with # and ; starting a comment) and stops the print on a word with no =
                # or an unclosed quote. Any extended command, a macro included.
                lex = shlex.shlex(rest, posix=True)
                lex.whitespace_split, lex.commenters = True, "#;"
                try:
                    params = {k.upper(): v for k, v in (word.split("=", 1) for word in lex)}
                except ValueError:
                    forbidden.add((no, "a malformed extended command"))
                    continue
            else:
                params = {k.upper(): v.strip('"') for k, v in PARAM.findall(rest)}

        if cmd.startswith("T") and m:
            if dialect == "klipper" and cmd not in allow:
                note_unknown(cmd, no)
            t = float(m.group(2))
            if not t <= MAX_TOOL:
                note_unknown("T above %d" % MAX_TOOL, no)
                continue
            t = int(t)
            gone = dialect != "klipper" and missing_tool(t, no, "T%d" % t)
            if gone:
                limit_why["T%d" % t] = gone
                forbidden.add((no, "T%d" % t))
                continue
            if dialect == "klipper":
                # Klipper changes tools only through a macro, which may activate any extruder.
                unreadable("T%d" % t, no)
            elif rrf and words.get("P", 1.0) != 0:
                # RepRapFirmware selects the tool itself, running its tfree, tpre, and tpost
                # files around the change unless P0 says to run none.
                if t != active:
                    prev = active
                    tools.setdefault(t, {"target": None, "ready": False, "why": ""})
                    unreadable("T%d" % t, no)
                    if prev is not None:  # each extruder keeps its own retraction
                        owed.pop(None, None)
                        fw_retracted.discard(None)
                select(t, no)
            else:
                if dialect in ("marlin", "rrf") and t != active:
                    unresolved.add((no, "%s may move axes during a printer-specific tool change" % cmd))
                    pos.update(dict.fromkeys("XYZ"))
                    file_xy.update(dict.fromkeys("XY"))
                    home_left.clear()
                    offsets_unknown(cmd, no)
                select(t, no)
            continue

        key = cmd
        if cmd == "G10":
            # RepRapFirmware sets tool temperatures with G10 P S R; elsewhere G10 is a
            # firmware retract, and other words set offsets.
            extra = set(words) - ({"P", "S", "R"} if rrf else {"S"})
            if extra:
                key = "G10 with " + ",".join(sorted(extra))
        if cmd == "G92" and not set(words) & set("XYZE"):
            key = "G92 with no axes"
        if not m and cmd == "ACTIVATE_EXTRUDER" and dialect == "klipper":
            # Klipper's extruders are extruder and extruder1 to extruder98, matched exactly.
            mm = re.fullmatch(r"extruder([1-9]\d?)?", params.get("EXTRUDER", ""))
            if not mm or mm.group(1) == "99":
                key = "ACTIVATE_EXTRUDER with an unknown name"
        tool_word = "T" if cmd in ("M104", "M109") else "P" if cmd in ("M116", "G10") else None
        if tool_word in words and not 0 <= words[tool_word] <= MAX_TOOL:
            key = "%s with a tool outside 0 to %d" % (cmd, MAX_TOOL)
        if m and base_code(cmd) == "G29" and dialect != "klipper":
            # Bed leveling that writes to the printer's storage. Marlin's Unified Bed Leveling
            # saves the mesh to EEPROM with S, whatever its value, as M500 would, and Marlin
            # runs G29.2 as G29; its other leveling systems use S for steps that do not belong
            # in a print file either. RepRapFirmware has no probe that does not save, so its
            # saving forms need --allow.
            if not rrf:
                if "S" in rest.upper():
                    forbidden.add((no, "G29 S"))
                    continue
            elif words.get("S") not in RRF_G29_READS and "G29" not in allow:
                stores.add((no, clip(code, 40)))
        if key in FORBIDDEN or (m and base_code(cmd) in FORBIDDEN):
            forbidden.add((no, key if key in FORBIDDEN else base_code(cmd)))
            continue
        if key in KLIPPER_STOPS and dialect == "klipper":
            forbidden.add((no, key))
            continue
        bad_value = None
        if dialect == "klipper" and key in KLIPPER_LIMITS:
            limits = KLIPPER_LIMITS[key]
            if m:  # the raw value up to the next letter; WHOLE has checked that each is a number
                given = {k: v for k, v in WORD.findall(rest.upper())}
                sep = ""
            else:
                given, sep = params, "="
            if key == "M204" and "S" in given:
                given = {"S": given["S"]}
            for name in sorted(set(given) & set(limits)):
                why = limit_error(limits[name], given[name])
                if why and not (m and why == "is not a whole number"):  # M104 and M109 report their own
                    bad_value = ("%s %s%s%s" % (key, name, sep, clip(given[name], 20)),
                                 "Klipper stops the print: %s %s" % (name, why) if why != "is not a finite number"
                                 else "%s %s; Klipper's limits let it through, but no command means it" % (name, why))
                    break
        elif dialect == "klipper" and key == "EXCLUDE_OBJECT_START" and "NAME" not in params:
            bad_value = ("EXCLUDE_OBJECT_START with no NAME", "Klipper requires NAME and stops the print without it")
        elif dialect == "klipper" and key == "EXCLUDE_OBJECT_DEFINE":
            reset = params.get("RESET", "0")
            if not is_number(reset, int):
                bad_value = ("EXCLUDE_OBJECT_DEFINE RESET=%s" % clip(reset, 20),
                             "Klipper requires RESET to be a whole number")
            elif int(reset) == 0 and params.get("NAME"):
                # Klipper parses geometry only when the command is not resetting objects.
                for name, wrap in (("CENTER", "[%s]"), ("POLYGON", "%s")):
                    try:
                        if name in params:
                            json.loads(wrap % params[name])
                    except ValueError:
                        bad_value = ("EXCLUDE_OBJECT_DEFINE %s=%s" % (name, clip(params[name], 20)),
                                     "Klipper reads %s as JSON, and one it cannot read shuts the printer down" % name)
                        break
        elif key == "G4" and any(words.get(k, 0) < 0 for k in "PS"):
            # Marlin reads P as an unsigned number (0 - 1 is 4294967295 ms) and turns a negative S
            # into one: a dwell of weeks with the heaters on. What other firmware does is unknown.
            k = "P" if words.get("P", 0) < 0 else "S"
            bad_value = ("G4 %s%s" % (k, fmt(words[k])),
                         "Marlin reads a negative wait as a huge unsigned one, so G4 P-1 waits about 49 days "
                         "with the heaters on" if dialect == "marlin" else "a negative wait, which the script "
                         "cannot read")
        if not bad_value and key == cmd:
            # A tool selector: T on M104 and M109, and on Marlin's M221; P on RepRapFirmware's
            # M116 and G10; and the extruder Klipper's ACTIVATE_EXTRUDER names.
            if tool_word in words and (tool_word == "T" or rrf):
                named = words[tool_word]
            elif cmd == "M221" and dialect == "marlin" and "T" in words:
                named = words["T"]
            elif cmd == "ACTIVATE_EXTRUDER" and dialect == "klipper" and not m:
                named = int(params["EXTRUDER"][len("extruder"):] or 0)
            else:
                named = None
            if named is not None and 0 <= named <= MAX_TOOL:
                shown = ("ACTIVATE_EXTRUDER EXTRUDER=%s" % params["EXTRUDER"] if not m
                         else "%s %s%d" % (cmd, "T" if cmd == "M221" else tool_word, int(named)))
                gone = missing_tool(int(named), no, shown)
                if gone:
                    bad_value = (shown, gone)
        if bad_value:
            if forbidden.count < KEEP:
                limit_why[bad_value[0]] = bad_value[1]
            forbidden.add((no, bad_value[0]))
            continue
        if key == "G4":
            # No firmware limits a pause, and the heaters stay as the file left them through
            # it. Marlin waits for P (ms), or S (s) when given; the script counts the longer.
            pause = max(words.get("P", 0.0) / 1000.0, words.get("S", 0.0))
            dwell_total += pause
            if dwell_longest is None or pause > dwell_longest[1]:
                dwell_longest = (no, pause, clip(code, 40))
        if variant:
            allowed = variant in allow
            if not allowed:
                note_unknown(variant, no)
        else:
            allowed = (key in native and key not in LIMITS) or key in allow or key in macros
            if not allowed:
                note_unknown(key, no)
        if key in LIMITS:
            limit_cmds += 1
        # Follow a command's effects only when the file's firmware runs it, or when it
        # was checked and passed with --allow and the script knows what it does. Arcs
        # are traced either way: a firmware that runs one can carry the head off the bed.
        follow = (key in native or key in ("G2", "G3")
                  or (key in allow and key in KNOWN and (dialect != "klipper" or key in KLIPPER_MODULES)))

        if key in macros:
            # Verified to home X, Y, and Z, and to wait for the nozzle at the temperature
            # its named parameter passes; nothing else in the call is taken on trust,
            # its flow (M221) included.
            nozzle_p, bed_p = macros[key]
            unresolved.add((no, "%s may move axes inside a start macro whose motion the script does not check" % clip(key, 40)))
            for ax in "XYZ":
                homed[ax], pos[ax] = True, None
            file_xy.update(dict.fromkeys("XY"))
            home_left.clear()  # the macro may leave the head anywhere, not only where it homed
            offsets_unknown(key, no)
            abs_xyz, plane = None, None
            xyz_why = "after %s at line %d, which may leave relative positioning (state G90 after it)" % (key, no)
            plane_why = "after %s at line %d, which may change the arc plane (state G17 after it)" % (key, no)
            if dialect != "klipper":
                units = None
                units_why = "after %s at line %d, which may switch to inches (state G21 after it)" % (key, no)
            if len(home_events) < 8:
                home_events.append((no, key))
            # It may change any tool and leave any one active: only the nozzle it waits for,
            # the active one, is known.
            select(None, no, why="after %s at line %d" % (key, no))
            over_default = "after %s at line %d" % (key, no)
            bed["over"] = over_default
            heat_opaque = unseen = (no, key)
            comp_off = False
            if rrf:
                bed_idle[:] = [None, no]
            flow_unknown(key, no)
            for st in tools.values():
                st["target"] = None
                st["ready"] = None
                st["why"] = "after %s at line %d, which may change this tool's temperature" % (key, no)
                st["over"] = over_default
            values = {}
            for name, val in params.items():
                try:
                    v = float(val)
                except ValueError:
                    v = None
                values[name] = v if v is not None and math.isfinite(v) else None
            st = tools.setdefault(active, {"target": None, "ready": False, "why": ""})
            if nozzle_p is None:
                st["ready"], st["why"] = None, (
                    "%s at line %d sets the nozzle through a parameter --start-macro does not name; read its "
                    "definition, then pass --start-macro %s:NOZZLE_PARAM" % (key, no, key))
            elif values.get(nozzle_p) is None:
                st["ready"], st["why"] = None, "%s at line %d gives no number for %s" % (key, no, nozzle_p)
            else:
                set_nozzle(active, values[nozzle_p], True, no, "%s %s=" % (key, nozzle_p), pid)
            if bed_p is not None:
                if values.get(bed_p) is None:
                    temps_unverified.add((no, "%s gives no number for %s" % (key, bed_p)))
                    bed.update(ready=None, why="%s at line %d gives no number for %s" % (key, no, bed_p))
                else:
                    set_bed(values[bed_p], no, "%s %s=" % (key, bed_p), wait=True, both=pid)
            else:
                bed.update(ready=None, why=(
                    "%s at line %d may change the bed, and --start-macro names no bed parameter for it (read its "
                    "definition, then pass --start-macro %s:NOZZLE_PARAM:BED_PARAM)" % (key, no, key)))
            for name, v in values.items():
                if (name not in (nozzle_p, bed_p) and TEMP_PARAM.search(name) and "CHAMBER" not in name
                        and v is not None and v >= HEATER_FLOOR):
                    temps_unverified.add((no, "%s passes %s, which --start-macro does not name as its nozzle "
                                          "or bed parameter" % (key, clip(name, 40))))
            e_mode_why = e_pos_why = ("UNVERIFIED", "after %s at line %d, which may change the "
                                      "extrusion mode and E position" % (key, no))
            if not a.macro_checked:
                # --start-macro vouches for its homing and its waits; before or after them the
                # macro, and every macro it calls, may set any target and run any command.
                temps_unverified.add((no, "%s may set other heater targets than its waits (read its definition "
                                      "and every macro it calls, then pass --macro-checked)" % key))
                cmd_unseen.add((no, "%s may run commands the script cannot see (read its definition and every "
                                "macro it calls, then pass --macro-checked)" % key))
            continue

        if m and (key == "M98" or (dialect == "marlin" and base_code(key) == "M32")
                  or (re.fullmatch(r"M81\d", key) and not rest.strip())
                  or (key == "G29" and rrf and "S" not in words)):
            # RepRapFirmware's M98 runs a macro file, and so does its G29 with no S
            # (mesh.g); Marlin's M810-M819 with no arguments run a stored macro. The
            # firmware runs them whether or not they were allowed, and the script
            # cannot see what they do.
            unreadable(key, no)
            continue
        if m and rrf and base_code(key) in RRF_FILES:
            # RepRapFirmware runs a file on the printer for these, allowed or not.
            unreadable("%s (%s)" % (key, RRF_FILES[base_code(key)]), no)
            continue
        if m and rrf and base_code(key) in RRF_PROBES:
            if a.plain_homing:
                pos.update(dict.fromkeys("XYZ"))  # the probe, or its files, move the head
                file_xy.update(dict.fromkeys("XY"))
                home_left.update("XYZ")
            else:
                unreadable("%s (probe files)" % key, no)
            continue

        if not m:  # extended (Klipper) commands and macros
            if not follow:
                unreadable(key, no)
            elif key == "EXCLUDE_OBJECT_DEFINE" and "NAME" in params:
                declare("klipper", params["NAME"])
            elif key == "EXCLUDE_OBJECT_START" and "NAME" in params:
                section("klipper", params["NAME"])
            elif key == "EXCLUDE_OBJECT_END":
                section("klipper", None)
            elif key == "ACTIVATE_EXTRUDER":
                # Klipper changes nothing when the extruder is already active. A change
                # leaves the heaters alone, starts E at 0, and puts the flow back to 100%
                # (gcode_move's _handle_activate_extruder).
                t = int(params["EXTRUDER"][len("extruder"):] or 0)
                if t != active:
                    if active is not None:
                        e_pos = dict.fromkeys(e_pos, 0.0)
                        e_pos_why = None
                        odd_flow.clear()
                        flow_memo.clear()
                    elif e_pos_why is None and e_pos["klipper"] != 0:
                        e_pos_why = ("UNVERIFIED", "ACTIVATE_EXTRUDER at line %d starts E at 0 only if it changes "
                                     "the extruder (state G92 E0 after it)" % no)
                    select(t, no, standby=False, name="ACTIVATE_EXTRUDER")
            elif key == "TURN_OFF_HEATERS":
                unseen = None
                for t in tools:
                    tools[t].update(target=0.0, ready=False, why="TURN_OFF_HEATERS at line %d" % no, at=no)
                bed.update(target=0.0, ready=False, why="the bed was turned off (TURN_OFF_HEATERS at line %d)" % no,
                           at=no)
            elif key == "SET_GCODE_OFFSET":
                # Klipper adds the change to the position offset at once and keeps the new
                # value through homing; MOVE=1 also moves the head by the change. It reads
                # each value with float() (MOVE with int()) and stops the print on one that
                # fails; X_ADJUST is read only when X is not given.
                read = [ax if ax in params else ax + "_ADJUST" for ax in "XYZE"
                        if ax in params or ax + "_ADJUST" in params]
                move = is_number(params.get("MOVE", "0"), int)
                move = int(params.get("MOVE", "0")) != 0 if move else params.get("MOVE") not in ("0", "")
                if dialect == "klipper" and (not is_number(params.get("MOVE", "0"), int)
                                             or not all(is_number(params[k], float) and math.isfinite(float(params[k])) for k in read)
                                             or (move and (not is_number(params.get("MOVE_SPEED", "1"), float)
                                                           or not math.isfinite(float(params.get("MOVE_SPEED", "1")))))):

                    forbidden.add((no, "a value that is not one number"))
                    continue
                # Klipper reads MOVE_SPEED only for a move, with above=0., so it stops the
                # print on 0 or less; nan passes that test and leaves no usable speed.
                if dialect == "klipper" and move and not float(params.get("MOVE_SPEED", "1")) > 0:
                    note_unknown("Klipper MOVE_SPEED must be above zero", no)
                    continue
                for ax in "XYZ":
                    got = params.get(ax, params.get(ax + "_ADJUST"))
                    if got is None:
                        continue
                    try:
                        v = float(got)
                    except ValueError:
                        v = float("nan")
                    if not math.isfinite(v):
                        new = delta_ = None
                    elif ax in params:
                        new = v
                        delta_ = v - kept[ax] if kept[ax] is not None else None
                    else:
                        new = kept[ax] + v if kept[ax] is not None else None
                        delta_ = v
                    if new is not None:
                        kept[ax], kept_why[ax] = new, ""
                    elif kept[ax] is not None:
                        kept[ax] = None
                        kept_why[ax] = ("SET_GCODE_OFFSET at line %d set %s to a value the script "
                                        "cannot read" % (no, ax))
                    settle(ax)  # the G92 shift stays as it was
                    if ax in file_xy and not move and delta_ != 0:
                        file_xy[ax] = file_xy[ax] - delta_ if None not in (file_xy[ax], delta_) else None
                    if move and delta_ != 0:
                        if pos[ax] is None or delta_ is None:
                            pos[ax] = None
                            home_left.discard(ax)
                            unresolved.add((no, "SET_GCODE_OFFSET MOVE=1 moves %s from an unknown position "
                                                "or by an unknown amount" % ax))
                        else:
                            pos[ax] += delta_
                            lo[ax], hi[ax] = min(lo[ax], pos[ax]), max(hi[ax], pos[ax])
                            if not within(pos[ax], limit[ax]):
                                oob.add((no, "%s%s outside %s to %s" % (
                                    ax, fmt(pos[ax]), fmt(limit[ax][0]), fmt(limit[ax][1]))))
                if reach and move and None not in (pos["X"], pos["Y"]) and any(
                        k in params for k in ("X", "Y", "X_ADJUST", "Y_ADJUST")):
                    outside_reach(no, pos["X"], pos["Y"], "SET_GCODE_OFFSET moves to ")
                if "E" in params or "E_ADJUST" in params:
                    e_pos_why = ("UNVERIFIED", "SET_GCODE_OFFSET at line %d shifts the E position" % no)
                    if move:
                        e_unseen.add((no, "SET_GCODE_OFFSET MOVE with E may move the extruder; "
                                          "its offset-driven motion is not checked"))
            continue
        if not follow:
            # Not run by this firmware, or a variant the script cannot follow. Klipper
            # runs a G or M command it lacks only as a gcode_macro, which can do anything.
            if dialect == "klipper" or (rrf and m and cmd not in native):
                unreadable(key, no)
            elif key == "G20":
                # The printer may switch to inches; the script was not told it may.
                units, units_why = None, "after G20 at line %d, which was not allowed (--allow G20)" % no
            elif key in ("G18", "G19"):
                plane, plane_why = None, "after %s at line %d, which was not allowed (--allow %s)" % (key, no, key)
            elif (base_code(key) in SHIFTS_COORDINATES or (key == "G29.1" and dialect is None)
                  or (rrf and cmd == "G10" and set(words) & set("LXYZ"))):
                # RepRapFirmware's G10 with L sets a workplace, and with X, Y, or Z a tool offset.
                if base_code(key) == "M290":
                    unresolved.add((no, "M290 babystepping moves axes in a way the script does not model"))
                pos.update(dict.fromkeys("XYZ"))
                file_xy.update(dict.fromkeys("XY"))
                home_left.clear()
                offsets_unknown(key, no, "after %s at line %d, which moves the coordinate system in a "
                                "way the script does not follow (check the printer's offsets by hand)"
                                % (clip(key, 40), no))
            elif m and dialect == "marlin" and base_code(key) in ("G29", "G80"):
                # Marlin runs a G29 sub-code as G29: probing leaves the head where it ended.
                pos.update(dict.fromkeys("XYZ"))
                file_xy.update(dict.fromkeys("XY"))
                home_left.update("XYZ")
            elif m and dialect is None and cmd.startswith("M") and "." in key and base_code(key) in KNOWN:
                # A sub-code of a command the script follows: Marlin runs M104.1 as M104,
                # RepRapFirmware runs a macro file for it or rejects it, and Klipper runs
                # only a macro, so with --firmware other it may do anything its command can.
                unreadable(key, no)
            elif m and dialect == "marlin" and base_code(key) == "M600":
                unreadable(key, no)
            elif m and (cmd.startswith("G") or base_code(key) == "M125"):
                # Unmodeled G commands and M125 parking may move the head anywhere.
                # Their paths are not checked, and the position is unknown after them.
                unresolved.add((no, "%s moves the head in a way the script does not model" % clip(key, 40)))
                pos.update(dict.fromkeys("XYZ"))
                file_xy.update(dict.fromkeys("XY"))
                home_left.clear()
                if "E" in words:
                    e_pos_why = ("UNVERIFIED", "%s at line %d extrudes in a way the script does not model"
                                 % (clip(key, 40), no))
            continue

        if cmd in ("G0", "G1", "G2", "G3", "G92") and units == "inch":
            words = {k: v * INCH if k in LENGTH_WORDS else v for k, v in words.items()}

        if cmd in ("G20", "G21"):
            units = "inch" if cmd == "G20" else "mm"
        elif cmd in ("G17", "G18", "G19"):
            plane = {"G17": "XY", "G18": "ZX", "G19": "YZ"}[cmd]
            plane_why = "arc in the %s plane (%s at line %d), which the script does not trace" % (plane, cmd, no)
        elif cmd == "G29" and rrf and words.get("S") == 0 and not a.plain_homing:
            unreadable("G29 S0 (probe files)", no)
        elif cmd in ("G29", "G80"):
            comp_off = False
            unresolved.add((no, "%s may enable bed-leveling compensation whose physical Z limits the script does not check" % cmd))
            pos.update(dict.fromkeys("XYZ"))  # probing leaves the head where the last probe point was
            file_xy.update(dict.fromkeys("XY"))
            home_left.update("XYZ")
        elif cmd == "M420" and words.get("S", 0.0) != 0:
            comp_off = False
            unresolved.add((no, "M420 enables bed-leveling compensation whose physical Z limits the script does not check"))
        elif cmd == "M420" and "S" in words:
            comp_off = True  # until the next G28, G29, or G80
        elif cmd == "G90":
            abs_xyz, marlin_rel = True, False
        elif cmd == "G91":
            abs_xyz, marlin_rel = False, True
        elif cmd in ("M82", "M83"):
            m83 = marlin_rel = cmd == "M83"
            e_mode_cmd, e_mode_why = cmd, None
        elif cmd == "G92":
            # Zero is zero in either unit; any other value needs the units known.
            for ax in "XYZ":
                if ax in words:
                    known = pos[ax] is not None and (units is not None or words[ax] == 0)
                    if known and kept[ax] is not None:
                        shift[ax], shift_why[ax] = pos[ax] - words[ax] - kept[ax], ""
                    else:
                        shift[ax] = None
                        shift_why[ax] = ("G92 set %s at an unknown position" % ax if not known
                                         else kept_why[ax])
                    settle(ax)
                    if ax in file_xy:
                        file_xy[ax] = words[ax] if units is not None or words[ax] == 0 else None
            if "E" in words:
                e_pos = dict.fromkeys(e_pos, words["E"])
                e_pos_why = None if units is not None or words["E"] == 0 else (
                    "UNVERIFIED", "G92 E at line %d set E while the units were not known" % no)
        elif cmd == "G28" and rrf and not a.plain_homing:
            unreadable("G28 (homing files)", no)
        elif cmd == "G28":
            comp_off = a.bed_leveling_off  # Marlin's G28 can restore saved leveling; a flag says it stays off
            if dialect == "marlin" and "O" in rest.upper():
                note_unknown("conditional G28 homing is not modeled", no)
                continue
            axis_params = (set(re.findall(r"[A-Z_]+", rest.upper())) if dialect == "klipper"
                           else set(rest.upper()))
            axes = [ax for ax in "XYZ" if ax in axis_params] or list("XYZ")
            home_left.update(axes)
            for ax in axes:
                homed[ax], pos[ax] = True, None
                shift[ax], shift_why[ax] = 0.0, ""  # clears what G92 set; the kept offset stays
                settle(ax)
                if ax in file_xy:
                    file_xy[ax] = None
            if len(home_events) < 8:
                home_events.append((no, "G28"))
        elif cmd in ("M84", "M18"):
            letters = set("XYZ") if e_rule == "klipper" else set(re.findall(r"[XYZE]", rest.upper()))
            if not letters and "S" in words:
                if words["S"] > 0:
                    unresolved.add((no, "%s enables a motor idle timeout whose expiry the script does not model" % cmd))
                continue  # sets the idle timeout
            for ax in (letters & set("XYZ")) if letters else "XYZ":
                homed[ax], pos[ax] = False, None
                home_left.discard(ax)
                if ax in file_xy:
                    file_xy[ax] = None
        elif cmd in ("M104", "M109", "M140", "M190") and dialect in ("marlin", None) and "I" in words:
            note_unknown("unresolved heater preset", no)
        elif cmd in ("M104", "M109"):
            if dialect == "klipper" and "T" in words:
                raw_t = next(v for k, v in WORD.findall(rest.upper()) if k == "T")
                if not is_number(raw_t, int):
                    note_unknown("Klipper heater tool must be an integer", no)
                    continue
            t = int(words["T"]) if "T" in words else active
            if rrf and cmd == "M109" and active is None and "T" in words:
                unreadable("M109 implicit tool change", no)
            if dialect == "marlin" and ("B" in words or "F" in words):
                note_unknown("Marlin autotemperature parameters", no)
            # (value, whether M109 also waits for a hotter nozzle to cool): M109 R does on Marlin
            # and RepRapFirmware, M109 S does not, and Klipper's M109 does only under control: pid.
            if e_rule == "klipper":
                targets = [(words.get("S", 0.0), pid)]
            elif dialect == "marlin":
                targets = [(words[k], k == "R") for k in ("S" if cmd == "M104" else "SR") if k in words][:1]
            else:
                # RepRapFirmware takes R before S as the new target: on M109 always, and on M104
                # up to 3.5 (3.6 ignores M104 R). Other firmware may do either. Follow both, R last.
                targets = [(words[k], k == "R" and (rrf or "S" not in words)) for k in "SR" if k in words]
                if cmd == "M104" and "R" in words and words.get("S") != words["R"]:
                    temps_unverified.add((no, "M104 R is ignored by RepRapFirmware 3.6 but may set a target on older or other firmware; use S alone"))
            if not targets and cmd == "M109":
                # With no S or R, Marlin 2 and RepRapFirmware set nothing and do not wait (Marlin
                # 1.0 waited for the current target), so a bare M109 is no wait.
                st = tools.setdefault(t, {"target": None, "ready": False, "why": ""})
                if st["ready"] is False:
                    st["why"] = "M109 at line %d gives no S or R, which Marlin 2 and RepRapFirmware do not wait on" % no
            for v, both in targets:
                set_nozzle(t, v, cmd == "M109", no, cmd, both)
        elif cmd == "M116":
            # RepRapFirmware: no selector waits for every heater; P waits for one tool's
            # heaters; H names heaters the script cannot map to tools; C is the chamber.
            sel = rest.upper()
            p = re.search(r"P\s*([\d:]+)", sel)
            h = "H" in sel
            if p and ":" not in p.group(1):
                wait_current(int(words["P"]), no, "M116 P%d" % int(words["P"]))
            if h or (p and ":" in p.group(1)):
                for st in list(tools.values()) + [bed]:
                    if st["ready"] is not True:
                        st["ready"], st["why"] = None, (
                            "M116 at line %d waits for heaters the script cannot match to tools" % no)
            elif not p and not re.search(r"C", sel):
                for t in list(tools):
                    wait_current(t, no, cmd)
                if bed["target"] and within(bed["target"], bed_rng):  # every heater, the bed's too
                    bed.update(over="", ready=True, why="")
                    bed["first"] = bed["first"] or (no, cmd, bed["target"])
        elif cmd == "G10" and rrf and set(words) & set("PSR"):
            # With P, S, or R, RepRapFirmware's G10 sets temperatures: those of tool P, else of
            # the current tool (GetSpecifiedOrCurrentTool). Only a bare G10 retracts.
            t = int(words["P"]) if "P" in words else active
            if "S" in words:
                set_nozzle(t, words["S"], False, no, "G10")
            if "R" in words:
                note_temp("nozzle", words["R"])
                if not nozzle_ok(words["R"]):
                    bad_temps.add((no, "G10", "standby %s C is outside the allowed ranges" % fmt(words["R"])))
                idle[t] = [words["R"], no]
        elif cmd == "G10":
            unresolved.add((no, "G10 firmware retract: configured Z lift is not known"))
            fw_retracted.add(active)
        elif cmd == "G11":
            unresolved.add((no, "G11 firmware unretract: configured Z lift is not known"))
            fw_retracted.discard(active)
            # A firmware unretract feeds filament back, so it needs a ready nozzle as an
            # extruding move does. The retract (G10) pulls it, as a negative E move does.
            st = tools[active]
            if st["ready"] is None:
                heat_unverified.add((no, "G11 unretract: " + st["why"]))
                g11_unverified = True
            elif st["ready"] is False:
                heat_fail.add((no, "G11 unretract: " + (st["why"] or "no nozzle wait (M109) before it")))
                g11_fail = True
        elif cmd in ("M140", "M190"):
            if rrf and cmd == "M140" and "H" in rest.upper():
                note_unknown("bed heater reassignment is not allowed", no)
                continue
            if rrf and words.get("P", 0) != 0:
                note_unknown("nonzero bed selector is not modeled", no)
                continue
            # Klipper reads only S (none turns the bed off), and its M190 holds a hotter bed only
            # under control: pid. Marlin reads S before R; RepRapFirmware's M190 reads R before S.
            # M190 R waits for the bed to cool as well.
            if dialect == "klipper":
                v, both = words.get("S", 0.0), pid
            elif rrf and cmd == "M140":
                # M140 R sets the standby target, which the file must turn off (M140 R0). Alone, it
                # leaves the active target as it was, so R is never a fallback for S.
                v, both = words.get("S"), False
                if "R" in words:
                    standby_bed(words["R"], no)
            elif rrf and cmd == "M190":
                v, both = words.get("R", words.get("S")), "R" in words
            else:
                if dialect is None and cmd == "M140" and "R" in words:
                    temps_unverified.add((no, "M140 R: other firmware may read R as the active or the standby bed target"))
                v = words.get("S") if cmd == "M140" else words.get("S", words.get("R"))
                both = cmd == "M190" and "S" not in words and "R" in words
            if v is not None:
                set_bed(v, no, cmd, cmd == "M190", both)
        elif cmd == "M220":
            if "S" in words and (words["S"] <= 0 or
                                 (dialect == "marlin" and not 1 <= int(words["S"]) <= 32767)):
                note_unknown("M220 S outside supported positive range", no)
        elif cmd == "M221":
            flow_memo.clear()
            # Flow percentage. Only 100% (and --flow) is followed: Marlin reads S as a
            # 16-bit whole number, RepRapFirmware ignores S below 1, and Klipper
            # keeps one factor that a tool change resets, so any other flow leaves the
            # E moves after it unverified. Marlin and RepRapFirmware report the flow
            # when S is missing; Klipper resets it to 100%.
            pct = words.get("S", 100.0 if e_rule == "klipper" else None)
            if pct is None:
                continue
            flow_cmds += 1
            if e_rule == "klipper" and pct <= 0:
                forbidden.add((no, "M221 S0 or less"))
                continue
            # Marlin names the extruder with T and RepRapFirmware with D (otherwise the
            # current tool); Klipper ignores both, and other firmware may read either.
            if e_rule == "klipper":
                letter = None
            elif rrf:
                letter = "D" if "D" in words else None
            elif dialect == "marlin":
                letter = "T" if "T" in words else None
            else:
                letter = "D" if "D" in words else "T" if "T" in words else None
            if letter and not 0 <= words[letter] <= MAX_TOOL:
                note_unknown("M221 with %s above %d" % (letter, MAX_TOOL), no)
                continue
            # Keys: "all" on Klipper; "tool N" for tool N's extruders, which Marlin's T
            # names too; and the drive a RepRapFirmware D names, which need not be tool N's.
            flow_key = ("all" if e_rule == "klipper"
                        else tool_key(int(words["T"]) if letter == "T" and dialect == "marlin" else active)
                        if not letter or dialect == "marlin" else letter + str(int(words[letter])))
            if pct in normal_flows:
                if e_rule == "klipper":
                    odd_flow.clear()
                elif not (dialect is None and letter):  # other firmware: which extruder it names is not known
                    odd_flow.pop(flow_key, None)
                    flow_cleared.pop(flow_key, None)
                    if dialect is not None and flow_key == tool_key(active):
                        for key in odd_flow:
                            flow_cleared.setdefault(key, set()).add(active)
                    elif "kept" in odd_flow and (not letter or letter == "T" and dialect == "marlin"):
                        flow_cleared["kept"].add(int(words["T"]) if letter else active)
            else:
                if dialect is None and letter:
                    # On other firmware the extruder a lettered flow reaches is not known,
                    # so no later S100 clears it.
                    flow_key = "?" + flow_key
                whose = " for the active tool, whichever it is" if flow_key.startswith("tool ?") else ""
                if flow_key not in odd_flow and len(odd_flow) >= MAX_FLOWS:
                    # Past MAX_FLOWS, one entry stands for the rest and may reach any tool,
                    # so no E move scans more than MAX_FLOWS + 1 of them.
                    flow_key = "any"
                    whose = ", one of more than %d flows the script does not tell apart" % MAX_FLOWS
                odd_flow[flow_key] = "M221 S%s at line %d sets the flow to %s%%%s" % (fmt(pct), no, fmt(pct), whose)
                flow_cleared[flow_key] = set()
        elif cmd == "M486":
            label_args = re.sub(r'"[^"]*"', "", rest.upper())
            if not rrf:
                label_args = label_args.split("A", 1)[0]
            if re.search(r"[CPU]", label_args):
                note_unknown("M486 cancellation parameters", no)
                continue
            mm = re.match(r'\s*S\s*(-?\d{1,9})(?:\s+A\s*"?([^"]*)"?)?', rest, re.I)
            if mm:
                sid = int(mm.group(1))
                section("m486", None if sid < 0 else sid)
                if sid >= 0:
                    m486_last = sid
                    if mm.group(2) and (sid in m486_names or len(m486_names) < MAX_NAMES):
                        m486_names[sid] = clip(mm.group(2).strip())
            else:
                mm = re.match(r'\s*A\s*"?([^"]*)"?', rest, re.I)
                if mm and m486_last is not None and (m486_last in m486_names or len(m486_names) < MAX_NAMES):
                    m486_names[m486_last] = clip(mm.group(1).strip())
        elif cmd in ("G0", "G1", "G2", "G3"):
            if not comp_off and comp_unsure is None:
                comp_unsure = no
            if dialect == "klipper" and "F" in words and words["F"] <= 0:
                note_unknown("Klipper move F must be greater than zero", no)
                continue
            x0, y0 = pos["X"], pos["Y"]
            start_xyz = dict(pos)  # where the move starts: an extruding move lays filament from here
            fx0, fy0 = file_xy["X"], file_xy["Y"]
            reasons = []
            from_home = [ax for ax in "XYZ" if start_xyz[ax] is None and ax in home_left]
            if from_home and set(words) & set("XYZ") and not a.home_inside:
                # Its path runs from wherever homing or probing left the head, which may lie
                # outside the limits; inside them, a straight move to a point inside stays inside.
                reasons.append("moves from where homing or probing left %s, which the script does not know (pass "
                               "--home-inside once the printer's configuration shows it homes inside %s)"
                               % ("/".join(from_home), "--travel" if a.travel else "the bed"))
            outside = False
            if abs_xyz is None and set(words) & set("XYZ"):
                # Absolute and relative readings differ, so the move cannot be placed.
                reasons.append(xyz_why)
            if units is None and set(words) & set("XYZ"):
                reasons.append(units_why)
            for ax in "XYZ":
                if ax not in words:
                    continue
                if homed[ax] is False:
                    if first_extrude is None and last_prehome != no:
                        prehome.add(no)
                        last_prehome = no
                    reasons.append("%s is not homed" % ax)
                elif homed[ax] is None:
                    reasons.append("%s may not be homed" % ax)
                if ax in file_xy:
                    file_xy[ax] = (None if abs_xyz is None or units is None else words[ax] if abs_xyz
                                   else file_xy[ax] + words[ax] if file_xy[ax] is not None else None)
                if abs_xyz is None or units is None:
                    pos[ax] = None
                    home_left.discard(ax)
                elif abs_xyz:
                    pos[ax] = words[ax] + offset[ax] if offset[ax] is not None else None
                    if offset[ax] is None and offset_why[ax] not in reasons:
                        reasons.append(offset_why[ax])
                elif pos[ax] is not None:
                    pos[ax] += words[ax]
                else:
                    reasons.append("relative %s move from an unknown position" % ax)
                if pos[ax] is not None:
                    lo[ax], hi[ax] = min(lo[ax], pos[ax]), max(hi[ax], pos[ax])
                    if not within(pos[ax], limit[ax]):
                        oob.add((no, "%s%s outside %s to %s" % (ax, fmt(pos[ax]), fmt(limit[ax][0]), fmt(limit[ax][1]))))
                        outside = True
            if reach and not outside and ("X" in words or "Y" in words):
                if None not in (pos["X"], pos["Y"]):
                    outside = outside_reach(no, pos["X"], pos["Y"])
                else:
                    gone = [ax for ax in "XY" if pos[ax] is None and ax not in words]
                    if gone and len(gone) < 2 and pos["Y" if gone[0] == "X" else "X"] is not None:
                        reasons.append("%s is unknown, so the move cannot be placed on the round bed" % gone[0])
            arc = None  # (cx, cy, r, a0, sign, sweep) of an arc in bounds, sampled only if it extrudes
            path_xy = []  # points the XY path reaches beyond its ends: an arc's extremes
            if cmd in ("G2", "G3"):
                arcs += 1
                if dialect == "klipper":
                    offsets = {"XY": "IJ", "ZX": "IK", "YZ": "JK"}.get(plane)
                    if abs_xyz is False:
                        forbidden.add((no, "G2/G3 in relative mode"))
                    elif "R" in words:
                        forbidden.add((no, "G2/G3 with R"))
                    elif offsets and not any(words.get(k) for k in offsets):
                        forbidden.add((no, "G2/G3 with no offset"))
                ends = (x0, y0, pos["X"], pos["Y"])
                cx = cy = None
                if plane == "XY" and ("I" in words or "J" in words) and None not in ends:
                    cx, cy = x0 + words.get("I", 0.0), y0 + words.get("J", 0.0)
                if plane != "XY":
                    # Traced only in the XY plane, where slicers put their arcs.
                    reasons.append(plane_why)
                elif "R" in words:
                    reasons.append("R arcs, including mixed R/I/J arcs, are not modeled")
                elif cx is None or not (math.isfinite(cx) and math.isfinite(cy)):
                    reasons.append("arc without I and J, or from an unknown position")
                else:
                    # Check the arc's extreme points before sampling anything.
                    if words.get("P", 0.0) != 0.0:
                        reasons.append("arc with P circles is not modeled")
                    r, a0, sign, sweep, extremes = arc_geometry(x0, y0, pos["X"], pos["Y"], cx, cy, cmd == "G2")
                    r_end = math.hypot(pos["X"] - cx, pos["Y"] - cy)
                    if r >= EPS and not arc_radius_ok(r, r_end):
                        # The firmware's path is still the one traced below (the start radius,
                        # then a straight move), but it is not the arc the file describes.
                        reasons.append("arc whose end is %s mm off its circle (radius %s at the start, %s at "
                                       "the end)" % (fmt(abs(r_end - r)), fmt(r), fmt(r_end)))
                    worst = None
                    path_xy = list(extremes)
                    for px, py in extremes:
                        for ax, v in (("X", px), ("Y", py)):
                            lo[ax], hi[ax] = min(lo[ax], v), max(hi[ax], v)
                            if not within(v, limit[ax]):
                                miss = max(limit[ax][0] - v, v - limit[ax][1])
                                if worst is None or miss > worst[0]:
                                    worst = (miss, ax, v)
                    if worst is not None:
                        # One entry per arc: the point farthest outside the limits.
                        _, ax, v = worst
                        oob.add((no, "arc reaches %s%s, outside %s to %s"
                                 % (ax, fmt(v), fmt(limit[ax][0]), fmt(limit[ax][1]))))
                        outside = True
                    if reach:
                        # A round bed: the arc's farthest point from each circle's center.
                        far = arc_far(cx, cy, r, a0, sign, sweep, reach[0], reach[1])
                        if far:
                            path_xy.append(far)
                            if not outside:
                                outside = outside_reach(no, far[0], far[1], "arc reaches ")
                        far = arc_far(cx, cy, r, a0, sign, sweep, bed_circle[0], bed_circle[1])
                        if far and a.travel:
                            path_xy.append(far)
                    if r < EPS:
                        reasons.append("arc with no radius")
                    elif outside:
                        pass  # already a bounds failure; nothing to sample
                    elif not r * sweep <= MAX_ARC_MM:
                        reasons.append("arc longer than %d mm, not sampled" % MAX_ARC_MM)
                    elif on_bed(x0, y0):
                        arc = (cx, cy, r, a0, sign, sweep)
            if reasons:
                unresolved.add((no, "; ".join(reasons)))
            home_left.difference_update(ax for ax in "XYZ" if pos[ax] is not None)
            if pos["Z"] is not None:
                hi["Z"] = max(hi["Z"], pos["Z"])

            if "E" not in words:
                continue
            w = words["E"]
            rel = {"marlin": marlin_rel, "klipper": abs_xyz is False or m83, "m8x": m83}
            start = e_pos[e_rule or "marlin"]
            deltas = {}
            for r_ in rel:
                deltas[r_] = w if rel[r_] else w - e_pos[r_]
                e_pos[r_] = e_pos[r_] + w if rel[r_] else w
            delta = deltas[e_rule or "marlin"]
            if not math.isfinite(delta):
                note_unknown("E value out of range", no)
                continue
            # The move must not depend on state the file has not set by now; a later M82,
            # M83, or G92 E does not make an earlier move right. With the mode unknown, the
            # two readings agree only from a known E position of 0, such as a prime line
            # right after G92 E0. In Klipper, G91 makes E relative even after M82, so M82
            # settles the mode only once G90 or G91 has been set too.
            mode_why = e_mode_why
            if mode_why is None and e_rule == "klipper" and abs_xyz is None and not m83:
                mode_why = ("UNVERIFIED", xyz_why + "; in Klipper a G91 makes E relative even after M82")
            if mode_why is not None:
                why = None if e_pos_why is None and abs(start) <= EPS else mode_why
            else:
                why = e_pos_why if not rel[e_rule or "marlin"] else None
            if why is None and units is None and abs(delta) > EPS:
                why = ("UNVERIFIED", units_why)
            if why is not None:
                (e_unset if why[0] == "FAIL" else e_unseen).add((no, why[1]))
            if e_rule is None and max(deltas.values()) - min(deltas.values()) > EPS:
                ambiguous_e.add(no)
            net_e += delta
            debt = owed.get(active, 0.0)
            owed[active] = max(0.0, debt - delta)
            fresh = max(0.0, delta - debt)
            if delta <= 0:
                continue
            flow_msg = flow_issue(active)
            if flow_msg:
                flow_unseen.add((no, flow_msg))
            # The filament goes down along the whole path, so both ends must be known. G28 and
            # macros leave an axis unknown until a move sets it: an extruding move that sets it
            # still starts from wherever homing or the macro left the head.
            unset_axes = [ax for ax in "XYZ" if pos[ax] is None]
            unset_start = [ax for ax in "XYZ" if start_xyz[ax] is None and ax not in unset_axes]
            if unset_axes and not reasons:
                unresolved.add((no, "extrudes with %s unknown: no move has set %s since homing or a macro"
                                % ("/".join(unset_axes), "it" if len(unset_axes) == 1 else "them")))
            elif unset_start and not reasons:
                unresolved.add((no, "extrudes from an unknown %s: no move set %s since homing or a macro, so the "
                                "path starts wherever the head was (travel to the start without extruding first)"
                                % ("/".join(unset_start), "it" if len(unset_start) == 1 else "them")))

            extruding_moves += 1
            if first_extrude is None:
                first_extrude = no
            missing = [ax for ax in "XYZ" if homed[ax] is False]
            if missing and home_fail is None:
                home_fail = (no, missing)
            elif not missing and any(homed[ax] is None for ax in "XYZ") and home_unknown is None:
                home_unknown = no
            st = tools.get(active)
            if st["ready"] is True and (bed["ready"] is True or not bed_needed):
                pass
            elif st["ready"] is False:
                heat_fail.add((no, st["why"] or "no nozzle wait (M109) before it"))
            elif bed_needed and bed["ready"] is False:
                heat_fail.add((no, bed["why"]))
            else:
                heat_unverified.add((no, st["why"] if st["ready"] is None else bed["why"]))

            # Extrusion inside a labeled object must land on the bed whatever its feature,
            # supports and brims included: --travel covers only moves outside the objects.
            placed = None not in (x0, y0, pos["X"], pos["Y"])
            off_bed = None
            if (a.travel and placed and fresh > EPS
                    and (any(st["current"] is not None for st in styles.values())
                         or (feature and any(f in feature for f in ("skirt", "brim", "support"))))):
                for px, py in [(x0, y0), (pos["X"], pos["Y"])] + path_xy:
                    for ax, v in (("X", px), ("Y", py)):
                        miss = max(bed_xy[ax][0] - v, v - bed_xy[ax][1])
                        if miss > EPS and (off_bed is None or miss > off_bed[0]):
                            off_bed = (miss, ax, v)
                    if bed_circle:
                        miss = off_circle(px, py, bed_circle)
                        if miss > EPS and (off_bed is None or miss > off_bed[0]):
                            off_bed = (miss, "XY", (px, py))
                if off_bed:
                    miss, ax, v = off_bed
                    names = sorted({st["current"][0] if isinstance(st["current"], tuple) else st["current"]
                                    for st in styles.values() if st["current"] is not None}, key=str) or [feature or "unlabeled"]
                    where = ("X%s Y%s, %s mm outside the bed's radius %s around X%s Y%s" % (
                        fmt(v[0]), fmt(v[1]), fmt(miss), fmt(bed_circle[2]), fmt(bed_circle[0]), fmt(bed_circle[1]))
                        if ax == "XY" else "%s%s, outside the bed %s %s to %s" % (
                        ax, fmt(v), ax, fmt(bed_xy[ax][0]), fmt(bed_xy[ax][1])))
                    oob.add((no, "object %s extrudes at %s (--travel covers only moves outside the objects, "
                             "such as a purge line)" % (clip(str(names[0]), 40), where)))
            if not in_layers or (feature and any(f in feature for f in AUX_FEATURES)):
                continue
            z = pos["Z"]
            if fresh > EPS and ("X" in words or "Y" in words) and (
                    z is None or None in (x0, y0, pos["X"], pos["Y"])):
                unrastered += 1
            if z is not None:
                z_print = max(z_print, z)
                zr = round(z, 3)
                if len(z_levels) < 100000:
                    z_levels.add(zr)
                if fresh <= EPS or active in fw_retracted:
                    pass  # refills a retraction: no proof of an island
                elif arc:
                    raster_arc(zr, x0, y0, arc, pos["X"], pos["Y"])
                elif not outside and on_bed(x0, y0) and on_bed(pos["X"], pos["Y"]):
                    raster(zr, [(x0, y0, pos["X"], pos["Y"])])
            # Extrusion proves a labeled object only along an XY path at 100% flow, and only
            # what goes beyond refilling a retraction. A move with X or Y words that the
            # script cannot place, after a flow it does not follow, or while a firmware
            # retract of unknown length is pending, is kept apart: it may be a real path.
            in_file = None not in (fx0, fy0, file_xy["X"], file_xy["Y"])
            if placed:
                has_xy_path = arc is not None or math.hypot(pos["X"] - x0, pos["Y"] - y0) > EPS
            elif in_file:
                has_xy_path = (math.hypot(file_xy["X"] - fx0, file_xy["Y"] - fy0) > EPS or (
                    cmd in ("G2", "G3") and plane == "XY" and bool(words.get("I") or words.get("J"))))
            else:
                has_xy_path = False
            unplaced = not placed and not in_file and ("X" in words or "Y" in words)
            for st in styles.values():
                cur = st["current"]
                if cur is None:
                    continue
                if fresh <= EPS:
                    continue
                if off_bed:
                    continue  # off the bed: no proof of a printed part
                if has_xy_path and not flow_msg and active not in fw_retracted:
                    st["objects"][cur] += fresh
                elif unplaced or has_xy_path:
                    st["unplaced"][cur] = st["unplaced"].get(cur, 0.0) + fresh

    # A heater the file leaves on stays hot after the print, until the printer's idle
    # timeout turns it off, if it has one. Each heater the file set must end at 0.
    def heater(t):
        return "nozzle" if t is None else "T%d nozzle" % t

    left_unknown, end_state = [], Tally()
    p = tools[None]
    for t, st in tools.items():
        v = st["target"]
        if v is None:
            if heat_opaque:
                left_unknown.append(heater(t))
            continue
        if v <= 0:
            continue
        if t is None:
            # Set while the active tool was unknown: a named tool turned off later may be that one.
            later = sorted((o["at"], u) for u, o in tools.items()
                           if u is not None and o["target"] == 0 and o.get("at", 0) > st["at"])
            if a.extruders and set(range(a.extruders)) <= {u for _, u in later}:
                continue  # every nozzle the printer has was turned off after it
            if later:
                end_state.add((st["at"], (
                    "%s set the active tool, unknown then, to %s C, and only T%s was turned off after it, which "
                    "may not be that tool, so it may stay hot after the file ends (select the tool before heating "
                    "it, or end with M104 S0 while it is active)" % (st.get("cmd", "M104"), fmt(v), ", T".join(
                        "%d" % u for _, u in later[:4])))))
                continue
        elif p["target"] == 0 and p.get("at", 0) > st["at"]:
            end_state.add((st["at"], (
                "%s set T%d to %s C, and the only nozzle turned off after it was the active tool's (line %d), "
                "which may not be T%d, so T%d may stay hot after the file ends (end with M104 T%d S0)" % (
                    st.get("cmd", "M104"), t, fmt(v), p["at"], t, t, t))))
            continue
        bad_temps.add((st["at"], st.get("cmd", "M104"), "%s still at %s C when the file ends (end with M104%s S0)"
                       % (heater(t), fmt(v), "" if t is None else " T%d" % t)))
    # RepRapFirmware holds a tool in standby, as a tool becomes when another is selected,
    # at its standby target: only the tool still active is held at its active target.
    for t, (v, at) in idle.items():
        if v is None:
            if heat_opaque and heater(t) not in left_unknown:
                left_unknown.append(heater(t))
        elif v <= 0 or (t is not None and t == active):
            continue
        elif t is None:
            # Set while the active tool was unknown: that tool is still active unless one was selected since.
            if active is not None or active_since > at:
                end_state.add((at, (
                    "G10 set the standby target of the active tool, unknown then, to %s C, and %s was selected "
                    "after it, so that tool may be in standby and stay hot after the file ends (select the tool "
                    "before setting it, or end with G10 P<tool> R0 for every tool)" % (
                        fmt(v), "a tool" if active is None else "T%d" % active))))
        else:
            bad_temps.add((at, "G10", "T%d standby target still at %s C when the file ends, and T%d is %s: "
                           "RepRapFirmware holds a tool in standby at that target (end with G10 P%d R0)" % (
                               t, fmt(v), t, "not the active tool" if active is not None else
                               "not known to be the active tool", t)))
    if bed["target"] is None:
        if heat_opaque:
            left_unknown.append("bed")
    elif bed["target"] > 0:
        bad_temps.add((bed["at"], bed["cmd"], "bed still at %s C when the file ends (end with M140 S0)"
                       % fmt(bed["target"])))
    if bed_idle[0] is None:
        if heat_opaque:
            left_unknown.append("bed standby")
    elif bed_idle[0] > 0:
        bad_temps.add((bed_idle[1], "M140", "bed standby target still at %s C when the file ends (end with M140 R0)"
                       % fmt(bed_idle[0])))
    # A macro may heat tools the file never names. Only Klipper's TURN_OFF_HEATERS, or
    # turning off each of the --extruders tools the printer has, shows that they end off.
    if unseen:
        n = a.extruders

        def off(st):
            return st is not None and st["target"] == 0 and st.get("at", 0) > unseen[0]

        if n is None:
            end_state.add((unseen[0], (
                "%s may heat tools the file does not name, and nothing after it shows that every nozzle "
                "ends off (end with TURN_OFF_HEATERS on Klipper, or pass --extruders with the printer's "
                "number of nozzles and turn each one off)" % unseen[1])))
        else:
            left = [t for t in range(n) if not off(tools.get(t)) and not (n == 1 and off(tools[None]))
                    or (dialect == "rrf" and n > 1 and t != active
                        and not (t in idle and idle[t][0] == 0 and idle[t][1] > unseen[0]))]
            if left:
                end_state.add((unseen[0], (
                    "%s may heat any of the printer's %d nozzle%s, and T%s %s not turned off after it (end with "
                    "%s for each tool)" % (
                        unseen[1], n, "" if n == 1 else "s", ", T".join("%d" % t for t in left[:4]),
                        "is" if len(left) == 1 else "are",
                        "G10 P<tool> S0 R0" if dialect == "rrf" else "M104 T<tool> S0"))))
    if left_unknown:
        end_state.add((heat_opaque[0], (
            "%s may leave the %s on, and nothing after it turns %s off (end with %s, or read the macro to "
            "check that it does)" % (
                heat_opaque[1], " and ".join(left_unknown), "it" if len(left_unknown) == 1 else "them",
                ("G10 P<tool> S0 R0 for each tool and M140 S0" if any(st[0] is None for st in idle.values())
                 else "M104 S0 and M140 S0, or TURN_OFF_HEATERS on Klipper")
                + (", and M140 R0 for the standby bed" if "bed standby" in left_unknown else "")))))
    for item in end_state.items:
        temps_unverified.add(item)
    temps_unverified.count += end_state.count - len(end_state.items)

    results = []

    def add(name, status, text):
        results.append((name, status, text))

    flavor_text = ""
    if wrong_flavor and "volumetric" in wrong_flavor.first[1].lower():
        flavor_text = ("the file names flavor %s (line %d), which writes E as filament volume, and the script "
                       "reads E as length: slice it again with a flavor that is not volumetric"
                       % (wrong_flavor.first[1], wrong_flavor.first[0]))
    elif wrong_flavor:
        flavor_text = ("the file names flavor %s (line %d), which --firmware %s does not run: slice it again "
                       "with the printer's own flavor%s" % (wrong_flavor.first[1], wrong_flavor.first[0], a.firmware,
                                                            " (Klipper also takes Marlin's and Smoothieware's)"
                                                            if dialect == "klipper" else ""))
    if first_extrude is None:
        add("file", "FAIL", "no extruding moves: an empty or failed slice" + ("; " + flavor_text if flavor_text else ""))
        for name in ("home", "heat"):
            add(name, "FAIL", "no extruding moves: an empty or failed slice")
    else:
        if flavor_text:
            add("file", "FAIL", flavor_text)
        else:
            add("file", "PASS", "%d lines, %d extruding moves" % (line_count, extruding_moves))
        before = [(n, name) for n, name in home_events if n < first_extrude]
        by = ", ".join("%s at line %d" % (name, n) for n, name in before) or "nothing"
        if home_fail:
            add("home", "FAIL", "%s not homed at the extruding move on line %d (homed by %s)"
                % (", ".join(home_fail[1]), home_fail[0], by))
        elif home_unknown:
            macro = list(dict.fromkeys(name for n, name in home_events if n < home_unknown and name != "G28"))
            if any(name.endswith(FILE_RUNS) for name in macro):
                advice = ("read the printer's homing and probe files, and pass --plain-homing if they only home "
                          "and probe")
            else:
                advice = ("home with G28 after it, or, if it is the start macro and its definition on the printer "
                          "homes X, Y, and Z and waits for the nozzle, pass --start-macro %s:NOZZLE_PARAM[:BED_PARAM]"
                          % (macro[0] if macro else "NAME"))
            add("home", "UNVERIFIED", "homing before line %d depends on %s, which the script cannot read: %s"
                % (home_unknown, ", ".join(macro) or "a macro", advice))
        elif prehome:
            add("home", "UNVERIFIED", "%s before homing (first at line %d); allowed only when the printer "
                "maker's start sequence makes them" % (plural(prehome.count, "move"), prehome.first))
        else:
            add("home", "PASS", "X, Y, and Z homed (%s) before the first extrusion at line %d" % (by, first_extrude))

        def feeding(n, g11):
            return plural(n, "extruding move") if not g11 else "%d %s" % (
                n, "extruding move or unretract" if n == 1 else "extruding moves or unretracts")
        if heat_fail:
            add("heat", "FAIL", "%s without a ready nozzle%s; first at line %d: %s"
                % (feeding(heat_fail.count, g11_fail), " or bed" if bed_needed else "", heat_fail.first[0],
                   heat_fail.first[1]))
        elif heat_unverified:
            add("heat", "UNVERIFIED", "%s the script cannot check; first at line %d: %s"
                % (feeding(heat_unverified.count, g11_unverified), heat_unverified.first[0],
                   heat_unverified.first[1]))
        else:
            bed_part = " and a bed wait at %s-%s C (first: %s at line %d, %s C)" % (
                fmt(bed_rng[0]), fmt(bed_rng[1]), bed["first"][1], bed["first"][0], fmt(bed["first"][2])
            ) if bed_needed and bed["first"] else ""
            add("heat", "PASS", "every extruding move follows a nozzle wait at %s-%s C (first: %s at line %d, %s C)%s"
                % (fmt(noz[0]), fmt(noz[1]), first_wait[1], first_wait[0], fmt(first_wait[2]), bed_part))

    lim = "X %s to %s, Y %s to %s, Z 0 to %s" % (fmt(xr[0]), fmt(xr[1]), fmt(yr[0]), fmt(yr[1]), fmt(a.max_z))
    if reach:
        lim = "radius %s around X%s Y%s, Z 0 to %s" % (fmt(reach[2]), fmt(reach[0]), fmt(reach[1]), fmt(a.max_z))
    tail = "; %s more the script cannot place (first at line %d: %s)" % (
        plural(unresolved.count, "move"), unresolved.first[0], unresolved.first[1]) if unresolved else ""
    if oob:
        add("bounds", "FAIL", "%s out of bounds (limits %s): %s%s" % (plural(oob.count, "move"), lim,
                                                      "; ".join("line %d %s" % o for o in oob.items[:3]), tail))
    elif unresolved:
        add("bounds", "UNVERIFIED", "%s the script cannot place (first at line %d: %s); the rest stay inside %s"
            % (plural(unresolved.count, "move"), unresolved.first[0], unresolved.first[1], lim))
    elif comp_unsure is not None:
        add("bounds", "UNVERIFIED", "bed compensation may be on from line %d, which can raise or lower Z (Marlin's G28 "
            "can restore saved leveling, and Klipper keeps a loaded mesh): state M420 S0 after the last G28, G29, or "
            "G80, or check by hand that the printer's leveling is off" % comp_unsure)
    else:
        seen = ", ".join("%s %s to %s" % (ax, fmt(lo[ax]), fmt(hi[ax])) for ax in "XYZ" if lo[ax] <= hi[ax])
        add("bounds", "PASS", "%s, inside %s" % (seen or "no moves", lim))

    if bad_temps:
        add("temps", "FAIL", "; ".join("line %d %s: %s" % t for t in bad_temps.items))
    elif temps_unverified:
        add("temps", "UNVERIFIED", "%s the script cannot check (first at line %d: %s)%s"
            % (plural(temps_unverified.count, "temperature"), temps_unverified.first[0], temps_unverified.first[1],
               "" if temps_unverified.first in end_state.items else "; read the macro's definition and name its "
               "parameters with --start-macro NAME:NOZZLE_PARAM:BED_PARAM"))
    else:
        ranges = "%s-%s" % (fmt(noz[0]), fmt(noz[1]))
        if standby:
            ranges += ", standby %s-%s" % (fmt(standby[0]), fmt(standby[1]))
        if not temps["bed"]:
            add("temps", "UNVERIFIED", "no bed target is set in the file; verify the initial bed target "
                "by hand or set it explicitly to 0 or a profile temperature")
        else:
            add("temps", "PASS", "nozzle %s (%s); bed %s (%s-%s)" % (
                ", ".join(fmt(v) for v in sorted(temps["nozzle"])) or "none", ranges,
                ", ".join(fmt(v) for v in sorted(temps["bed"])), fmt(bed_rng[0]), fmt(bed_rng[1])))

    dwell_note = ""
    if dwell_total > max_dwell + EPS:
        dwell_note = ("G4 pauses add up to %s, more than --max-dwell %s (the longest: line %d, %s); the heaters "
                      "stay as the file left them, so pass a larger --max-dwell only for pauses the printer "
                      "profile's own G-code makes, such as a heat soak"
                      % (duration(dwell_total), duration(max_dwell), dwell_longest[0], dwell_longest[2]))
    if forbidden or unknown or stores:
        parts = []
        if forbidden:
            parts.append("; ".join("line %d %s (%s)" % (n, c, FORBIDDEN.get(c) or KLIPPER_STOPS.get(c) or limit_why[c])
                                   for n, c in forbidden.items))
        # Command names can be checked and allowed; the other entries describe lines
        # the script will not read at all, such as several commands on one line.
        named = [k for k in unknown if re.fullmatch(r"[A-Z0-9_]+(?:\.\d+)?", k) or k == "other commands"]
        lines = [k for k in unknown if k not in named]
        listed = lambda keys: ", ".join("%s (line %d, %dx)" % (k, unknown[k][0], unknown[k][1]) for k in keys[:8])
        if named:
            parts.append("not run by this firmware or not known to this script%s: %s. Check each against the "
                         "printer's documentation and its maker's profile, then pass --allow %s "
                         "(--start-macro NAME:NOZZLE_PARAM[:BED_PARAM] for a start macro)"
                         % (" for --firmware " + a.firmware, listed(named),
                            ",".join(k for k in named[:8] if k != "other commands") or "the command"))
        if lines:
            parts.append("lines the script will not read: %s; rewrite them in the printer profile's custom "
                         "G-code, one command per line" % listed(lines))
        if stores:
            parts.append("bed leveling that saves the height map to the SD card: %s. Load a saved map with "
                         "G29 S1 instead, or pass --allow G29 once the printer's own start sequence is known to "
                         "probe and save" % ", ".join("line %d %s" % s for s in stores.items))
        if dwell_note:
            parts.append(dwell_note)
        add("commands", "FAIL", "; ".join(parts))
    elif cmd_unseen or dwell_note:
        notes = []
        if cmd_unseen:
            notes.append("%s: %s" % ("; ".join("line %d %s" % c for c in cmd_unseen.items[:3]),
                                     "check those commands by hand" if cmd_unseen.count > 3 else "check them by hand"))
        if dwell_note:
            notes.append(dwell_note)
        add("commands", "UNVERIFIED", "no firmware-changing or stop commands in the file, but %s" % "; ".join(notes))
    else:
        add("commands", "PASS", "no firmware-changing or stop commands; every command is known or allowed")

    if e_mode_cmd is None:
        add("extrusion", "FAIL", "extrusion mode not stated (no M82 or M83)")
    elif e_unset:
        add("extrusion", "FAIL", "%s whose length depends on state the file has not set yet (first at "
            "line %d: %s); the printer may still hold the mode and E position of its last job. Put M82 "
            "or M83, then G92 E0, in the start G-code before the first E move"
            % (plural(e_unset.count, "E move"), e_unset.first[0], e_unset.first[1]))
    elif net_e <= 0:
        add("extrusion", "FAIL", "%s set, but net extrusion is %s mm" % (e_mode_cmd, fmt(net_e)))
    elif e_unseen:
        add("extrusion", "UNVERIFIED", "%s whose length depends on the units, extrusion mode, or E position "
            "(first at line %d: %s); set them in the file before those moves (G21, G90, M82 or M83, G92 E0), "
            "or confirm by hand what the printer holds there" % (plural(e_unseen.count, "E move"),
                                                                 e_unseen.first[0], e_unseen.first[1]))
    elif flow_unseen:
        add("extrusion", "UNVERIFIED", "%s at a flow the script cannot take as 100%% (first at line %d: %s): "
            "state M221 S100 in the start G-code and after any macro, set any other flow with the slicer's "
            "extrusion multiplier, or check by hand that the parts still get their material"
            % (plural(flow_unseen.count, "E move"),
                                                              flow_unseen.first[0], flow_unseen.first[1]))
    elif ambiguous_e:
        add("extrusion", "UNVERIFIED", "%s read differently by Marlin, Klipper, and other firmware "
            "(first at line %d), and --firmware is other" % (plural(ambiguous_e.count, "E move"),
                                                            ambiguous_e.first))
    else:
        add("extrusion", "PASS", "%s (%s); net extrusion %s mm" % (
            e_mode_cmd, "absolute" if e_mode_cmd == "M82" else "relative", fmt(net_e)))

    labeled = [(style, st) for style, st in styles.items() if st["objects"]]
    if names_over:
        add("parts", "FAIL", "more than %d labeled objects in one label style" % MAX_NAMES)
    elif labeled:
        status, texts = "PASS", []
        for style, st in labeled:
            shared = collections.Counter(k[0] for k in st["objects"] if isinstance(k, tuple))

            def show(k):
                if style == "m486":
                    return m486_names.get(k, "object %d" % k)
                return k[0] if shared[k[0]] == 1 else "%s [%s]" % (k[0], k[1][:12])
            printed = ["%s (%s mm)" % (show(k), fmt(v)) for k, v in st["objects"].items() if v > EPS]
            unsure = [str(show(k)) for k, v in st["objects"].items()
                      if v <= EPS and st["unplaced"].get(k, 0.0) > EPS]
            missing = [str(show(k)) for k, v in st["objects"].items()
                       if v <= EPS and st["unplaced"].get(k, 0.0) <= EPS]
            if missing or len(printed) + len(unsure) != a.parts:
                status = "FAIL"
            elif unsure and status == "PASS":
                status = "UNVERIFIED"
            texts.append("%s: %d with extrusion, %s%s%s" % (
                STYLE_NAMES[style], len(printed), ", ".join(printed[:12]) or "none",
                "; extruding only in moves the script cannot place%s: %s" % (
                    " or at a flow it does not follow" if flow_unseen else "", ", ".join(unsure[:12]))
                if unsure else "",
                "; declared with no extrusion: " + ", ".join(missing[:12]) if missing else ""))
        add("parts", status, "%s (need %d)" % ("; ".join(texts), a.parts))
    elif raster_over:
        add("parts", "UNVERIFIED", "no object labels, and too much extrusion on the lowest layers to count "
            "islands within the work limit: turn on object labels")
    else:
        counts = [len(islands(layers[z])) for z in sorted(layers)[1:]]
        found = 0
        if counts:
            tally = collections.Counter(counts)
            found = max(c for c, n in tally.items() if n == max(tally.values()))
        text = "no object labels; %s of extrusion at least 5 mm across (most common count on layers " \
               "2 to %d: %s) (need %d)" % (plural(found, "island"), len(counts) + 1,
                                           " ".join(str(c) for c in counts) or "none", a.parts)
        if found == a.parts:
            add("parts", "UNVERIFIED", text + "; island count alone cannot identify distinct parts: turn on object labels")
        elif found < a.parts and unrastered:
            add("parts", "UNVERIFIED", text + "; %s could not be placed on the bed (see bounds), so islands "
                "may be missing: turn on object labels" % plural(unrastered, "extruding move"))
        elif found < a.parts:
            add("parts", "UNVERIFIED", text + "; small parts or sub-cell gaps can hide islands: turn on object labels")
        else:
            add("parts", "UNVERIFIED", text + "; a part can print as several islands: turn on object labels")

    levels = "%d%s" % (len(z_levels), "+" if len(z_levels) >= 100000 else "")
    notes = [
        "layers %s (%s), print height %s mm, highest move %s mm" % (
            layer_markers or levels, "layer markers" if layer_markers else "Z levels with extrusion",
            fmt(z_print) if z_print != float("-inf") else "n/a", fmt(hi["Z"]) if hi["Z"] != float("-inf") else "n/a"),
        "firmware %s; slicer %s; flavor %s; time %s; filament %s" % (
            a.firmware, info.get("slicer", "not stated"), flavor or "not stated",
            info.get("time", "not stated"), info.get("filament", "not stated")),
        "profiles %s" % (", ".join("%s %s" % (k.replace("_", " "), info[k])
                                   for k in ("printer_profile", "print_profile", "filament_profile") if k in info)
                         or "not named in the file"),
        "arcs (G2/G3) %d; machine limit commands (M201-M205, SET_VELOCITY_LIMIT) %d; flow commands (M221) %d"
        % (arcs, limit_cmds, flow_cmds),
    ]
    return results, notes


def main(argv):
    ap = argparse.ArgumentParser(prog="check-gcode.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="G-code file, or a .gcode.3mf")
    ap.add_argument("--bed", type=parse_bed, required=True,
                    help="the bed in mm: WxH for a bed whose origin is its front-left corner, such as 220x220, "
                    "or its bounds X0:X1,Y0:Y1 for any other origin, such as --bed=-110:110,-110:110 for one "
                    "centered on the origin; take them from the printer's configuration")
    ap.add_argument("--round-bed", action="store_true",
                    help="the bed is round, such as a delta's: the circle inside the --bed square, which must be "
                    "as wide as it is deep (--bed=-110:110,-110:110 for a radius of 110 around the origin); with "
                    "--travel, the head may reach the circle inside that square outside the objects")
    ap.add_argument("--max-z", type=positive_mm, required=True, help="build height in mm")
    ap.add_argument("--nozzle", type=parse_range, required=True, help="nozzle printing range in C, such as 190-220")
    ap.add_argument("--bed-temp", type=parse_range, required=True,
                    help="bed range in C, such as 50-70; one from 0, such as 0-0, is an unheated profile that "
                    "needs no bed wait")
    ap.add_argument("--cold-start", action="store_true",
                    help="the nozzle and bed are no hotter than the top of --nozzle and --bed-temp when the print "
                    "starts, as the printer's display or print host shows: a wait that only heats (M109 S, M190 S, "
                    "Klipper's waits) then counts")
    ap.add_argument("--home-inside", action="store_true",
                    help="G28 and probing leave the head inside the bed, or inside --travel when it is given, as "
                    "the printer's configuration shows: a move from where they left it then stays inside the "
                    "limits")
    ap.add_argument("--macro-checked", action="store_true",
                    help="every --start-macro's definition, and every macro it calls, was read: it sets no heater "
                    "target outside --nozzle, --nozzle-standby, and --bed-temp, and runs no command that changes "
                    "settings or stops the machine")
    ap.add_argument("--pid-waits", action="store_true",
                    help="on Klipper, printer.cfg's [extruder] and [heater_bed] sections use control: pid, so "
                    "M109, M190, and a start macro's waits also wait for a hotter heater to cool")
    ap.add_argument("--extruders", type=positive_int,
                    help="the printer's number of nozzles, from its profile, as tools 0 to N-1. A line that "
                    "names a tool past them (T<n>, M104 or M109 T<n>, Marlin's M221 T<n>, RepRapFirmware's M116 "
                    "or G10 P<n>, Klipper's ACTIVATE_EXTRUDER) fails the command check. A macro may heat any of "
                    "them, so after one the file must turn each off (M104 T<n> S0, or M104 S0 when there is one; "
                    "G10 P<n> S0 R0 on RepRapFirmware), unless it ends with Klipper's TURN_OFF_HEATERS. Without "
                    "it, a line that names a tool past 0 is unverified, and only TURN_OFF_HEATERS shows that a "
                    "nozzle the file never names ends off")
    ap.add_argument("--parts", type=positive_int, required=True, help="number of parts the file should print")
    ap.add_argument("--firmware", type=str.lower, choices=list(FIRMWARES), required=True,
                    help="the printer's firmware, as the printer or its maker states it, never as the file "
                    "does: marlin (and firmware built on it, such as Prusa's), klipper, reprapfirmware, or "
                    "other (any other firmware, such as Bambu's: only the commands all three share are followed, "
                    "with the meaning those three give them, and the file's flavor is not checked, except "
                    "that a volumetric flavor fails)")
    ap.add_argument("--travel", type=parse_travel, help="the printer's stated XY travel when it is wider than "
                    "the bed, written --travel=X0:X1,Y0:Y1 (such as --travel=-2:222,-3:222)")
    ap.add_argument("--nozzle-standby", type=parse_range, help="lower nozzle targets the maker's profile uses "
                    "while nothing extrudes, such as a probing temperature, 150-175")
    ap.add_argument("--allow", type=parse_names, action="append", default=[], metavar="CMD[,CMD]",
                    help="commands checked against the printer's documentation and its maker's profile, "
                    "such as M862.3,M555 or G2,G3")
    ap.add_argument("--start-macro", type=parse_macros, action="append", default=[],
                    metavar="NAME[:NOZZLE_PARAM[:BED_PARAM]]",
                    help="a start macro whose definition was read on the printer: it homes X, Y, and Z and "
                    "waits for the nozzle of the tool it leaves active at the temperature NOZZLE_PARAM passes "
                    "(and waits for the bed at "
                    "BED_PARAM), named exactly as the definition reads them, such as "
                    "START_PRINT:EXTRUDER_TEMP:BED_TEMP. Without NOZZLE_PARAM the heating is unverified")
    ap.add_argument("--flow", type=parse_flows, action="append", default=[], metavar="PCT[,PCT]",
                    help="whole-number M221 flows that the printer profile's own G-code sets, which count as "
                    "100, such as 95 for Prusa's MK3 start G-code")
    ap.add_argument("--bed-leveling-off", action="store_true",
                    help="the printer's bed-leveling compensation is off, as the printer shows it: no leveling on "
                    "Marlin, no mesh loaded on Klipper or RepRapFirmware. Without it, bounds is unverified until "
                    "the file turns compensation off with M420 S0 after its last G28, G29, or G80, which only "
                    "Marlin's M420 does (Klipper has no M420; BED_MESH_CLEAR is not modeled)")
    ap.add_argument("--plain-homing", action="store_true",
                    help="RepRapFirmware only: the printer's homing files (homeall.g, homex.g, homey.g, homez.g) "
                    "and probe files (deployprobe.g, retractprobe.g) were read, and they only home and probe. "
                    "Without it, G28 and probing are macros the script cannot read")
    ap.add_argument("--max-dwell", type=seconds, default=MAX_DWELL, metavar="SECONDS",
                    help="the most the file's G4 pauses may add up to (default %d, 30 minutes). No firmware "
                    "limits a pause, and the heaters stay as the file left them through it, so longer pauses "
                    "leave the command check unverified; raise it only for pauses the printer profile's own "
                    "G-code makes, such as a heat soak" % MAX_DWELL)
    ap.add_argument("--plate", type=int, help="plate number in a .gcode.3mf")
    ap.add_argument("--max-mb", type=positive_int, default=MAX_MB,
                    help="size budget in MiB for the file, or its plate once decompressed (default %d)" % MAX_MB)
    a = ap.parse_args(argv)
    if a.plain_homing and a.firmware != "reprapfirmware":
        ap.error("--plain-homing applies only to --firmware reprapfirmware")
    for name, area in (("--bed", a.bed), ("--travel", a.travel)):
        if a.round_bed and area and abs((area[0][1] - area[0][0]) - (area[1][1] - area[1][0])) > EPS:
            ap.error("with --round-bed, %s must be as wide as it is deep: the square around a circle" % name)

    budget = a.max_mb << 20
    try:
        label, opener = open_gcode(a.file, a.plate, budget)
        results, notes = check(lambda: read_lines(opener, budget), a)
    # zipfile raises UnicodeDecodeError, a ValueError, for a name flagged UTF-8 that is not.
    except (OSError, ReadError, EOFError, RuntimeError, ValueError, zipfile.BadZipFile, zlib.error) as err:
        print("check-gcode: cannot check %s: %s" % (shown(a.file), shown(str(err))))
        return 2

    print("check-gcode: %s" % shown(label))
    for name, status, text in results:
        print("%-10s %-9s %s" % (status, name, text))
    for note in notes:
        print("info       %s" % note)
    failed = [n for n, st, _ in results if st == "FAIL"]
    unverified = [n for n, st, _ in results if st == "UNVERIFIED"]
    passed = len(results) - len(failed) - len(unverified)
    if failed:
        print("RESULT: FAIL %s (%d of %d checks passed)" % (", ".join(failed), passed, len(results)))
        return 1
    if unverified:
        print("RESULT: UNVERIFIED %s (%d of %d checks passed); check these by hand before anyone prints the file"
              % (", ".join(unverified), passed, len(results)))
        return 3
    print("RESULT: PASS (%d of %d checks passed)" % (passed, len(results)))
    return 0


if __name__ == "__main__":
    # A name the console cannot encode prints as an escape instead of stopping the script.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as err:  # a crash is no verdict: exit 2 (cannot check), never 1 (FAIL)
        traceback.print_exc()
        print("check-gcode: cannot check: internal error: %s" % clip(repr(err)))
        sys.exit(2)
