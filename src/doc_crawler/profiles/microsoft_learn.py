"""Site profile for Microsoft Learn documentation pages."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import urlparse, urljoin, urlunparse, parse_qs, urlencode

from .base import SiteProfile
from ..extractors.copy_markdown import CopyMarkdownExtractor
from ..extractors.html_to_md import HtmlToMarkdownExtractor
from ..utils.url import resolve_relative
from ..utils.postprocess import apply_postprocess

log = logging.getLogger("doc_crawler.profiles.microsoft_learn")

TOC_SELECTOR = "nav[aria-label='Table of contents'] a, .toc a, #side-doc-outline a"
ARTICLE_SELECTOR = "main article, div#main-content, main .content"
COPY_BTN_SELECTOR = "button[aria-label*='Copy']"


class MicrosoftLearnProfile(SiteProfile):
    """Profile for https://learn.microsoft.com documentation pages."""

    async def get_links(self, page: Any, config: dict) -> list[str]:
        strategy: str = config["navigation"]["strategy"]

        if strategy == "toc":
            links = await self._get_toc_links(page, config)
            if links:
                return links
            log.debug("TOC empty, falling back to in_page_links")

        return await self._get_in_page_links(page, config)

    async def extract_markdown(self, page: Any, config: dict) -> tuple[str, str]:
        preferred: str = config["extraction"]["preferred"]

        if preferred == "copy_markdown":
            md = await CopyMarkdownExtractor.extract(page, config)
            if md:
                return apply_postprocess(md, config), "copy_markdown"
            log.debug("copy_markdown extractor returned nothing, trying html_to_md")

        md = await HtmlToMarkdownExtractor.extract(page, config)
        if md:
            return apply_postprocess(md, config), "html_to_md"

        raise ValueError("No content could be extracted from page")

    def normalize_url(self, url: str) -> str:
        """
        Strip view= locale redirects and fragments; lowercase scheme+host.
        Example: strips ?view=azure-devops to get a stable URL.
        """
        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower()
        netloc = parsed.netloc.lower()
        path = parsed.path
        if path != "/" and path.endswith("/"):
            path = path.rstrip("/")

        # Drop view= param (and other locale/noise params) but keep others
        qs = parse_qs(parsed.query, keep_blank_values=False)
        for noise in ("view", "tabs", "pivots"):
            qs.pop(noise, None)
        query = urlencode({k: v[0] for k, v in qs.items()}, doseq=False)

        normalized = urlunparse((scheme, netloc, path, "", query, ""))
        return normalized.rstrip("?")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _get_toc_links(self, page: Any, config: dict) -> list[str]:
        """
        Expand collapsed tree items in the left-nav, then collect all <a> links.

        Microsoft Learn uses a li[role="treeitem"] tree where section headers
        (e.g. "Accounts") have aria-expanded="false" and no <a> tag — clicking
        them reveals child links.  We expand every collapsed node before harvesting.
        """
        tree_item_sel = "li[role='treeitem']"
        try:
            await page.wait_for_selector(tree_item_sel, timeout=5000)
        except Exception:
            log.debug("No tree items found in left nav, skipping toc strategy")
            return []

        # Expand the full tree depth with multiple passes.
        # Level-N+1 items are injected into the DOM only after their parent
        # expands, so a single pass only reaches the top level.  We repeat
        # until no visible collapsed items remain or we hit the safety limit.
        MAX_ROUNDS = 8
        for round_num in range(MAX_ROUNDS):
            try:
                collapsed = await page.query_selector_all(
                    "li[role='treeitem'][aria-expanded='false']"
                )
            except Exception as exc:
                log.debug("query_selector_all failed on round %d: %s", round_num, exc)
                break

            if not collapsed:
                break

            clicked = 0
            for item in collapsed:
                try:
                    if await item.is_visible():
                        await item.click(timeout=1000)
                        await asyncio.sleep(0.05)
                        clicked += 1
                except Exception as exc:
                    log.debug("Could not click tree item (round %d): %s", round_num, exc)

            log.debug("Tree expansion round %d: clicked %d items", round_num + 1, clicked)
            if clicked == 0:
                break  # nothing visible left to expand

            await asyncio.sleep(0.4)  # let newly injected children render

        # Collect all <a> links that are now visible in the tree
        try:
            hrefs: list[str] = await page.eval_on_selector_all(
                "li[role='treeitem'] a[href]",
                "els => els.map(e => e.href)",
            )
        except Exception as exc:
            log.debug("Failed to collect tree links: %s", exc)
            hrefs = []

        return self._resolve_and_filter(hrefs, page.url)

    async def _get_in_page_links(self, page: Any, config: dict) -> list[str]:
        article_sel: str = config["extraction"]["html_to_md"].get(
            "article_selector", ARTICLE_SELECTOR
        )
        try:
            hrefs: list[str] = await page.eval_on_selector_all(
                f"{article_sel} a[href]",
                "els => els.map(e => e.href || e.getAttribute('href'))",
            )
        except Exception as exc:
            log.debug("in_page_links extraction failed: %s", exc)
            hrefs = []

        if not hrefs:
            # Fallback: all links on page
            try:
                hrefs = await page.eval_on_selector_all(
                    "a[href]",
                    "els => els.map(e => e.href || e.getAttribute('href'))",
                )
            except Exception:
                hrefs = []

        return self._resolve_and_filter(hrefs, page.url)

    def _resolve_and_filter(self, hrefs: list[str | None], base_url: str) -> list[str]:
        results: list[str] = []
        seen: set[str] = set()
        for href in hrefs:
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            absolute = resolve_relative(href, base_url)
            # Drop fragments
            if "#" in absolute:
                absolute = absolute.split("#")[0]
            if not absolute or absolute in seen:
                continue
            seen.add(absolute)
            results.append(absolute)
        return results
