"""Load and validate YAML crawl configuration."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


_REQUIRED_TOP_LEVEL = {"site_name", "profile", "seed_urls"}


def load_config(config_path: str | Path) -> dict[str, Any]:
    """
    Load a YAML config file, apply environment variable overrides, and validate.

    Raises:
        FileNotFoundError: if config_path does not exist.
        ValueError: if required keys are missing.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as fh:
        cfg: dict[str, Any] = yaml.safe_load(fh) or {}

    _validate(cfg)
    _apply_defaults(cfg)
    return cfg


def merge_overrides(cfg: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """
    Shallow-merge CLI overrides into config.
    Only non-None override values are applied.
    """
    result = dict(cfg)
    for key, value in overrides.items():
        if value is None:
            continue
        # Support dot-notation keys like "crawl.concurrency"
        if "." in key:
            parts = key.split(".", 1)
            section = parts[0]
            subkey = parts[1]
            result.setdefault(section, {})
            result[section] = dict(result[section])
            result[section][subkey] = value
        else:
            result[key] = value
    return result


def _validate(cfg: dict[str, Any]) -> None:
    missing = _REQUIRED_TOP_LEVEL - set(cfg.keys())
    if missing:
        raise ValueError(f"Config is missing required keys: {missing}")
    if not isinstance(cfg.get("seed_urls"), list) or not cfg["seed_urls"]:
        raise ValueError("Config 'seed_urls' must be a non-empty list")


def _apply_defaults(cfg: dict[str, Any]) -> None:
    cfg.setdefault("url_rules", {})
    cfg["url_rules"].setdefault("allowed_domains", [])
    cfg["url_rules"].setdefault("include", [])
    cfg["url_rules"].setdefault("exclude", [])

    cfg.setdefault("navigation", {})
    cfg["navigation"].setdefault("strategy", "in_page_links")
    cfg["navigation"].setdefault("toc_selector",
        "nav[aria-label='Table of contents'] a, .toc a, #side-doc-outline a")

    cfg.setdefault("extraction", {})
    cfg["extraction"].setdefault("preferred", "html_to_md")
    cfg["extraction"].setdefault("content_ready_selector",
        "main article, div#main-content, main .content")
    cfg["extraction"].setdefault("copy_markdown", {})
    cfg["extraction"]["copy_markdown"].setdefault("button_selector",
        "button[aria-label*='Copy']")
    cfg["extraction"].setdefault("html_to_md", {})
    cfg["extraction"]["html_to_md"].setdefault("article_selector",
        "main article, div#main-content, main .content")
    cfg["extraction"]["html_to_md"].setdefault("remove_selectors", [])

    cfg.setdefault("output", {})
    cfg["output"].setdefault("path_naming", "slug")
    cfg["output"].setdefault("max_filename_length", 120)

    cfg.setdefault("crawl", {})
    cfg["crawl"].setdefault("concurrency", 3)
    cfg["crawl"].setdefault("max_pages", 500)
    cfg["crawl"].setdefault("page_timeout_ms", 30000)
    cfg["crawl"].setdefault("goto_timeout_ms", 60000)
    cfg["crawl"].setdefault("retry", {})
    cfg["crawl"]["retry"].setdefault("max_attempts", 3)
    cfg["crawl"]["retry"].setdefault("backoff_base_ms", 1000)
    cfg["crawl"]["retry"].setdefault("backoff_max_ms", 30000)
