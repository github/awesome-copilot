#!/usr/bin/env python3
"""tour.py - build interactive product tours as SCORM packages.

Part of the product-tour skill by Mini Course Generator. MIT License.
Standard library only (Python 3.8+). Pillow is used if installed, only for --jpeg.

  python3 tour.py build   TOUR.json [--version 1.2|2004] [--mastery 80] [--web] [--jpeg] [--out DIR]
  python3 tour.py sheet   TOUR.json [--grid 50] [--out sheet.html]    # every step with its box drawn
  python3 tour.py grid    IMAGE [--step 50] [--box x1,y1,x2,y2] ...    # measure coordinates on one screen
  python3 tour.py preview PATH [--port 8765] [--plain]               # test LMS for a zip or build folder

Exit codes: 0 = ok (warnings allowed), 1 = errors found, 2 = bad usage.
"""
import argparse
import hashlib
import html
import http.server
import json
import re
import shutil
import socketserver
import struct
import sys
import tempfile
import unicodedata
import zipfile
from functools import partial
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
RUNTIME_NAME = "scorm-runtime.js"
SIDES = {"right", "left", "top", "bottom"}
AT_WORDS = {"center", "top", "bottom", "left", "right", "top-left", "top-right", "bottom-left", "bottom-right",
            "top-center", "bottom-center"}
# Limits when unpacking a zip to preview it, so a hostile archive cannot fill the disk.
MAX_ZIP_ENTRIES = 20000
MAX_ZIP_FILE = 1024 ** 3          # 1 GB per file
MAX_ZIP_TOTAL = 4 * 1024 ** 3     # 4 GB in all
# Bounds for the coordinate grid, so a bogus image size cannot build a huge page.
MAX_GRID_SIDE = 20000
MAX_GRID_LINES = 2000
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def paint(code, text):
    return "\033[%sm%s\033[0m" % (code, text) if sys.stdout.isatty() else text


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def print(self):
        for m in self.errors:
            print("  %s %s" % (paint("31", "ERROR"), m))
        for m in self.warnings:
            print("  %s %s" % (paint("33", "WARN "), m))


# ----------------------------------------------------------------------------- images

def image_size(path):
    """(width, height) of a PNG, JPEG, GIF, WebP or SVG file, or None."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".svg":
        t = p.read_bytes()[:4000].decode("utf-8", "backslashreplace")
        m = re.search(r"<svg\b[^>]*>", t, re.S)
        if not m:
            return None
        tag = m.group(0)
        w = re.search(r'\bwidth="([\d.]+)(px)?"', tag)
        h = re.search(r'\bheight="([\d.]+)(px)?"', tag)
        if w and h:
            return int(float(w.group(1))), int(float(h.group(1)))
        vb = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', tag)
        return (int(float(vb.group(1))), int(float(vb.group(2)))) if vb else None
    with open(p, "rb") as f:
        head = f.read(32)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", head[16:24])
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", head[6:10])
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            kind = head[12:16]
            f.seek(0)
            data = f.read(64)
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if kind == b"VP8L":
                b = data[21:25]
                return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            if kind == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
            return None
        if head[:2] == b"\xff\xd8":
            f.seek(2)
            while True:
                b = f.read(1)
                while b and b != b"\xff":
                    b = f.read(1)
                while b == b"\xff":
                    b = f.read(1)
                if not b:
                    return None
                marker = b[0]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    continue
                seg = f.read(2)
                if len(seg) < 2:
                    return None
                length = struct.unpack(">H", seg)[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    data = f.read(5)
                    h, w = struct.unpack(">HH", data[1:5])
                    return w, h
                f.seek(length - 2, 1)
    return None


# ----------------------------------------------------------------------------- tour file

def slugify(text):
    t = "".join(c for c in unicodedata.normalize("NFKD", text) if ord(c) < 128)
    t = re.sub(r"^-+|-+$", "", re.sub(r"[^A-Za-z0-9]+", "-", t)).lower()
    return t or "tour"


_XML_ESCAPES = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})


def xml_escape(s):
    return s.translate(_XML_ESCAPES)


def fill_slots(text, slots):
    """Put each value in place of its placeholder in a template, in one pass.

    One pass means text inside an inserted value (a tour title that happens to contain
    a placeholder) is never substituted again.
    """
    pattern = re.compile("|".join(re.escape(k) for k in sorted(slots, key=len, reverse=True)))
    return pattern.sub(lambda m: slots[m.group(0)], text)


def make_ident(slug, title):
    """A manifest identifier. XML ids must start with a letter, so "2026 Onboarding" gets a prefix."""
    slug = slug[:40]
    if not slug[0].isalpha():
        slug = "tour-" + slug
    return "%s-%s" % (slug, hashlib.sha1(title.encode()).hexdigest()[:8])


def inside(base, ref):
    """The file ref points at, if it stays inside the tour folder (links resolved); else None."""
    f = (base / ref).resolve()
    return f if f == base or base in f.parents else None


def outside_root(src_dir):
    """An ignore function for copytree that skips links pointing outside src_dir."""
    top = Path(src_dir).resolve()

    def ignore(dirpath, names):
        skip = set()
        for n in names:
            path = Path(dirpath) / n
            real = path.resolve()
            if real != top and top not in real.parents:
                skip.add(n)
                print(paint("33", "note: ") + "skipped %s: it links outside %s" % (path, top))
            elif path.is_symlink() and real.is_dir():
                # copytree follows links to folders; one pointing back up would copy forever.
                skip.add(n)
                print(paint("33", "note: ") + "skipped %s: it links to a folder" % path)
        return skip
    return ignore


def overlaps(a, b):
    """True if paths a and b are the same or one contains the other."""
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or a in b.parents or b in a.parents


def safe_extract(z, dest):
    """Extract a zip after checking entry paths and sizes. Returns an error message or None."""
    infos = z.infolist()
    if len(infos) > MAX_ZIP_ENTRIES:
        return "zip has %d entries (limit %d)" % (len(infos), MAX_ZIP_ENTRIES)
    total = 0
    for i in infos:
        if i.filename.startswith("/") or ".." in PurePosixPath(i.filename.replace("\\", "/")).parts:
            return "zip entry %s has an unsafe path" % i.filename
        if i.file_size > MAX_ZIP_FILE:
            return "zip entry %s unpacks to %d MB (limit %d MB)" % (i.filename, i.file_size // 1024 ** 2, MAX_ZIP_FILE // 1024 ** 2)
        total += i.file_size
    if total > MAX_ZIP_TOTAL:
        return "zip unpacks to %d MB (limit %d MB)" % (total // 1024 ** 2, MAX_ZIP_TOTAL // 1024 ** 2)
    # Each member is read up to its declared size, so the checks above also bound what is written.
    z.extractall(str(dest))
    return None


def is_box(v):
    return isinstance(v, list) and len(v) == 4 and all(isinstance(n, (int, float)) for n in v)


def text_len(h):
    return len(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h or "")).strip())


def load_tour(path, rep):
    """Read and validate a tour file. Returns (tour, base_dir, (W, H)) or (None, ...) on fatal errors."""
    p = Path(path).expanduser().resolve()
    if not p.exists():
        rep.error("%s does not exist" % p)
        return None, None, None
    try:
        tour = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        rep.error("%s is not valid JSON: %s" % (p.name, e))
        return None, None, None
    base = p.parent
    if not tour.get("title"):
        rep.error("the tour needs a title")
    steps = tour.get("steps") or []
    if not steps:
        rep.error("the tour has no steps")
        return None, base, None

    sizes = {}

    def check_image(ref, where):
        if not ref:
            rep.error("%s has no image" % where)
            return None
        f = inside(base, ref)
        if f is None:
            rep.error("%s: image %s is outside the tour folder; copy it next to the tour file" % (where, ref))
            return None
        if not f.exists():
            rep.error("%s: image %s not found" % (where, ref))
            return None
        if f.suffix.lower() not in IMAGE_EXT:
            rep.error("%s: %s is not a PNG, JPEG, GIF, WebP or SVG image" % (where, ref))
            return None
        size = image_size(f)
        if not size:
            rep.error("%s: cannot read the size of %s" % (where, ref))
            return None
        sizes.setdefault(tuple(size), []).append(ref)
        kb = f.stat().st_size / 1024
        if kb > 600:
            rep.warn("%s: %s is %d KB; large screens slow the tour down (try --jpeg or compress it)" % (where, ref, kb))
        return size

    clicks = 0
    for i, s in enumerate(steps, 1):
        where = "step %d" % i
        size = check_image(s.get("image"), where)
        if not s.get("html"):
            rep.error("%s has no html text" % where)
        info = bool(s.get("info"))
        if not info:
            clicks += 1
            if not is_box(s.get("target")):
                rep.error("%s is a click step but has no target box [x1, y1, x2, y2] (or set \"info\": true)" % where)
        for key in ("target", "focus"):
            b = s.get(key)
            if b is None:
                continue
            if not is_box(b):
                rep.error("%s: %s must be [x1, y1, x2, y2] in image pixels" % (where, key))
                continue
            if b[0] >= b[2] or b[1] >= b[3]:
                rep.error("%s: %s %s has x1 >= x2 or y1 >= y2" % (where, key, b))
            if size and (b[0] < 0 or b[1] < 0 or b[2] > size[0] or b[3] > size[1]):
                rep.error("%s: %s %s is outside the %dx%d image" % (where, key, b, size[0], size[1]))
            if size and key == "target" and ((b[2] - b[0]) < size[0] * 0.008 or (b[3] - b[1]) < size[1] * 0.012):
                rep.warn("%s: target %s is very small; learners will miss it, make the box cover the whole control" % (where, b))
        at = s.get("at")
        if at is not None and not ((isinstance(at, str) and at in AT_WORDS) or
                                   (isinstance(at, list) and len(at) == 2 and all(isinstance(n, (int, float)) for n in at))):
            rep.error("%s: at must be one of %s or [x%%, y%%]" % (where, ", ".join(sorted(AT_WORDS))))
        if s.get("side") is not None and s.get("side") not in SIDES:
            rep.error("%s: side must be right, left, top or bottom" % where)
        if not info and text_len(s.get("html")) > 220:
            rep.warn("%s: %d characters is long for a click step; keep click steps to one or two short sentences" % (where, text_len(s.get("html"))))

    for key in ("intro", "outro"):
        sec = tour.get(key) or {}
        if sec.get("image"):
            check_image(sec.get("image"), key)
    # The logo and font are copied into the package, so they must come from the tour folder too.
    for label, ref in (("logo", tour.get("logo")), ("theme.fontFile", (tour.get("theme") or {}).get("fontFile"))):
        if not ref:
            continue
        f = inside(base, ref)
        if f is None:
            rep.error("%s %s is outside the tour folder; copy it next to the tour file" % (label, ref))
        elif not f.is_file():
            rep.error("%s %s not found" % (label, ref))
    if clicks == 0:
        rep.warn("no click steps: the tour has nothing to practice and test mode is turned off")

    if len(sizes) > 1:
        detail = "; ".join("%dx%d: %s" % (k[0], k[1], ", ".join(v[:3]) + ("..." if len(v) > 3 else "")) for k, v in sizes.items())
        rep.error("all screens must have the same size, so boxes line up (%s). Capture them at one window size, or resize them" % detail)
    wh = next(iter(sizes)) if sizes else None
    return tour, base, wh


# ----------------------------------------------------------------------------- manifest

def build_manifest(ident, title, version, files, mastery=None, description=None):
    t = xml_escape(title)
    file_lines = "\n".join('      <file href="%s"/>' % xml_escape(f) for f in files)
    if version == "1.2":
        m = "\n        <adlcp:masteryscore>%d</adlcp:masteryscore>" % mastery if mastery is not None else ""
        return """<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier="{id}" version="1.0"
  xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2"
  xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd http://www.imsglobal.org/xsd/imsmd_rootv1p2p1 imsmd_rootv1p2p1.xsd http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd">
  <metadata>
    <schema>ADL SCORM</schema>
    <schemaversion>1.2</schemaversion>
  </metadata>
  <organizations default="{id}-org">
    <organization identifier="{id}-org">
      <title>{t}</title>
      <item identifier="{id}-item" identifierref="{id}-res" isvisible="true">
        <title>{t}</title>{m}
      </item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="{id}-res" type="webcontent" adlcp:scormtype="sco" href="index.html">
{files}
    </resource>
  </resources>
</manifest>
""".format(id=ident, t=t, m=m, files=file_lines)

    desc = ""
    if description:
        desc = ("\n    <lom xmlns=\"http://ltsc.ieee.org/xsd/LOM\"><general><description><string language=\"en\">%s</string>"
                "</description></general></lom>" % xml_escape(description))
    seq = ""
    if mastery is not None:
        seq = """
        <imsss:sequencing>
          <imsss:objectives>
            <imsss:primaryObjective objectiveID="{id}-primary" satisfiedByMeasure="true">
              <imsss:minNormalizedMeasure>{mm:.2f}</imsss:minNormalizedMeasure>
            </imsss:primaryObjective>
          </imsss:objectives>
        </imsss:sequencing>""".format(id=ident, mm=mastery / 100.0)
    return """<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier="{id}" version="1"
  xmlns="http://www.imsglobal.org/xsd/imscp_v1p1"
  xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_v1p3"
  xmlns:adlseq="http://www.adlnet.org/xsd/adlseq_v1p3"
  xmlns:adlnav="http://www.adlnet.org/xsd/adlnav_v1p3"
  xmlns:imsss="http://www.imsglobal.org/xsd/imsss"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.imsglobal.org/xsd/imscp_v1p1 imscp_v1p1.xsd http://www.adlnet.org/xsd/adlcp_v1p3 adlcp_v1p3.xsd http://www.adlnet.org/xsd/adlseq_v1p3 adlseq_v1p3.xsd http://www.adlnet.org/xsd/adlnav_v1p3 adlnav_v1p3.xsd http://www.imsglobal.org/xsd/imsss imsss_v1p0.xsd">
  <metadata>
    <schema>ADL SCORM</schema>
    <schemaversion>2004 4th Edition</schemaversion>{desc}
  </metadata>
  <organizations default="{id}-org">
    <organization identifier="{id}-org">
      <title>{t}</title>
      <item identifier="{id}-item" identifierref="{id}-res" isvisible="true">
        <title>{t}</title>{seq}
      </item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="{id}-res" type="webcontent" adlcp:scormType="sco" href="index.html">
{files}
    </resource>
  </resources>
</manifest>
""".format(id=ident, t=t, seq=seq, desc=desc, files=file_lines)


# ----------------------------------------------------------------------------- build

BUILD_ITEMS = {"index.html", "imsmanifest.xml", RUNTIME_NAME, "screens", "fonts", "brand"}


def not_a_build(folder):
    """Why folder is not an earlier build of a tour, or None when it is safe to replace."""
    if folder.is_symlink() or not folder.is_dir():
        return "is a link or not a folder"
    names = {c.name for c in folder.iterdir()}
    if not names:
        return None
    extra = sorted(names - BUILD_ITEMS)
    if extra:
        return "holds files a build does not write (%s)" % ", ".join(extra[:3])
    page = folder / "index.html"
    if page.is_symlink() or not page.is_file() or "var TOUR = " not in page.read_text(encoding="utf-8", errors="replace"):
        return "has no tour page from an earlier build"
    if any((folder / n).is_symlink() for n in names):
        return "holds links"
    return None


def cmd_build(a):
    rep = Report()
    tour, base, wh = load_tour(a.tour, rep)
    if tour is None or rep.errors:
        rep.print()
        print("\nFix the errors above in %s, then build again." % a.tour)
        return 1
    title = tour["title"]
    slug = slugify(title)[:60]
    version = a.version or str(tour.get("scorm", {}).get("version", "1.2"))
    if version not in ("1.2", "2004"):
        print("error: SCORM version must be 1.2 or 2004")
        return 2
    mastery = a.mastery if a.mastery is not None else tour.get("scorm", {}).get("mastery")
    if mastery is not None and (isinstance(mastery, bool) or not isinstance(mastery, (int, float)) or not 0 <= mastery <= 100):
        print("error: the passing score (--mastery or scorm.mastery) must be a number from 0 to 100")
        return 2
    if mastery is not None:
        mastery = int(round(mastery))
    test_on = tour.get("test", True) is not False and any(not s.get("info") for s in tour["steps"])
    if mastery is not None and not test_on:
        rep.warn("a passing score only applies to test mode, which this tour does not have; ignoring mastery")
        mastery = None

    src = Path(a.tour).expanduser().resolve().parent
    if a.out:
        out_root = Path(a.out).expanduser().resolve()
    else:
        out_root = (src / "dist").resolve()
        if out_root != src / "dist":
            print("error: %s links to %s; pass --out to build there on purpose" % (src / "dist", out_root))
            return 2
    out = out_root / slug
    if out.is_symlink():
        print("error: %s is a link; remove it or pass another --out" % out)
        return 2
    # The build folder is emptied first, so it must not be (or hold) the tour's own files.
    if out.resolve() == src or out.resolve() in src.parents:
        print("error: the build folder %s would contain the tour files in %s; pass another --out" % (out, src))
        return 2
    sec = [tour.get("intro") or {}, tour.get("outro") or {}]
    refs = [s.get("image") for s in tour["steps"]] + [x.get("image") for x in sec]
    refs += [tour.get("logo"), (tour.get("theme") or {}).get("fontFile")]
    held = sorted(set(r for r in refs if isinstance(r, str) and r and out.resolve() in (base / r).resolve().parents))
    if held:
        print("error: the build folder %s holds files the tour uses (%s); move them or pass another --out"
              % (out, ", ".join(held[:3])))
        return 2
    zpath = out_root / ("%s-scorm%s.zip" % (slug, "".join(version.split("."))))
    if zpath.is_symlink():
        print("error: %s is a link; remove it or pass another --out" % zpath)
        return 2
    if out.exists() or out.is_symlink():
        problem = not_a_build(out)
        if problem:
            print("error: %s %s, so it is not replaced; pass another --out or remove it yourself" % (out, problem))
            return 2
        shutil.rmtree(str(out))
    (out / "screens").mkdir(parents=True)

    pil = None
    if a.jpeg:
        try:
            from PIL import Image as pil  # noqa: N813
        except ImportError:
            rep.warn("--jpeg needs Pillow (pip install pillow); copying images as they are")

    copied = {}

    def copy_asset(ref, folder="screens"):
        if not ref:
            return None
        if ref in copied:
            return copied[ref]
        src = (base / ref).resolve()
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", src.name)
        stem, ext = Path(name).stem, Path(name).suffix.lower()
        if pil and ext in (".png", ".webp") and folder == "screens":
            ext = ".jpg"
        dest_name, n = stem + ext, 2
        taken = set(copied.values())
        while "%s/%s" % (folder, dest_name) in taken:
            dest_name, n = "%s-%d%s" % (stem, n, ext), n + 1
        dest = out / folder / dest_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if pil and ext == ".jpg" and src.suffix.lower() != ".jpg":
            pil.open(str(src)).convert("RGB").save(str(dest), quality=85, optimize=True, progressive=True)
        else:
            shutil.copy2(str(src), str(dest))
        rel = "%s/%s" % (folder, dest_name)
        copied[ref] = rel
        return rel

    W, H = wh
    theme = dict(tour.get("theme") or {})
    if theme.get("fontFile"):
        fam = theme.get("fontFamily") or Path(theme["fontFile"]).stem
        theme["fontFace"] = {"family": fam, "src": copy_asset(theme["fontFile"], "fonts")}
        theme["font"] = "'%s', %s" % (fam, theme.get("font") or "ui-sans-serif, system-ui, sans-serif")
    theme.pop("fontFile", None)
    theme.pop("fontFamily", None)

    steps = []
    for s in tour["steps"]:
        d = {"img": copy_asset(s["image"]), "html": s["html"], "alt": s.get("alt", "")}
        for key in ("target", "focus", "at", "side"):
            if s.get(key) is not None:
                d[key] = s[key]
        if s.get("info"):
            d["info"] = True
        steps.append(d)
    intro, outro = tour.get("intro") or {}, tour.get("outro") or {}
    data = {
        "title": title, "W": W, "H": H, "theme": theme, "labels": tour.get("labels") or {},
        "logo": copy_asset(tour.get("logo"), "brand"), "test": test_on,
        "intro": {"title": intro.get("title") or title, "html": intro.get("html", ""), "img": copy_asset(intro.get("image"))},
        "steps": steps,
        "outro": {"title": outro.get("title", "You're done!"), "html": outro.get("html", ""),
                  "img": copy_asset(outro.get("image")), "cta": outro.get("cta")},
    }

    page = (ASSETS / "player.html").read_text(encoding="utf-8")
    # Inside <script>, "</" could close the tag and "<!--" changes how the browser parses the rest.
    tour_js = fill_slots(json.dumps(data, ensure_ascii=False, indent=1), {"</": "<\\/", "<!--": "<\\!--"})
    slots = {"/*TOUR*/": tour_js, "/*TITLE*/": html.escape(title), "/*LANG*/": html.escape(tour.get("language", "en"))}
    if a.web:
        slots["<!--RUNTIME-->\n"] = ""
    else:
        attrs = ' data-scorm-version="%s" data-completion="manual"' % version
        if mastery is not None:
            attrs += ' data-mastery="%d"' % int(mastery)
        if a.strict_12 and version == "1.2":
            attrs += ' data-description="off"'
        slots["<!--RUNTIME-->"] = '<script src="%s"%s></script>' % (RUNTIME_NAME, attrs)
        shutil.copy2(str(ASSETS / RUNTIME_NAME), str(out / RUNTIME_NAME))
    page = fill_slots(page, slots)
    (out / "index.html").write_text(page, encoding="utf-8")

    files = sorted(f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file())
    size_kb = sum((out / f).stat().st_size for f in files) / 1024
    rep.print()
    print("\n%s %s" % (paint("32", "Built"), out))
    clicks = sum(1 for s in steps if not s.get("info"))
    print("  %d steps (%d to click, %d to read), screens %dx%d, %d files, %.0f KB" % (
        len(steps), clicks, len(steps) - clicks, W, H, len(files), size_kb))
    if a.web:
        print("  web build: no SCORM tracking; host the folder on any static server")
        return 0

    ident = make_ident(slug, title)
    (out / "imsmanifest.xml").write_text(
        build_manifest(ident, title, version, files, mastery, tour.get("description")), encoding="utf-8")
    with zipfile.ZipFile(str(zpath), "w", zipfile.ZIP_DEFLATED) as z:
        for rel in ["imsmanifest.xml"] + files:
            z.write(str(out / rel), rel)
    print("  %s %s (%.0f KB)" % (paint("32", "SCORM %s" % version), zpath, zpath.stat().st_size / 1024))
    print("  tracking: completed at the end of either mode%s" % (
        "; test mode reports a score and one interaction per click step" if test_on else ""))
    if mastery is not None:
        print("  passing score: %d%% in test mode (finishing the guided mode alone marks it completed, not passed)" % mastery)
    return 0


# ----------------------------------------------------------------------------- sheet and grid

SHEET_CSS = """
body { font: 14px/1.45 system-ui, sans-serif; margin: 24px; color: #1f2937; background: #f5f6f8; }
h1 { font-size: 20px; margin: 0 0 4px; } .sub { color: #6b7280; margin-bottom: 20px; }
.step { background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px; margin: 0 0 22px; }
.head { display: flex; gap: 12px; align-items: baseline; margin-bottom: 8px; flex-wrap: wrap; }
.no { font-weight: 700; } .kind { font-size: 12px; padding: 1px 8px; border-radius: 9px; background: #eef2ff; color: #4338ca; }
.kind.info { background: #ecfdf5; color: #047857; } .meta { color: #6b7280; font-size: 12px; }
.text { margin: 0 0 10px; max-width: 760px; } .text p { margin: 0 0 6px; }
.screen { position: relative; width: 100%; max-width: 1400px; }
.screen img { width: 100%; display: block; border: 1px solid #d1d5db; }
.box { position: absolute; outline: 3px solid #e11d48; background: rgba(225, 29, 72, .12); }
.box.focus { outline-color: #059669; background: rgba(5, 150, 105, .12); }
.box span { position: absolute; left: 0; top: -20px; font: 11px/1 ui-monospace, monospace; background: #e11d48; color: #fff; padding: 3px 5px; white-space: nowrap; }
.box.focus span { background: #059669; }
.grid { position: absolute; inset: 0; pointer-events: none; }
"""


def grid_problem(w, h, step):
    """Why a grid of this size cannot be drawn, or None."""
    if step < 1:
        return "the grid step must be at least 1 pixel"
    if w > MAX_GRID_SIDE or h > MAX_GRID_SIDE:
        return "the image is %dx%d, larger than a screen (limit %d px a side)" % (w, h, MAX_GRID_SIDE)
    if w // step + h // step > MAX_GRID_LINES:
        return "a grid every %d px on %dx%d needs too many lines; use a larger step" % (step, w, h)
    return None


def grid_svg(w, h, step):
    lines = []
    for x in range(0, w + 1, step):
        major = x % (step * 2) == 0
        lines.append('<line x1="%d" y1="0" x2="%d" y2="%d" stroke="%s" stroke-width="%s"/>' % (
            x, x, h, "rgba(37,99,235,.55)" if major else "rgba(37,99,235,.25)", max(1, w // 1200)))
        if major and x:
            lines.append('<text x="%d" y="%d" font-size="%d" fill="#1d4ed8" font-family="monospace">%d</text>' % (x + 3, max(12, w // 100), max(10, w // 110), x))
    for y in range(0, h + 1, step):
        major = y % (step * 2) == 0
        lines.append('<line x1="0" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="%s"/>' % (
            y, w, y, "rgba(37,99,235,.55)" if major else "rgba(37,99,235,.25)", max(1, w // 1200)))
        if major and y:
            lines.append('<text x="3" y="%d" font-size="%d" fill="#1d4ed8" font-family="monospace">%d</text>' % (y - 3, max(10, w // 110), y))
    return '<svg class="grid" viewBox="0 0 %d %d" preserveAspectRatio="none">%s</svg>' % (w, h, "".join(lines))


def box_div(b, w, h, cls, label):
    return '<div class="box %s" style="left:%.4f%%;top:%.4f%%;width:%.4f%%;height:%.4f%%"><span>%s</span></div>' % (
        cls, b[0] / w * 100, b[1] / h * 100, (b[2] - b[0]) / w * 100, (b[3] - b[1]) / h * 100, html.escape(label))


def screen_html(src, w, h, boxes, grid):
    parts = ['<div class="screen"><img src="%s" alt="">' % html.escape(src)]
    if grid:
        parts.append(grid_svg(w, h, grid))
    for b, cls, label in boxes:
        parts.append(box_div(b, w, h, cls, label))
    parts.append("</div>")
    return "".join(parts)


def rel_src(path, out_dir):
    try:
        return Path(path).resolve().relative_to(out_dir.resolve()).as_posix()
    except ValueError:
        return Path(path).resolve().as_uri()


def cmd_sheet(a):
    rep = Report()
    tour, base, wh = load_tour(a.tour, rep)
    if tour is None or not wh:
        rep.print()
        return 1
    w, h = wh
    problem = grid_problem(w, h, a.grid) if a.grid else None
    if problem:
        print("error: %s" % problem)
        return 2
    out = Path(a.out).expanduser() if a.out else base / "tour-sheet.html"
    if out.is_symlink():
        print("error: %s is a link; remove it or pass another --out" % out)
        return 2
    out = out.resolve()
    body = ['<h1>%s</h1><div class="sub">%d steps, screens %dx%d. Red = click target, green = focus. Boxes are [x1, y1, x2, y2] in image pixels.</div>'
            % (html.escape(tour.get("title", "")), len(tour["steps"]), w, h)]
    for i, s in enumerate(tour["steps"], 1):
        boxes = []
        if is_box(s.get("target")):
            boxes.append((s["target"], "", "target %s" % s["target"]))
        if is_box(s.get("focus")):
            boxes.append((s["focus"], "focus", "focus %s" % s["focus"]))
        kind = "read" if s.get("info") else "click"
        meta = " ".join(x for x in [("at %s" % s["at"]) if s.get("at") else "", ("side %s" % s["side"]) if s.get("side") else ""] if x)
        body.append('<div class="step"><div class="head"><span class="no">Step %d</span><span class="kind %s">%s</span>'
                    '<span class="meta">%s %s</span></div><div class="text">%s</div>%s</div>' % (
                        i, "info" if s.get("info") else "", kind, html.escape(s.get("image", "")), html.escape(meta),
                        s.get("html", ""), screen_html(rel_src(base / s["image"], out.parent), w, h, boxes, a.grid)))
    out.write_text('<!doctype html><meta charset="utf-8"><title>Tour sheet</title><style>%s</style>%s' % (SHEET_CSS, "".join(body)), encoding="utf-8")
    rep.print()
    print("%s %s" % (paint("32", "Wrote"), out))
    print("  Open it in a browser and check that every red box covers exactly the control the text names.")
    return 1 if rep.errors else 0


def cmd_grid(a):
    img = Path(a.image).expanduser().resolve()
    size = image_size(img) if img.exists() else None
    if not size:
        print("error: cannot read %s" % a.image)
        return 2
    w, h = size
    problem = grid_problem(w, h, a.step)
    if problem:
        print("error: %s" % problem)
        return 2
    boxes = []
    for i, raw in enumerate(a.box or [], 1):
        try:
            b = [float(v) for v in raw.split(",")]
            assert len(b) == 4
        except (ValueError, AssertionError):
            print("error: --box takes x1,y1,x2,y2")
            return 2
        boxes.append((b, "", "%d: %s" % (i, raw)))
    out = Path(a.out).expanduser() if a.out else img.with_name(img.stem + "-grid.html")
    if out.is_symlink():
        print("error: %s is a link; remove it or pass another --out" % out)
        return 2
    out = out.resolve()
    page = '<!doctype html><meta charset="utf-8"><title>Grid</title><style>%s</style><h1>%s</h1><div class="sub">%dx%d px, grid every %d px (labels every %d). Read a control\'s box as [x1, y1, x2, y2].</div>%s' % (
        SHEET_CSS, html.escape(img.name), w, h, a.step, a.step * 2, screen_html(rel_src(img, out.parent), w, h, boxes, a.step))
    out.write_text(page, encoding="utf-8")
    print("%s %s (%dx%d)" % (paint("32", "Wrote"), out, w, h))
    return 0


# ----------------------------------------------------------------------------- preview

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{
        ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml", ".webp": "image/webp",
        ".woff2": "font/woff2", ".woff": "font/woff"})

    def host_ok(self):
        """Only answer requests addressed to this machine, so a web page cannot reach the
        preview through a DNS name that points at 127.0.0.1 (DNS rebinding)."""
        port = self.server.server_address[1]
        host = (self.headers.get("Host") or "").lower()
        if host in ("127.0.0.1:%d" % port, "localhost:%d" % port, "[::1]:%d" % port):
            return True
        self.send_error(403, "Unexpected Host header")
        return False

    def do_HEAD(self):
        if self.host_ok():
            super().do_HEAD()

    def do_GET(self):
        if not self.host_ok():
            return
        # Refuse service worker scripts: one registered by a package would outlive the preview
        # and intercept the next package served on this port.
        if self.headers.get("Service-Worker") == "script":
            self.send_error(403, "Service workers are disabled in the preview")
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if len(args) > 1 and str(args[1]).startswith(("4", "5")):
            sys.stderr.write("  %s %s\n" % (args[1], args[0]))


def not_a_preview(root):
    """Why --dir is not empty or an earlier preview folder, or None when preview may use it."""
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        return "is a link or not a folder"
    if not root.exists():
        return None
    names = {c.name for c in root.iterdir()}
    extra = sorted(names - {"pkg", "index.html"})
    if extra:
        return "holds files a preview does not write (%s)" % ", ".join(extra[:3])
    if any((root / n).is_symlink() for n in names):
        return "holds links"
    page = root / "index.html"
    if page.exists() and "__scormPlayer" not in page.read_text(encoding="utf-8", errors="replace"):
        return "has an index.html that is not the test player"
    return None


def cmd_preview(a):
    p = Path(a.path).expanduser().resolve()
    root = Path(a.dir).expanduser().resolve() if a.dir else Path(tempfile.mkdtemp(prefix="tour-preview-"))
    # Only an empty folder or an earlier preview: pkg/ is deleted, index.html is replaced and the
    # whole folder is served to the package's scripts.
    problem = not_a_preview(Path(a.dir).expanduser()) if a.dir else None
    if problem:
        print("error: --dir %s %s; give a new or empty folder" % (a.dir, problem))
        return 2
    pkg = root / "pkg"
    if overlaps(p, pkg):
        print("error: the preview folder %s and %s overlap; pick another --dir" % (pkg, p))
        return 2
    if pkg.exists():
        shutil.rmtree(str(pkg))
    if p.is_dir():
        shutil.copytree(str(p), str(pkg), ignore=outside_root(p))
    elif p.suffix.lower() == ".zip":
        with zipfile.ZipFile(str(p)) as z:
            problem = safe_extract(z, pkg)
        if problem:
            print("error: %s" % problem)
            return 1
    else:
        print("error: give a build folder or a .zip")
        return 2
    plain = a.plain or not (pkg / "imsmanifest.xml").exists()
    if plain:
        page, note = "pkg/index.html", "the tour on its own, no LMS"
    else:
        shutil.copy2(str(ASSETS / "test-player.html"), str(root / "index.html"))
        page, note = "index.html", "inside a test LMS that logs every SCORM call"
    if a.no_serve:
        print("Prepared %s\nServe that folder over HTTP and open /%s (%s)" % (root, page, note))
        return 0
    handler = partial(QuietHandler, directory=str(root))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", a.port), handler) as httpd:
        print("Tour preview, %s: http://127.0.0.1:%d/%s\n(serving %s, Ctrl-C to stop)" % (note, httpd.server_address[1], page, root))
        sys.stdout.flush()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tour.py", description="Build interactive product tours as SCORM packages.")
    sub = ap.add_subparsers(dest="cmd")

    b = sub.add_parser("build", help="validate a tour file and build the player, SCORM manifest and zip")
    b.add_argument("tour", help="tour.json")
    b.add_argument("--version", choices=["1.2", "2004"], help="SCORM version (default: tour.json scorm.version, else 1.2)")
    b.add_argument("--mastery", type=int, help="passing score 0-100 for test mode (default: tour.json scorm.mastery)")
    b.add_argument("--strict-12", action="store_true",
                   help="SCORM 1.2: never send step text as the interaction description. It is not in the 1.2 data "
                        "model, so strict LMSs log an error for it, but some hosts (Mini Course Generator among them) show it")
    b.add_argument("--web", action="store_true", help="plain web build: no SCORM runtime or manifest")
    b.add_argument("--jpeg", action="store_true", help="convert PNG/WebP screens to JPEG (needs Pillow); much smaller packages")
    b.add_argument("--out", help="output folder (default: dist/ next to tour.json)")

    s = sub.add_parser("sheet", help="write an HTML proof sheet: every step's screen with its boxes drawn")
    s.add_argument("tour")
    s.add_argument("--grid", type=int, default=0, help="also draw a coordinate grid every N pixels")
    s.add_argument("--out", help="output .html (default: tour-sheet.html next to tour.json)")

    g = sub.add_parser("grid", help="write an HTML page with a coordinate grid over one screen")
    g.add_argument("image")
    g.add_argument("--step", type=int, default=50, help="grid spacing in image pixels (default 50)")
    g.add_argument("--box", action="append", help="draw a box x1,y1,x2,y2 to check it; repeatable")
    g.add_argument("--out", help="output .html (default: <image>-grid.html)")

    v = sub.add_parser("preview", help="serve a build folder or zip in a local test LMS")
    v.add_argument("path")
    v.add_argument("--port", type=int, default=8765)
    v.add_argument("--plain", action="store_true", help="open the tour on its own, without the test LMS")
    v.add_argument("--dir", help="folder to stage the preview in (default: a temp folder)")
    v.add_argument("--no-serve", action="store_true", help="only stage the files; serve them with your own server")

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 2
    return {"build": cmd_build, "sheet": cmd_sheet, "grid": cmd_grid, "preview": cmd_preview}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
