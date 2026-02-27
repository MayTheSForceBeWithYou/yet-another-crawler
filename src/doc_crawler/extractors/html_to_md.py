"""Extractor that converts the article HTML to Markdown via markdownify."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse

log = logging.getLogger("doc_crawler.extractors.html_to_md")


class HtmlToMarkdownExtractor:
    """Convert article HTML to Markdown using markdownify."""

    @staticmethod
    async def extract(page: object, config: dict) -> str | None:  # type: ignore[type-arg]
        """
        Returns markdown text or None if article element not found.
        """
        from markdownify import markdownify  # type: ignore[import]

        selector: str = config["extraction"]["html_to_md"]["article_selector"]
        remove_sels: list[str] = config["extraction"]["html_to_md"].get("remove_selectors", [])

        # Remove unwanted elements from DOM before extracting
        for sel in remove_sels:
            try:
                await page.eval_on_selector_all(  # type: ignore[attr-defined]
                    sel, "els => els.forEach(e => e.remove())"
                )
            except Exception as exc:
                log.debug("Could not remove selector %r: %s", sel, exc)

        try:
            el = page.locator(selector).first  # type: ignore[attr-defined]
            html: str = await el.inner_html(timeout=10000)
        except Exception as exc:
            log.warning("Could not get article HTML with selector %r: %s", selector, exc)
            return None

        if not html or not html.strip():
            log.warning("Article HTML is empty for selector %r", selector)
            return None

        md: str = markdownify(html, heading_style="ATX", strip=["script", "style"])
        md = _fix_links(md, page.url)  # type: ignore[attr-defined]
        md = _collapse_blank_lines(md)
        result = md.strip()
        return result or None


def _fix_links(md: str, base_url: str) -> str:
    """Convert relative markdown links to absolute URLs."""

    def _resolve(match: re.Match) -> str:  # type: ignore[type-arg]
        href = match.group(1)
        if href.startswith(("http://", "https://", "mailto:", "#", "//")):
            return match.group(0)
        absolute = urljoin(base_url, href)
        return f"]({absolute})"

    # Match ](href) patterns (not images with !)
    return re.sub(r"\]\(([^)]+)\)", _resolve, md)


def _collapse_blank_lines(md: str) -> str:
    """Replace 3+ consecutive blank lines with 2."""
    return re.sub(r"\n{3,}", "\n\n", md)
