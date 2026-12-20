# circuitmaestro.com

**In Memoriam: Derek Matsunaga**

This repository permanently rehosts *Derek's web file*, the personal site
Derek ran at circuitmaestro.com, as a memorial, so that it doesn't get lost
to time.

Derek built some genuinely cool things and wrote them up in detail: a
cordless caller ID system from 1994, the DataHolster, the MuxBox, the
sCoPilot, an SNTP network clock driven by an Apple remote, along with pages
for his cat Tiger and his cars. He seemed like a cool guy, and it comes
through on every page.

The site is also a time capsule. It's hand-built HTML from the early web:
framesets, GIF buttons, a circuit-board background, a "best viewed at
800x600" note, and badges telling you to get Netscape or Internet Explorer.
Later versions moved to CSS and server-side includes, but kept the same
spirit. It is a shame to lose old-school web design like this, so it is
preserved as it was, not modernized.

## Versions

The site changed over the years, so three snapshots are hosted side by side.
A bar at the top of every page lets you switch between them:

| Version | Path | Era |
| --- | --- | --- |
| 2004 | [`/2004/`](https://circuitmaestro.com/2004/) | The original frames-and-GIF-buttons site |
| 2018 | [`/2018/`](https://circuitmaestro.com/2018/) | The redesign, plus the photo gallery |
| Final | [`/`](https://circuitmaestro.com/) | The site as it last stood, at Derek's original addresses |

The final version lives at the site root, so old links and bookmarks such as
`circuitmaestro.com/Projects/SNTPclock/` still work.

## What's missing

Everything here was recovered from the [Internet Archive's Wayback
Machine](https://web.archive.org/web/*/circuitmaestro.com). Anything it never
captured is gone:

- Most photos in the gallery. Only 28 of them were archived; the rest show a
  "Photo not archived" placeholder.
- The project source code downloads (`.sit` and `.zip` files).
- Two SNTP clock videos.

Derek's old email links have been disabled, since that address no longer
reaches him.

If you have copies of any of the missing files, please open an issue.

## Ownership

I am the current lawful owner of the circuitmaestro.com domain. The site's
content is Derek's and is preserved here in his memory, not as my own work.

## How it's built

The site is static and served by GitHub Pages from `docs/`.

1. Each version was downloaded with
   [wayback-machine-downloader](https://github.com/StrawberryMaster/wayback-machine-downloader)
   (the maintained StrawberryMaster fork), using `--to` to stop at that
   version's date:

   ```sh
   wayback_machine_downloader circuitmaestro.com --to 20041231 -d raw/2004
   wayback_machine_downloader circuitmaestro.com --to 20181231 -d raw/2018
   wayback_machine_downloader circuitmaestro.com --to 20260210123020 -d raw/2026
   ```

2. `tools/repair_captures.py raw/2026 20260210123020` replaces files the
   Wayback Machine only captured as the old host's "One moment, please..."
   bot-check page with the newest real capture.

3. `tools/build_archive.py raw docs` turns those downloads into the site:
   the final version at the root of `docs/`, older ones in `docs/2004/` and
   `docs/2018/`. It makes links relative, fixes filename case for GitHub
   Pages, gives gallery pages and photos proper `.html`/`.jpg` names, borrows
   files that were only archived in a later snapshot, swaps never-archived
   images for the placeholder, adds the memorial bar and version picker, and
   writes search engine metadata (canonical links, descriptions, `sitemap.xml`,
   `robots.txt`). It replaces everything in `docs/` except `CNAME`,
   `.nojekyll`, `404.html`, and `_memoriam/`.

4. `tools/make_placeholder.py docs/_memoriam` draws the placeholder images
   (requires Pillow).

5. `tools/missing_report.py raw docs MISSING.md` regenerates the inventory
   of what's missing, and `tools/external_links.py docs EXTERNAL_LINKS.md`
   the list of outside links and embeds to archive. `tools/serve.py` previews `docs/` locally the way GitHub
   Pages serves it.

## Removal requests

For family, heir, or estate removal requests, reach out to me in writing, or
by email to the address below, and I will oblige. My intention is not to make
money off of the site or to misrepresent Derek; this is purely archival and
memorial.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/contact-dark.png">
  <img src="assets/contact-light.png" width="208" alt="Contact email address (shown as an image)">
</picture>
