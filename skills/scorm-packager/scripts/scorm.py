#!/usr/bin/env python3
"""scorm.py - package, check, and preview SCORM 1.2 / 2004 content.

Part of the scorm-packager skill by Mini Course Generator. MIT License.
Standard library only (Python 3.8+).

  python3 scorm.py package SRC [--title T] [--version 1.2|2004] [--runtime] [--mastery 80] [--out course.zip]
  python3 scorm.py check PATH          # a folder or a .zip, including packages exported by other tools
  python3 scorm.py preview PATH        # serve a local test LMS that logs every API call

Exit codes: 0 = ok (warnings allowed), 1 = errors found, 2 = bad usage.
"""
import argparse
import hashlib
import html
import http.server
import os
import posixpath
import re
import shutil
import socketserver
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from functools import partial
from urllib.parse import unquote
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
RUNTIME_NAME = "scorm-runtime.js"

JUNK_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", ".gitignore", ".gitkeep"}
JUNK_DIRS = {"__MACOSX", ".git", ".svn", ".idea", ".vscode", "node_modules"}
HTML_EXT = {".html", ".htm", ".xhtml"}
TEXT_EXT = HTML_EXT | {".css", ".js", ".mjs"}
# Limits when unpacking a zip to check or preview it, so a hostile archive cannot fill the disk.
MAX_ZIP_ENTRIES = 20000
MAX_ZIP_FILE = 1024 ** 3          # 1 GB per file
MAX_ZIP_TOTAL = 4 * 1024 ** 3     # 4 GB in all
TEMPLATE_IDS = ("com.scorm.golfsamples", "golf_sample_default_org", "com.scorm.manifesttemplates")

NO_COLOR = not sys.stdout.isatty() or os.environ.get("NO_COLOR")


def paint(code, text):
    return text if NO_COLOR else "\033[%sm%s\033[0m" % (code, text)


class Report:
    def __init__(self):
        self.errors, self.warnings, self.notes = [], [], []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def note(self, msg):
        self.notes.append(msg)

    def print(self, heading=None):
        if heading:
            print(paint("1", heading))
        for m in self.errors:
            print("  " + paint("31", "ERROR ") + m)
        for m in self.warnings:
            print("  " + paint("33", "WARN  ") + m)
        for m in self.notes:
            print("  " + paint("2", "note  ") + m)
        if not (self.errors or self.warnings or self.notes):
            print("  " + paint("32", "ok    ") + "no problems found")


# ----------------------------------------------------------------------------- files

def is_junk(rel):
    parts = PurePosixPath(rel).parts
    return any(p in JUNK_DIRS for p in parts[:-1]) or parts[-1] in JUNK_NAMES or parts[-1].startswith("._")


def list_files(root):
    """All files under root as POSIX relative paths, junk excluded, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in JUNK_DIRS)
        for f in sorted(filenames):
            rel = Path(dirpath, f).relative_to(root).as_posix()
            if not is_junk(rel):
                out.append(rel)
    return out


def escaping_links(root, files):
    """Files that are symlinks, or sit under one, and resolve outside root."""
    root = Path(root).resolve()
    out = []
    for rel in files:
        real = (root / rel).resolve()
        if real != root and root not in real.parents:
            out.append(rel)
    return out


def outside_root(src_dir):
    """An ignore function for copytree that skips links pointing outside src_dir, and links to
    folders, which copytree would follow (a link back to a parent would copy forever)."""
    top = Path(src_dir).resolve()

    def ignore(dirpath, names):
        skip = set(n for n in names if n in JUNK_DIRS or n in JUNK_NAMES)
        for n in names:
            path = Path(dirpath) / n
            real = path.resolve()
            if real != top and top not in real.parents:
                skip.add(n)
                print(paint("33", "note: ") + "skipped %s: it links outside %s" % (path, top))
            elif path.is_symlink() and real.is_dir():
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


def read_text(path):
    data = Path(path).read_bytes()
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


# ----------------------------------------------------------------------------- lint

TAG_RE = re.compile(r"""<(?P<tag>[a-zA-Z][\w-]*)\b(?P<attrs>(?:[^>"']|"[^"]*"|'[^']*')*)>""", re.S)
URL_ATTR_RE = re.compile(r"""\s(?P<attr>src|href|poster|data|srcset)\s*=\s*(?P<q>["'])(?P<val>.*?)(?P=q)""", re.S | re.I)
CSS_URL_RE = re.compile(r"""url\(\s*(?P<q>["']?)(?P<val>[^"')]+?)(?P=q)\s*\)""")
CSS_IMPORT_RE = re.compile(r"""@import\s+(?P<q>["'])(?P<val>[^"']+)(?P=q)""")
SCRIPT_BLOCK_RE = re.compile(r"<script\b(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.S | re.I)
STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(?P<body>.*?)</style>", re.S | re.I)
GLOBAL_API_RE = re.compile(
    r"(?:^|[\n;{}]\s*)(?:var|let|const)\s+(API(?:_1484_11)?)\s*(?:=|;|,)|\bwindow\.(API(?:_1484_11)?)\s*=(?!=)"
)
OWN_SCORM_RE = re.compile(r"LMSInitialize|API_1484_11|pipwerks|scormdriver|SCORM2004_|\bdoLMSInitialize\b")
SKIP_SCHEMES = ("data:", "blob:", "mailto:", "tel:", "javascript:", "about:", "#")


def classify(url):
    u = url.strip()
    if not u or u.startswith(SKIP_SCHEMES) or "{{" in u or "${" in u or "<%" in u:
        return "skip", u
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", u) or u.startswith("//"):
        return "remote", u
    if u.startswith("/"):
        return "absolute", u
    return "local", u


def tag_refs(tag, attr, val):
    """(kind, url, tag) references in one URL attribute of an HTML tag."""
    if attr == "srcset":
        return [classify(part.split()[0]) + (tag,) for part in val.split(",") if part.strip()]
    if tag == "base":
        return []
    kind, u = classify(val)
    if tag == "a" and attr == "href" and kind == "remote":
        return []  # outbound links are fine
    return [(kind, u, tag)]


def collect_refs(rel, text):
    """(kind, url, tag) references found in an HTML or CSS file."""
    refs = []
    ext = PurePosixPath(rel).suffix.lower()
    if ext in HTML_EXT:
        # Ignore code inside <script> bodies (string literals are not references).
        stripped = SCRIPT_BLOCK_RE.sub(lambda m: "<script%s></script>" % m.group("attrs"), text)
        stripped = re.sub(r"<!--.*?-->", "", stripped, flags=re.S)
        # Every URL attribute on a tag is checked: <img src srcset> has two references.
        for tm in TAG_RE.finditer(stripped):
            tag = tm.group("tag").lower()
            for m in URL_ATTR_RE.finditer(tm.group("attrs")):
                refs.extend(tag_refs(tag, m.group("attr").lower(), html.unescape(m.group("val"))))
        for m in STYLE_BLOCK_RE.finditer(text):
            for mm in list(CSS_URL_RE.finditer(m.group("body"))) + list(CSS_IMPORT_RE.finditer(m.group("body"))):
                refs.append(classify(mm.group("val")) + ("css",))
    elif ext == ".css":
        for mm in list(CSS_URL_RE.finditer(text)) + list(CSS_IMPORT_RE.finditer(text)):
            refs.append(classify(mm.group("val")) + ("css",))
    return refs


def own_scorm_files(root, files):
    """Files (other than our runtime) that already contain SCORM API code."""
    hits = []
    for rel in files:
        if PurePosixPath(rel).suffix.lower() in TEXT_EXT and PurePosixPath(rel).name != RUNTIME_NAME:
            if OWN_SCORM_RE.search(read_text(Path(root) / rel)):
                hits.append(rel)
    return hits


def lint_tree(root, files, rep, entry=None):
    """Checks that apply to the content itself, whether it is a folder or an extracted zip."""
    root = Path(root)
    exact = set(files)
    lower = {}
    for f in files:
        lower.setdefault(f.lower(), f)
    remote_seen, missing_seen = set(), set()
    total = 0

    for rel in files:
        p = root / rel
        size = p.stat().st_size
        total += size
        name = PurePosixPath(rel).name
        if " " in rel or any(ord(c) > 127 for c in rel):
            rep.warn("%s: file name has spaces or non-ASCII characters; some LMSs fail to serve these" % rel)
        if size > 100 * 1024 * 1024:
            rep.warn("%s is %.0f MB; many LMSs cap uploads, consider hosting large video elsewhere" % (rel, size / 1048576))
        if rel == "imsmanifest.xml" or PurePosixPath(rel).suffix.lower() not in TEXT_EXT:
            continue
        text = read_text(p)
        base = PurePosixPath(rel).parent

        for kind, url, tag in collect_refs(rel, text):
            if kind == "remote":
                key = url.split("?")[0]
                if key not in remote_seen and tag in ("script", "link", "img", "iframe", "video", "audio", "source", "css", "embed", "object"):
                    remote_seen.add(key)
                    rep.warn("%s loads %s from the internet; bundle it in the package so it works offline and behind strict LMS firewalls" % (rel, url))
            elif kind == "absolute":
                rep.error("%s uses the root-absolute path %s; LMSs host packages under a sub-path, use a relative path" % (rel, url))
            elif kind == "local":
                clean = re.split(r"[?#]", url)[0]
                if not clean:
                    continue
                try:
                    from urllib.parse import unquote
                    clean = unquote(clean)
                except Exception:
                    pass
                target = os.path.normpath(str(base / clean)).replace(os.sep, "/")
                if target.startswith(".."):
                    rep.error("%s references %s, which is outside the package" % (rel, url))
                    continue
                if target in exact or target.rstrip("/") + "/index.html" in exact:
                    continue
                if target.lower() in lower:
                    rep.error("%s references %s but the file is %s; LMS servers are case-sensitive" % (rel, url, lower[target.lower()]))
                elif (rel, target) not in missing_seen:
                    missing_seen.add((rel, target))
                    rep.error("%s references %s, which is not in the package" % (rel, url))

        if PurePosixPath(rel).name != RUNTIME_NAME:
            js = text
            if PurePosixPath(rel).suffix.lower() in HTML_EXT:
                js = "\n".join(m.group("body") for m in SCRIPT_BLOCK_RE.finditer(text))
            m = GLOBAL_API_RE.search(js)
            if m:
                rep.warn("%s declares a global named %s; hosts that inject their own SCORM API object can be broken by it, rename the variable" % (rel, m.group(1) or m.group(2)))

    if entry and entry.split("?")[0] not in exact:
        rep.error("entry point %s is not in the package" % entry)
    if total > 500 * 1024 * 1024:
        rep.warn("package content is %.0f MB; many LMSs reject uploads this large" % (total / 1048576))
    return total


# ----------------------------------------------------------------------------- manifest

def slugify(text):
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return t or "course"


def make_ident(title):
    """A manifest identifier from a title. XML ids must start with a letter, so "2026 Safety" gets a prefix."""
    slug = slugify(title)[:40]
    if not slug[0].isalpha():
        slug = "course-" + slug
    return "%s-%s" % (slug, hashlib.sha1(title.encode()).hexdigest()[:8])


def xml_escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def build_manifest(ident, title, version, entry, files, mastery=None, description=None):
    t = xml_escape(title)
    file_lines = "\n".join('      <file href="%s"/>' % xml_escape(f) for f in files)
    desc = ""
    if description:
        desc = ("\n    <lom xmlns=\"http://ltsc.ieee.org/xsd/LOM\"><general><description><string language=\"en\">%s</string>"
                "</description></general></lom>" % xml_escape(description)) if version == "2004" else ""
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
    <resource identifier="{id}-res" type="webcontent" adlcp:scormtype="sco" href="{entry}">
{files}
    </resource>
  </resources>
</manifest>
""".format(id=ident, t=t, m=m, entry=xml_escape(entry), files=file_lines)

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
    <resource identifier="{id}-res" type="webcontent" adlcp:scormType="sco" href="{entry}">
{files}
    </resource>
  </resources>
</manifest>
""".format(id=ident, t=t, seq=seq, desc=desc, entry=xml_escape(entry), files=file_lines)


def local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


XML_BASE = "{http://www.w3.org/XML/1998/namespace}base"


def package_path(*parts):
    """Join xml:base values and an href into a package path: ./a/../b.html?x=1 -> b.html."""
    joined = ""
    for part in parts:
        part = (part or "").split("#")[0].split("?")[0]
        if not part:
            continue
        joined = part if (part.startswith("/") or not joined) else joined.rstrip("/") + "/" + part
    path = posixpath.normpath(unquote(joined)) if joined else ""
    return "" if path == "." else path


def check_manifest(root, files, rep):
    """Validate imsmanifest.xml at root. Returns (version, entry) or (None, None)."""
    mpath = Path(root) / "imsmanifest.xml"
    if not mpath.exists():
        nested = [f for f in files if f.lower().endswith("/imsmanifest.xml")]
        if nested:
            rep.error("imsmanifest.xml is inside %s/, not at the zip root; zip the folder's contents, not the folder" % nested[0].rsplit("/", 1)[0])
        else:
            rep.error("no imsmanifest.xml; this is not a SCORM package")
        return None, None
    try:
        tree = ET.parse(str(mpath))
    except ET.ParseError as e:
        rep.error("imsmanifest.xml is not valid XML: %s" % e)
        return None, None
    m = tree.getroot()
    if local(m.tag) != "manifest":
        rep.error("imsmanifest.xml root element is <%s>, expected <manifest>" % local(m.tag))
        return None, None

    ident = m.get("identifier", "")
    if not ident:
        rep.error("<manifest> has no identifier")
    if any(t in ident for t in TEMPLATE_IDS) or any(t in ET.tostring(m, encoding="unicode") for t in TEMPLATE_IDS[1:2]):
        rep.warn("manifest uses identifiers copied from a public SCORM template (%s); LMSs that key courses by identifier can treat different courses as the same one" % ident)

    sv = ""
    for el in m.iter():
        if local(el.tag) == "schemaversion":
            sv = (el.text or "").strip()
            break
    if re.search(r"2004|CAM 1\.3", sv, re.I):
        version = "2004"
    elif sv in ("1.2", ""):
        version = "1.2"
        if not sv:
            rep.warn("manifest has no <schemaversion>; LMSs will usually treat it as SCORM 1.2")
    else:
        version = "1.2"
        rep.warn("unrecognised <schemaversion>%s</schemaversion>" % sv)

    resources, res_base = {}, {}
    for parent in m.iter():
        if local(parent.tag) != "resources":
            continue
        for el in parent:
            if local(el.tag) == "resource":
                resources[el.get("identifier")] = el
                # Paths resolve against <manifest>, <resources> and <resource> xml:base, in that order.
                res_base[el.get("identifier")] = (m.get(XML_BASE), parent.get(XML_BASE), el.get(XML_BASE))
    orgs = [el for el in m.iter() if local(el.tag) == "organization"]
    org_parent = next((el for el in m.iter() if local(el.tag) == "organizations"), None)
    if not orgs:
        rep.error("manifest has no <organization>; LMSs need one to build the course outline")
    elif org_parent is not None and org_parent.get("default") and org_parent.get("default") not in {o.get("identifier") for o in orgs}:
        rep.error("<organizations default=\"%s\"> does not match any <organization identifier>" % org_parent.get("default"))

    entry, scos = None, 0
    exact = set(files)
    for item in m.iter():
        if local(item.tag) != "item" or not item.get("identifierref"):
            continue
        res = resources.get(item.get("identifierref"))
        if res is None:
            rep.error("<item identifierref=\"%s\"> points at a resource that does not exist" % item.get("identifierref"))
            continue
        href = res.get("href")
        if not href:
            rep.error("resource %s has no href (nothing to launch)" % res.get("identifier"))
            continue
        full = package_path(*res_base[res.get("identifier")] + (href,))
        if full not in exact:
            rep.error("launch file %s (resource %s) is not in the package" % (full, res.get("identifier")))
        stype = ""
        for k, v in res.attrib.items():
            if local(k).lower() == "scormtype":
                stype = v
        if stype.lower() == "sco":
            scos += 1
        if entry is None:
            entry = full
    if entry is None and orgs:
        rep.error("no <item> launches a resource")
    if orgs and scos == 0:
        rep.warn("no resource is marked scormtype=\"sco\"; the LMS will open the content but will not track completion or score")

    listed = {}
    for rid, res in resources.items():
        for f in res:
            if local(f.tag) == "file" and f.get("href"):
                listed[f.get("href")] = package_path(*res_base[rid] + (f.get("href"),))
    missing = sorted(h for h, path in listed.items() if path not in exact)
    for h in missing[:10]:
        rep.error("manifest lists %s, which is not in the package" % h)
    if len(missing) > 10:
        rep.error("...and %d more listed files are missing" % (len(missing) - 10))
    return version, entry


# ----------------------------------------------------------------------------- commands

def find_entry(src, files, wanted):
    if wanted:
        return wanted
    if "index.html" in files:
        return "index.html"
    htmls = [f for f in files if PurePosixPath(f).suffix.lower() in HTML_EXT and "/" not in f]
    if len(htmls) == 1:
        return htmls[0]
    return None


def html_title(path):
    m = re.search(r"<title[^>]*>(.*?)</title>", read_text(path), re.S | re.I)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def inject_runtime(entry_path, version, completion, mastery, runtime_rel, strict12=False, local_save=False):
    text = read_text(entry_path)
    if RUNTIME_NAME in text:
        return False
    attrs = ' data-scorm-version="%s" data-completion="%s"' % (version, completion)
    if mastery is not None:
        attrs += ' data-mastery="%d"' % mastery
    if strict12 and version == "1.2":
        attrs += ' data-description="off"'
    if local_save:
        attrs += ' data-local-save="on"'
    tag = '<script src="%s"%s></script>' % (runtime_rel, attrs)
    # After <meta charset> when present (it must stay early), else right after <head>.
    m = re.search(r"<meta\b[^>]*charset[^>]*>", text, re.I) or re.search(r"<head\b[^>]*>", text, re.I)
    if m:
        text = text[:m.end()] + "\n" + tag + text[m.end():]
    else:
        m = re.search(r"<html\b[^>]*>", text, re.I)
        text = (text[:m.end()] + "\n" + tag + text[m.end():]) if m else tag + "\n" + text
    Path(entry_path).write_text(text, encoding="utf-8")
    return True


def cmd_package(a):
    src = Path(a.src).expanduser().resolve()
    if not src.exists():
        print("error: %s does not exist" % src)
        return 2
    single = None
    if src.is_file():
        if src.suffix.lower() not in HTML_EXT:
            print("error: give a folder or a single .html file")
            return 2
        single, src = src, src.parent
        a.entry = single.name
    if a.mastery is not None and not 0 <= a.mastery <= 100:
        print("error: --mastery must be between 0 and 100")
        return 2

    out = Path(a.out).expanduser().resolve() if a.out else None
    # A single file is packaged alone; anything it references locally must be in a folder instead.
    files = [single.name] if single else list_files(src)
    # Never package a link to something outside the folder: it would copy unrelated files into the zip.
    links = escaping_links(src, files)
    if links:
        print("error: %s link%s to files outside %s (%s). Copy what the course needs into the folder instead."
              % (len(links), "s" if len(links) > 1 else "", src, ", ".join(links[:3])))
        return 1
    entry = find_entry(src, files, a.entry)
    if not entry:
        print("error: no index.html; pass --entry with the page that starts the course")
        return 2
    # The launch page is read, and with --runtime rewritten, so it must be one of the files collected above.
    entry_file = re.split(r"[?#]", entry, 1)[0]
    if entry_file not in files or PurePosixPath(entry_file).suffix.lower() not in HTML_EXT:
        print("error: the entry %s is not an HTML file in %s; pass --entry with a page inside the folder" % (entry, src))
        return 2

    title = a.title or html_title(src / entry_file) or src.name.replace("-", " ").replace("_", " ").title()
    if out is None:
        out = Path.cwd() / ("%s-scorm%s.zip" % (slugify(title)[:60], a.version.replace(".", "")))
    # Writing through a link would overwrite whatever file it points at.
    if (Path(a.out).expanduser() if a.out else out).is_symlink():
        print("error: %s is a link; remove it or pass another --out" % (a.out or out))
        return 2
    # Leave out the package itself (and earlier builds of it) when the zip is written inside the source.
    if src in out.parents:
        mine = out.relative_to(src).as_posix()
        files = [f for f in files if f != mine]
    ident = a.id or make_ident(title)
    if not a.id:
        print(paint("2", "note: ") + "the identifier %s comes from the title; give two courses with the same title "
              "different --id values so an LMS does not treat one as an update of the other" % ident)
    if not re.match(r"^[A-Za-z_][\w.-]*$", ident):
        print("error: --id must start with a letter and use only letters, digits, - _ .")
        return 2

    with tempfile.TemporaryDirectory(prefix="scorm-pkg-") as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        for rel in files:
            if rel == "imsmanifest.xml":
                continue
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src / rel), str(dst))
        if "imsmanifest.xml" in files:
            print(paint("33", "note: ") + "the source already has an imsmanifest.xml; it is replaced by a new one")

        if a.runtime:
            own = own_scorm_files(stage, [f for f in list_files(stage)])
            if own and not a.force:
                print("error: the content already has its own SCORM code (%s).\n"
                      "Package it without --runtime so two wrappers do not fight over the LMS session,\n"
                      "or pass --force if you are sure." % ", ".join(own[:3]))
                return 1
            entry_dir = PurePosixPath(entry_file).parent
            runtime_rel_path = (entry_dir / RUNTIME_NAME).as_posix() if str(entry_dir) != "." else RUNTIME_NAME
            shutil.copy2(str(ASSETS / RUNTIME_NAME), str(stage / runtime_rel_path))
            if inject_runtime(stage / entry_file, a.version, a.completion, a.mastery, RUNTIME_NAME, a.strict_12, a.local_save):
                print("runtime: added %s and a <script> tag in %s (completion: %s)" % (runtime_rel_path, entry, a.completion))
            else:
                print("runtime: %s already references %s, left as is" % (entry, RUNTIME_NAME))

        staged = list_files(stage)
        has_own = bool(own_scorm_files(stage, staged)) and not a.runtime
        rep = Report()
        lint_tree(stage, staged, rep, entry)
        if rep.errors and not a.force:
            rep.print("Problems in %s" % src)
            if single:
                print("\nThis page uses other local files. Package its folder instead of the single file.")
            print("\nFix the errors above, or pass --force to package anyway.")
            return 1

        (stage / "imsmanifest.xml").write_text(
            build_manifest(ident, title, a.version, entry, staged, a.mastery, a.description), encoding="utf-8")

        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(str(out), "w", zipfile.ZIP_DEFLATED) as z:
            for rel in ["imsmanifest.xml"] + staged:
                z.write(str(stage / rel), rel)

    print()
    rep2 = Report()
    rc = check_zip(out, rep2)
    rep2.print("Checked %s" % out.name)
    size = out.stat().st_size
    print("\n%s %s" % (paint("32", "Created") if rc == 0 else paint("31", "Created with errors"), out))
    print("  SCORM %s, %d files, %.1f KB, launches %s" % (a.version, len(staged), size / 1024, entry))
    print("  title: %s | identifier: %s%s" % (title, ident, " | mastery: %d%%" % a.mastery if a.mastery is not None else ""))
    if has_own:
        print("  tracking: the content's own SCORM code")
    elif not a.runtime:
        print("  tracking: none added; the LMS will only see a launch. Use --runtime to report completion and score.")
    return rc


def check_zip(path, rep):
    path = Path(path)
    try:
        z = zipfile.ZipFile(str(path))
    except zipfile.BadZipFile:
        rep.error("%s is not a valid zip file" % path.name)
        return 1
    with z, tempfile.TemporaryDirectory(prefix="scorm-check-") as tmp:
        names = [n for n in z.namelist() if not n.endswith("/")]
        junk = sorted({n.split("/")[0] if n.startswith("__MACOSX") else n for n in names if is_junk(n)})
        if junk:
            rep.warn("zip contains system files (%s); harmless, but some LMSs list them as content" % ", ".join(junk[:4]))
        if any("\\" in n for n in names):
            rep.error("zip entries use backslashes (created on Windows without a proper tool); LMSs will not find the files")
        problem = safe_extract(z, tmp)
        if problem:
            rep.error(problem)
            return 1
        files = list_files(tmp)
        version, entry = check_manifest(tmp, files, rep)
        lint_tree(tmp, [f for f in files if f != "imsmanifest.xml"], rep, None)
        if version:
            rep.note("SCORM %s, launches %s, %d files" % (version, entry, len(files)))
    return 1 if rep.errors else 0


def cmd_check(a):
    p = Path(a.path).expanduser().resolve()
    rep = Report()
    if p.is_dir():
        files = list_files(p)
        if "imsmanifest.xml" in files:
            check_manifest(p, files, rep)
        else:
            rep.note("no imsmanifest.xml yet; checking the content only (run `package` to create one)")
        # Files reached through links out of the folder are reported, never read.
        escaping = escaping_links(p, files)
        for rel in escaping[:5]:
            rep.error("%s links to a file outside the folder; `package` refuses links like this" % rel)
        if len(escaping) > 5:
            rep.error("%d more files link outside the folder" % (len(escaping) - 5))
        files = [f for f in files if f not in set(escaping)]
        own = own_scorm_files(p, files)
        if own:
            rep.note("content already has SCORM API code (%s); package it without --runtime" % ", ".join(own[:3]))
        lint_tree(p, [f for f in files if f != "imsmanifest.xml"], rep, find_entry(p, files, a.entry) if "imsmanifest.xml" not in files else None)
        rc = 1 if rep.errors else 0
    elif p.suffix.lower() == ".zip":
        rc = check_zip(p, rep)
    else:
        print("error: give a folder or a .zip")
        return 2
    rep.print("Checked %s" % p.name)
    return rc


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{
        ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
        ".json": "application/json", ".svg": "image/svg+xml", ".webp": "image/webp",
        ".woff2": "font/woff2", ".vtt": "text/vtt", ".mp4": "video/mp4"})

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
        if args and str(args[1]).startswith(("4", "5")):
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
    root = Path(a.dir).expanduser().resolve() if a.dir else Path(tempfile.mkdtemp(prefix="scorm-preview-"))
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
        print("error: give a folder or a .zip")
        return 2
    if not (pkg / "imsmanifest.xml").exists():
        print("error: no imsmanifest.xml at the package root; run `package` first")
        return 1
    shutil.copy2(str(ASSETS / "test-player.html"), str(root / "index.html"))
    query = "?both=1" if a.both else ""
    if a.no_serve:
        print("Prepared %s\nServe that folder over HTTP and open /index.html%s" % (root, query))
        return 0
    handler = partial(QuietHandler, directory=str(root))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", a.port), handler) as httpd:
        url = "http://127.0.0.1:%d/index.html%s" % (httpd.server_address[1], query)
        print("SCORM test player: %s\n(serving %s, Ctrl-C to stop)" % (url, root))
        sys.stdout.flush()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Package, check, and preview SCORM 1.2 / 2004 content.")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("package", help="build a SCORM zip from a folder or a single HTML file")
    p.add_argument("src", help="folder with the course files, or one .html file")
    p.add_argument("--title", help="course title (default: the entry page's <title>)")
    p.add_argument("--version", choices=["1.2", "2004"], default="1.2", help="SCORM version (default 1.2, the most widely supported)")
    p.add_argument("--entry", help="launch page, relative to the folder (default index.html)")
    p.add_argument("--runtime", action="store_true", help="add scorm-runtime.js so the content reports completion, score, and answers")
    p.add_argument("--completion", choices=["launch", "manual"], default="launch",
                   help="with --runtime: completed on launch (default), or only when the content calls ScormRT.complete()/score()")
    p.add_argument("--mastery", type=int, help="passing score 0-100; makes the LMS record passed/failed")
    p.add_argument("--id", help="manifest identifier (default: from the title)")
    p.add_argument("--description", help="short description (written to SCORM 2004 metadata)")
    p.add_argument("--strict-12", action="store_true",
                   help="SCORM 1.2 with --runtime: never send question text. It is not in the 1.2 data model, so strict "
                        "LMSs log an error for it, but some hosts (Mini Course Generator among them) show it in reports")
    p.add_argument("--local-save", action="store_true",
                   help="with --runtime: inside an LMS, also keep save() state in the browser's localStorage, for hosts "
                        "that do not keep suspend data. Off by default: other courses on the same site could read it")
    p.add_argument("--out", help="output zip path")
    p.add_argument("--force", action="store_true", help="package even if the content check finds errors")

    c = sub.add_parser("check", help="check a folder or an existing SCORM zip")
    c.add_argument("path")
    c.add_argument("--entry", help="launch page when checking a folder without a manifest")

    v = sub.add_parser("preview", help="serve a local test LMS that shows every SCORM call")
    v.add_argument("path", help="SCORM zip or a folder that has an imsmanifest.xml")
    v.add_argument("--port", type=int, default=8765)
    v.add_argument("--both", action="store_true", help="expose both the 1.2 and 2004 APIs, like some hosts do")
    v.add_argument("--dir", help="folder to stage the player in (default: a temp folder)")
    v.add_argument("--no-serve", action="store_true", help="only stage the files; serve them with your own server")

    a = ap.parse_args(argv)
    if a.cmd == "package":
        return cmd_package(a)
    if a.cmd == "check":
        return cmd_check(a)
    if a.cmd == "preview":
        return cmd_preview(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
