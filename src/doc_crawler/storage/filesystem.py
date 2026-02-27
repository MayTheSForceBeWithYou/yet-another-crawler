"""FileSystemStorage: write Markdown files and maintain manifest / failures logs."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..utils.hashing import content_hash
from ..utils.url import url_to_slug, normalize_url

log = logging.getLogger("doc_crawler.storage")


class FileSystemStorage:
    """
    Manages output files for a crawl session.

    Directory layout:
        {output_dir}/{site_name}/
            <slug>.md           — page markdown files
            manifest.jsonl      — one JSON line per successfully saved page
            failures.jsonl      — one JSON line per failed page
    """

    MANIFEST_FILE = "manifest.jsonl"
    FAILURES_FILE = "failures.jsonl"

    def __init__(self, output_dir: str | Path, config: dict[str, Any]) -> None:
        self._config = config
        site_name: str = config["site_name"]
        self._site_dir = Path(output_dir) / site_name
        self._site_dir.mkdir(parents=True, exist_ok=True)
        self._manifest_path = self._site_dir / self.MANIFEST_FILE
        self._failures_path = self._site_dir / self.FAILURES_FILE

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def write_page(
        self,
        url: str,
        normalized_url: str,
        title: str,
        markdown: str,
        extractor: str,
        elapsed_ms: float,
        hash_: str | None = None,
    ) -> Path:
        """
        Write a Markdown file with YAML front matter and append to manifest.

        Returns the output path.
        """
        hash_ = hash_ or content_hash(markdown)
        output_path = self._output_path(normalized_url)

        front_matter = self._build_front_matter(url, title, hash_, extractor)
        full_content = front_matter + "\n" + markdown + "\n"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(full_content, encoding="utf-8")
        log.debug("Wrote %s → %s", url, output_path)

        self._append_manifest(
            {
                "url": url,
                "normalized_url": normalized_url,
                "output_path": str(output_path),
                "title": title,
                "status": "ok",
                "error": None,
                "elapsed_ms": round(elapsed_ms, 1),
                "content_hash": hash_,
                "extractor": extractor,
            }
        )
        return output_path

    def write_failure(self, url: str, normalized_url: str, error: str, elapsed_ms: float) -> None:
        """Append an entry to failures.jsonl."""
        self._append_jsonl(
            self._failures_path,
            {
                "url": url,
                "normalized_url": normalized_url,
                "status": "fail",
                "error": error,
                "elapsed_ms": round(elapsed_ms, 1),
                "failed_at": _utc_now(),
            },
        )

    def get_saved_normalized_urls(self) -> set[str]:
        """
        Read manifest.jsonl and return the set of already-saved normalized URLs.
        Used to pre-populate _visited for resume mode.
        """
        saved: set[str] = set()
        if not self._manifest_path.exists():
            return saved
        with self._manifest_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    nurl = entry.get("normalized_url") or ""
                    if nurl:
                        saved.add(nurl)
                except json.JSONDecodeError:
                    log.warning("Skipping malformed manifest line: %r", line)
        return saved

    def is_saved(self, normalized_url: str) -> bool:
        saved = self.get_saved_normalized_urls()
        return normalized_url in saved

    def write_queued_urls(self, normalized_urls: set[str]) -> Path:
        """
        Write all queued (visited) normalized URLs to tree_links.txt.

        Each line shows the normalized URL and the expected output filename,
        so the file can be diffed against the output directory to find gaps.
        """
        out_path = self._site_dir / "tree_links.txt"
        max_len = self._config.get("output", {}).get("max_filename_length", 120)
        sorted_urls = sorted(normalized_urls)

        lines = [
            f"# Queued URLs for crawl: {self._config['site_name']}",
            f"# Generated: {_utc_now()}",
            f"# Total: {len(sorted_urls)}",
            "#",
            "# Format: <normalized_url>  ->  <expected_output_file>",
            "",
        ]
        for url in sorted_urls:
            slug = url_to_slug(url, max_length=max_len) or "index"
            lines.append(f"{url}  ->  {slug}.md")

        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        log.info("Wrote %d queued URLs to %s", len(sorted_urls), out_path)
        return out_path

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _output_path(self, normalized_url: str) -> Path:
        naming = self._config.get("output", {}).get("path_naming", "slug")
        max_len = self._config.get("output", {}).get("max_filename_length", 120)

        if naming == "slug":
            slug = url_to_slug(normalized_url, max_length=max_len)
            if not slug:
                slug = "index"
            return self._site_dir / f"{slug}.md"
        else:
            # Hash-based naming
            from ..utils.hashing import content_hash as _ch
            import hashlib
            digest = hashlib.md5(normalized_url.encode()).hexdigest()
            return self._site_dir / f"{digest}.md"

    def _build_front_matter(self, url: str, title: str, hash_: str, extractor: str) -> str:
        site = self._config["site_name"]
        fetched_at = _utc_now()
        lines = [
            "---",
            f'source_url: "{url}"',
            f'fetched_at: "{fetched_at}"',
            f'title: "{_escape_yaml(title)}"',
            f'site: "{site}"',
            f'content_hash: "{hash_}"',
            f'extractor: "{extractor}"',
            "---",
        ]
        return "\n".join(lines) + "\n"

    def _append_manifest(self, entry: dict) -> None:
        self._append_jsonl(self._manifest_path, entry)

    def _append_jsonl(self, path: Path, entry: dict) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _escape_yaml(s: str) -> str:
    return s.replace('"', '\\"')
