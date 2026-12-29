"""Sync project source files into LibriScribe's project_data.json.

Uses only Settings paths (no hardcoded Windows drives) and has no side effects
at import time. Available sources: scenes.json, outline.md, world.json,
characters.json. Missing sources are skipped with a message.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import Settings, get_settings, validate_env_or_die
from .io_utils import atomic_write_json, read_json_or_default

SCENE_FIELDS = ("scene_number", "summary", "characters", "setting", "goal", "emotional_beat")


def _find_source(settings: Settings, name: str) -> Path | None:
    for root in (settings.base_dir, settings.proj_dir):
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def _target_path(settings: Settings) -> Path:
    for candidate in (
        settings.base_dir / "project_data.json",
        settings.proj_dir / "project_data.json",
        settings.proj_dir / settings.project_name / "project_data.json",
    ):
        if candidate.is_file():
            return candidate
    return settings.base_dir / "project_data.json"


def sync_chars(settings: Settings | None = None) -> dict[str, Any]:
    """Sync characters.json into project_data.json; return the embedded roster."""
    cfg = settings or get_settings()
    source = _find_source(cfg, "characters.json")
    if source is None:
        print("sync chars: no characters.json found, skipping")
        return {}
    data = json.loads(source.read_text(encoding="utf-8"))
    chars = data["characters"] if isinstance(data, dict) and "characters" in data else data
    if isinstance(chars, list):
        roster = {c["name"]: c for c in chars if isinstance(c, dict) and "name" in c}
    elif isinstance(chars, dict):
        roster = dict(chars)
    else:
        raise ValueError(f"Unsupported characters.json format: {source}")

    target = _target_path(cfg)
    project = read_json_or_default(target, {"project_name": cfg.project_name, "chapters": {}})
    project["characters"] = roster
    atomic_write_json(target, project)
    print("embedded roster:", sorted(roster.keys()))
    return roster


def sync_all(settings: Settings | None = None) -> Path:
    """Sync scenes, outline, worldbuilding and characters into project_data.json."""
    cfg = settings or get_settings()
    sync_chars(cfg)
    target = _target_path(cfg)
    project = read_json_or_default(
        target,
        {
            "project_name": cfg.project_name,
            "title": cfg.project_name.replace("_", " ").title(),
            "chapters": {},
        },
    )

    scenes_file = _find_source(cfg, "scenes.json")
    if scenes_file is not None:
        disk = json.loads(scenes_file.read_text(encoding="utf-8"))
        if isinstance(disk, dict):
            for ch, scenes in disk.items():
                if ch in project.get("chapters", {}):
                    project["chapters"][ch]["scenes"] = [
                        {
                            field: s.get(field, "" if field != "characters" else [])
                            for field in SCENE_FIELDS
                        }
                        for s in scenes
                        if isinstance(s, dict)
                    ]
            print("scenes synced:", {k: len(v["scenes"]) for k, v in project["chapters"].items()})
        else:
            print("sync scenes: scenes.json is not a chapter map, skipping")
    else:
        print("sync scenes: no scenes.json found, skipping")

    outline_file = _find_source(cfg, "outline.md")
    if outline_file is not None:
        project["outline"] = outline_file.read_text(encoding="utf-8")
        print("outline synced:", outline_file)
    else:
        print("sync outline: no outline.md found, skipping")

    world_file = _find_source(cfg, "world.json")
    if world_file is not None:
        world = json.loads(world_file.read_text(encoding="utf-8"))
        project["worldbuilding"] = (
            world["worldbuilding"]
            if isinstance(world, dict) and "worldbuilding" in world
            else world
        )
        print("worldbuilding synced:", world_file)
    else:
        print("sync worldbuilding: no world.json found, skipping")

    atomic_write_json(target, project)
    print("project_data synced:", target)
    return target


if __name__ == "__main__":
    sync_all(validate_env_or_die())
