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
  manifold   no edge is shared by more than two facets, and the facets around each
             vertex form one fan, each reaching the next across an edge: a vertex
             where two parts of a surface meet at a single point, and nothing else
             joins those facets there, is pinched, which no edge count shows
  outward    every shell faces out of the material: an outer surface has a positive
             signed volume, and the surface of an enclosed cavity (a shell inside one
             other shell) a negative one; a part held inside a cavity is positive again.
             Which shell encloses which is checked only for shells that touch or cross
             neither each other nor themselves, so this fails while any do
  shells     the number of separate shells, cavities included, is --shells (default
             1: one part per file), and no two shells touch or cross: each lies wholly
             inside or wholly outside every other, with a gap between their surfaces.
             No shell touches or crosses itself either: two facets of one shell
             meet only along the edge or at the corner they share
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
binary STL's 32-bit numbers hold, which a slicer reads as infinity. Comparing facets
for the outward and shells checks stops at a work limit that grows with the facet
count, and a mesh that reaches it fails both: that takes many overlapping shells, or
thousands of long thin facets that meet at one point, as in a finely divided round cap.
Export such a mesh with fewer or more even facets.

Standard library only. Exit code 0 when every file passes, 1 when any check fails,
and 2 on a usage or read error.
"""

import argparse
import bisect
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
CROSS_BUDGET = 10000000    # facet pieces and box tests for the shell contact test, a facet pair counting 20
CROSS_PER_FACET = 200      # more of them for each facet, as every facet is compared with the facets near it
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
_DEC = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)"
_NRM = r"(?:[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|(?i:[-+]?(?:nan|inf(?:inity)?)))"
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
    first_facet = {}                 # undirected edge -> (first facet that uses it, its corners at the edge's ends)
    undirected = collections.Counter()
    parent = list(range(len(tris)))  # union-find over facets that share an edge
    # Union-find over corners (3 * facet + 0, 1, or 2): the corners at one vertex that lie
    # in the same fan of facets, each reaching the next across an edge, share a root.
    fan = list(range(3 * len(tris)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def fan_root(i):
        while fan[i] != i:
            fan[i] = fan[fan[i]]
            i = fan[i]
        return i

    vol6 = []
    flat = set()                     # facets with zero area
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for n, (a, b, c) in enumerate(tris):
        ka, kb, kc = key(a), key(b), key(c)
        if ka == kb or kb == kc or ka == kc or zero_area(a, b, c):
            flat.add(n)
        for u, w, cu, cw in ((ka, kb, 3 * n, 3 * n + 1), (kb, kc, 3 * n + 1, 3 * n + 2),
                             (kc, ka, 3 * n + 2, 3 * n)):
            directed[(u, w)] += 1
            edge = (u, w) if u < w else (w, u)
            undirected[edge] += 1
            low, high = (cu, cw) if u < w else (cw, cu)  # the corners at edge[0] and edge[1]
            if edge in first_facet:
                other, other_low, other_high = first_facet[edge]
                parent[root(n)] = root(other)
                fan[fan_root(low)] = fan_root(other_low)
                fan[fan_root(high)] = fan_root(other_high)
            else:
                first_facet[edge] = (n, low, high)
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
    # A vertex whose facets form more than one fan is pinched: surfaces meet there at a
    # point, which no edge count shows. Each fan is one root among the vertex's corners.
    fans = {}
    pinched = []
    for c in range(3 * len(tris)):
        if fan[c] == c:
            v = key(tris[c // 3][c % 3])
            fans[v] = fans.get(v, 0) + 1
            if fans[v] == 2:
                pinched.append(v)
    return {
        "facets": len(tris), "unpaired": unpaired, "nonmanifold": nonmanifold, "pinched": pinched,
        "volume": sum(vol6) / 6.0, "shells": list(shells.values()), "degenerate": len(flat), "flat": flat,
        "lo": lo, "hi": hi,
    }


def pinch_note(pinched):
    """The manifold line's account of vertices where the surface meets itself at a point."""
    if not pinched:
        return ""
    return "; %d vert%s where separate fans of facets meet, first at %s, %s, %s" % (
        (len(pinched), "ex" if len(pinched) == 1 else "ices") + tuple(fmt(v) for v in pinched[0]))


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


def orient(a, b, c, d):
    """Six times the signed volume of tetrahedron abcd, or 0 when d lies in plane abc
    within rounding."""
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    wx, wy, wz = d[0] - a[0], d[1] - a[1], d[2] - a[2]
    det = ux * (vy * wz - vz * wy) - uy * (vx * wz - vz * wx) + uz * (vx * wy - vy * wx)
    scale = (abs(ux) + abs(uy) + abs(uz)) * (abs(vx) + abs(vy) + abs(vz)) * (abs(wx) + abs(wy) + abs(wz))
    return 0.0 if abs(det) <= 1e-12 * scale else det


def orient2(a, b, c):
    """Twice the signed area of 2D triangle abc, or 0 when c lies on line ab within rounding."""
    det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    scale = (abs(b[0] - a[0]) + abs(b[1] - a[1])) * (abs(c[0] - a[0]) + abs(c[1] - a[1]))
    return 0.0 if abs(det) <= 1e-12 * scale else det


def segments_meet2(p, q, r, s):
    """Whether 2D segments pq and rs share a point, touching included."""
    d1, d2, d3, d4 = orient2(r, s, p), orient2(r, s, q), orient2(p, q, r), orient2(p, q, s)
    if ((d1 > 0) != (d2 > 0) or d1 == 0 or d2 == 0) and ((d3 > 0) != (d4 > 0) or d3 == 0 or d4 == 0):
        if d1 or d2 or d3 or d4:
            return (d1 * d2 <= 0) and (d3 * d4 <= 0)
        # All four on one line: they meet if their extents overlap on it.
        return all(min(p[k], q[k]) <= max(r[k], s[k]) and min(r[k], s[k]) <= max(p[k], q[k]) for k in (0, 1))
    return False


def inside2(p, a, b, c):
    """Whether 2D point p lies in triangle abc, its edges included."""
    s1, s2, s3 = orient2(a, b, p), orient2(b, c, p), orient2(c, a, p)
    return (s1 >= 0 and s2 >= 0 and s3 >= 0) or (s1 <= 0 and s2 <= 0 and s3 <= 0)


def segment_meets(p, q, a, b, c):
    """Whether segment pq shares a point with triangle abc, touching included."""
    dp, dq = orient(a, b, c, p), orient(a, b, c, q)
    if (dp > 0 and dq > 0) or (dp < 0 and dq < 0):
        return False
    if dp == 0 and dq == 0:
        # In the triangle's plane: compare them in the two axes the plane shows best.
        n = [abs(x) for x in ((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
                              (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
                              (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))]
        k = n.index(max(n))
        i, j = [m for m in range(3) if m != k]
        p2, q2, a2, b2, c2 = ((v[i], v[j]) for v in (p, q, a, b, c))
        return (inside2(p2, a2, b2, c2) or inside2(q2, a2, b2, c2)
                or any(segments_meet2(p2, q2, e, f) for e, f in ((a2, b2), (b2, c2), (c2, a2))))
    s1, s2, s3 = orient(p, q, a, b), orient(p, q, b, c), orient(p, q, c, a)
    return (s1 >= 0 and s2 >= 0 and s3 >= 0) or (s1 <= 0 and s2 <= 0 and s3 <= 0)


def flat_facets_meet(t, u):
    """Whether two facets in one plane share a point, touching included: they do unless
    an edge of one has all three corners of the other strictly on its outer side. None
    when a facet is too thin to tell its sides apart in the plane."""
    n = [abs(x) for x in ((t[1][1] - t[0][1]) * (t[2][2] - t[0][2]) - (t[1][2] - t[0][2]) * (t[2][1] - t[0][1]),
                          (t[1][2] - t[0][2]) * (t[2][0] - t[0][0]) - (t[1][0] - t[0][0]) * (t[2][2] - t[0][2]),
                          (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]))]
    k = n.index(max(n))
    i, j = [m for m in range(3) if m != k]
    t2, u2 = [(p[i], p[j]) for p in t], [(p[i], p[j]) for p in u]
    for a, b in ((t2, u2), (u2, t2)):
        turn = orient2(a[0], a[1], a[2])
        if not turn:
            return None
        for m in range(3):
            p, q = a[m], a[m - 2]
            if all(orient2(p, q, v) * turn < 0 for v in b):
                return False
    return True


def facets_meet(t, u):
    """Whether two facets share a point, touching included. Two facets meet exactly when
    an edge of one meets the other: where their planes cross, the stretch both cover ends
    on an edge of one of them."""
    d = [orient(t[0], t[1], t[2], v) for v in u]
    if all(x > 0 for x in d) or all(x < 0 for x in d):
        return False
    e = [orient(u[0], u[1], u[2], v) for v in t]
    if all(x > 0 for x in e) or all(x < 0 for x in e):
        return False
    if not any(d) and not any(e):
        flat = flat_facets_meet(t, u)
        if flat is not None:
            return flat
    return (any(segment_meets(t[i], t[i - 1], *u) for i in range(3))
            or any(segment_meets(u[i], u[i - 1], *t) for i in range(3)))


def corner_meet(t, m, u, n):
    """Whether facets t and u, whose corners t[m] and u[n] are one point and which share
    no other corner, share any other point: they do exactly when the edge of one facing
    away from that corner meets the other."""
    return (segment_meets(t[m - 2], t[m - 1], *u) or segment_meets(u[n - 2], u[n - 1], *t))


def folded(v, w, a, c):
    """Whether facets vwa and vwc, which share edge vw, overlap beyond it: they do only
    when they lie in one plane, with a and c on the same side of the edge."""
    if orient(v, w, a, c):
        return False
    u = (w[0] - v[0], w[1] - v[1], w[2] - v[2])
    p = (a[0] - v[0], a[1] - v[1], a[2] - v[2])
    q = (c[0] - v[0], c[1] - v[1], c[2] - v[2])
    n1 = (u[1] * p[2] - u[2] * p[1], u[2] * p[0] - u[0] * p[2], u[0] * p[1] - u[1] * p[0])
    n2 = (u[1] * q[2] - u[2] * q[1], u[2] * q[0] - u[0] * q[2], u[0] * q[1] - u[1] * q[0])
    return n1[0] * n2[0] + n1[1] * n2[1] + n1[2] * n2[2] > 0


def unit(v):
    """v scaled to length 1, or None when it is too short to have a direction; scaled
    first by its largest part, so that squaring cannot overflow."""
    s = max(abs(x) for x in v)
    if not s:
        return None
    v = (v[0] / s, v[1] / s, v[2] / s)
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n)


def touch_apart(t, u):
    """Whether two facets whose boxes meet cannot share a point because the boxes only
    touch: on some axis one facet ends where the other begins, and one of the two reaches
    that plane with a single corner, which lies outside the other facet's box."""
    tb = [(min(p[k] for p in t), max(p[k] for p in t)) for k in range(3)]
    ub = [(min(p[k] for p in u), max(p[k] for p in u)) for k in range(3)]
    for k in range(3):
        for lo_f, lo_b, hi_f, hi_b in ((t, tb, u, ub), (u, ub, t, tb)):
            if lo_b[k][1] == hi_b[k][0]:
                plane = lo_b[k][1]
                for f, other in ((lo_f, hi_b), (hi_f, lo_b)):
                    on = [p for p in f if p[k] == plane]
                    if len(on) == 1 and not all(other[m][0] <= on[0][m] <= other[m][1] for m in range(3)):
                        return True
    return False


def contacts(tris, shells, boxes, flat):
    """Where shells touch or cross, each other or themselves: a list of (shell, shell,
    point), at most one for each pair of shells and one for each shell with itself, or
    None when the work budget runs out. Each shell is compared with itself, and with each
    other shell whose box overlaps its own, in the box they share. The facets there,
    less those with zero area, are cut into pieces whose boxes are no wider than a grid
    cell, about the size of a typical facet, on two axes, so that a long thin facet lies
    only in the cells it passes through. Two facets are compared only when pieces of
    them share a cell and the pieces' boxes meet; two facets of one shell that share a
    corner meet there by design and are not compared. A cell with many such pairs is
    split into eight and its pieces cut to fit, so that pieces of long facets that meet
    at a point, as in a fan, part before they are compared. Two facets of one shell that
    share a corner or an edge are compared apart from the grid (see corner_contacts).
    The result is a dict: for "pairs" (two shells) and "selves" (a shell with itself),
    how many touch or cross and a point near the first."""
    budget = CROSS_BUDGET + CROSS_PER_FACET * len(tris)
    work = [0]
    found = {"pairs": [0, None], "selves": [0, None]}

    def shell_pairs():
        """Each shell with itself, then each two shells whose boxes overlap, found by a
        sweep along x and handed on one at a time rather than kept, as a malformed file
        can hold millions of them. None when the work budget runs out."""
        for i in range(len(shells)):
            yield i, i
        open_ = []
        for j in sorted(range(len(shells)), key=lambda j: boxes[j][0][0]):
            lo, hi = boxes[j]
            open_ = [i for i in open_ if boxes[i][1][0] >= lo[0]]
            work[0] += len(open_)
            if work[0] > budget:
                yield None
                return
            for i in open_:
                if all(boxes[i][0][k] <= hi[k] and lo[k] <= boxes[i][1][k] for k in range(3)):
                    yield i, j
            open_.append(j)

    fbox = {}  # facet -> (box, whether it has zero area)
    corners = {}  # facet -> its corners' numbers, by the key that pairs edges, for the shell in hand
    facing = {}   # facet -> the axis and sign of its normal's largest part, as a number from 0 to 5

    def box_of(a, b, c):
        return ((min(a[0], b[0], c[0]), min(a[1], b[1], c[1]), min(a[2], b[2], c[2])),
                (max(a[0], b[0], c[0]), max(a[1], b[1], c[1]), max(a[2], b[2], c[2])))

    def apart(p, q):
        return (p[1][0] < q[0][0] or q[1][0] < p[0][0] or p[1][1] < q[0][1] or q[1][1] < p[0][1]
                or p[1][2] < q[0][2] or q[1][2] < p[0][2])

    def cut(f, tri, size, within, out):
        """Add to out the pieces of tri that meet box within, as (facet, corners, box),
        halving each along its longest edge while its box is longer than size on two
        axes. A piece long on one axis only, such as a facet along a cylinder's side,
        already fits its box. Stops when the work budget runs out."""
        stack = [tri]
        while stack:
            a, b, c = stack.pop()
            work[0] += 4
            if work[0] > budget:
                return
            box = box_of(a, b, c)
            if apart(box, within):
                continue
            ext = sorted(box[1][k] - box[0][k] for k in range(3))
            if ext[1] <= size:
                out.append((f, (a, b, c), box))
                continue
            e = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2,
                 (b[0] - c[0]) ** 2 + (b[1] - c[1]) ** 2 + (b[2] - c[2]) ** 2,
                 (c[0] - a[0]) ** 2 + (c[1] - a[1]) ** 2 + (c[2] - a[2]) ** 2)
            longest = max(e)
            if longest == e[0]:
                m = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (a[2] + b[2]) / 2.0)
                stack += [(a, m, c), (m, b, c)]
            elif longest == e[1]:
                m = ((b[0] + c[0]) / 2.0, (b[1] + c[1]) / 2.0, (b[2] + c[2]) / 2.0)
                stack += [(a, b, m), (a, m, c)]
            else:
                m = ((c[0] + a[0]) / 2.0, (c[1] + a[1]) / 2.0, (c[2] + a[2]) / 2.0)
                stack += [(a, b, m), (m, b, c)]

    def file_pieces(f, tri, size, within, cells, slot, spans):
        """Cut tri to fit cells of the given size and file each piece, under slot, in the
        cells spans gives for its box. False when the work budget runs out, which is
        checked before each piece is filed, as a long piece can span many cells."""
        pieces = []
        cut(f, tri, size, within, pieces)
        for piece in pieces:
            span = spans(piece[2])
            work[0] += len(span[0]) * len(span[1]) * len(span[2])
            if work[0] > budget:
                return False
            for key_ in itertools.product(*span):
                cells.setdefault(key_, ([], []))[slot].append(piece)
        return work[0] <= budget

    def meeting(left, right, tested):
        """The pairs of facets, one of each shell, whose pieces' boxes meet, less those
        already compared: a sweep along the axis on which the pieces are thinnest. None
        when the work budget runs out."""
        a = min(range(3), key=lambda k: sum(box[1][k] - box[0][k] for _, _, box in left + right))
        items = sorted([(box[0][a], 0, f, box) for f, _, box in left] + [(box[0][a], 1, g, box) for g, _, box in right])
        work[0] += len(items)
        open_, out = ([], []), set()
        for lo_a, s, f, box in items:
            other = open_[1 - s]
            other[:] = [x for x in other if x[0] >= lo_a]
            work[0] += len(other)
            if work[0] > budget:
                return None
            for _, g, ob in other:
                if not apart(box, ob):
                    pair = (f, g) if s == 0 else (g, f)
                    if pair not in tested:
                        out.add(pair)
            open_[s].append((box[1][a], f, box))
        return out

    def star_pairs(members):
        """The pairs of members, (facet, index of the shared corner) around one corner,
        that may meet beyond it. Each facet is a wedge from the corner; two wedges that meet
        beyond it share a direction, and so do their shadows seen along the corner's
        normal, which are arcs of a circle. Three or fewer members are all paired; more
        are paired only where their arcs overlap, found by a sweep, and a wedge whose shadow
        is too thin to give an arc is paired with every other. None when the work budget
        runs out."""
        k = len(members)
        if k <= 3:
            work[0] += k * k
            return None if work[0] > budget else itertools.combinations(range(k), 2)
        normal = [0.0, 0.0, 0.0]
        for f, _ in members:
            a, b, c = tris[f]
            n = unit(((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
                      (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
                      (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])))
            if n:
                normal = [normal[x] + n[x] for x in range(3)]
        work[0] += 8 * k
        axis = unit(normal) if max(abs(x) for x in normal) > 1e-6 * k else None
        if axis is None:
            work[0] += k * k
            return None if work[0] > budget else itertools.combinations(range(k), 2)
        low = min(range(3), key=lambda x: abs(axis[x]))
        e1 = unit((axis[1] * (low == 2) - axis[2] * (low == 1), axis[2] * (low == 0) - axis[0] * (low == 2),
                   axis[0] * (low == 1) - axis[1] * (low == 0)))
        e2 = (axis[1] * e1[2] - axis[2] * e1[1], axis[2] * e1[0] - axis[0] * e1[2], axis[0] * e1[1] - axis[1] * e1[0])
        arcs, wild = [], []
        for x, (f, m) in enumerate(members):
            t = tris[f]
            ends = []
            for q in (t[m - 2], t[m - 1]):
                d = unit((q[0] - t[m][0], q[1] - t[m][1], q[2] - t[m][2]))
                ends.append((d[0] * e1[0] + d[1] * e1[1] + d[2] * e1[2], d[0] * e2[0] + d[1] * e2[1] + d[2] * e2[2]))
            (ax, ay), (bx, by) = ends
            cross = ax * by - ay * bx
            if min(math.hypot(ax, ay), math.hypot(bx, by)) < 1e-6 or abs(cross) < 1e-6:
                wild.append(x)
                continue
            start = math.atan2(ay, ax) if cross > 0 else math.atan2(by, bx)
            start %= 2 * math.pi
            end = start + math.atan2(abs(cross), ax * bx + ay * by)
            arcs.append((start - 1e-9, end + 1e-9, x))
            if end + 1e-9 > 2 * math.pi:
                arcs.append((start - 2 * math.pi - 1e-9, end - 2 * math.pi + 1e-9, x))
        arcs.sort()
        out, open_ = set(), []
        for start, end, x in arcs:
            open_ = [o for o in open_ if o[0] >= start]
            work[0] += 1 + len(open_)
            if work[0] > budget:
                return None
            out.update((y, x) if y < x else (x, y) for _, y in open_ if y != x)
            open_.append((end, x))
        for x in wild:
            work[0] += k
            if work[0] > budget:
                return None
            out.update((y, x) if y < x else (x, y) for y in range(k) if y != x)
        return out

    def corner_contacts(facets):
        """A point where two facets of one shell that share a corner or an edge also meet
        elsewhere, False when none do, or None when the work budget runs out. Two that
        share only a corner meet beyond it when the edge of one facing away from it meets
        the other; two that share an edge overlap only when folded flat onto one side."""
        stars, edges = collections.defaultdict(list), collections.defaultdict(list)
        for f in facets:
            c = corners[f]
            for m in range(3):
                stars[c[m]].append((f, m))
                edges[(min(c[m], c[m - 1]), max(c[m], c[m - 1]))].append((f, (m + 1) % 3))
        work[0] += 6 * len(facets)
        if work[0] > budget:
            return None
        for members in edges.values():
            for (f, x), (g, y) in itertools.combinations(members, 2):
                work[0] += 4
                if work[0] > budget:
                    return None
                t, u = tris[f], tris[g]
                if set(corners[f]) != set(corners[g]) and folded(t[x - 2], t[x - 1], t[x], u[y]):
                    return t[x]
        for members in stars.values():
            todo = star_pairs(members)
            if todo is None:
                return None
            for x, y in todo:
                (f, m), (g, n) = members[x], members[y]
                if len(set(corners[f]) & set(corners[g])) > 1:
                    continue  # they share an edge: compared above
                work[0] += 20
                if work[0] > budget:
                    return None
                if corner_meet(tris[f], m, tris[g], n):
                    return tris[f][m]
        return False

    def meeting_self(items, tested):
        """The pairs of facets of one shell that share no corner and whose pieces' boxes
        meet, less those already compared. In a small cell every pair is tried. In a larger
        one the pieces are grouped: the facets around each corner many of them share (a
        fan), whose pairs all share that corner and are never tried, and the others by the
        way they face, so that the two sides of a thin wall, which face apart, fall in
        different groups. Each two groups, and each facing group with itself, are then
        swept along the axis on which the fewest of their boxes overlap, which parts the
        sheets that lie close together. None when the work budget runs out."""
        out = set()
        if len(items) <= 12:
            work[0] += len(items) * (len(items) - 1) // 2
            if work[0] > budget:
                return None
            for x, (f, _, box) in enumerate(items):
                cf = corners[f]
                for g, _, ob in items[x + 1:]:
                    if g != f:
                        cg = corners[g]
                        if cf[0] not in cg and cf[1] not in cg and cf[2] not in cg and not apart(box, ob):
                            pair = (f, g) if f < g else (g, f)
                            if pair not in tested:
                                out.add(pair)
            return out
        tally = collections.Counter(c for f in {f for f, _, _ in items} for c in corners[f])
        hubs = [c for c, n in tally.most_common(8) if n >= 16]
        groups = collections.defaultdict(list)
        for f, _, box in items:
            cf = corners[f]
            g = next((h for h, c in enumerate(hubs) if c in cf), None)
            groups[("fan", g) if g is not None else ("faces", facing[f])].append((f, box))
        work[0] += 2 * len(items)

        def overlaps(k, boxes_):
            # For each box, how many boxes start no later and end no earlier than its start.
            los = sorted(box[0][k] for box in boxes_)
            his = sorted(box[1][k] for box in boxes_)
            return sum(bisect.bisect_right(los, lo) - bisect.bisect_left(his, lo) for lo in los)

        keys = sorted(groups)
        for x, g1 in enumerate(keys):
            for g2 in keys[x:]:
                if g1 == g2 and g1[0] == "fan":
                    continue
                one, two = groups[g1], groups[g2]
                both = [b for _, b in one] + ([] if g1 == g2 else [b for _, b in two])
                work[0] += 3 * len(both)
                if g1 == g2:
                    a = min(range(3), key=lambda k: overlaps(k, both))
                    rows = sorted((box[0][a], 0, f, box) for f, box in one)
                else:
                    one_b, two_b = [b for _, b in one], [b for _, b in two]
                    a = min(range(3), key=lambda k: overlaps(k, both) - overlaps(k, one_b) - overlaps(k, two_b))
                    rows = sorted([(box[0][a], 0, f, box) for f, box in one]
                                  + [(box[0][a], 1, f, box) for f, box in two])
                work[0] += len(rows)
                open_ = ([], [])
                for lo_a, s, f, box in rows:
                    # Within one group each piece meets those before it; across two, those of the other.
                    side = open_[0] if g1 == g2 else open_[1 - s]
                    side[:] = [o for o in side if o[0] >= lo_a]
                    work[0] += len(side)
                    if work[0] > budget:
                        return None
                    cf = corners[f]
                    for _, g, ob in side:
                        if g != f and not apart(box, ob):
                            cg = corners[g]
                            if cf[0] not in cg and cf[1] not in cg and cf[2] not in cg:
                                pair = (f, g) if f < g else (g, f)
                                if pair not in tested:
                                    out.add(pair)
                    open_[s].append((box[1][a], f, box))
        return out

    for pair in shell_pairs():
        if pair is None:
            return None
        i, j = pair
        own = i == j
        if own:
            region = boxes[i]
            work[0] += len(shells[i]["facets"])
            if work[0] > budget:
                return None
            sides = [[f for f in shells[i]["facets"] if f not in flat]]
            if len(sides[0]) < 2:
                continue
            ids = {}
            corners.clear()
            facing.clear()
            for f in sides[0]:
                a, b, c = tris[f]
                corners[f] = (ids.setdefault(key(a), len(ids)), ids.setdefault(key(b), len(ids)),
                              ids.setdefault(key(c), len(ids)))
                u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
                n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                k = max(range(3), key=lambda m: abs(n[m]))
                facing[f] = 2 * k + (n[k] < 0)
            del ids
            hit = corner_contacts(sides[0])
            if hit is None:
                return None
            if hit:
                found["selves"][0] += 1
                found["selves"][1] = found["selves"][1] or hit
                continue
        else:
            region = (tuple(max(boxes[i][0][k], boxes[j][0][k]) for k in range(3)),
                      tuple(min(boxes[i][1][k], boxes[j][1][k]) for k in range(3)))
            sides = []
            for sh in (i, j):
                work[0] += len(shells[sh]["facets"])
                if work[0] > budget:
                    return None
                side = []
                for f in shells[sh]["facets"]:
                    if f not in fbox:
                        fbox[f] = box_of(*tris[f]), zero_area(*tris[f])
                    box, zero = fbox[f]
                    if not zero and not apart(box, region):
                        side.append(f)
                if not side:
                    break
                sides.append(side)
            if len(sides) < 2:
                continue
        areas = []
        for side in sides:
            for f in side:
                a, b, c = tris[f]
                u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
                n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                areas.append(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])  # twice the area, squared
        areas.sort()
        cell = math.sqrt(math.sqrt(areas[len(areas) // 2]))  # the side of a square of twice the median area
        if own:
            # Within one shell, twice the side of a square of twice the mean area instead, so
            # that a part's large flat faces are not cut into thousands of pieces.
            cell = 2.0 * math.sqrt(sum(math.sqrt(x) for x in areas) / len(areas))
        cell = max(cell, max(abs(x) for x in region[0] + region[1]) * 2.0 ** -40) or 1.0

        def grid_spans(box):
            return [range(int(math.floor(box[0][k] / cell)), int(math.floor(box[1][k] / cell)) + 1)
                    for k in range(3)]

        def busy(left, right):
            return len(left) > 1 if own else bool(left and right)

        grid = {}
        for s, side in enumerate(sides):
            for f in side:
                if not file_pieces(f, tris[f], cell, region, grid, s, grid_spans):
                    return None
        stack = [(tuple(k * cell for k in key_), cell, left, right, 0)
                 for key_, (left, right) in grid.items() if busy(left, right)]
        del grid
        tested, hit = set(), None
        while stack and hit is None:
            corner, size, left, right, depth = stack.pop()
            near = meeting_self(left, tested) if own else meeting(left, right, tested)
            if near is None:
                return None
            if depth < 8 and len(near) > (max(64, 8 * len(left)) if own else 64):
                half = size / 2.0
                mid = tuple(x + half for x in corner)
                inside = (corner, tuple(x + size for x in corner))

                def half_spans(box):
                    return [range(0 if box[0][k] < mid[k] else 1, (1 if box[1][k] >= mid[k] else 0) + 1)
                            for k in range(3)]

                children = {}
                for s, side in enumerate((left, right)):
                    for f, tri, _ in side:
                        if not file_pieces(f, tri, half, inside, children, s, half_spans):
                            return None
                stack += [(tuple(corner[k] + key_[k] * half for k in range(3)), half, l2, r2, depth + 1)
                          for key_, (l2, r2) in children.items() if busy(l2, r2)]
                continue
            for f, g in near:
                tested.add((f, g))
                work[0] += 20
                if work[0] > budget:
                    return None
                if own and touch_apart(tris[f], tris[g]):
                    continue
                if facets_meet(tris[f], tris[g]):
                    a, b, c = tris[f]
                    hit = tuple(a[k] / 3.0 + b[k] / 3.0 + c[k] / 3.0 for k in range(3))
                    break
        if hit is not None:
            kind = found["selves" if own else "pairs"]
            kind[0] += 1
            kind[1] = kind[1] or hit
    return found


def nesting(tris, shells, flat):
    """For each shell, how many other shells enclose it, by the generalized winding
    number of a point on its largest facet, and where shells touch or cross, each other
    or themselves (see contacts). The winding number of one point stands for the whole
    shell only when no shells touch or cross, so the depths are None while any do. Each
    point is tested only against the bounding boxes that can hold it, found through a
    grid, so shells far apart cost little. None when the contact test's work budget runs
    out, and the depths None when the nesting test's does."""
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
    touching = contacts(tris, shells, boxes, flat)
    if touching is None:
        return None
    if touching["pairs"][0] or touching["selves"][0]:
        return None, touching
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
    # The work depends only on which boxes hold which points, so it is counted in full
    # before any winding number is computed.
    holders = []
    for i, p in enumerate(points):
        candidates = big + grid.get(tuple(cell_of(p[k]) for k in range(3)), [])
        held = [j for j in candidates
                if j != i and all(boxes[j][0][k] <= p[k] <= boxes[j][1][k] for k in range(3))]
        work += 1 + len(candidates) + sum(len(shells[j]["facets"]) for j in held)
        if work > WINDING_BUDGET:
            return None, touching
        holders.append(held)
    depths = []
    for p, held in zip(points, holders):
        windings = (sum(solid_angle(p, *tris[f]) for f in shells[j]["facets"]) / (4 * math.pi) for j in held)
        depths.append(sum(1 for w in windings if abs(w) > 0.5))
    return depths, touching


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
        nest = nesting(tris, shells, r["flat"])
        meet, fold = (nest[1]["pairs"], nest[1]["selves"]) if nest else ((0, None), (0, None))
        cavities, notes = "", []
        if meet[0]:  # two shells that touch or cross
            notes.append("%d pair%s touch or cross, first near %s, %s, %s" % (
                (meet[0], "" if meet[0] == 1 else "s") + tuple(fmt(v) for v in meet[1])))
        if fold[0]:  # a shell that touches or crosses itself
            notes.append("%d shell%s, first near %s, %s, %s" % (
                (fold[0], " touches or crosses itself" if fold[0] == 1 else "s touch or cross themselves")
                + tuple(fmt(v) for v in fold[1])))
        if nest is None:
            outward = (False, "too many facets lie close together to check within the work limit")
            notes.append("too many facets lie close together to check, within the work limit, whether shells "
                         "touch or cross")
        elif meet[0]:
            outward = (False, "signed volume %s; which shell encloses which cannot be checked while shells "
                       "touch or cross" % fmt(r["volume"]))
        elif fold[0]:
            outward = (False, "signed volume %s; which side of a shell is inside cannot be checked while it "
                       "touches or crosses itself" % fmt(r["volume"]))
        elif nest[0] is None:
            outward = (False, "too many overlapping shells to check their nesting within the work limit")
        else:
            depths = nest[0]
            # An enclosed cavity (odd depth) faces into the void, so its volume is negative.
            wrong = [sh for sh, d in zip(shells, depths)
                     if not (sh["volume"] < 0 if d % 2 else sh["volume"] > 0)]
            n_cav = sum(1 for d in depths if d % 2)
            cavities = ", %d of them enclosed cavit%s" % (n_cav, "y" if n_cav == 1 else "ies") if n_cav else ""
            outward = (not wrong, "signed volume %s; %d of %d shells inside out" % (
                fmt(r["volume"]), len(wrong), len(shells)))
        checks = [
            ("closed", r["unpaired"] == 0, "%d unpaired edges" % r["unpaired"]),
            ("manifold", r["nonmanifold"] == 0 and not r["pinched"],
             "%d edges shared by more than two facets%s" % (r["nonmanifold"], pinch_note(r["pinched"]))),
            ("outward",) + outward,
            ("shells", len(shells) == a.shells and not notes, "%d shell%s%s (expected %d)%s"
             % (len(shells), "" if len(shells) == 1 else "s", cavities, a.shells, "".join("; " + n for n in notes))),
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
        gap = math.hypot(max(0.0, gx), max(0.0, gy)) if gx > 0 or gy > 0 else max(gx, gy)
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
