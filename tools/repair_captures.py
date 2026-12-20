#!/usr/bin/env python3
"""Replace bad files in a wayback_machine_downloader download with the most
recent good capture from the Wayback Machine.

"Bad" means the archive captured something other than the real file: the
old host's "One moment, please..." bot-check page, a file whose bytes don't
match its extension (e.g. a .pdf that is really HTML), or an empty file.

Usage: repair_captures.py <raw_version_dir> <cutoff_timestamp>
       e.g. repair_captures.py raw/2026 20260210123020

Prefers the newest good capture at or before the cutoff; if there is none,
falls back to the oldest good capture after it. Writes a log of what it did
to <raw_version_dir>/../repair-<version>.log.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CDX = "https://web.archive.org/cdx/search/cdx"
MAGIC = {
    ".pdf": b"%PDF", ".gif": b"GIF8", ".png": b"\x89PNG",
    ".jpg": b"\xff\xd8", ".jpeg": b"\xff\xd8", ".zip": b"PK",
}
UA = "archive-repair/1.0"
DELAY = 1.5  # seconds between requests, to stay under rate limits


def is_bad(data: bytes, ext: str) -> str | None:
    if not data:
        return "empty"
    if b"wsidchk" in data or b"One moment, please" in data or b"<title>Captcha</title>" in data:
        return "botcheck"
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        return "wrongtype"
    return None


def get(url: str, tries: int = 6) -> bytes:
    for i in range(tries):
        time.sleep(DELAY)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            wait = 10 * (i + 1)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            wait = 10 * (i + 1)
        print(f"    retry in {wait}s: {url[:100]}", flush=True)
        time.sleep(wait)
    raise RuntimeError(f"giving up on {url}")


def captures(original_url: str):
    q = urllib.parse.urlencode({
        "url": original_url,
        "output": "json",
        "fl": "timestamp,original,digest",
        "filter": "statuscode:200",
    })
    body = get(f"{CDX}?{q}")
    rows = json.loads(body or b"[]")
    return rows[1:] if rows else []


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


def gallery_map():
    """sha256(query)[:12] -> original URL, for gallery2/main.php?... files."""
    q = urllib.parse.urlencode({
        "url": "circuitmaestro.com/gallery2/main.php*",
        "fl": "original",
        "collapse": "urlkey",
    })
    out = {}
    for line in get(f"{CDX}?{q}").decode().splitlines():
        if "?" in line:
            query = line.split("?", 1)[1]
            out[hashlib.sha256(normalize_query(query).encode()).hexdigest()[:12]] = line
    return out


def main():
    root, cutoff = Path(sys.argv[1]), sys.argv[2]
    log_path = root.parent / f"repair-{root.name}.log"
    bad = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.name.startswith("."):
            why = is_bad(p.read_bytes(), p.suffix.lower())
            if why:
                bad.append((p, why))
    print(f"{len(bad)} bad files in {root}", flush=True)

    gmap = gallery_map() if any("main__q" in p.name for p, _ in bad) else {}

    results = []
    for p, why in bad:
        rel = p.relative_to(root).as_posix()
        if "main__q" in p.name:
            h = p.stem.split("main__q", 1)[1]
            url = gmap.get(h)
            if not url:
                results.append((rel, why, "no-url", ""))
                print(f"  ? {rel}: original URL unknown", flush=True)
                continue
        else:
            url = f"http://circuitmaestro.com/{rel}"

        try:
            caps = captures(url)
        except Exception as e:  # noqa: BLE001
            results.append((rel, why, "cdx-error", str(e)))
            print(f"  ! {rel}: CDX error {e}", flush=True)
            continue

        before = sorted((c for c in caps if c[0] <= cutoff), reverse=True)
        after = sorted(c for c in caps if c[0] > cutoff)
        tried_digests = set()
        fixed = None
        for ts, original, digest in before + after:
            if digest in tried_digests:
                continue
            tried_digests.add(digest)
            try:
                data = get(f"https://web.archive.org/web/{ts}id_/{original}")
            except Exception:  # noqa: BLE001
                continue
            if not is_bad(data, p.suffix.lower()):
                p.write_bytes(data)
                fixed = ts
                break
        status = f"fixed@{fixed}" if fixed else "no-good-capture"
        results.append((rel, why, status, f"{len(tried_digests)} versions tried"))
        print(f"  {'+' if fixed else '-'} {rel}: {status} ({len(tried_digests)} versions tried)", flush=True)

    with log_path.open("w") as f:
        for r in results:
            f.write("\t".join(r) + "\n")
    n = sum(r[2].startswith("fixed") for r in results)
    print(f"done: {n}/{len(results)} fixed; log at {log_path}", flush=True)


if __name__ == "__main__":
    main()
