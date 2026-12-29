"""Compatibility shim: the single canon-check implementation lives in scripts.canon_check."""

from __future__ import annotations

from .canon_check import (
    BaseReviewer,
    CanonChecker,
    CanonFact,
    FlashLiteReviewer,
    GroqReviewer,
    MistralReviewer,
    OllamaReviewer,
    Reviewer,
    Verdict,
    VerdictParseError,
    Violation,
    is_hedge,
    log_verdict,
    parse_canon_md,
    parse_verdict,
    parse_verdict_strict,
    print_verdict,
    select_reviewers,
    validate_canon_md,
    validate_violations_with_llm,
)

__all__ = [
    "BaseReviewer",
    "CanonChecker",
    "CanonFact",
    "FlashLiteReviewer",
    "GroqReviewer",
    "MistralReviewer",
    "OllamaReviewer",
    "Reviewer",
    "Verdict",
    "VerdictParseError",
    "Violation",
    "is_hedge",
    "log_verdict",
    "parse_canon_md",
    "parse_verdict",
    "parse_verdict_strict",
    "print_verdict",
    "select_reviewers",
    "validate_canon_md",
    "validate_violations_with_llm",
]
