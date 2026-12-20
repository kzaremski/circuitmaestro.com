#!/usr/bin/env python3
"""Inventory what the archive is missing and write MISSING.md.

Usage: missing_report.py <raw_dir> <docs_dir> <out.md>

- Site files: every local link in the built site (docs/) whose target
  doesn't exist, outside the photo gallery, grouped by file.
- Gallery: every photo found in any archived gallery page (album listings
  and photo pages), with whether its photo page, full-size image, and
  thumbnail survived. Looks in all raw versions.
"""

from __future__ import annotations

import collections
import hashlib
import html
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_archive import VERSIONS, is_host_placeholder, normalize_query  # noqa: E402

# Manual results; update when re-checked.
OTHER_ARCHIVES = [
    ("Internet Archive (Wayback Machine)",
     "Source of this site. Only 28 gallery images were ever captured, all of "
     "them 150-pixel thumbnails; no full-size gallery photos, project source "
     "downloads, or SNTP clock videos."),
    ("Arquivo.pt", "No captures of circuitmaestro.com."),
    ("archive.today (archive.ph)",
     "Not checked: it blocks automated lookups with a CAPTCHA. Check by hand at "
     "https://archive.ph/circuitmaestro.com"),
    ("Common Crawl",
     "Not yet checked: its index server was returning errors (HTTP 504)."),
    ("Memento Time Travel aggregator", "Unreachable at time of checking."),
]

LINK_RE = re.compile(r"""\s(?:href|src|background)\s*=\s*["']([^"']*)["']""", re.I)
IMG_MAGIC = (b"\xff\xd8", b"\x89PNG", b"GIF8")


def qfile(query: str) -> str:
    q = html.unescape(query)
    return f"main__q{hashlib.sha256(normalize_query(q).encode()).hexdigest()[:12]}"


def text(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s))).strip()


# ---------------------------------------------------------------- site files

def broken_site_links(docs: Path):
    """target -> {version: set(referring pages)} for non-gallery targets."""
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    # The final version is at the docs root, beside the older version folders.
    not_final = {prefix for _, prefix, _ in VERSIONS if prefix} | {"_memoriam", "404.html"}
    for _, prefix, _ in VERSIONS:
        root = docs / prefix if prefix else docs
        for p in root.rglob("*"):
            if p.suffix.lower() not in (".html", ".htm", ".shtml"):
                continue
            rel_page = p.relative_to(root).as_posix()
            if rel_page.startswith("gallery2/"):
                continue
            if not prefix and rel_page.split("/")[0] in not_final:
                continue
            for u in LINK_RE.findall(p.read_text(errors="replace")):
                u = html.unescape(u).split("#")[0].split("?")[0]
                if not u or re.match(r"^([a-z]+:|//)", u, re.I):
                    continue
                tgt = (p.parent / u).resolve()
                if tgt.is_dir():
                    tgt = tgt / "index.html"
                if tgt.exists():
                    continue
                try:
                    rel = tgt.relative_to(root.resolve()).as_posix()
                except ValueError:
                    continue  # outside the version (e.g. shared _memoriam)
                if rel.startswith("gallery2/"):
                    continue
                out[rel][prefix].add(rel_page)
    return out


# ------------------------------------------------------------------- gallery

class Gallery:
    def __init__(self, raw: Path):
        self.files = {}  # main__q<hash> -> Path (real content only)
        for key, _, _ in VERSIONS:
            gdir = raw / key / "gallery2"
            if not gdir.is_dir():
                continue
            for p in gdir.glob("main__q*"):
                data = p.read_bytes()
                if is_host_placeholder(data):
                    continue
                self.files.setdefault(p.stem, p)
        self.photos = {}  # item id -> dict(title, album, image, thumb)
        self.albums = {}  # album item id -> title

    def page_ok(self, item_id: str) -> bool:
        p = self.files.get(qfile(f"g2_itemId={item_id}"))
        return p is not None and not p.read_bytes().startswith(IMG_MAGIC)

    def image_ok(self, img_id: str | None) -> bool:
        if not img_id:
            return False
        p = self.files.get(qfile(f"g2_view=core.DownloadItem&g2_itemId={img_id}&g2_serialNumber=2"))
        return p is not None and p.read_bytes().startswith(IMG_MAGIC)

    def photo(self, item_id):
        return self.photos.setdefault(
            item_id, {"title": None, "album": None, "image": None, "thumb": None}
        )

    def scan(self):
        for p in self.files.values():
            data = p.read_bytes()
            if data.startswith(IMG_MAGIC):
                continue
            t = data.decode("utf-8", "replace")
            crumbs = re.findall(r'class="BreadCrumb-\d+">\s*([\s\S]*?)</(?:a|span)>', t)
            crumbs = [text(c) for c in crumbs]
            view = re.search(r'id="gsImageView"[\s\S]*?<img src="main\.php\?([^"]+)"[^>]*alt="([^"]*)"', t)
            if view:
                # A photo page: breadcrumb is gallery > album > photo.
                own = re.search(r'name="g2_return" value="/gallery2/main\.php\?g2_itemId=(\d+)"', t)
                if own:
                    ph = self.photo(own.group(1))
                    ph["title"] = ph["title"] or text(view.group(2))
                    ph["album"] = ph["album"] or (crumbs[-2] if len(crumbs) >= 2 else None)
                    m = re.search(r"g2_itemId=(\d+)", html.unescape(view.group(1)))
                    ph["image"] = ph["image"] or (m.group(1) if m else None)
                    if len(crumbs) >= 2:
                        a = re.search(r'g2_itemId=(\d+)[^"]*" class="BreadCrumb-2"', t)
                        if a:
                            self.albums.setdefault(a.group(1), crumbs[-2])
                continue
            # An album listing: thumbnails link to photo pages.
            album = crumbs[-1] if crumbs else None
            for item_id, thumb_q, alt in re.findall(
                r'<a href="main\.php\?g2_itemId=(\d+)">\s*<img src="main\.php\?([^"]+)"[^>]*alt="([^"]*)"',
                t,
            ):
                ph = self.photo(item_id)
                ph["title"] = ph["title"] or text(alt)
                ph["album"] = ph["album"] or album
                m = re.search(r"g2_itemId=(\d+)", html.unescape(thumb_q))
                ph["thumb"] = ph["thumb"] or (m.group(1) if m else None)
        # Albums are themselves items with listing pages, not photos.
        for aid in list(self.albums):
            self.photos.pop(aid, None)
        for pid in [k for k, v in self.photos.items() if v["title"] in self.albums.values()]:
            if not self.photos[pid]["image"]:
                self.photos.pop(pid)


def yes(b: bool) -> str:
    return "yes" if b else "**missing**"


def main():
    raw, docs, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    lines = []
    w = lines.append

    w("# What's missing from the archive")
    w("")
    w("Everything on this site was recovered from the Internet Archive's Wayback")
    w("Machine. This is an inventory of what it never captured, or only captured")
    w("as the old web host's \"One moment, please...\" bot-check page. If you have")
    w("copies of any of these files, please get in touch (see the README).")
    w("")
    w("Generated by `tools/missing_report.py`.")
    w("")

    # Site files
    broken = broken_site_links(docs)
    w("## Site files")
    w("")
    if not broken:
        w("Nothing outside the photo gallery is missing.")
    else:
        w("Files Derek's pages link to that were never archived:")
        w("")
        w("| File | Linked from |")
        w("| --- | --- |")
        for rel in sorted(broken, key=str.lower):
            refs = []
            for prefix, pages in sorted(broken[rel].items(), key=lambda kv: kv[0] or "9999"):
                for pg in sorted(pages):
                    refs.append(f"`/{prefix + '/' if prefix else ''}{pg}`")
            w(f"| `{rel}` | {', '.join(refs)} |")
        if any(r.endswith(".m4v") for r in broken):
            w("")
            w("The two SNTP clock videos (`.m4v`) are probably not lost: the final")
            w("version of the same pages embeds videos from Derek's YouTube channel")
            w("instead (\"SNTP Clock menus\", \"Demonstration of SNTP Clock")
            w("commands\"), still up as of December 2026. Very likely the same")
            w("recordings, but not confirmed. See EXTERNAL_LINKS.md.")
    w("")

    # Gallery
    g = Gallery(raw)
    g.scan()
    by_album = collections.defaultdict(list)
    for pid, ph in g.photos.items():
        by_album[ph["album"] or "(unknown album)"].append((pid, ph))

    total = len(g.photos)
    n_page = sum(g.page_ok(pid) for pid in g.photos)
    n_img = sum(g.image_ok(ph["image"]) for ph in g.photos.values())
    n_thumb = sum(g.image_ok(ph["thumb"]) for ph in g.photos.values())
    w("## Photo gallery")
    w("")
    w(f"Derek's gallery (`/gallery2/`) lists **{total} photos** across the archived")
    w("album and photo pages. What survived:")
    w("")
    w("| | Archived | Missing |")
    w("| --- | --- | --- |")
    w(f"| Photo pages | {n_page} | {total - n_page} |")
    w(f"| Full-size photos | {n_img} | {total - n_img} |")
    w(f"| Thumbnails | {n_thumb} | {total - n_thumb} |")
    w("")
    w("A photo counts as missing its full-size image if its photo page was never")
    w("archived either, since that page is the only record of which image file")
    w("it used. Missing photos show a \"Photo not archived\" placeholder on the")
    w("site; missing photo pages show \"Page not archived\".")
    w("")
    w("The gallery's login, search, and slideshow pages are not listed: they")
    w("only ever worked on the original server.")
    w("")

    def sort_key(item):
        pid, ph = item
        return int(pid)

    for album in sorted(by_album):
        photos = sorted(by_album[album], key=sort_key)
        w(f"### {album}")
        w("")
        w("| Photo | Item | Page | Full size | Thumbnail |")
        w("| --- | --- | --- | --- | --- |")
        for pid, ph in photos:
            title = (ph["title"] or "(untitled)").replace("|", "\\|")
            w(
                f"| {title} | {pid} | {yes(g.page_ok(pid))} | "
                f"{yes(g.image_ok(ph['image']))} | {yes(g.image_ok(ph['thumb']))} |"
            )
        w("")

    w("## Other archives checked")
    w("")
    w("Searched for anything the Wayback Machine lacks (as of December 2026):")
    w("")
    w("| Archive | Result |")
    w("| --- | --- |")
    for name, result in OTHER_ARCHIVES:
        w(f"| {name} | {result} |")
    w("")

    out.write_text("\n".join(lines).rstrip() + "\n")
    print(f"wrote {out}: {len(broken)} site files, {total} gallery photos "
          f"({n_page} pages, {n_img} full-size, {n_thumb} thumbnails archived)")


if __name__ == "__main__":
    main()
