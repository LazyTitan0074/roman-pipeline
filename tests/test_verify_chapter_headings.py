"""Regression tests for EPUB verification with markdown headings and HTML entities.

The chapter file starts with `## Chapter N: Title`; the EPUB renders it as
`<h3>Chapter N: Title</h3>` with punctuation HTML-escaped (`'` -> `&#x27;`).
Paragraph extraction must strip markdown heading markers and unescape entities.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from scripts import verify


def test_paragraphs_strip_markdown_heading() -> None:
    body = "The banners rolled down the muddy street while the court watched in silence. " * 3
    chapter = f"## Chapter 1: The Bastard's Sword\n\n{body}\n"
    paragraphs = verify._paragraphs(chapter)
    assert len(paragraphs) == 1
    assert paragraphs[0].startswith("Chapter 1: The Bastard's Sword")


def test_verify_epub_matches_markdown_heading(tmp_path: Path) -> None:
    body = "The banners rolled down the muddy street while the court watched in silence. " * 3
    proj = tmp_path / "book"
    (proj / "chapters").mkdir(parents=True)
    (proj / "publish").mkdir()
    (proj / "chapters" / "chapter_01.md").write_text(
        f"## Chapter 1: The Bastard's Sword\n\n{body}\n", encoding="utf-8"
    )
    epub = proj / "publish" / "book.epub"
    xhtml = (
        '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml">'
        "<body><h3>Chapter 1: The Bastard&#x27;s Sword</h3>"
        f"<p>{body}</p></body></html>"
    )
    with zipfile.ZipFile(epub, "w") as z:
        z.writestr("OEBPS/ch01.xhtml", xhtml)

    class _Settings:
        base_dir = proj
        proj_dir = proj
        num_chapters = 1
        project_name = "book"

    assert verify.verify_epub(_Settings()) is True
