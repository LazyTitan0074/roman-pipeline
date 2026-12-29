"""Small file I/O helpers: atomic writes and JSONL appends.

All text writes go through ``atomic_write_text`` so a crash or interruption can
never leave a truncated verdict, registry, or project data file behind.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> Path:
    """Write ``content`` to ``path`` atomically, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def atomic_write_json(path: Path, data: Any, indent: int = 2) -> Path:
    """Serialize ``data`` as UTF-8 JSON and write it atomically."""
    return atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=indent) + "\n")


def read_json_or_default(path: Path, default: Any) -> Any:
    """Read JSON from ``path``, returning ``default`` if missing or invalid."""
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def append_jsonl(path: Path, record: dict[str, Any], encoding: str = "utf-8") -> Path:
    """Append one JSON line atomically (open/append of a single small write)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with path.open("a", encoding=encoding) as handle:
        handle.write(line)
    return path


def project_title(settings) -> str:
    """Book title from project_data.json, falling back to the project name."""
    for candidate in (
        Path(settings.base_dir) / settings.project_name / "project_data.json",
        Path(settings.base_dir) / "project_data.json",
    ):
        if candidate.is_file():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if data.get("title"):
                    return str(data["title"]).strip()
            except (OSError, ValueError):
                pass
    return settings.project_name.replace("_", " ").title()
