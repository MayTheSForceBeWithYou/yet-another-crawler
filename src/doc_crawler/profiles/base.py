"""Abstract base class for site profiles."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SiteProfile(ABC):
    """
    A site profile encapsulates site-specific logic for:
    - Discovering links on a page
    - Extracting clean Markdown content
    - Normalizing URLs (profile-specific canonicalization)
    """

    @abstractmethod
    async def get_links(self, page: Any, config: dict) -> list[str]:
        """
        Discover crawlable links on the current page.

        Args:
            page: Playwright Page object.
            config: Full crawl config dict.

        Returns:
            List of absolute URLs to crawl next.
        """
        ...

    @abstractmethod
    async def extract_markdown(self, page: Any, config: dict) -> tuple[str, str]:
        """
        Extract page content as Markdown.

        Args:
            page: Playwright Page object.
            config: Full crawl config dict.

        Returns:
            Tuple of (markdown_text, extractor_name).
            extractor_name is e.g. "copy_markdown" or "html_to_md".

        Raises:
            ValueError: if no content could be extracted.
        """
        ...

    def normalize_url(self, url: str) -> str:
        """
        Profile-specific URL canonicalization.
        Default implementation delegates to utils.normalize_url.
        Subclasses may override to add profile-specific stripping
        (e.g. view= query params for Microsoft Learn).
        """
        from ..utils.url import normalize_url
        return normalize_url(url)
