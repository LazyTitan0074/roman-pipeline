"""Log viewing utilities."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .io_utils import append_jsonl

console = Console()


def append_cost_entry(
    base_dir: Path,
    *,
    stage: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cost_usd: float = 0.0,
    chapter: int | None = None,
) -> Path:
    """Append a token/cost record to cost_log.jsonl."""
    record = {
        "at": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "model": model,
        "chapter": chapter,
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "total_tokens": int(prompt_tokens) + int(completion_tokens),
        "cost_usd": round(float(cost_usd), 8),
    }
    return append_jsonl(base_dir / "cost_log.jsonl", record)


def summarize_costs(base_dir: Path, chapter: int | None = None) -> dict[str, object]:
    """Aggregate token and USD totals from cost_log.jsonl."""
    cost_log = base_dir / "cost_log.jsonl"
    summary = {
        "entries": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
        "by_model": {},
    }
    if not cost_log.exists():
        return summary
    by_model: dict[str, dict[str, float | int]] = {}
    for line in cost_log.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if chapter is not None and entry.get("chapter") != chapter:
            continue
        pt = int(entry.get("prompt_tokens", 0))
        ct = int(entry.get("completion_tokens", 0))
        tt = int(entry.get("total_tokens", pt + ct))
        cu = float(entry.get("cost_usd", 0.0))
        summary["entries"] = int(summary["entries"]) + 1
        summary["prompt_tokens"] = int(summary["prompt_tokens"]) + pt
        summary["completion_tokens"] = int(summary["completion_tokens"]) + ct
        summary["total_tokens"] = int(summary["total_tokens"]) + tt
        summary["cost_usd"] = round(float(summary["cost_usd"]) + cu, 8)
        m = str(entry.get("model", "unknown"))
        bucket = by_model.setdefault(m, {"entries": 0, "total_tokens": 0, "cost_usd": 0.0})
        bucket["entries"] = int(bucket["entries"]) + 1
        bucket["total_tokens"] = int(bucket["total_tokens"]) + tt
        bucket["cost_usd"] = round(float(bucket["cost_usd"]) + cu, 8)
    summary["by_model"] = by_model
    return summary


def show_logs(
    base_dir: Path,
    chapter: int | None = None,
    limit: int = 20,
    show_costs: bool = False,
) -> None:
    """Show retry and canon logs."""

    # Retry log
    retry_log = base_dir / "retry_log.jsonl"
    if retry_log.exists():
        console.print("\n[bold cyan]Retry Log[/bold cyan]")
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Ch", style="yellow", width=4)
        table.add_column("Attempt", width=8)
        table.add_column("Writer", style="green")
        table.add_column("Verdict", width=8)
        table.add_column("Violations", width=10)
        table.add_column("Time", width=20)

        lines = retry_log.read_text(encoding="utf-8").strip().split("\n")
        for line in lines[-limit:]:
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if chapter is not None and entry.get("chapter") != chapter:
                    continue
                verdict_style = "green" if entry.get("verdict") == "PASS" else "red"
                table.add_row(
                    str(entry.get("chapter", "")),
                    str(entry.get("attempt", "")),
                    entry.get("writer", "")[:40],
                    f"[{verdict_style}]{entry.get('verdict', '')}[/{verdict_style}]",
                    str(entry.get("violations", "")),
                    entry.get("at", "")[:19].replace("T", " "),
                )
            except json.JSONDecodeError:
                pass
        console.print(table)
    else:
        console.print("[dim]No retry_log.jsonl found[/dim]")

    # Canon registry
    registry = base_dir / "canon_registry.json"
    if registry.exists():
        console.print("\n[bold cyan]Canon Registry[/bold cyan]")
        import json as json_lib

        reg = json_lib.loads(registry.read_text(encoding="utf-8"))
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Ch", style="yellow", width=4)
        table.add_column("Status", width=10)
        table.add_column("Reviewer", style="green", width=30)
        table.add_column("Violations", width=10)

        for ch_str, data in sorted(reg.get("chapters", {}).items(), key=lambda x: int(x[0])):
            ch_num = int(ch_str)
            if chapter is not None and ch_num != chapter:
                continue
            status = data.get("status", "UNKNOWN")
            status_style = "green" if status == "pass" else "red"
            table.add_row(
                ch_str,
                f"[{status_style}]{status}[/{status_style}]",
                data.get("reviewer", "")[:30],
                str(data.get("violations", "")),
            )
        console.print(table)
    else:
        console.print("[dim]No canon_registry.json found[/dim]")

    # Canon log (detailed)
    canon_log = base_dir / "canon_log.jsonl"
    if canon_log.exists() and chapter is not None:
        console.print(f"\n[bold cyan]Canon Log (Chapter {chapter})[/bold cyan]")
        lines = canon_log.read_text(encoding="utf-8").strip().split("\n")
        for line in lines[-10:]:  # last 10 entries for this chapter
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if entry.get("chapter") != chapter:
                    continue
                console.print(f"  Writer: {entry.get('writer')}")
                console.print(f"  Reviewer: {entry.get('reviewer')}")
                console.print(f"  Pass: {entry.get('pass')}")
                for v in entry.get("violations", []):
                    console.print(
                        f"    [red]Violation[/red] [{v.get('fact')}]: {v.get('why')[:100]}"
                    )
                console.print(f"  Time: {entry.get('at')[:19].replace('T', ' ')}")
                console.print()
            except json.JSONDecodeError:
                pass


    if show_costs:
        summary = summarize_costs(base_dir, chapter=chapter)
        console.print("\n[bold cyan]Cost / Token Summary[/bold cyan]")
        if not summary["entries"]:
            console.print("[dim]No cost_log.jsonl entries found[/dim]")
        else:
            console.print(
                f"  Entries: {summary['entries']} | Tokens: {summary['total_tokens']} "
                f"(prompt: {summary['prompt_tokens']}, completion: {summary['completion_tokens']}) | "
                f"Cost: ${summary['cost_usd']:.6f}"
            )


if __name__ == "__main__":
    from .config import get_settings

    settings = get_settings()
    show_logs(settings.base_dir)
