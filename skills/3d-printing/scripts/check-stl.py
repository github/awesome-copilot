#!/usr/bin/env python3
"""Check STL meshes before slicing.

Reads binary and ASCII STL. STL has no units; sizes are in file units, which slicers
read as millimeters. For each file it reports the facet count, size, volume, and
these checks, each PASS or FAIL:

  closed     every directed edge has its opposite (no holes, consistent winding)
  manifold   no edge is shared by more than two facets
  outward    every shell faces out of the material: an outer surface has a positive
             signed volume, and the surface of an enclosed cavity (a shell inside one
             other shell) a negative one; a part held inside a cavity is positive again
  shells     the number of separate shells, cavities included, is --shells (default
             1: one part per file)
  fits       the size fits inside --max-size, when given
  size       the size matches --size within --tol, when given

With two or more files it also prints the gap between their bounding boxes.
Standard library only. Exit code 0 when every file passes, 1 when any check fails,
and 2 on a usage or read error.
"""

import argparse
import collections
import itertools
import math
import struct
import sys

WINDING_BUDGET = 10000000  # facet evaluations for the shell nesting test


def read_stl(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if len(data) == 84 + 50 * count:
            tris = []
            for i in range(count):
                v = struct.unpack_from("<12f", data, 84 + 50 * i)
                tris.append((tuple(v[3:6]), tuple(v[6:9]), tuple(v[9:12])))
            return "binary", tris
    text = data.decode("ascii", errors="replace")
    if not text.lstrip().lower().startswith("solid"):
        raise ValueError("not a binary STL (size does not match its facet count) and not ASCII STL")
    verts, tris = [], []
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0].lower() == "vertex":
            if len(parts) != 4:
                raise ValueError("an ASCII STL vertex must have three coordinates")
            verts.append(tuple(float(p) for p in parts[1:4]))
            if len(verts) == 3:
                tris.append(tuple(verts))
                verts = []
    return "ascii", tris


def key(p):
    return (round(p[0], 5), round(p[1], 5), round(p[2], 5))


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
        if ka == kb or kb == kc or ka == kc:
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
    number of a point on its largest facet. None when the work budget runs out."""
    boxes, points = [], []
    for sh in shells:
        lo, hi = [float("inf")] * 3, [float("-inf")] * 3
        best, point = -1.0, None
        for f in sh["facets"]:
            a, b, c = tris[f]
            for p in (a, b, c):
                for i in range(3):
                    lo[i], hi[i] = min(lo[i], p[i]), max(hi[i], p[i])
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - a[i] for i in range(3)]
            area = math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2
                             + (u[0] * v[1] - u[1] * v[0]) ** 2)
            if area > best:
                best, point = area, tuple((a[i] + b[i] + c[i]) / 3.0 for i in range(3))
        boxes.append((lo, hi))
        points.append(point)
    depths, work = [], 0
    for i, p in enumerate(points):
        depth = 0
        for j, other in enumerate(shells):
            work += 1
            if work > WINDING_BUDGET:
                return None
            lo, hi = boxes[j]
            if i == j or not all(lo[k] <= p[k] <= hi[k] for k in range(3)):
                continue
            work += len(other["facets"])
            if work > WINDING_BUDGET:
                return None
            winding = sum(solid_angle(p, *tris[f]) for f in other["facets"]) / (4 * math.pi)
            if abs(winding) > 0.5:
                depth += 1
        depths.append(depth)
    return depths


def fmt(v):
    return "%.2f" % (v + 0.0)


def parse_size(text, name):
    vals = text.lower().split("x")
    try:
        if len(vals) == 3:
            return [float(v) for v in vals]
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("%s must look like 220x220x250" % name)


def main(argv):
    ap = argparse.ArgumentParser(prog="check-stl.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--max-size", type=lambda t: parse_size(t, "--max-size"),
                    help="build volume XxYxZ in mm, such as 220x220x250")
    ap.add_argument("--size", type=lambda t: parse_size(t, "--size"),
                    help="designed size XxYxZ in mm; give one file per run")
    ap.add_argument("--tol", type=float, default=0.1, help="tolerance for --size in mm (default 0.1)")
    ap.add_argument("--shells", type=int, default=1,
                    help="separate shells each file should hold, cavities included (default 1; a print-in-place "
                    "assembly holds one per part, and a part with an enclosed cavity holds one more)")
    a = ap.parse_args(argv)

    failed_any = False
    boxes = []
    for path in a.files:
        try:
            kind, tris = read_stl(path)
        except (OSError, ValueError, struct.error) as err:
            print("check-stl: %s: cannot read: %s" % (path, err))
            return 2
        if not tris:
            print("FAIL %s: no facets" % path)
            failed_any = True
            continue
        r = analyse(tris)
        size = [r["hi"][i] - r["lo"][i] for i in range(3)]
        boxes.append((path, r["lo"], r["hi"]))
        shells = r["shells"]
        depths = nesting(tris, shells) if len(shells) > 1 else [0]
        if depths is None:
            outward = (False, "too many overlapping shells to check their nesting within the work limit")
            cavities = ""
        else:
            # An enclosed cavity (odd depth) faces into the void, so its volume is negative.
            wrong = [sh for sh, d in zip(shells, depths) if (sh["volume"] > 0) != (d % 2 == 0)]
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
        print("%s %s (%s STL)" % ("PASS" if not failed else "FAIL", path, kind))
        print("  facets %d, size %s x %s x %s, volume %s, degenerate facets %d" % (
            r["facets"], fmt(size[0]), fmt(size[1]), fmt(size[2]), fmt(abs(r["volume"])), r["degenerate"]))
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
    sys.exit(main(sys.argv[1:]))
