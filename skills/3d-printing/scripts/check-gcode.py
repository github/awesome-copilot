#!/usr/bin/env python3
"""Check a sliced G-code file before anyone prints it.

FILE is a G-code file, or a Bambu .gcode.3mf (add --plate N when it holds several
plates). Take every limit from the printer and filament maker or the user's verified
profile; none has a default.

Each check prints PASS, FAIL, or UNVERIFIED (the script cannot decide: check it by
hand, and report it with the file):

  file       the file has extruding moves
  home       X, Y, and Z are homed before every extruding move
  heat       every extruding move runs at a nozzle target inside --nozzle, after a
             wait (M109, M116) that no later shutdown, standby target, or tool change
             has undone
  bounds     every move, arcs included, resolves to a position inside the bed (or
             --travel) and 0 to --max-z
  temps      every nozzle target is 0 or inside --nozzle or --nozzle-standby; every
             bed target is 0 or inside --bed-temp
  commands   nothing that changes firmware settings or stops the machine, and every
             other command is one this script knows or one given with --allow
  extrusion  M82 or M83 states the extrusion mode, and net extrusion is positive
  parts      exactly --parts labeled objects have extruding moves in their own
             sections; without labels, that many islands of extrusion on the layers
             just above the first. Skirts, brims, purge lines, wipe and prime towers,
             and supports do not count

Standard library only. It reads the file and never sends anything to a printer.
Exit code 0 when every check passes, 1 when any fails, 3 when none fails but some
are unverified, and 2 on a usage or read error.
"""

import argparse
import collections
import math
import re
import sys
import zipfile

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
    "SAVE_CONFIG": "Klipper save config",
}
# Commands slicers write that change no saved setting or safety limit. The script
# follows the ones that move, home, heat, or label; the others it only lets through.
KNOWN = {
    "G0", "G1", "G4", "G10", "G11", "G17", "G21", "G28", "G29", "G80", "G90", "G91", "G92",
    "M17", "M18", "M73", "M75", "M76", "M77", "M82", "M83", "M84", "M104", "M105", "M106",
    "M107", "M109", "M114", "M115", "M116", "M117", "M118", "M140", "M190", "M201", "M203",
    "M204", "M205", "M220", "M221", "M300", "M400", "M420", "M486", "M572", "M900",
    "EXCLUDE_OBJECT_DEFINE", "EXCLUDE_OBJECT_START", "EXCLUDE_OBJECT_END",
    "SET_PRINT_STATS_INFO", "SET_PRESSURE_ADVANCE", "SET_VELOCITY_LIMIT", "TURN_OFF_HEATERS",
}
LIMITS = {"M201", "M203", "M204", "M205", "SET_VELOCITY_LIMIT"}
AUX_FEATURES = ("skirt", "brim", "wipe", "prime", "purge", "support", "custom")
NOZZLE_PARAMS = ("EXTRUDER", "HOTEND", "NOZZLE")
STYLE_NAMES = {
    "comment": "'; printing object' labels",
    "label id": "'unique label id' labels",
    "m486": "M486 labels",
    "klipper": "EXCLUDE_OBJECT labels",
    "mesh": "';MESH:' labels",
}
EPS = 1e-3
CODE = re.compile(r"([GMT])0*(\d+(?:\.\d+)?)", re.I)
WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
PARAM = re.compile(r"(\w+)=(\"[^\"]*\"|\S+)")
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


def parse_range(text):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*", text)
    if not m or float(m.group(1)) > float(m.group(2)):
        raise argparse.ArgumentTypeError("expected LOW-HIGH in C, such as 190-220")
    return float(m.group(1)), float(m.group(2))


def parse_bed(text):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)\s*", text)
    if not m:
        raise argparse.ArgumentTypeError("expected XxY in mm, such as 220x220")
    return float(m.group(1)), float(m.group(2))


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


def fmt(v):
    return ("%.2f" % (v + 0.0)).rstrip("0").rstrip(".")


def within(v, rng):
    return rng[0] - EPS <= v <= rng[1] + EPS


def is_layer_marker(comment):
    return comment in ("LAYER_CHANGE", "CHANGE_LAYER") or re.fullmatch(r"LAYER:-?\d+", comment) is not None


def arc_path(x0, y0, x1, y1, cx, cy, clockwise):
    """Points about 1 mm apart along an arc, and its extreme points in X and Y."""
    r = math.hypot(x0 - cx, y0 - cy)
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    sign = -1.0 if clockwise else 1.0
    sweep = (sign * (a1 - a0)) % (2 * math.pi)
    if sweep < 1e-9:
        sweep = 2 * math.pi  # start and end coincide: a full circle
    n = max(4, int(r * sweep))
    path = [(cx + r * math.cos(a0 + sign * sweep * i / n), cy + r * math.sin(a0 + sign * sweep * i / n))
            for i in range(n)] + [(x1, y1)]
    extremes = []
    for k in range(4):
        ang = k * math.pi / 2
        if (sign * (ang - a0)) % (2 * math.pi) <= sweep:
            extremes.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return path, extremes


def islands(segments, cell=1.0, min_size=5.0):
    """Connected groups of extrusion on one layer: rasterize each segment to cells of
    `cell` mm and join touching cells (8 neighbours). Returns the size of each group that
    is at least min_size mm across."""
    cells = set()
    for x0, y0, x1, y1 in segments:
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) / (cell / 2)) + 1)
        for i in range(n + 1):
            t = i / n
            cells.add((int((x0 + (x1 - x0) * t) // cell), int((y0 + (y1 - y0) * t) // cell)))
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
        size = max(max(xs) - min(xs), max(ys) - min(ys)) * cell + cell
        if size >= min_size:
            sizes.append(size)
    return sorted(sizes, reverse=True)


def read_gcode(path, plate):
    """Return a label for the file and its lines."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            plates = sorted((n for n in zf.namelist() if re.fullmatch(r"Metadata/plate_\d+\.gcode", n)),
                            key=lambda n: int(re.search(r"(\d+)\.gcode$", n).group(1)))
            if not plates:
                raise ValueError("a 3MF package with no Metadata/plate_<n>.gcode; slice it to .gcode.3mf first")
            if plate is None and len(plates) > 1:
                raise ValueError("%d plates (%s); choose one with --plate N" % (len(plates), ", ".join(plates)))
            name = plates[0] if plate is None else "Metadata/plate_%d.gcode" % plate
            if name not in plates:
                raise ValueError("no %s; the package holds %s" % (name, ", ".join(plates)))
            return "%s (%s)" % (path, name), zf.read(name).decode("utf-8", errors="replace").splitlines()
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] == b"GCDE":
        raise ValueError("binary G-code (.bgcode); export plain G-code (PrusaSlicer binary_gcode = 0) to check it")
    return path, data.decode("utf-8", errors="replace").splitlines()


def check(lines, a):
    noz, bed_rng, standby = a.nozzle, a.bed_temp, a.nozzle_standby
    xr, yr = a.travel if a.travel else ((0.0, a.bed[0]), (0.0, a.bed[1]))
    limit = {"X": xr, "Y": yr, "Z": (0.0, a.max_z)}
    allow = {n for group in a.allow for n in group}
    macros = {n for group in a.start_macro for n in group}

    # The flavor sits at the end of PrusaSlicer files, and layer markers decide what
    # counts as the purge line, so read both first.
    flavor, has_markers = None, False
    for raw in lines:
        s = raw.strip()
        if s.startswith(";"):
            c = s[1:].strip()
            m = re.match(r"(?:gcode_flavor = |FLAVOR:)(.+)$", c)
            if m and flavor is None:
                flavor = m.group(1).strip()
            has_markers = has_markers or is_layer_marker(c)
    low = (flavor or "").lower()
    e_rule = "klipper" if "klipper" in low else "marlin" if ("marlin" in low or "sprinter" in low) else None

    homed = dict.fromkeys("XYZ", False)       # True, False, or None (unknown after a macro)
    pos = dict.fromkeys("XYZ", None)          # physical position, None until known
    offset = dict.fromkeys("XYZ", 0.0)        # physical minus logical (G92), None when unknown
    abs_xyz, m83, marlin_rel = True, False, False
    e_pos = {"marlin": 0.0, "klipper": 0.0, "m8x": 0.0}
    e_mode_cmd, net_e, ambiguous_e = None, 0.0, []
    active = 0
    tools = {0: {"target": None, "ready": False, "why": "no nozzle wait (M109) before it"}}
    first_wait = None
    first_extrude, extruding_moves = None, 0
    home_events, prehome, home_fail, home_unknown = [], [], None, None
    heat_fail, heat_unverified = [], []
    unresolved, oob = [], []
    lo = dict.fromkeys("XYZ", float("inf"))
    hi = dict.fromkeys("XYZ", float("-inf"))
    z_print = float("-inf")
    temps = {"nozzle": set(), "bed": set()}
    bad_temps, forbidden = [], []
    unknown = collections.OrderedDict()
    limit_cmds = arcs = layer_markers = 0
    styles = collections.OrderedDict()
    m486_names, m486_last = {}, None
    feature, in_layers = None, not has_markers
    layers = collections.defaultdict(list)
    info = {}

    def section(style, name):
        st = styles.setdefault(style, {"current": None, "objects": collections.OrderedDict()})
        st["current"] = name
        if name is not None:
            st["objects"].setdefault(name, 0.0)

    def nozzle_ok(v):
        return v == 0 or within(v, noz) or (standby is not None and within(v, standby))

    def set_nozzle(t, v, wait, no, cmd):
        nonlocal first_wait
        temps["nozzle"].add(v)
        if not nozzle_ok(v):
            bad_temps.append((no, cmd, "nozzle %s C is outside %s-%s" % (fmt(v), fmt(noz[0]), fmt(noz[1]))))
        st = tools.setdefault(t, {"target": None, "ready": False, "why": ""})
        st["target"] = v
        if v == 0:
            st["ready"], st["why"] = False, "the nozzle was turned off (%s S0 at line %d)" % (cmd, no)
        elif not within(v, noz):
            st["ready"], st["why"] = False, "the nozzle target is %s C (%s at line %d), not a printing temperature" % (fmt(v), cmd, no)
        elif wait:
            st["ready"], st["why"] = True, ""
            first_wait = first_wait or (no, cmd, v)
        elif st["ready"] is False:
            st["why"] = "%s S%s at line %d sets the nozzle target without waiting for it" % (cmd, fmt(v), no)

    def wait_current(t, no, cmd):
        nonlocal first_wait
        st = tools.setdefault(t, {"target": None, "ready": False, "why": ""})
        if st["target"] is not None and within(st["target"], noz):
            st["ready"], st["why"] = True, ""
            first_wait = first_wait or (no, cmd, st["target"])

    def set_bed(v, no, cmd):
        temps["bed"].add(v)
        if v != 0 and not within(v, bed_rng):
            bad_temps.append((no, cmd, "bed %s C is outside %s-%s" % (fmt(v), fmt(bed_rng[0]), fmt(bed_rng[1]))))

    for no, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        if s.startswith(";"):
            c = s[1:].strip()
            if is_layer_marker(c):
                layer_markers += 1
                in_layers = True
            m = re.match(r"(?:TYPE|FEATURE):\s*(.+)$", c)
            if m:
                feature = m.group(1).strip().lower()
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
                    info[key] = m.group(1).strip()
            continue

        code = s.split(";", 1)[0].strip()
        code = re.sub(r"^N\d+\s*", "", code, flags=re.I)
        code = re.sub(r"\*\d+$", "", code).strip()
        if not code:
            continue
        m = CODE.match(code)
        if m:
            cmd = m.group(1).upper() + m.group(2)
            rest = code[m.end():]
            if "(" in rest or ")" in rest:
                unknown.setdefault("parenthesized syntax", [no, 0])[1] += 1
                continue
            words = {k: float(v) for k, v in WORD.findall(rest.upper())}
            params = {}
        else:
            cmd = code.split()[0].upper()
            rest = code[len(cmd):]
            words = {}
            params = {k.upper(): v.strip('"') for k, v in PARAM.findall(rest)}

        if cmd.startswith("T") and m:
            t = int(float(m.group(2)))
            if t != active:
                active = t
                st = tools.setdefault(t, {"target": None, "ready": None, "why": ""})
                st["ready"] = None
                st["why"] = (
                    "tool change to T%d at line %d: a new nozzle wait is needed "
                    "because the tool may have cooled to standby" % (t, no)
                )
            continue

        key = cmd
        if cmd == "G10" and set(words) - {"P", "S", "R"}:
            key = "G10 with offsets"
        if cmd == "G92" and not set(words) & set("XYZE"):
            key = "G92 with no axes"
        if key in FORBIDDEN:
            forbidden.append((no, key))
            continue
        allowed = key in KNOWN or key in allow or key in macros
        if not allowed:
            unknown.setdefault(key, [no, 0])[1] += 1
        if key in LIMITS:
            limit_cmds += 1

        if key in macros:
            for ax in "XYZ":
                homed[ax], pos[ax], offset[ax] = True, None, 0.0
            home_events.append((no, key))
            nozzle_seen = False
            for name, val in params.items():
                try:
                    v = float(val)
                except ValueError:
                    continue
                if "BED" in name:
                    set_bed(v, no, key)
                elif any(p in name for p in NOZZLE_PARAMS):
                    set_nozzle(active, v, True, no, "%s %s=" % (key, name))
                    nozzle_seen = True
            if not nozzle_seen:
                st = tools[active]
                st["ready"], st["why"] = None, "%s at line %d has no nozzle temperature parameter" % (key, no)
            continue

        if not m:  # extended (Klipper) commands and macros
            if key == "EXCLUDE_OBJECT_DEFINE" and "NAME" in params:
                styles.setdefault("klipper", {"current": None, "objects": collections.OrderedDict()})
                styles["klipper"]["objects"].setdefault(params["NAME"], 0.0)
            elif key == "EXCLUDE_OBJECT_START" and "NAME" in params:
                section("klipper", params["NAME"])
            elif key == "EXCLUDE_OBJECT_END":
                section("klipper", None)
            elif key == "TURN_OFF_HEATERS":
                for t in tools:
                    tools[t].update(target=0.0, ready=False, why="TURN_OFF_HEATERS at line %d" % no)
            elif key not in KNOWN:
                # A macro or another command whose moves and heating the script cannot see.
                pos.update(dict.fromkeys("XYZ"))
                if not allowed:
                    for ax in "XYZ":
                        if homed[ax] is False:
                            homed[ax] = None
                    home_events.append((no, key))
                    for st in tools.values():
                        st["ready"], st["why"] = None, "after %s at line %d, which this script cannot read" % (key, no)
            continue

        if cmd == "G90":
            abs_xyz, marlin_rel = True, False
        elif cmd == "G91":
            abs_xyz, marlin_rel = False, True
        elif cmd in ("M82", "M83"):
            m83 = marlin_rel = cmd == "M83"
            e_mode_cmd = cmd
        elif key == "G92":
            for ax in "XYZ":
                if ax in words:
                    offset[ax] = pos[ax] - words[ax] if pos[ax] is not None else None
            if "E" in words:
                e_pos = dict.fromkeys(e_pos, words["E"])
        elif cmd == "G28":
            axes = [ax for ax in "XYZ" if re.search(ax, rest.upper())] or list("XYZ")
            for ax in axes:
                homed[ax], pos[ax], offset[ax] = True, None, 0.0
            home_events.append((no, "G28"))
        elif cmd in ("M84", "M18"):
            letters = set(re.findall(r"[XYZE]", rest.upper()))
            if not letters and "S" in words:
                continue  # sets the idle timeout
            for ax in (letters & set("XYZ")) if letters else "XYZ":
                homed[ax], pos[ax] = False, None
        elif cmd in ("M104", "M109"):
            t = int(words["T"]) if "T" in words else active
            v = words.get("S", words.get("R"))
            if v is None:
                if cmd == "M109":
                    wait_current(t, no, cmd)
            else:
                set_nozzle(t, v, cmd == "M109", no, cmd)
        elif cmd == "M116":
            for t in list(tools):
                wait_current(t, no, cmd)
        elif cmd == "G10" and key == "G10" and "P" in words:
            t = int(words["P"])
            if "S" in words:
                set_nozzle(t, words["S"], False, no, "G10")
            if "R" in words:
                temps["nozzle"].add(words["R"])
                if not nozzle_ok(words["R"]):
                    bad_temps.append((no, "G10", "standby %s C is outside the allowed ranges" % fmt(words["R"])))
        elif cmd in ("M140", "M190"):
            v = words.get("S", words.get("R"))
            if v is not None:
                set_bed(v, no, cmd)
        elif cmd == "M486":
            mm = re.match(r'\s*S\s*(-?\d+)(?:\s+A\s*"?([^"]*)"?)?', rest, re.I)
            if mm:
                sid = int(mm.group(1))
                section("m486", None if sid < 0 else sid)
                if sid >= 0:
                    m486_last = sid
                    if mm.group(2):
                        m486_names[sid] = mm.group(2).strip()
            else:
                mm = re.match(r'\s*A\s*"?([^"]*)"?', rest, re.I)
                if mm and m486_last is not None:
                    m486_names[m486_last] = mm.group(1).strip()
        elif cmd in ("G0", "G1", "G2", "G3"):
            x0, y0 = pos["X"], pos["Y"]
            reasons = []
            for ax in "XYZ":
                if ax not in words:
                    continue
                if homed[ax] is False:
                    if not prehome or prehome[-1] != no:
                        prehome.append(no)
                    reasons.append("%s is not homed" % ax)
                elif homed[ax] is None:
                    reasons.append("%s may not be homed" % ax)
                if abs_xyz:
                    pos[ax] = words[ax] + offset[ax] if offset[ax] is not None else None
                    if offset[ax] is None:
                        reasons.append("G92 set %s at an unknown position" % ax)
                elif pos[ax] is not None:
                    pos[ax] += words[ax]
                else:
                    reasons.append("relative %s move from an unknown position" % ax)
                if pos[ax] is not None:
                    lo[ax], hi[ax] = min(lo[ax], pos[ax]), max(hi[ax], pos[ax])
                    if not within(pos[ax], limit[ax]):
                        oob.append((no, "%s%s outside %s to %s" % (ax, fmt(pos[ax]), fmt(limit[ax][0]), fmt(limit[ax][1]))))
            path = None
            if cmd in ("G2", "G3"):
                arcs += 1
                ends = (x0, y0, pos["X"], pos["Y"])
                if ("I" in words or "J" in words) and None not in ends:
                    path, extremes = arc_path(x0, y0, pos["X"], pos["Y"],
                                              x0 + words.get("I", 0.0), y0 + words.get("J", 0.0), cmd == "G2")
                    for px, py in extremes:
                        for ax, v in (("X", px), ("Y", py)):
                            lo[ax], hi[ax] = min(lo[ax], v), max(hi[ax], v)
                            if not within(v, limit[ax]):
                                oob.append((no, "arc reaches %s%s, outside %s to %s"
                                            % (ax, fmt(v), fmt(limit[ax][0]), fmt(limit[ax][1]))))
                                break
                else:
                    reasons.append("arc without I and J, or from an unknown position")
            if reasons:
                unresolved.append((no, "; ".join(reasons)))
            if pos["Z"] is not None:
                hi["Z"] = max(hi["Z"], pos["Z"])

            if "E" not in words:
                continue
            w = words["E"]
            rel = {"marlin": marlin_rel, "klipper": (not abs_xyz) or m83, "m8x": m83}
            deltas = {}
            for r in rel:
                deltas[r] = w if rel[r] else w - e_pos[r]
                e_pos[r] = e_pos[r] + w if rel[r] else w
            if e_rule is None and max(deltas.values()) - min(deltas.values()) > EPS:
                ambiguous_e.append(no)
            delta = deltas[e_rule or "marlin"]
            net_e += delta
            if delta <= EPS:
                continue

            extruding_moves += 1
            if first_extrude is None:
                first_extrude = no
            missing = [ax for ax in "XYZ" if homed[ax] is False]
            if missing and home_fail is None:
                home_fail = (no, missing)
            elif not missing and any(homed[ax] is None for ax in "XYZ") and home_unknown is None:
                home_unknown = no
            st = tools.get(active)
            if st["ready"] is True:
                pass
            elif st["ready"] is None:
                heat_unverified.append((no, st["why"]))
            else:
                heat_fail.append((no, st["why"] or "no nozzle wait (M109) before it"))

            if not in_layers or (feature and any(f in feature for f in AUX_FEATURES)):
                continue
            z = pos["Z"]
            if z is not None:
                z_print = max(z_print, z)
                if path:
                    pts = [(x0, y0)] + path
                    layers[round(z, 3)].extend((p[0], p[1], q[0], q[1]) for p, q in zip(pts, pts[1:]))
                elif None not in (x0, y0, pos["X"], pos["Y"]):
                    layers[round(z, 3)].append((x0, y0, pos["X"], pos["Y"]))
            has_xy_path = (
                None not in (x0, y0, pos["X"], pos["Y"])
                and (path is not None or math.hypot(pos["X"] - x0, pos["Y"] - y0) > EPS)
            )
            for st in styles.values():
                if st["current"] is not None and has_xy_path:
                    st["objects"][st["current"]] += delta

    results = []

    def add(name, status, text):
        results.append((name, status, text))

    if first_extrude is None:
        for name in ("file", "home", "heat"):
            add(name, "FAIL", "no extruding moves: an empty or failed slice")
    else:
        add("file", "PASS", "%d lines, %d extruding moves" % (len(lines), extruding_moves))
        before = [(n, name) for n, name in home_events if n < first_extrude]
        by = ", ".join("%s at line %d" % (name, n) for n, name in before) or "nothing"
        early = [n for n in prehome if n < first_extrude]
        if home_fail:
            add("home", "FAIL", "%s not homed at the extruding move on line %d (homed by %s)"
                % (", ".join(home_fail[1]), home_fail[0], by))
        elif home_unknown:
            macro = [name for n, name in home_events if n < home_unknown and name != "G28"]
            add("home", "UNVERIFIED", "homing before line %d depends on %s; read its definition on the printer, "
                "then pass --start-macro %s" % (home_unknown, ", ".join(macro) or "a macro", macro[0] if macro else "NAME"))
        elif early:
            add("home", "UNVERIFIED", "%d move%s before homing (first at line %d); allowed only when the printer "
                "maker's start sequence makes them" % (len(early), "" if len(early) == 1 else "s", early[0]))
        else:
            add("home", "PASS", "X, Y, and Z homed (%s) before the first extrusion at line %d" % (by, first_extrude))

        if heat_fail:
            add("heat", "FAIL", "%d extruding move%s without a ready nozzle; first at line %d: %s"
                % (len(heat_fail), "" if len(heat_fail) == 1 else "s", heat_fail[0][0], heat_fail[0][1]))
        elif heat_unverified:
            add("heat", "UNVERIFIED", "%d extruding move%s the script cannot check; first at line %d: %s"
                % (len(heat_unverified), "" if len(heat_unverified) == 1 else "s", heat_unverified[0][0],
                   heat_unverified[0][1]))
        else:
            add("heat", "PASS", "every extruding move follows a nozzle wait at %s-%s C (first: %s at line %d, %s C)"
                % (fmt(noz[0]), fmt(noz[1]), first_wait[1], first_wait[0], fmt(first_wait[2])))

    lim = "X %s to %s, Y %s to %s, Z 0 to %s" % (fmt(xr[0]), fmt(xr[1]), fmt(yr[0]), fmt(yr[1]), fmt(a.max_z))
    tail = "; %d more move%s the script cannot place (first at line %d: %s)" % (
        len(unresolved), "" if len(unresolved) == 1 else "s", unresolved[0][0], unresolved[0][1]) if unresolved else ""
    if oob:
        add("bounds", "FAIL", "%d move%s outside %s: %s%s" % (len(oob), "" if len(oob) == 1 else "s", lim,
                                                         "; ".join("line %d %s" % o for o in oob[:3]), tail))
    elif unresolved:
        add("bounds", "UNVERIFIED", "%d move%s the script cannot place (first at line %d: %s); the rest stay inside %s"
            % (len(unresolved), "" if len(unresolved) == 1 else "s", unresolved[0][0], unresolved[0][1], lim))
    else:
        seen = ", ".join("%s %s to %s" % (ax, fmt(lo[ax]), fmt(hi[ax])) for ax in "XYZ" if lo[ax] <= hi[ax])
        add("bounds", "PASS", "%s, inside %s" % (seen or "no moves", lim))

    if bad_temps:
        add("temps", "FAIL", "; ".join("line %d %s: %s" % t for t in bad_temps[:4]))
    else:
        ranges = "%s-%s" % (fmt(noz[0]), fmt(noz[1]))
        if standby:
            ranges += ", standby %s-%s" % (fmt(standby[0]), fmt(standby[1]))
        add("temps", "PASS", "nozzle %s (%s); bed %s (%s-%s)" % (
            ", ".join(fmt(v) for v in sorted(temps["nozzle"])) or "none", ranges,
            ", ".join(fmt(v) for v in sorted(temps["bed"])) or "none", fmt(bed_rng[0]), fmt(bed_rng[1])))

    if forbidden or unknown:
        parts = []
        if forbidden:
            parts.append("; ".join("line %d %s (%s)" % (n, c, FORBIDDEN[c]) for n, c in forbidden[:4]))
        if unknown:
            plain = [k for k in unknown if " " not in k]
            parts.append("not known to this script: %s. Check each against the printer's documentation and its "
                         "maker's profile, then pass --allow %s (--start-macro for a start macro)"
                         % (", ".join("%s (line %d, %dx)" % (k, v[0], v[1]) for k, v in list(unknown.items())[:8]),
                            ",".join(plain) or "the command"))
        add("commands", "FAIL", "; ".join(parts))
    else:
        add("commands", "PASS", "no firmware-changing or stop commands; every command is known or allowed")

    if e_mode_cmd is None:
        add("extrusion", "FAIL", "extrusion mode not stated (no M82 or M83)")
    elif net_e <= 0:
        add("extrusion", "FAIL", "%s set, but net extrusion is %s mm" % (e_mode_cmd, fmt(net_e)))
    elif ambiguous_e:
        add("extrusion", "UNVERIFIED", "%d E move%s read differently by Marlin, Klipper, and other firmware "
            "(first at line %d); the file names flavor %s" % (len(ambiguous_e), "" if len(ambiguous_e) == 1 else "s",
                                                             ambiguous_e[0], flavor or "none"))
    else:
        add("extrusion", "PASS", "%s (%s); net extrusion %s mm" % (
            e_mode_cmd, "absolute" if e_mode_cmd == "M82" else "relative", fmt(net_e)))

    labeled = [(style, st) for style, st in styles.items() if st["objects"]]
    zs = sorted(layers)
    if labeled:
        ok, texts = True, []
        for style, st in labeled:
            def show(k):
                return m486_names.get(k, "object %d" % k) if style == "m486" else k
            printed = ["%s (%s mm)" % (show(k), fmt(v)) for k, v in st["objects"].items() if v > EPS]
            empty = [str(show(k)) for k, v in st["objects"].items() if v <= EPS]
            ok = ok and len(printed) == a.parts and not empty
            texts.append("%s: %d with extrusion, %s%s" % (
                STYLE_NAMES[style], len(printed), ", ".join(printed) or "none",
                "; declared with no extrusion: " + ", ".join(empty) if empty else ""))
        add("parts", "PASS" if ok else "FAIL", "%s (need %d)" % ("; ".join(texts), a.parts))
    else:
        counts = [len(islands(layers[z])) for z in zs[1:11]]
        found = 0
        if counts:
            tally = collections.Counter(counts)
            found = max(c for c, n in tally.items() if n == max(tally.values()))
        text = "no object labels; %d island%s of extrusion at least 5 mm across (most common count on layers " \
               "2 to %d: %s) (need %d)" % (found, "" if found == 1 else "s", len(counts) + 1,
                                           " ".join(str(c) for c in counts) or "none", a.parts)
        if found == a.parts:
            add("parts", "PASS", text)
        elif found < a.parts:
            add("parts", "UNVERIFIED", text + "; small parts or sub-cell gaps can hide islands: turn on object labels")
        else:
            add("parts", "UNVERIFIED", text + "; a part can print as several islands: turn on object labels")

    notes = [
        "layers %d (%s), print height %s mm, highest move %s mm" % (
            layer_markers or len(zs), "layer markers" if layer_markers else "Z levels with extrusion",
            fmt(z_print) if z_print != float("-inf") else "n/a", fmt(hi["Z"]) if hi["Z"] != float("-inf") else "n/a"),
        "slicer %s; flavor %s; time %s; filament %s" % (
            info.get("slicer", "not stated"), flavor or "not stated",
            info.get("time", "not stated"), info.get("filament", "not stated")),
        "profiles %s" % (", ".join("%s %s" % (k.replace("_", " "), info[k])
                                   for k in ("printer_profile", "print_profile", "filament_profile") if k in info)
                         or "not named in the file"),
        "arcs (G2/G3) %d; machine limit commands (M201-M205, SET_VELOCITY_LIMIT) %d" % (arcs, limit_cmds),
    ]
    return results, notes


def main(argv):
    ap = argparse.ArgumentParser(prog="check-gcode.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="G-code file, or a .gcode.3mf")
    ap.add_argument("--bed", type=parse_bed, required=True, help="bed size in mm, XxY, such as 220x220")
    ap.add_argument("--max-z", type=float, required=True, help="build height in mm")
    ap.add_argument("--nozzle", type=parse_range, required=True, help="nozzle printing range in C, such as 190-220")
    ap.add_argument("--bed-temp", type=parse_range, required=True, help="bed range in C, such as 50-70")
    ap.add_argument("--parts", type=int, required=True, help="number of parts the file should print")
    ap.add_argument("--travel", type=parse_travel, help="the printer's stated XY travel when it is wider than "
                    "the bed, written --travel=X0:X1,Y0:Y1 (such as --travel=-2:222,-3:222)")
    ap.add_argument("--nozzle-standby", type=parse_range, help="lower nozzle targets the maker's profile uses "
                    "while nothing extrudes, such as a probing temperature, 150-175")
    ap.add_argument("--allow", type=parse_names, action="append", default=[], metavar="CMD[,CMD]",
                    help="commands checked against the printer's documentation and its maker's profile, "
                    "such as M862.3,M555 or G2,G3")
    ap.add_argument("--start-macro", type=parse_names, action="append", default=[], metavar="NAME",
                    help="a start macro whose definition was read on the printer: it homes X, Y, and Z and "
                    "waits for the nozzle at its nozzle temperature parameter, such as START_PRINT")
    ap.add_argument("--plate", type=int, help="plate number in a .gcode.3mf")
    a = ap.parse_args(argv)

    try:
        label, lines = read_gcode(a.file, a.plate)
    except (OSError, ValueError, zipfile.BadZipFile) as err:
        print("check-gcode: cannot check %s: %s" % (a.file, err))
        return 2

    results, notes = check(lines, a)
    print("check-gcode: %s" % label)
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
    sys.exit(main(sys.argv[1:]))
