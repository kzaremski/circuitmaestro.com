#!/usr/bin/env python3
"""Build the GitHub Pages archive of circuitmaestro.com from Wayback downloads.

Input:  one directory per version, as produced by wayback_machine_downloader
        (StrawberryMaster fork) with `--to <timestamp> -d <raw>/<key>`.
Output: the final version at the site root (so Derek's original URLs work),
        older versions under /<year>/, with links rewritten to stay inside
        their version, gallery .php pages renamed to .html, Derek's mailto
        links turned into an explanation, an "In Memoriam" bar with a version
        picker on every page, and SEO metadata (canonical, robots, description,
        sitemap.xml, robots.txt).

Usage:  build_archive.py <raw_dir> <out_dir>
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import sys
from pathlib import Path

# (raw folder, published prefix, label), oldest first. The final version is
# published at the site root (prefix "").
VERSIONS = [
    ("2004", "2004", "2004 version"),
    ("2018", "2018", "2018 version"),
    ("2026", "", "Final version (2026)"),
]

SITE = "https://circuitmaestro.com/"
NAME = "Derek Matsunaga"
ASSET_DIR = "_memoriam"  # shared banner.css / banner.js at the site root

# Hand-maintained files in the output root that the build must not delete.
KEEP_IN_OUT = {"CNAME", ".nojekyll", ASSET_DIR, "404.html"}

SKIP_TOP = {".well-known", "cgi-sys"}
SKIP_ROOT_FILES = {"robots.txt", "sitemap.xml"}  # the build writes its own
HTML_EXT = {".html", ".htm", ".shtml", ".php"}
NOINDEX_TITLES = {"Gallery User Administration", "Gallery Search", "Page not archived"}
HOME_DESCRIPTION = (
    "In memoriam: Derek Matsunaga's web file, CircuitMaestro.com. His "
    "electronics projects (DataHolster, Cordless Caller ID, MuxBox, sCoPilot, "
    "SNTP clock), his cat Tiger, and his photo gallery, preserved from the "
    "Internet Archive."
)

HOST_RE = re.compile(r"^https?://(?:www\.)?circuitmaestro\.com(?::\d+)?", re.I)
ATTR_RE = re.compile(
    r"""(\s(?:href|src|background|action)\s*=\s*)(["'])(.*?)\2""", re.I | re.S
)
ATTR_UNQUOTED_RE = re.compile(
    r"""(\s(?:href|src|background|action)\s*=\s*)([^\s"'>]+)""", re.I
)
CSS_URL_RE = re.compile(r"""url\(\s*(["']?)([^"')]+)\1\s*\)""", re.I)
MAILTO_RE = re.compile(
    r"""\shref\s*=\s*(?:"mailto:[^"]*circuitmaestro\.com[^"]*"|'mailto:[^']*circuitmaestro\.com[^']*')""",
    re.I,
)


def q_digest(query: str) -> str:
    # Must match the downloader's naming: sha256(normalized query)[:12]
    return hashlib.sha256(normalize_query(query).encode()).hexdigest()[:12]


def normalize_query(query: str) -> str:
    """Match wayback_machine_downloader's sanitize_and_prepare_id: percent-decode
    until stable, then strip '<!--' runs and control characters."""
    raw = query.encode("utf-8", "surrogateescape")
    while True:
        dec = re.sub(rb"%([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
        if dec == raw:
            break
        raw = dec
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"<!--+", "", text)
    return re.sub(r"[\x00-\x1f]", "", text)


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp"}
MAGIC = [(b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif")]


def sniff_image(p: Path):
    head = p.open("rb").read(8)
    for sig, ext in MAGIC:
        if head.startswith(sig):
            return ext
    return None


def out_name(rel: str, src: Path | None = None) -> str:
    """Map a downloaded file path to its published path.

    Gallery URLs were saved as main__q<hash>.php whatever their content:
    images get their real extension, pages become .html.
    """
    if rel.lower().endswith(".php"):
        ext = sniff_image(src) if src is not None else None
        return rel[:-4] + (ext or ".html")
    return rel


def placeholder_for(target: str, query: str):
    """Placeholder filename if a missing target is an image, else None."""
    ext = os.path.splitext(target)[1].lower()
    if ext in (".png", ".gif"):
        return "missing.png"
    if ext in IMAGE_EXT or "DownloadItem" in query:
        return "missing.jpg"
    return None


class Version:
    def __init__(self, key: str, prefix: str, src: Path):
        self.key = key
        self.prefix = prefix  # "" = site root
        self.src = src
        self.fallbacks = []  # later Versions to borrow never-archived-yet files from
        self.borrowed = []  # published paths taken from a fallback, in order
        self.files = {}  # published rel path -> source Path
        self.src_lower = {}  # downloaded rel path (lowercase) -> published rel path
        for p in src.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(src).as_posix()
            if rel.split("/")[0] in SKIP_TOP or rel.startswith(".") or rel in SKIP_ROOT_FILES:
                continue
            pub = out_name(rel, p)
            self.files[pub] = p
            self.src_lower[rel.lower()] = pub
        self.lower = {k.lower(): k for k in self.files}
        self.dirs_lower = {}
        for k in self.files:
            parts = k.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i])
                self.dirs_lower[d.lower()] = d

    def up(self, rel: str) -> str:
        """Relative path from the directory of `rel` to the site root."""
        return "../" * (rel.count("/") + (1 if self.prefix else 0))

    def url(self, pub: str) -> str:
        """Absolute public URL of a published path in this version."""
        path = (self.prefix + "/" if self.prefix else "") + pub
        if path.endswith("index.html"):
            path = path[: -len("index.html")]
        return SITE + path

    def resolve(self, path: str):
        """Map a downloaded-style or published path to the published path
        with correct case, or None if the archive doesn't have it."""
        path = path.strip("/")
        if path in self.files:
            return path
        for cand in (path, (path + "/index.html").strip("/")):
            c = cand.lower()
            if c in self.src_lower:
                return self.src_lower[c]
            if c in self.lower:
                return self.lower[c]
        # Not archived at this date, but the Wayback Machine may have saved it
        # later: borrow the file from the nearest later version.
        for fb in self.fallbacks:
            found = fb._resolve_local(path)
            if found:
                self._adopt(found, fb.files[found])
                return found
        return None

    def _resolve_local(self, path: str):
        saved, self.fallbacks = self.fallbacks, []
        try:
            return self.resolve(path)
        finally:
            self.fallbacks = saved

    def _adopt(self, pub: str, src: Path):
        if pub in self.files:
            return
        self.files[pub] = src
        self.lower[pub.lower()] = pub
        self.borrowed.append(pub)
        parts = pub.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            d = "/".join(parts[:i])
            self.dirs_lower.setdefault(d.lower(), d)

    def resolve_dir(self, path: str):
        path = path.strip("/")
        if path == "":
            return ""
        return self.dirs_lower.get(path.lower())


def rewrite_url(url: str, v: Version, file_rel: str) -> str:
    raw = html.unescape(url.strip())
    if not raw or raw.startswith(("#", "javascript:", "mailto:", "data:")):
        return url
    m = HOST_RE.match(raw)
    if m:
        raw = raw[m.end():] or "/"
    elif re.match(r"^[a-z][a-z0-9+.-]*:", raw, re.I) or raw.startswith("//"):
        return url  # external link, leave alone

    frag = ""
    if "#" in raw:
        raw, frag = raw.split("#", 1)
        frag = "#" + frag
    path, _, query = raw.partition("?")

    file_dir = os.path.dirname(file_rel)
    if path.startswith("/"):
        target = path.lstrip("/")
    else:
        target = os.path.normpath(os.path.join(file_dir, path)).replace("\\", "/")
        if target == ".":
            target = ""
        if target.startswith(".."):
            return url
    trailing_slash = path.endswith("/") or path == ""

    if query:
        base, dot, ext = target.rpartition(".")
        if dot:
            target = f"{base}__q{q_digest(query)}.{ext}"
        else:
            target = f"{target}__q{q_digest(query)}"

    if trailing_slash or target == "":
        found_dir = v.resolve_dir(target)
        if found_dir is not None:
            new = (found_dir + "/") if found_dir else ""
        else:
            new = target
    else:
        found = v.resolve(target)
        if found is None:
            d = v.resolve_dir(target)
            if d is not None:
                new = d + "/"
            else:
                ph = placeholder_for(target, query)
                if ph:
                    # Never archived: point at the shared stand-in image.
                    return f"{v.up(file_rel)}{ASSET_DIR}/{ph}"
                new = out_name(target)
        else:
            new = found

    rel = os.path.relpath(new or ".", file_dir or ".").replace("\\", "/")
    if new.endswith("/") or new == "":
        rel = rel.rstrip("/") + "/"
    return rel + frag


def picker_html(v: Version, rel: str, versions) -> str:
    up = v.up(rel)
    opts = []
    for key, prefix, label in VERSIONS:
        other = versions[key]
        target = other._resolve_local(rel) or ""
        if target.endswith("index.html"):
            target = target[: -len("index.html")]
        href = up + (prefix + "/" if prefix else "") + target or "./"
        sel = " selected" if other is v else ""
        opts.append(f'<option value="{html.escape(href)}"{sel}>{html.escape(label)}</option>')
    return (
        f'<div id="im-bar" role="banner">'
        f'<span class="im-title">In Memoriam: {html.escape(NAME)}</span>'
        f'<span class="im-note">An archived copy of Derek\'s web file, restored from the Internet Archive.</span>'
        f'<label class="im-pick">Version '
        f'<select onchange="if(this.value)window.top.location.href=this.value">'
        f'{"".join(opts)}</select></label></div>'
    )


def asset_tags(up: str) -> str:
    return (
        f'<link rel="stylesheet" href="{up}{ASSET_DIR}/banner.css">'
        f'<script src="{up}{ASSET_DIR}/banner.js" defer></script>'
    )


def page_title(text: str) -> str:
    m = re.search(r"<title[^>]*>([\s\S]*?)</title>", text, re.I)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def describe(text: str) -> str | None:
    """A short description from the page's own visible text, if it has any."""
    body = re.sub(
        r"<(head|script|style|banner_style|nav_style|noframes)[\s\S]*?</\1>", " ", text, flags=re.I
    )
    # Inline tags join their neighbors ("<b>S</b>imple"); others separate words.
    body = re.sub(r"</?(?:b|i|u|em|strong|font|span|a|sup|sub)\b[^>]*>", "", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    words = re.sub(r"\s+", " ", html.unescape(body)).strip()
    if len(words) < 60:
        return None
    if len(words) > 155:
        words = words[:155].rsplit(" ", 1)[0] + "..."
    return words


def seo_tags(v: Version, rel: str, text: str, final: Version) -> tuple[str, bool]:
    """Canonical, robots, and description tags. Returns (tags, indexable)."""
    title = page_title(text)
    noindex = title in NOINDEX_TITLES
    if v is final:
        canonical = v.url(rel)
    else:
        # Older versions point search engines at the same page in the final
        # version, so the three copies don't compete.
        same = final._resolve_local(rel)
        canonical = final.url(same) if same else v.url(rel)
    tags = f'<link rel="canonical" href="{html.escape(canonical)}">'
    if noindex:
        tags += '<meta name="robots" content="noindex">'
    if not re.search(r'<meta[^>]+name=["\']description["\']', text, re.I):
        if v is final and rel == "index.html":
            desc = HOME_DESCRIPTION
        elif rel.startswith("gallery2/"):
            # Gallery page text is mostly menus; the title is the photo/album name.
            desc = f"{title}, from {NAME}'s photo gallery on CircuitMaestro.com." if title else None
        else:
            desc = describe(text)
        if desc:
            tags += f'<meta name="description" content="{html.escape(desc)}">'
    return tags, (not noindex and canonical == v.url(rel))


def add_to_head(text: str, tags: str) -> str:
    if re.search(r"<head[^>]*>", text, re.I):
        return re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + tags, text, count=1, flags=re.I)
    if re.search(r"<html[^>]*>", text, re.I):
        return re.sub(r"(<html[^>]*>)", lambda m: m.group(1) + "<head>" + tags + "</head>",
                      text, count=1, flags=re.I)
    return "<head>" + tags + "</head>" + text


def inject(text: str, bar: str, assets: str, seo: str, frame_banner_name: str | None) -> str:
    if frame_banner_name:
        # Wrap the original frameset in an outer one with a banner frame on top.
        m = re.search(r"<frameset", text, re.I)
        end = text.lower().rfind("</frameset>")
        inner = text[m.start(): end + len("</frameset>")]
        outer = (
            '<frameset rows="20,*" border="0" frameborder="0">'
            f'<frame src="{frame_banner_name}" name="im-bar" scrolling="no" noresize>'
            f"{inner}</frameset>"
        )
        text = text[: m.start()] + outer + text[end + len("</frameset>"):]
        return add_to_head(text, seo)

    text = add_to_head(text, seo + assets)
    if re.search(r"<body[^>]*>", text, re.I):
        text = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + bar, text, count=1, flags=re.I)
    else:
        text = bar + text
    return text


def process_html(text: str, v: Version, rel: str, versions, final: Version):
    # Derek's address no longer reaches him: keep the link, but have it
    # explain that (handled by banner.js) instead of opening a mail client.
    text = MAILTO_RE.sub(
        ' href="#" data-im-email title="Derek\'s email address is no longer active"', text
    )
    text = ATTR_RE.sub(
        lambda m: m.group(1) + m.group(2) + rewrite_url(m.group(3), v, rel) + m.group(2), text
    )
    text = ATTR_UNQUOTED_RE.sub(
        lambda m: m.group(1) + '"' + rewrite_url(m.group(2), v, rel) + '"', text
    )
    text = CSS_URL_RE.sub(
        lambda m: f'url("{rewrite_url(m.group(2), v, rel)}")', text
    )
    up = v.up(rel)
    bar = picker_html(v, rel, versions)
    assets = asset_tags(up)
    seo, indexable = seo_tags(v, rel, text, final)
    frame_page = None
    if re.search(r"<frameset", text, re.I):
        frame_page = Path(rel).stem + ".memoriam.html"
    out = inject(text, bar, assets, seo, frame_page)
    extra = None
    if frame_page:
        extra = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            '<meta name="robots" content="noindex">'
            + assets.replace(" defer", "")
            + "</head><body class='im-frame'>"
            + bar
            + "</body></html>"
        )
    return out, extra, indexable


NOT_ARCHIVED_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Page not archived</title></head>
<body style="margin:0;font:16px/1.5 Georgia,serif;background:#f0f0f0;color:#333">
<div style="max-width:560px;margin:15vh auto;padding:0 16px;text-align:center">
<h1 style="font-weight:normal">Page not archived</h1>
<p>The Internet Archive only saved a placeholder from the old web host for
this page, so its contents are lost.</p>
<p><a href="{home}">Back to Derek's web file</a></p>
</div></body></html>
"""


def is_host_placeholder(data: bytes) -> bool:
    """The old host's bot-check page ("One moment, please..."), captured by
    the Wayback Machine instead of the real page."""
    return (
        b"wsidchk" in data
        or b"One moment, please" in data
        or b"<title>Captcha</title>" in data  # the host's reCAPTCHA wall
    )


def decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def clean_output(out_dir: Path):
    """Remove everything the build generates, keeping hand-maintained files."""
    if not (out_dir / "CNAME").exists():
        sys.exit(f"refusing to clean {out_dir}: no CNAME, is this the Pages folder?")
    for p in out_dir.iterdir():
        if p.name in KEEP_IN_OUT:
            continue
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()


def write_sitemap(out_dir: Path, urls: list[str]):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in sorted(set(urls)):
        lines.append(f"  <url><loc>{html.escape(u)}</loc></url>")
    lines.append("</urlset>")
    (out_dir / "sitemap.xml").write_text("\n".join(lines) + "\n")
    (out_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n")


def main():
    raw_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    versions = {key: Version(key, prefix, raw_dir / key) for key, prefix, _ in VERSIONS}
    order = [key for key, _, _ in VERSIONS]
    for i, key in enumerate(order):
        versions[key].fallbacks = [versions[k] for k in order[i + 1:]]
    final = versions[order[-1]]

    clean_output(out_dir)
    sitemap = []
    for v in versions.values():
        dst_root = out_dir / v.prefix if v.prefix else out_dir
        queue = list(v.files)
        done = set()
        while queue:
            rel = queue.pop(0)
            if rel in done:
                continue
            done.add(rel)
            n_borrowed = len(v.borrowed)
            src = v.files[rel]
            dst = dst_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            ext = os.path.splitext(rel)[1].lower()  # published name, not the .php download
            if ext in HTML_EXT:
                data = src.read_bytes()
                if is_host_placeholder(data):
                    data = NOT_ARCHIVED_PAGE.format(home=v.up(rel) or "./").encode()
                text, extra, indexable = process_html(decode(data), v, rel, versions, final)
                dst.write_text(text, encoding="utf-8")
                if extra:
                    (dst.parent / (Path(rel).stem + ".memoriam.html")).write_text(
                        extra, encoding="utf-8"
                    )
                if indexable and v is final:
                    sitemap.append(v.url(rel))
            elif ext == ".css":
                text = decode(src.read_bytes())
                text = CSS_URL_RE.sub(
                    lambda m: f'url("{rewrite_url(m.group(2), v, rel)}")', text
                )
                dst.write_text(text, encoding="utf-8")
            elif is_host_placeholder(src.read_bytes()):
                continue  # only the host's bot-check was archived
            else:
                shutil.copy2(src, dst)
            # Files borrowed while rewriting this one need processing too.
            queue.extend(v.borrowed[n_borrowed:])
        where = f"/{v.prefix}/" if v.prefix else "/"
        print(f"{v.key} -> {where}: {len(v.files)} files "
              f"({len(v.borrowed)} borrowed from later snapshots)")
    write_sitemap(out_dir, sitemap)
    print(f"sitemap.xml: {len(set(sitemap))} URLs")


if __name__ == "__main__":
    main()
