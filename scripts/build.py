"""Unified build system: manuscript assembly, EPUB (deterministic, no AI rewrite)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import Settings, get_settings
from .io_utils import atomic_write_text
from .make_epub import generate_epub


class ManuscriptBuilder:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.proj = settings.proj_dir
        self.base = settings.base_dir
        self.num_chapters = settings.num_chapters

    def _title(self) -> str:
        project_data = self.base / self.settings.project_name / "project_data.json"
        if project_data.exists():
            try:
                data = json.loads(project_data.read_text(encoding="utf-8"))
                if data.get("title"):
                    return str(data["title"])
            except Exception:
                pass
        return self.settings.project_name.replace("_", " ").title()

    def assemble(self) -> Path:
        """Assemble chapters → manuscript.md in base_dir."""
        parts = [f"# {self._title()}\n\n_A novel in {self.num_chapters} chapters._\n"]
        total_words = 0

        for n in range(1, self.num_chapters + 1):
            ch_file = self.proj / "chapters" / f"chapter_{n:02d}.md"
            if not ch_file.exists():
                raise FileNotFoundError(f"Missing chapter {n} at {ch_file}")
            text = ch_file.read_text(encoding="utf-8").strip()
            if not re.search(r"(?m)^#{1,3}\s+.*\bChapter\s+%d\b" % n, text):
                text = f"# {self._title()} — Chapter {n}: Chapter {n}\n\n" + text
            total_words += len(text.split())
            parts.append("\n\n---\n\n" + text)

        ms = "\n".join(parts) + "\n"
        out = atomic_write_text(self.base / "manuscript.md", ms)
        print(f"manuscript: {self.num_chapters}/{self.num_chapters} chapters, {total_words} words")
        return out

    def format_official(self) -> Path:
        """Copy manuscript.md → manuscript_official.md (no AI rewriting)."""
        src = self.base / "manuscript.md"
        if not src.exists():
            raise FileNotFoundError("manuscript.md not found; run assemble first")
        dst = atomic_write_text(
            self.base / "manuscript_official.md", src.read_text(encoding="utf-8")
        )
        print(f"formatted: copied {src} -> {dst}")
        return dst

    def make_epub(self) -> Path:
        """Generate EPUB from formatted manuscript."""
        epub_path = generate_epub(
            self.base, self.settings.project_name, self.num_chapters, title=self._title()
        )
        print(f"EPUB generated: {epub_path}")
        return epub_path


def build_all(settings) -> None:
    """Run complete build pipeline (no cover generation)."""
    builder = ManuscriptBuilder(settings)
    builder.assemble()
    builder.format_official()
    builder.make_epub()
    print("BUILD OK")


if __name__ == "__main__":
    settings = get_settings()
    build_all(settings)
