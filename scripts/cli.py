"""Unified CLI for roman-pipeline. Single entry point for all operations."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.console import Console
from rich.table import Table

if TYPE_CHECKING:
    from .config import Settings

# Global CLI runtime state (set by callback)
_CLI_STATE: dict[str, object] = {
    "project": None,
    "json": False,
}


# Lazy imports - avoid triggering config validation at import time
def _validate_env_or_die():
    from .config import validate_env_or_die

    return validate_env_or_die()


def _find_project_root() -> Path:
    """Find the project directory by looking for .env file in current, parent, or subdirectories."""
    # If ROMAN_PIPELINE_ENV_FILE is set, use its directory
    env_file_path = os.getenv("ROMAN_PIPELINE_ENV_FILE")
    if env_file_path:
        env_file = Path(env_file_path).expanduser().resolve()
        if env_file.exists():
            return env_file.parent

    # Check current directory and parents
    for path in [Path.cwd()] + list(Path.cwd().parents):
        env_file = path / ".env"
        if env_file.exists():
            try:
                content = env_file.read_text(encoding="utf-8")
                if "PROJECT_NAME" in content or "WRITER_MODEL" in content:
                    return path
            except Exception:
                pass

    # Check subdirectories (project folders)
    for subdir in Path.cwd().iterdir():
        if subdir.is_dir() and not subdir.name.startswith("."):
            env_file = subdir / ".env"
            if env_file.exists():
                try:
                    content = env_file.read_text(encoding="utf-8")
                    if "PROJECT_NAME" in content or "WRITER_MODEL" in content:
                        return subdir
                except Exception:
                    pass

    return Path.cwd()


def _chdir_to_project():
    """Change to explicit --project directory or auto-discovered project root."""
    explicit = _CLI_STATE.get("project")
    if explicit is not None:
        target = Path(str(explicit)).expanduser().resolve()
        if target.is_file():
            os.environ["ROMAN_PIPELINE_ENV_FILE"] = str(target)
            project_root = target.parent
        elif target.is_dir():
            env_file = target / ".env"
            if env_file.is_file():
                os.environ["ROMAN_PIPELINE_ENV_FILE"] = str(env_file)
            project_root = target
        else:
            console.print(f"[red]Project path not found: {target}[/red]")
            raise typer.Exit(code=1)
        if project_root != Path.cwd():
            os.chdir(project_root)
        return

    project_root = _find_project_root()
    if project_root != Path.cwd():
        os.chdir(project_root)
        if not _CLI_STATE.get("json"):
            print(f"[dim]Changed to project directory: {project_root}[/dim]")


app = typer.Typer(
    name="roman-pipeline",
    help="AI-driven novel production pipeline",
    add_completion=False,
    no_args_is_help=True,
)
console = Console()


# ─── Helpers ───
def _settings() -> "Settings":
    return _validate_env_or_die()


def _print_config() -> None:
    s = _settings()
    if _CLI_STATE.get("json"):
        payload = {
            "base_dir": str(s.base_dir),
            "proj_dir": str(s.proj_dir),
            "project_name": s.project_name,
            "num_chapters": s.num_chapters,
            "writer_provider": s.writer_provider,
            "writer_model": s.writer_model,
            "reviewer_primary": s.reviewer_primary,
            "max_attempts": s.max_attempts,
        }
        typer.echo(json.dumps(payload, indent=2))
        return
    table = Table(title="Pipeline Configuration", show_header=True, header_style="bold cyan")
    table.add_column("Setting", style="yellow")
    table.add_column("Value", style="green")
    table.add_row("BASE_DIR", str(s.base_dir))
    table.add_row("PROJ_DIR", str(s.proj_dir))
    table.add_row("PROJECT_NAME", s.project_name)
    table.add_row("NUM_CHAPTERS", str(s.num_chapters))
    table.add_row("WRITER", f"{s.writer_provider}/{s.writer_model}")
    table.add_row("REVIEWER_PRIMARY", s.reviewer_primary)
    table.add_row("MAX_ATTEMPTS", str(s.max_attempts))
    console.print(table)


# ─── Commands ───
@app.command()
def config() -> None:
    """Show current configuration."""
    _chdir_to_project()
    _print_config()


@app.command()
def init(
    name: str = typer.Argument(..., help="Project name (folder name)"),
    target: Path = typer.Option(Path("."), "--target", "-t", help="Target directory"),
    title: str | None = typer.Option(None, "--title", help="Book title (defaults to name)"),
    genre: str = typer.Option("Fantasy", "--genre", "-g", help="Genre"),
    language: str = typer.Option("English", "--language", "-l", help="Language"),
    author: str = typer.Option("Author Name", "--author", "-a", help="Author name"),
    num_chapters: int = typer.Option(10, "--chapters", "-c", help="Number of chapters"),
) -> None:
    """Create a new project from templates."""
    from scripts.init_project import create_project

    create_project(
        name, target, title or name.replace("_", " ").title(), genre, language, author, num_chapters
    )


@app.command()
def chapter(
    n: int = typer.Argument(..., help="Chapter number (1-based)"),
    max_attempts: int = typer.Option(
        None, "--max-attempts", "-m", help="Override max retry attempts"
    ),
) -> None:
    """Run production for one chapter: sync → write → canon check → retry."""
    _chdir_to_project()
    from scripts.capitol_runner import run_chapter

    s = _settings()
    attempts = max_attempts or s.max_attempts
    run_chapter(n, attempts, s)


@app.command()
def check(
    n: int = typer.Argument(..., help="Chapter number to verify"),
    writer: str = typer.Option("unknown", "--writer", "-w", help="Writer model identifier"),
    fresh: bool = typer.Option(
        False, "--fresh", help="Bypass the verdict cache (forces API calls)"
    ),
) -> None:
    """Run canon check on an existing chapter."""
    _chdir_to_project()
    from scripts.canon_check import check_chapter

    s = _settings()
    result = check_chapter(n, writer, s, use_cache=not fresh, quiet=bool(_CLI_STATE.get("json")))
    if _CLI_STATE.get("json"):
        typer.echo(json.dumps(result, indent=2, default=str))
    if not result.get("pass"):
        raise typer.Exit(code=1)


@app.command()
def build(
    target: str = typer.Option(
        "all", "--target", "-t", help="Target: manuscript | format | epub | all"
    ),
) -> None:
    """Build manuscript, format, and/or EPUB."""
    _chdir_to_project()
    from scripts.build import ManuscriptBuilder

    s = _settings()
    builder = ManuscriptBuilder(s)

    if target in ("manuscript", "all"):
        console.print("[cyan]Assembling manuscript...[/cyan]")
        builder.assemble()

    if target in ("format", "all"):
        console.print("[cyan]Formatting official manuscript...[/cyan]")
        builder.format_official()

    if target in ("epub", "all"):
        console.print("[cyan]Generating EPUB...[/cyan]")
        builder.make_epub()

    console.print("[green]Build complete![/green]")


@app.command()
def sync() -> None:
    """Sync all project data: scenes, outline, worldbuilding → LibriScribe project_data.json."""
    _chdir_to_project()
    from scripts.sync_all import sync_all

    s = _settings()
    sync_all(s)


@app.command()
def verify(
    check: str = typer.Option(
        "all", "--check", "-c", help="What to verify: struct | build | epub | review | all"
    ),
) -> None:
    """Run verification checks."""
    _chdir_to_project()
    from scripts.verify import run_verification

    s = _settings()
    run_verification(check, s, json_output=bool(_CLI_STATE.get("json")))


@app.command()
def logs(
    chapter: int | None = typer.Option(None, "--chapter", "-ch", help="Filter by chapter"),
    limit: int = typer.Option(20, "--limit", "-l", help="Number of entries to show"),
    costs: bool = typer.Option(False, "--costs", help="Include cost/token summary"),
) -> None:
    """Show retry / canon logs."""
    _chdir_to_project()
    from scripts.logs import show_logs, summarize_costs

    s = _settings()
    if _CLI_STATE.get("json"):
        payload: dict[str, object] = {
            "base_dir": str(s.base_dir),
            "costs": summarize_costs(s.base_dir, chapter=chapter),
        }
        typer.echo(json.dumps(payload, indent=2))
        return
    show_logs(s.base_dir, chapter, limit, show_costs=costs)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    project: Path | None = typer.Option(
        None, "--project", "-p", help="Explicit project directory or .env file"
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Emit machine-readable JSON output where supported"
    ),
) -> None:
    _CLI_STATE["project"] = project
    _CLI_STATE["json"] = json_output
    if ctx.invoked_subcommand is None:
        _chdir_to_project()
        _print_config()
        if not json_output:
            console.print("\n[dim]Use --help for commands[/dim]")


if __name__ == "__main__":
    app()
