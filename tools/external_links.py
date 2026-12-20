#!/usr/bin/env python3
"""List every external link and embed on Derek's pages as archive candidates,
and check whether the Wayback Machine already has a capture of each.

Usage: external_links.py <docs_dir> <out.md> [--no-check]

Looks at the built site (all versions). Skips links to circuitmaestro.com,
the memorial's own metadata, and the photo gallery software's boilerplate.
For each URL, asks the Wayback Machine for the capture closest to the date
of the earliest site version that links to it.
"""

from __future__ import annotations

import collections
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_archive import VERSIONS  # noqa: E402

# Derek's own accounts elsewhere, found from his pages (checked by hand).
DEREK_ACCOUNTS = [
    ("YouTube channel \"Derek M\"", "https://www.youtube.com/@derekm5354",
     "Hosts the SNTP clock videos embedded in the final version (\"SNTP Clock "
     "menus\", \"Demonstration of SNTP Clock commands\"), both still up as of "
     "December 2026. The highest-priority candidate: the channel may hold more "
     "of his videos, and YouTube deletes inactive or unclaimed content."),
]

# Approximate date of each version, for the "closest capture" lookup.
VERSION_DATES = {"2004": "20041231", "2018": "20181231", "": "20260210"}
SKIP_HOSTS = {
    "circuitmaestro.com", "www.circuitmaestro.com",
    "gallery.sourceforge.net",  # "Powered by Gallery" badge on every gallery page
}
TAG_RE = re.compile(r"<(a|iframe|embed|object|param|img|frame|script)\b([^>]*)>", re.I)
ATTR_RE = re.compile(r'\s(href|src|data|value)\s*=\s*"([^"]+)"', re.I)
KIND = {
    "a": "link", "iframe": "embed", "embed": "embed", "object": "embed",
    "param": "embed", "img": "image", "frame": "frame", "script": "script",
}


def link_text(after: str) -> str:
    end = re.search(r"</a>", after, re.I)
    inner = after[: end.start()] if end else ""
    alt = re.search(r'alt="([^"]*)"', inner, re.I)
    t = re.sub(r"<[^>]+>", " ", inner)
    t = re.sub(r"\s+", " ", html.unescape(t)).strip()
    return t or (html.unescape(alt.group(1)).strip() if alt else "")


def collect(docs: Path):
    found = {}  # url -> dict(kind, texts, pages: {version prefix: set(paths)})
    other_prefixes = {p for _, p, _ in VERSIONS if p} | {"_memoriam"}
    for _, prefix, _ in VERSIONS:
        root = docs / prefix if prefix else docs
        for p in sorted(root.rglob("*")):
            if p.suffix.lower() not in (".html", ".htm", ".shtml"):
                continue
            rel = p.relative_to(root).as_posix()
            if not prefix and rel.split("/")[0] in other_prefixes:
                continue
            if rel.endswith(".memoriam.html") or rel == "404.html":
                continue
            t = p.read_text(errors="replace")
            if "<title>Captcha</title>" in t:
                continue  # host junk, not Derek's page
            for m in TAG_RE.finditer(t):
                tag, attrs, after = m.group(1), m.group(2), t[m.end(): m.end() + 600]
                for _, url in ATTR_RE.findall(attrs):
                    url = html.unescape(url).strip()
                    if url.startswith("//"):
                        url = "http:" + url
                    if not re.match(r"^https?://", url, re.I):
                        continue
                    host = urllib.parse.urlsplit(url).hostname or ""
                    if host.lower() in SKIP_HOSTS:
                        continue
                    e = found.setdefault(url, {"kind": KIND[tag.lower()], "texts": set(),
                                               "pages": collections.defaultdict(set)})
                    if tag.lower() == "a":
                        txt = link_text(after)
                        if txt:
                            e["texts"].add(txt)
                    e["pages"][prefix].add(rel)
    return found


def cdx_closest(url: str, when: str):
    q = urllib.parse.urlencode({
        "url": url, "closest": when, "sort": "closest", "limit": "1",
        "fl": "timestamp,original", "filter": "statuscode:[23]..",
    })
    for attempt in range(5):
        time.sleep(1.5)
        try:
            req = urllib.request.Request(
                f"https://web.archive.org/cdx/search/cdx?{q}",
                headers={"User-Agent": "archive-research/1.0"},
            )
            line = urllib.request.urlopen(req, timeout=60).read().decode().strip()
            if not line:
                return None
            ts, original = line.split()[:2]
            return ts, f"https://web.archive.org/web/{ts}/{original}"
        except Exception:  # noqa: BLE001
            time.sleep(10 * (attempt + 1))
    return "error"


def wayback_closest(url: str, when: str):
    q = urllib.parse.urlencode({"url": url, "timestamp": when})
    for attempt in range(5):
        time.sleep(1.5)
        try:
            req = urllib.request.Request(
                f"https://archive.org/wayback/available?{q}",
                headers={"User-Agent": "archive-research/1.0"},
            )
            data = json.load(urllib.request.urlopen(req, timeout=60))
            snap = data.get("archived_snapshots", {}).get("closest")
            if snap and snap.get("available"):
                return snap["timestamp"], snap["url"]
            # The availability API sometimes returns nothing for URLs that are
            # archived; confirm against the CDX index before reporting "none".
            return cdx_closest(url, when)
        except Exception:  # noqa: BLE001
            time.sleep(10 * (attempt + 1))
    return "error"


def page_url(prefix: str, rel: str) -> str:
    path = (prefix + "/" if prefix else "") + rel
    if path.endswith("index.html"):
        path = path[: -len("index.html")]
    return "/" + path


def main():
    docs, out = Path(sys.argv[1]), Path(sys.argv[2])
    check = "--no-check" not in sys.argv
    found = collect(docs)
    order = [p for _, p, _ in VERSIONS]

    rows = []
    for i, (url, e) in enumerate(sorted(found.items(), key=lambda kv: kv[0].lower())):
        first = min(e["pages"], key=order.index)
        status = wayback_closest(url, VERSION_DATES[first]) if check else None
        if check:
            print(f"{i + 1}/{len(found)} {url} -> {status if status else 'none'}", flush=True)
        rows.append((url, e, status))

    by_host = collections.defaultdict(list)
    for url, e, status in rows:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        host = host[4:] if host.startswith("www.") else host
        by_host[host].append((url, e, status))

    n_arch = sum(isinstance(s, tuple) for _, _, s in rows)
    n_none = sum(s is None for _, _, s in rows)
    lines = []
    w = lines.append
    w("# External links: archive candidates")
    w("")
    w("Every link and embed on Derek's pages that points to another website, so")
    w("they can be saved before (or because) they disappear. Most date from the")
    w("2000s and many of those sites are gone or have moved.")
    w("")
    w("\"Wayback capture\" is the Internet Archive capture closest to the date of")
    w("the earliest site version that links to it. Links with no capture are the")
    w("best candidates for saving elsewhere if a copy can still be found; for")
    w("still-live pages, submit them at https://web.archive.org/save.")
    w("")
    w("Generated by `tools/external_links.py`. Excludes the photo gallery's")
    w("\"Powered by Gallery\" badge, which is on every gallery page.")
    w("")
    if check:
        w(f"**{len(rows)} external URLs** on {len(by_host)} sites: {n_arch} have a "
          f"Wayback capture, {n_none} have none"
          + (f", {len(rows) - n_arch - n_none} could not be checked" if len(rows) - n_arch - n_none else "")
          + ".")
        w("")

    w("## Derek's own accounts")
    w("")
    w("| Account | Notes |")
    w("| --- | --- |")
    for name, url, note in DEREK_ACCOUNTS:
        w(f"| [{name}]({url}) | {note} |")
    w("")

    embeds = [(u, e, s) for u, e, s in rows if e["kind"] == "embed"]
    if embeds:
        w("## Embedded media")
        w("")
        w("Videos and other media embedded in Derek's pages:")
        w("")
        w("| URL | On pages | Wayback capture |")
        w("| --- | --- | --- |")
        for u, e, s in embeds:
            w(f"| <{u}> | {pages_cell(e)} | {capture_cell(s, check)} |")
        w("")

    w("## Links by site")
    w("")
    for host in sorted(by_host):
        items = [r for r in by_host[host] if r[1]["kind"] != "embed"]
        if not items:
            continue
        w(f"### {host}")
        w("")
        w("| URL | Link text | On pages | Wayback capture |")
        w("| --- | --- | --- | --- |")
        for u, e, s in items:
            text = "; ".join(sorted(e["texts"]))[:80].replace("|", "\\|") or f"({e['kind']})"
            w(f"| <{u}> | {text} | {pages_cell(e)} | {capture_cell(s, check)} |")
        w("")

    out.write_text("\n".join(lines).rstrip() + "\n")
    print(f"wrote {out}: {len(rows)} URLs on {len(by_host)} sites")


def pages_cell(e) -> str:
    order = [p for _, p, _ in VERSIONS]
    cells = []
    for prefix in sorted(e["pages"], key=order.index):
        for rel in sorted(e["pages"][prefix]):
            cells.append(f"`{page_url(prefix, rel)}`")
    if len(cells) > 4:
        cells = cells[:4] + [f"+{len(cells) - 4} more"]
    return ", ".join(cells)


def capture_cell(s, check: bool) -> str:
    if not check:
        return "not checked"
    if s == "error":
        return "check failed"
    if not s:
        return "**none**"
    ts, url = s
    return f"[{ts[:4]}-{ts[4:6]}-{ts[6:8]}]({url})"


if __name__ == "__main__":
    main()
