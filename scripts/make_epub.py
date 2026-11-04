"""Generate a valid EPUB 2 from manuscript_official.md (stdlib only)."""
from __future__ import annotations

import html
import re
import uuid
import zipfile
from pathlib import Path

AUTHOR_DEFAULT = "L. T."
LANG = "en"


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    return text


def _md_to_body(md: str) -> str:
    out = []
    for line in md.split("\n"):
        s = line.strip()
        if not s:
            continue
        if s == "---":
            out.append("<hr/>")
            continue
        if re.match(r"^#{0,4}\s*\*{0,2}Scene \d+.*$", s):
            out.append('<p style="text-align:center">* * *</p>')
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            level = min(len(m.group(1)) + 1, 4)
            label = m.group(2).strip("*").strip()
            out.append("<h%d>%s</h%d>" % (level, _inline(label), level))
            continue
        out.append("<p>" + _inline(s) + "</p>")
    return "\n".join(out)


def _split_chapters(src: str):
    # Try H2 format first: ## Chapter N: Title
    chunks = re.split(
        r"(?m)^##\s+\*{0,2}Chapter\s+(\d+):\s*(.+?)\*{0,2}\s*$", src
    )
    if len(chunks) == 1:
        # Fall back to H1 format: # Title — Chapter N: Title
        chunks = re.split(
            r"(?m)^#{1,3}\s+.+?\s*—\s*Chapter\s+(\d+):\s*(.+?)\s*$", src
        )
    front = chunks[0].strip()
    chapters = []
    i = 1
    while i < len(chunks):
        number, title, body = chunks[i], chunks[i + 1], chunks[i + 2]
        chapters.append(
            (
                "ch%02d" % int(number),
                "Chapter %s: %s" % (number, title.strip()),
                "## Chapter %s: %s\n\n%s" % (number, title.strip(), body),
            )
        )
        i += 3
    return front, chapters


def _book_title(base: Path, project_name: str) -> str:
    import json

    for candidate in (
        base / project_name / "project_data.json",
        base / "project_data.json",
    ):
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if data.get("title"):
                    return str(data["title"]).strip()
            except (OSError, ValueError):
                pass
    return project_name.replace("_", " ").title()


def generate_epub(
    base,
    project_name: str,
    num_chapters: int,
    title: str | None = None,
    author: str = AUTHOR_DEFAULT,
) -> Path:
    """Build ``publish/<Title>.epub`` from the assembled manuscript."""
    base = Path(base)
    src_path = base / "manuscript_official.md"
    if not src_path.exists():
        src_path = base / "manuscript.md"
    if not src_path.exists():
        raise FileNotFoundError(
            "No manuscript found. Run `roman-pipeline build --target manuscript` first."
        )

    src = src_path.read_text(encoding="utf-8")
    book_title = title or _book_title(base, project_name)
    front, chapters = _split_chapters(src)
    if len(chapters) != num_chapters:
        raise ValueError(
            "expected %d chapters, found %d in %s"
            % (num_chapters, len(chapters), src_path)
        )

    files = [("title", "Title Page", front)]
    files.extend(chapters)

    outdir = base / "publish"
    outdir.mkdir(parents=True, exist_ok=True)
    safe_title = re.sub(r"[^A-Za-z0-9]+", "_", book_title).strip("_") or "book"
    epub = outdir / (safe_title + ".epub")

    cover_src = next(
        (
            p
            for p in (
                outdir / "cover_front_final.png",
                outdir / "cover_front.png",
            )
            if p.exists()
        ),
        None,
    )
    cover_bytes = cover_src.read_bytes() if cover_src else None

    book_id = str(uuid.uuid4())
    css = (
        "body{font-family:serif;line-height:1.5;margin:5%}"
        "h1{text-align:center}h2{margin-top:2em}hr{margin:2em 20%}"
    )
    manifest = "".join(
        '<item id="%s" href="%s.xhtml" media-type="application/xhtml+xml"/>\n'
        % (fid, fid)
        for fid, _, _ in files
    ) + (
        '<item id="css" href="style.css" media-type="text/css"/>\n'
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
    )
    if cover_bytes:
        manifest += (
            '<item id="cover-image" href="cover.png" media-type="image/png"/>\n'
        )
        manifest = manifest.replace(
            '<item id="title"',
            '<item id="coverpage" href="cover.xhtml" '
            'media-type="application/xhtml+xml"/>\n<item id="title"',
        )

    spine = "".join('<itemref idref="%s"/>\n' % fid for fid, _, _ in files)
    nav = "".join(
        '<navPoint id="n%s" playOrder="%d"><navLabel><text>%s</text></navLabel>'
        '<content src="%s.xhtml"/></navPoint>\n'
        % (k, k, html.escape(nav_title), fid)
        for k, (fid, nav_title, _) in enumerate(files, 1)
    )
    if cover_bytes:
        spine = '<itemref idref="coverpage"/>\n' + spine
        nav = (
            '<navPoint id="n0" playOrder="0"><navLabel><text>Cover</text></navLabel>'
            '<content src="cover.xhtml"/></navPoint>\n' + nav
        )

    opf = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="bookid" version="2.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>%(title)s</dc:title>
<dc:creator>%(author)s</dc:creator>
<dc:language>%(lang)s</dc:language>
<dc:identifier id="bookid">urn:uuid:%(bid)s</dc:identifier>
<meta name="cover" content="cover-image"/>
</metadata>
<manifest>
%(manifest)s</manifest>
<spine toc="ncx">
%(spine)s</spine>
</package>""" % {
        "title": html.escape(book_title),
        "author": html.escape(author),
        "lang": LANG,
        "bid": book_id,
        "manifest": manifest,
        "spine": spine,
    }

    ncx = """<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="urn:uuid:%s"/></head>
<docTitle><text>%s</text></docTitle>
<navMap>
%s</navMap>
</ncx>""" % (book_id, html.escape(book_title), nav)

    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""

    page = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>%s</body></html>"""

    with zipfile.ZipFile(epub, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/toc.ncx", ncx, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", css, compress_type=zipfile.ZIP_DEFLATED)
        for fid, page_title, md in files:
            z.writestr(
                "OEBPS/%s.xhtml" % fid,
                page % (html.escape(page_title), _md_to_body(md)),
                compress_type=zipfile.ZIP_DEFLATED,
            )
        if cover_bytes:
            z.writestr("OEBPS/cover.png", cover_bytes, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr(
                "OEBPS/cover.xhtml",
                page
                % (
                    "Cover",
                    '<div style="text-align:center"><img src="cover.png" alt="cover" '
                    'style="max-width:100%%"/></div>',
                ),
                compress_type=zipfile.ZIP_DEFLATED,
            )

    with zipfile.ZipFile(epub) as z:
        names = z.namelist()
        assert names[0] == "mimetype", names[:3]
        import xml.dom.minidom as minidom

        minidom.parseString(z.read("OEBPS/content.opf"))
        minidom.parseString(z.read("OEBPS/toc.ncx"))
        for fid, _, _ in files:
            minidom.parseString(z.read("OEBPS/%s.xhtml" % fid))

    print(
        "EPUB valid: %s (%d bytes, %d files, %d chapters)"
        % (epub, epub.stat().st_size, len(names), len(chapters))
    )
    return epub
