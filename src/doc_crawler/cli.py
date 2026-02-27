"""CLI entry point for doc-crawler."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click
from rich.console import Console

from .config import load_config, merge_overrides
from .crawler import DocCrawler
from .utils.logging import setup_logging

console = Console()


@click.group()
@click.option("--log-level", default="INFO", show_default=True,
              type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
              help="Logging verbosity.")
def main(log_level: str) -> None:
    """doc-crawler: async Playwright documentation crawler."""
    setup_logging(log_level)


@main.command()
@click.option(
    "--config", "-c",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to YAML crawl config.",
)
@click.option(
    "--output-dir", "-o",
    default="output",
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Root directory for crawl output.",
)
@click.option(
    "--max-pages",
    default=None,
    type=int,
    help="Override max_pages from config.",
)
@click.option(
    "--concurrency",
    default=None,
    type=int,
    help="Override crawl.concurrency from config.",
)
@click.option(
    "--headless/--headful",
    default=True,
    show_default=True,
    help="Run browser headless (default) or headed. "
         "Headless is recommended for production: eliminates focus-stealing "
         "between concurrent pages and is faster.",
)
@click.option(
    "--resume",
    is_flag=True,
    default=False,
    help="Skip URLs already saved in manifest.jsonl.",
)
def crawl(
    config: Path,
    output_dir: Path,
    max_pages: int | None,
    concurrency: int | None,
    headless: bool,
    resume: bool,
) -> None:
    """Crawl a documentation site and save Markdown files."""
    try:
        cfg = load_config(config)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc}")
        sys.exit(1)

    # Apply CLI overrides
    overrides: dict = {}
    if max_pages is not None:
        overrides["crawl.max_pages"] = max_pages
    if concurrency is not None:
        overrides["crawl.concurrency"] = concurrency
    cfg = merge_overrides(cfg, overrides)

    console.print(
        f"[bold green]Starting crawl[/bold green] "
        f"site=[cyan]{cfg['site_name']}[/cyan] "
        f"profile=[cyan]{cfg['profile']}[/cyan] "
        f"max_pages=[cyan]{cfg['crawl']['max_pages']}[/cyan] "
        f"concurrency=[cyan]{cfg['crawl']['concurrency']}[/cyan] "
        f"mode=[cyan]{'headless' if headless else 'headful'}[/cyan] "
        f"resume=[cyan]{resume}[/cyan]"
    )

    crawler = DocCrawler(
        config=cfg,
        output_dir=output_dir,
        headful=not headless,
        resume=resume,
    )

    try:
        asyncio.run(crawler.run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user.[/yellow]")
        sys.exit(130)
