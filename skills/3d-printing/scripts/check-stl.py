#!/usr/bin/env python3
"""Check STL meshes before slicing.

Reads binary and ASCII STL. STL has no units; sizes are in file units, which slicers
read as millimeters. ASCII STL must be laid out as PrusaSlicer and Cura both read it:
solid, then for each facet "facet normal" and three numbers, "outer loop", three
"vertex" lines of three decimal numbers each, "endloop", and "endfacet", then
endsolid. Each record takes a line of its own, its keyword in lowercase; blank lines,
indents, and more than one solid pass, and lines end in LF or CRLF. PrusaSlicer
counts facets by counting lines, so two records on a line, or lines that end in CR
alone, would lose facets without a warning. It also counts lines of four or more
spaces or tabs, indented solid or endsolid lines, and each further 99 characters of a
long line; six or more of those make it refuse the file with an error, which the
script does not predict. PrusaSlicer tells binary STL from ASCII by bytes 85 to 212
alone: binary if any is above 127, ASCII if none is. So a character that is not ASCII
there is a read error in an ASCII file, and so is a binary file with no byte above 127
there (zero normals and round coordinates give that). For each file it reports the
facet count, size, volume, and these checks, each PASS or FAIL:

  closed     every directed edge has its opposite (no holes, consistent winding)
  manifold   no edge is shared by more than two facets
  outward    every shell faces out of the material: an outer surface has a positive
             signed volume, and the surface of an enclosed cavity (a shell inside one
             other shell) a negative one; a part held inside a cavity is positive again
  shells     the number of separate shells, cavities included, is --shells (default
             1: one part per file)
  facets     no facet has zero area: two of its corners the same point, or all three
             on one line. A corner closer to the line through the other two than
             0.00001 file units, or a millionth of the facet's largest coordinate
             when that is more, counts as on it, so that rounding in the file does
             not hide such a facet
  fits       the size fits inside --max-size, when given
  size       the size matches --size within --tol, when given

With two or more files it also prints the gap between their bounding boxes.

Limits: a file may be at most --max-mb MiB (256 by default) and hold at most
--max-facets facets (1000000 by default; each takes up to about 2 KB of memory once
loaded). Both are checked before the facets are loaded: a binary file by its size
and its stated facet count, an ASCII file as it is read. A file over
either limit, an ASCII line longer than 1 MiB, an ASCII facet spread over more than
1 MiB of lines, an ASCII record out of place, or a coordinate that is not a finite
number is a read error. So is an ASCII coordinate beyond about 3.4e38, the largest a
binary STL's 32-bit numbers hold, which a slicer reads as infinity.

Standard library only. Exit code 0 when every file passes, 1 when any check fails,
and 2 on a usage or read error.
"""

import argparse
import collections
import itertools
import io
import math
import os
import re
import stat
import struct
import sys
import traceback

WINDING_BUDGET = 10000000  # box tests and facet evaluations for the shell nesting test
MAX_MB = 256               # default file size budget, MiB
MAX_FACETS = 1000000       # default facet budget; up to about 2 KB of memory each once loaded
MAX_LINE = 1 << 20         # longest ASCII line, bytes
CHUNK = 50 * 8192          # bytes read at a time
FACET = struct.Struct("<12fH")
FIRST_WORD = re.compile(r"\S+")
BLANK = re.compile(r"\s*")
NONBLANK = re.compile(r"\S[^\n]*")             # a line, from its first character that is not a space
LONE_CR = re.compile(r"\r[^\S\r\n]*\S")        # a CR that ends a line on its own
# ASCII STL records, each on a line of its own: blank lines may come between them, and
# spaces (or a CR) before and after each. A vertex holds three decimal numbers; a normal,
# which slicers recompute, may also read nan or inf.
_EOL = r"[^\S\n]*\n"
_GAP = r"\s*"  # after a record's LF, any whitespace is blank lines and then an indent
_DEC = r"([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)"
_NRM = r"(?:[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|(?i:[-+]?(?:nan|inf(?:inity)?)))"
_VERTEX = "vertex" + (r"[^\S\n]+" + _DEC) * 3 + _EOL + _GAP
FACET_TEXT = re.compile("facet normal" + (r"[^\S\n]+" + _NRM) * 3 + _EOL + _GAP + "outer loop" + _EOL + _GAP
                        + _VERTEX * 3 + "endloop" + _EOL + _GAP + "endfacet" + _EOL)
# PrusaSlicer and Cura both take the rest of a solid or endsolid line as its name.
SOLID_LINE = re.compile(r"solid[^\n]*\n")
ENDSOLID_LINE = re.compile(r"endsolid[^\n]*\n")
RECORD = {  # each record as one stripped line, for explaining what went wrong
    "solid": re.compile(r"solid.*"), "endsolid": re.compile(r"endsolid.*"),
    "facet": re.compile(r"facet normal" + (r"\s+" + _NRM) * 3), "outer": re.compile(r"outer loop"),
    "vertex": re.compile(r"vertex" + (r"\s+" + _DEC) * 3), "endloop": re.compile(r"endloop"),
    "endfacet": re.compile(r"endfacet"),
}
EXPECTED = {"solid": "'solid'", "endsolid": "'endsolid'", "facet": "'facet normal' and three numbers",
            "outer": "'outer loop'", "vertex": "'vertex' and three numbers", "endloop": "'endloop'",
            "endfacet": "'endfacet'"}
OVER_MB = "the file is over the %d MiB size budget; raise --max-mb if the file is genuine"
NOT_STL = "not a binary STL (size does not match its facet count) and not ASCII STL"
NOT_FINITE = ("facet %d has a coordinate that is not a finite number (NaN, infinity, or beyond the 3.4e38 "
              "an STL's 32-bit numbers hold)")
FLOAT32_MAX = 3.4028234663852886e38
PRUSA_BINARY = ("byte %d is above 127 (not ASCII), and PrusaSlicer reads any STL with such a byte among bytes "
                "85 to 212 as binary STL, so it would misread this ASCII file; save it with ASCII characters only")
PRUSA_ASCII = ("bytes 85 to 212 hold no byte above 127, and PrusaSlicer reads such a file as ASCII STL, so it "
               "would not load this binary STL; export it again with facet normals")
CR_ONLY = ("its lines end in a carriage return alone (CR, as on old Macs): PrusaSlicer and Cura split "
           "lines only at LF, so they would read it wrongly or not at all; save it with LF or CRLF line ends")


def read_stl(path, max_bytes=MAX_MB << 20, max_facets=MAX_FACETS):
    """Return the STL kind and its facets, each three (x, y, z) vertices. The size and
    facet budgets are checked before the facets are loaded; going over either raises
    ValueError."""
    over_mb = OVER_MB % (max_bytes >> 20)
    with open(path, "rb") as fh:
        st = os.fstat(fh.fileno())
        if stat.S_ISREG(st.st_mode):
            size = st.st_size
            if size > max_bytes:
                raise ValueError(over_mb)
        else:  # a pipe or device states no size: read it, within the budget
            data = fh.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(over_mb)
            fh, size = io.BytesIO(data), len(data)
        head = fh.read(84)
        if len(head) == 84:
            count = struct.unpack_from("<I", head, 80)[0]
            if size == 84 + 50 * count:
                if count > max_facets:
                    raise ValueError("the binary STL states %d facets, over the %d facet budget; raise "
                                     "--max-facets if the mesh is genuine" % (count, max_facets))
                return "binary", read_binary(fh, count)
        return "ascii", read_ascii(fh, head, max_bytes, max_facets)


def read_binary(fh, count):
    tris = []
    while len(tris) < count:
        want = min(CHUNK, 50 * (count - len(tris)))
        chunk = fh.read(want)
        if len(chunk) != want:
            raise ValueError("the file ended before its last facet (it changed while being read)")
        # PrusaSlicer (admesh) tells binary from ASCII by bytes 85 to 212 alone: with none
        # above 127 it reads the file as text. Zero normals and round coordinates do that.
        if not tris and len(chunk) >= 128 and max(chunk[:128]) <= 127:
            raise ValueError(PRUSA_ASCII)
        for v in FACET.iter_unpack(chunk):
            # Nine float32 values cannot overflow a float64 sum, so the sum is finite
            # exactly when every coordinate is.
            if not math.isfinite(sum(v[3:12])):
                raise ValueError(NOT_FINITE % (len(tris) + 1))
            tris.append((v[3:6], v[6:9], v[9:12]))
    return tris


def ascii_blocks(fh, head, max_bytes):
    """Yield (block, last): the text of the stream, head (already read) first, in blocks
    of whole lines, holding at most one chunk and one line at a time. ASCII decoding maps
    byte for byte, so chunks can be decoded on their own."""
    total, buf = len(head), head.decode("ascii", errors="replace")
    # The first chunk starts at byte 85. A file that does not start with solid is no ASCII
    # STL at all, which read_ascii reports instead.
    lead = head.lstrip()
    window = len(head) == 84 and (not lead or lead[:5].lower() == b"solid")
    while True:
        chunk = fh.read(CHUNK)
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(OVER_MB % (max_bytes >> 20))
        text = buf + chunk.decode("ascii", errors="replace")
        if "\0" in text:
            raise ValueError(NOT_STL)  # a binary STL whose size does not match, or no STL at all
        if window:
            # PrusaSlicer (admesh) tells binary from ASCII by bytes 85 to 212 alone.
            odd = next((i for i, b in enumerate(chunk[:128]) if b > 127), None)
            if odd is not None:
                raise ValueError(PRUSA_BINARY % (85 + odd))
            window = False
        if LONE_CR.search(text):
            raise ValueError(CR_ONLY)
        cut = text.rfind("\n") + 1 if chunk else len(text)
        block, buf = text[:cut], text[cut:]
        # Only the first line of a block holds text carried over from earlier chunks;
        # every later line lies inside this chunk, which is shorter than MAX_LINE.
        first = block.find("\n")
        if len(buf) > MAX_LINE or (first if first >= 0 else len(block)) > MAX_LINE:
            raise ValueError("a line is longer than 1 MiB, so this is not ASCII STL")
        yield block, not chunk
        if not chunk:
            return


def diagnose(text, pos, inside, done, line):
    """Say why the text at pos, which starts on the given line, is not the next ASCII STL
    record, or return None when the records there are right but the text ends first."""
    expect = ["facet", "outer", "vertex", "vertex", "vertex", "endloop", "endfacet"] if inside else ["solid"]
    for step, m in zip(range(len(expect)), NONBLANK.finditer(text, pos)):  # blank lines skipped
        line += text.count("\n", pos, m.start())
        pos, found, want = m.start(), m.group().strip(), expect[step]
        if RECORD[want].fullmatch(found):
            continue
        where = "line %d (facet %d)" % (line, done + 1) if inside else "line %d" % line
        if inside and step == 0 and RECORD["endsolid"].fullmatch(found.lower()):
            want = "endsolid"
        shown_ = found if len(found) <= 60 else found[:57] + "..."
        if RECORD[want].fullmatch(found.lower()):
            return "%s: '%s' must be in lowercase, as PrusaSlicer reads it" % (where, shown_)
        keyword = {"vertex": "vertex", "facet": "facet normal"}.get(want)
        if keyword and found.lower().startswith(keyword):
            numbers = found.split()[len(keyword.split()):]
            if len(numbers) != 3:
                return "%s: an ASCII STL %s, found '%s'" % (
                    where, "vertex must have three coordinates" if want == "vertex"
                    else "facet normal must have three numbers", shown_)
            if want == "vertex":
                try:
                    if not all(abs(float(n)) <= FLOAT32_MAX for n in numbers):
                        return NOT_FINITE % (done + 1)
                except ValueError:
                    pass
                return "%s: '%s' does not give three decimal numbers" % (where, shown_)
        return "%s: expected %s, found '%s'" % (
            where, EXPECTED[want] + (" or 'endsolid'" if inside and step == 0 else ""), shown_)
    return None


def read_ascii(fh, head, max_bytes, max_facets):
    """Read ASCII STL as PrusaSlicer and Cura both can: each record on a line of its own,
    in order, its keyword in lowercase, every facet inside a solid that endsolid closes."""
    tris, solids, inside, started = [], 0, False, False
    carry, line0 = "", 1  # text left from the last block, and the line it starts on
    for block, last in ascii_blocks(fh, head, max_bytes):
        if not started:
            first = FIRST_WORD.search(block)
            if first is None:
                line0 += block.count("\n")
                continue
            if not first.group().lower().startswith("solid"):
                raise ValueError(NOT_STL)
            started = True
        text = carry + block
        if last and not text.endswith("\n"):
            text += "\n"
        pos, end = 0, len(text)
        while True:
            pos = BLANK.match(text, pos).end()
            if pos >= end:
                carry = ""
                break
            if inside:
                m = FACET_TEXT.match(text, pos)
                if m:
                    if len(tris) >= max_facets:
                        raise ValueError("the ASCII STL holds more than %d facets, over the facet budget; raise "
                                         "--max-facets if the mesh is genuine" % max_facets)
                    v = [float(x) for x in m.groups()]
                    # A slicer reads STL coordinates as 32-bit numbers, which end at FLOAT32_MAX.
                    if not all(abs(x) <= FLOAT32_MAX for x in v):
                        raise ValueError(NOT_FINITE % (len(tris) + 1))
                    v = struct.unpack("<9f", struct.pack("<9f", *v))
                    tris.append(((v[0], v[1], v[2]), (v[3], v[4], v[5]), (v[6], v[7], v[8])))
                    pos = m.end()
                    continue
                m = ENDSOLID_LINE.match(text, pos)
                if m:
                    inside, pos = False, m.end()
                    continue
            else:
                m = SOLID_LINE.match(text, pos)
                if m:
                    solids += 1
                    if solids > max_facets:
                        raise ValueError("the ASCII STL holds more than %d solids; raise --max-facets if the "
                                         "mesh is genuine" % max_facets)
                    inside, pos = True, m.end()
                    continue
            # Nothing fits here: a facet the end of this block cuts off, or an error.
            line = line0 + text.count("\n", 0, pos)
            why = diagnose(text, pos, inside, len(tris), line)
            if why is None and not last and inside and end - pos <= MAX_LINE:
                carry = text[pos:]
                break
            if why is None:
                why = ("the ASCII STL ends inside facet %d" % (len(tris) + 1) if last else
                       "line %d (facet %d): the facet runs on for more than 1 MiB" % (line, len(tris) + 1))
            raise ValueError(why)
        line0 += text.count("\n", 0, end - len(carry))
    if not started:
        raise ValueError(NOT_STL)
    if inside:
        raise ValueError("the ASCII STL ends without endsolid, after facet %d" % len(tris))
    return tris


def key(p):
    return (round(p[0], 5), round(p[1], 5), round(p[2], 5))


def zero_area(a, b, c):
    """Whether facet abc has no area: some corner lies within the tolerance of the line
    through the other two. Measured on edges scaled to at most 1, so that squaring them
    cannot overflow; the coordinates are at most FLOAT32_MAX, so the edges are finite."""
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    s = max(abs(x) for x in u + v)
    if s == 0.0:
        return True
    u = (u[0] / s, u[1] / s, u[2] / s)
    v = (v[0] / s, v[1] / s, v[2] / s)
    w = (v[0] - u[0], v[1] - u[1], v[2] - u[2])
    nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
    longest = max(u[0] * u[0] + u[1] * u[1] + u[2] * u[2], v[0] * v[0] + v[1] * v[1] + v[2] * v[2],
                  w[0] * w[0] + w[1] * w[1] + w[2] * w[2])
    # The smallest height of the facet is twice its area over its longest edge.
    tol = max(1e-5, 1e-6 * max(abs(x) for x in a + b + c)) / s
    return nx * nx + ny * ny + nz * nz <= tol * tol * longest


def analyse(tris):
    directed = collections.Counter()
    first_facet = {}                 # undirected edge -> first facet that uses it
    undirected = collections.Counter()
    parent = list(range(len(tris)))  # union-find over facets that share an edge

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    vol6 = []
    degenerate = 0
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for n, (a, b, c) in enumerate(tris):
        ka, kb, kc = key(a), key(b), key(c)
        if ka == kb or kb == kc or ka == kc or zero_area(a, b, c):
            degenerate += 1
        for u, w in ((ka, kb), (kb, kc), (kc, ka)):
            directed[(u, w)] += 1
            edge = (u, w) if u < w else (w, u)
            undirected[edge] += 1
            if edge in first_facet:
                parent[root(n)] = root(first_facet[edge])
            else:
                first_facet[edge] = n
        vol6.append(a[0] * (b[1] * c[2] - b[2] * c[1])
                    - a[1] * (b[0] * c[2] - b[2] * c[0])
                    + a[2] * (b[0] * c[1] - b[1] * c[0]))
        for p in (a, b, c):
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    shells = collections.OrderedDict()
    for n, v in enumerate(vol6):
        sh = shells.setdefault(root(n), {"volume": 0.0, "facets": []})
        sh["volume"] += v / 6.0
        sh["facets"].append(n)
    unpaired = sum(max(0, n - directed.get((w, u), 0)) for (u, w), n in directed.items())
    nonmanifold = sum(1 for n in undirected.values() if n > 2)
    return {
        "facets": len(tris), "unpaired": unpaired, "nonmanifold": nonmanifold,
        "volume": sum(vol6) / 6.0, "shells": list(shells.values()), "degenerate": degenerate,
        "lo": lo, "hi": hi,
    }


def solid_angle(p, a, b, c):
    """Signed solid angle of triangle abc seen from point p (Van Oosterom and Strackee)."""
    ax, ay, az = a[0] - p[0], a[1] - p[1], a[2] - p[2]
    bx, by, bz = b[0] - p[0], b[1] - p[1], b[2] - p[2]
    cx, cy, cz = c[0] - p[0], c[1] - p[1], c[2] - p[2]
    det = ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    if abs(det) < 1e-12:  # p in the facet's plane, or a degenerate facet
        return 0.0
    la = math.sqrt(ax * ax + ay * ay + az * az)
    lb = math.sqrt(bx * bx + by * by + bz * bz)
    lc = math.sqrt(cx * cx + cy * cy + cz * cz)
    den = (la * lb * lc + (ax * bx + ay * by + az * bz) * lc
           + (ax * cx + ay * cy + az * cz) * lb + (bx * cx + by * cy + bz * cz) * la)
    return 2.0 * math.atan2(det, den)


def nesting(tris, shells):
    """For each shell, how many other shells enclose it, by the generalized winding
    number of a point on its largest facet. Each point is tested only against the
    bounding boxes that can hold it, found through a grid, so shells far apart cost
    little. None when the work budget runs out."""
    boxes, points = [], []
    for sh in shells:
        lo, hi = [float("inf")] * 3, [float("-inf")] * 3
        best, point = -1.0, tris[sh["facets"][0]][0]
        for f in sh["facets"]:
            a, b, c = tris[f]
            for p in (a, b, c):
                for i in range(3):
                    lo[i], hi[i] = min(lo[i], p[i]), max(hi[i], p[i])
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - a[i] for i in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            area = n[0] * n[0] + n[1] * n[1] + n[2] * n[2]  # squared: * overflows to inf where ** raises
            if area > best:
                best, point = area, tuple(a[i] / 3.0 + b[i] / 3.0 + c[i] / 3.0 for i in range(3))
        boxes.append((lo, hi))
        points.append(point)
    # Grid cells as large as the 90th-percentile box: at least nine boxes in ten
    # then span at most two cells on each axis and are filed in at most eight cells.
    # A larger box is tested against every point instead of being filed.
    sizes = sorted(max(hi[k] - lo[k] for k in range(3)) for lo, hi in boxes)
    cell = sizes[len(sizes) * 9 // 10] or sizes[-1] or 1.0
    # No smaller than 2**-40 of the largest coordinate, so that a cell index stays a finite
    # number and a box spans a countable number of cells, however tiny most boxes are.
    cell = max(cell, max(max(abs(x) for x in lo + hi) for lo, hi in boxes) * 2.0 ** -40)
    grid, big, work = {}, [], 0

    def cell_of(v):
        return int(math.floor(v / cell))

    for j, (lo, hi) in enumerate(boxes):
        span = [range(cell_of(lo[k]), cell_of(hi[k]) + 1) for k in range(3)]
        if len(span[0]) * len(span[1]) * len(span[2]) > 8:
            big.append(j)
            continue
        for c in itertools.product(*span):
            grid.setdefault(c, []).append(j)
    depths = []
    for i, p in enumerate(points):
        depth = 0
        candidates = big + grid.get(tuple(cell_of(p[k]) for k in range(3)), [])
        work += 1 + len(candidates)
        if work > WINDING_BUDGET:
            return None
        for j in candidates:
            lo, hi = boxes[j]
            if j == i or not all(lo[k] <= p[k] <= hi[k] for k in range(3)):
                continue
            facets = shells[j]["facets"]
            work += len(facets)
            if work > WINDING_BUDGET:
                return None
            winding = sum(solid_angle(p, *tris[f]) for f in facets) / (4 * math.pi)
            if abs(winding) > 0.5:
                depth += 1
        depths.append(depth)
    return depths


def fmt(v):
    return "%.2f" % (v + 0.0)


def positive_int(text):
    if not re.fullmatch(r"\s*\d+\s*", text) or int(text) < 1:
        raise argparse.ArgumentTypeError("expected a whole number of 1 or more")
    return int(text)


def parse_size(text, name):
    vals = text.lower().split("x")
    try:
        if len(vals) == 3:
            sizes = [float(v) for v in vals]
            if all(math.isfinite(v) and v > 0 for v in sizes):
                return sizes
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("%s must look like 220x220x250" % name)


def tolerance(text):
    try:
        v = float(text)
    except ValueError:
        v = float("nan")
    if not (math.isfinite(v) and v >= 0):
        raise argparse.ArgumentTypeError("expected a tolerance in mm of 0 or more, such as 0.1")
    return v


def shown(text):
    """The text with control, format, and other unprintable characters escaped,
    so a file name or error cannot rewrite the report on a terminal."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def main(argv):
    ap = argparse.ArgumentParser(prog="check-stl.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--max-size", type=lambda t: parse_size(t, "--max-size"),
                    help="build volume XxYxZ in mm, such as 220x220x250")
    ap.add_argument("--size", type=lambda t: parse_size(t, "--size"),
                    help="designed size XxYxZ in mm; give one file per run")
    ap.add_argument("--tol", type=tolerance, default=0.1, help="tolerance for --size in mm (default 0.1)")
    ap.add_argument("--shells", type=positive_int, default=1,
                    help="separate shells each file should hold, cavities included (default 1; a print-in-place "
                    "assembly holds one per part, and a part with an enclosed cavity holds one more)")
    ap.add_argument("--max-mb", type=positive_int, default=MAX_MB,
                    help="size budget for each file in MiB (default %d)" % MAX_MB)
    ap.add_argument("--max-facets", type=positive_int, default=MAX_FACETS,
                    help="facet budget for each file (default %d; up to about 2 KB of memory each)" % MAX_FACETS)
    a = ap.parse_args(argv)

    failed_any = False
    boxes = []
    for path in a.files:
        label = shown(path)
        try:
            kind, tris = read_stl(path, a.max_mb << 20, a.max_facets)
        except (OSError, ValueError, struct.error) as err:
            print("check-stl: %s: cannot read: %s" % (label, shown(str(err))))
            return 2
        if not tris:
            print("FAIL %s: no facets" % label)
            failed_any = True
            continue
        r = analyse(tris)
        size = [r["hi"][i] - r["lo"][i] for i in range(3)]
        boxes.append((label, r["lo"], r["hi"]))
        shells = r["shells"]
        depths = nesting(tris, shells) if len(shells) > 1 else [0]
        if depths is None:
            outward = (False, "too many overlapping shells to check their nesting within the work limit")
            cavities = ""
        else:
            # An enclosed cavity (odd depth) faces into the void, so its volume is negative.
            wrong = [sh for sh, d in zip(shells, depths)
                     if not (sh["volume"] < 0 if d % 2 else sh["volume"] > 0)]
            n_cav = sum(1 for d in depths if d % 2)
            cavities = ", %d of them enclosed cavit%s" % (n_cav, "y" if n_cav == 1 else "ies") if n_cav else ""
            outward = (not wrong, "signed volume %s; %d of %d shells inside out" % (
                fmt(r["volume"]), len(wrong), len(shells)))
        checks = [
            ("closed", r["unpaired"] == 0, "%d unpaired edges" % r["unpaired"]),
            ("manifold", r["nonmanifold"] == 0, "%d edges shared by more than two facets" % r["nonmanifold"]),
            ("outward",) + outward,
            ("shells", len(shells) == a.shells, "%d shell%s%s (expected %d)"
             % (len(shells), "" if len(shells) == 1 else "s", cavities, a.shells)),
            ("facets", r["degenerate"] == 0, "%d with zero area (two corners the same point, or all three on "
             "one line)" % r["degenerate"]),
        ]
        if a.max_size:
            fits = all(size[i] <= a.max_size[i] + 1e-6 for i in range(3))
            checks.append(("fits", fits, "%s x %s x %s inside %s" % (
                fmt(size[0]), fmt(size[1]), fmt(size[2]), "x".join("%g" % v for v in a.max_size))))
        if a.size:
            ok = all(abs(size[i] - a.size[i]) <= a.tol + 1e-9 for i in range(3))
            checks.append(("size", ok, "%s x %s x %s against %s within %s" % (
                fmt(size[0]), fmt(size[1]), fmt(size[2]), "x".join("%g" % v for v in a.size), "%g" % a.tol)))
        failed = [c for c in checks if not c[1]]
        failed_any = failed_any or bool(failed)
        print("%s %s (%s STL)" % ("PASS" if not failed else "FAIL", label, kind))
        print("  facets %d, size %s x %s x %s, volume %s" % (
            r["facets"], fmt(size[0]), fmt(size[1]), fmt(size[2]), fmt(abs(r["volume"]))))
        print("  min %s, %s, %s  max %s, %s, %s" % tuple(fmt(v) for v in r["lo"] + r["hi"]))
        for name, ok, text in checks:
            print("  %s %-8s %s" % ("PASS" if ok else "FAIL", name, text))

    for (p1, lo1, hi1), (p2, lo2, hi2) in itertools.combinations(boxes, 2):
        gx = max(lo2[0] - hi1[0], lo1[0] - hi2[0])
        gy = max(lo2[1] - hi1[1], lo1[1] - hi2[1])
        gap = max(gx, gy)
        print("gap %s to %s: %s (bounding boxes%s)" % (
            p1, p2, fmt(gap), ", overlapping in XY" if gap < 0 else ""))
    print("RESULT: %s" % ("FAIL" if failed_any else "PASS"))
    return 1 if failed_any else 0


if __name__ == "__main__":
    # A name the console cannot encode prints as an escape instead of stopping the script.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as err:  # a crash is no verdict: exit 2 (cannot check), never 1 (FAIL)
        traceback.print_exc()
        print("check-stl: cannot check: internal error: %s" % shown(repr(err))[:200])
        sys.exit(2)
