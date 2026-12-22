"""Write inspected Nstdata Crawl Markdown and its source manifest to a new folder."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urldefrag, urlsplit


STATES = ("saved", "partial", "failed", "skipped")


def required_text(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected nonempty text for {key}")
    return value


def source_url(record, key):
    url = required_text(record, key)
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
        raise ValueError(f"Expected a public HTTP(S) source in {key}")
    if re.search(r"[\s<>]", url):
        raise ValueError(f"Invalid character in {key}")
    return urldefrag(url).url


def write_export(data, destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Choose a new export directory: {destination}")
    seed = source_url(data, "seed")
    coverage = required_text(data, "coverage")
    limit = data["max_pages"]
    if type(limit) is not int or limit < 1 or not isinstance(data["pages"], list):
        raise ValueError("Expected a positive max_pages and a list of pages")
    entries = []
    counts = Counter()
    seen = set()
    index = ["# Documentation export", "", f"Source: <{seed}>", "", coverage, ""]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / "export"
        articles = stage / "articles"
        articles.mkdir(parents=True)
        for page in data["pages"]:
            url = source_url(page, "url")
            status = page["status"]
            if url in seen or status not in STATES:
                raise ValueError(f"Duplicate source or invalid status for {url}")
            seen.add(url)
            counts[status] += 1
            title = " ".join((page.get("title") or url).split())
            entry = {"url": url, "title": title, "status": status, "file": None}
            if status != "saved":
                entry["reason"] = required_text(page, "reason")
            if status in ("saved", "partial"):
                body = required_text(page, "markdown")
                slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "article"
                digest = hashlib.sha256(url.encode()).hexdigest()[:16]
                path = articles / f"{slug}-{digest}.md"
                entry["file"] = path.relative_to(stage).as_posix()
                label = html.escape(title, quote=False)
                label = re.sub(r"([\\\[\]`*_~])", r"\\\1", label)
                note = f"> Partial export: {entry['reason']}\n\n" if status == "partial" else ""
                with path.open("x", encoding="utf-8") as article:
                    article.write(f"Source: [{label}](<{url}>)\n\n{note}{body}")
                index.append(f"- [{label}]({entry['file']}) ({status})")
            else:
                index.append(f"- <{url}> ({status}) — {entry['reason']}")
            entries.append(entry)
        manifest = {"seed": seed, "max_pages": limit, "coverage": coverage,
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "counts": {key: counts[key] for key in STATES}, "pages": entries}
        (stage / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
        (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
        stage.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    write_export(json.loads(args.input.read_text(encoding="utf-8")), args.destination)
