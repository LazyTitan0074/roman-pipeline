"""Compatibility shim: character sync lives in scripts.sync_all."""

from __future__ import annotations

from .config import validate_env_or_die
from .sync_all import sync_chars

__all__ = ["sync_chars"]

if __name__ == "__main__":
    sync_chars(validate_env_or_die())
