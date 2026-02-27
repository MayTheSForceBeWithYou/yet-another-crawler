"""Core BFS crawler using asyncio workers and Playwright."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from .config import merge_overrides
from .profiles import get_profile, SiteProfile
from .storage import FileSystemStorage
from .utils.url import normalize_url, passes_url_rules
from .utils.retry import retry_async

log = logging.getLogger("doc_crawler.crawler")


@dataclass
class PageResult:
    url: str
    normalized_url: str
    output_path: str | None = None
    title: str = ""
    status: str = "ok"          # ok | fail | skipped
    error: str | None = None
    elapsed_ms: float = 0.0
    content_hash: str | None = None
    extractor_used: str | None = None


class DocCrawler:
    """
    Async BFS crawler.

    Architecture:
    - asyncio.Queue feeds URLs to N worker coroutines
    - queue.join() waits until all items processed
    - Workers add new links BEFORE task_done() so join() waits for them
    - _visited set (guarded by Lock) prevents duplicate queuing
    """

    def __init__(
        self,
        config: dict[str, Any],
        output_dir: str | Path = "output",
        headful: bool = False,
        resume: bool = False,
    ) -> None:
        self._config = config
        self._output_dir = Path(output_dir)
        self._headful = headful
        self._resume = resume

        self._profile: SiteProfile = get_profile(config["profile"])
        self._storage = FileSystemStorage(output_dir, config)

        self._visited: set[str] = set()
        self._visited_lock = asyncio.Lock()
        self._pages_saved = 0
        self._pages_failed = 0
        self._pages_skipped = 0

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def run(self) -> None:
        """Launch browser and run the crawl."""
        async with async_playwright() as pw:
            browser: Browser = await pw.chromium.launch(headless=not self._headful)
            try:
                context: BrowserContext = await browser.new_context(
                    viewport={"width": 1280, "height": 900},
                    # Grant clipboard-read permission for copy_markdown extractor
                    permissions=["clipboard-read", "clipboard-write"],
                )
                await self._crawl(context)
            finally:
                await browser.close()

        self._storage.write_queued_urls(self._visited)

        log.info(
            "Crawl complete. saved=%d failed=%d skipped=%d",
            self._pages_saved,
            self._pages_failed,
            self._pages_skipped,
        )

    # ------------------------------------------------------------------
    # Internal crawl logic
    # ------------------------------------------------------------------

    async def _crawl(self, context: BrowserContext) -> None:
        queue: asyncio.Queue[str] = asyncio.Queue()
        max_pages: int = self._config["crawl"]["max_pages"]
        concurrency: int = self._config["crawl"]["concurrency"]

        # Resume: pre-populate visited from manifest
        if self._resume:
            saved_urls = self._storage.get_saved_normalized_urls()
            async with self._visited_lock:
                self._visited.update(saved_urls)
            log.info("Resume mode: %d URLs already saved", len(saved_urls))

        # Seed the queue with start URLs
        for seed in self._config["seed_urls"]:
            norm = self._profile.normalize_url(seed)
            async with self._visited_lock:
                if norm not in self._visited:
                    self._visited.add(norm)
                    await queue.put(seed)

        # Shared counter and lock for max_pages enforcement
        pages_counter = {"count": 0}
        counter_lock = asyncio.Lock()

        # Start workers
        workers = [
            asyncio.create_task(
                self._worker(context, queue, pages_counter, counter_lock, max_pages),
                name=f"worker-{i}",
            )
            for i in range(concurrency)
        ]

        # Wait for queue to drain
        await queue.join()

        # Cancel idle workers
        for w in workers:
            w.cancel()
        await asyncio.gather(*workers, return_exceptions=True)

    async def _worker(
        self,
        context: BrowserContext,
        queue: asyncio.Queue,
        pages_counter: dict,
        counter_lock: asyncio.Lock,
        max_pages: int,
    ) -> None:
        """Worker coroutine: pop URLs, process pages, enqueue discovered links."""
        while True:
            try:
                url: str = await queue.get()
            except asyncio.CancelledError:
                return

            try:
                # Check max_pages limit
                async with counter_lock:
                    if pages_counter["count"] >= max_pages:
                        log.debug("Max pages reached, dropping %s", url)
                        self._pages_skipped += 1
                        continue

                norm = self._profile.normalize_url(url)

                # Resume skip: already saved
                if self._resume:
                    saved = self._storage.get_saved_normalized_urls()
                    if norm in saved:
                        log.info("[skip] %s", url)
                        self._pages_skipped += 1
                        continue

                result = await self._process_page(context, url)

                if result.status == "ok":
                    async with counter_lock:
                        pages_counter["count"] += 1
                    self._pages_saved += 1

                    # Discover and enqueue new links
                    page_links = result.__dict__.get("_links", [])
                    for link in page_links:
                        link_norm = self._profile.normalize_url(link)
                        async with self._visited_lock:
                            if link_norm not in self._visited:
                                # Check url_rules before queueing
                                if passes_url_rules(link_norm, self._config.get("url_rules", {})):
                                    self._visited.add(link_norm)
                                    await queue.put(link)

                elif result.status == "fail":
                    self._pages_failed += 1

            except asyncio.CancelledError:
                return
            except Exception as exc:
                log.exception("Unexpected error processing %s: %s", url, exc)
                self._pages_failed += 1
            finally:
                queue.task_done()

    async def _process_page(self, context: BrowserContext, url: str) -> PageResult:
        """Open page, extract content, write to disk, return PageResult."""
        norm = self._profile.normalize_url(url)
        result = PageResult(url=url, normalized_url=norm)
        start = time.monotonic()

        page: Page = await context.new_page()
        try:
            # Navigate with retry
            goto_timeout = self._config["crawl"]["goto_timeout_ms"]
            retry_cfg = self._config["crawl"]["retry"]

            async def _goto() -> None:
                await page.goto(url, timeout=goto_timeout, wait_until="domcontentloaded")

            try:
                await retry_async(
                    _goto,
                    max_attempts=retry_cfg["max_attempts"],
                    backoff_base_ms=retry_cfg["backoff_base_ms"],
                    backoff_max_ms=retry_cfg["backoff_max_ms"],
                )
            except Exception as exc:
                result.status = "fail"
                result.error = f"Navigation failed: {exc}"
                elapsed = (time.monotonic() - start) * 1000
                result.elapsed_ms = elapsed
                self._storage.write_failure(url, norm, result.error, elapsed)
                log.error("[fail] %s — %s", url, exc)
                return result

            # Wait for content selector
            content_sel = self._config["extraction"]["content_ready_selector"]
            page_timeout = self._config["crawl"]["page_timeout_ms"]
            try:
                await page.wait_for_selector(content_sel, timeout=page_timeout)
            except Exception as exc:
                log.warning("Content selector not found on %s: %s", url, exc)
                # Don't abort — try extraction anyway

            # Extract title
            result.title = (await page.title()).strip()

            # Extract markdown
            try:
                markdown, extractor_name = await self._profile.extract_markdown(page, self._config)
            except Exception as exc:
                result.status = "fail"
                result.error = f"Extraction failed: {exc}"
                elapsed = (time.monotonic() - start) * 1000
                result.elapsed_ms = elapsed
                self._storage.write_failure(url, norm, result.error, elapsed)
                log.error("[fail] %s — %s", url, exc)
                return result

            elapsed = (time.monotonic() - start) * 1000
            result.elapsed_ms = elapsed
            result.extractor_used = extractor_name

            # Write to disk
            from .utils.hashing import content_hash
            hash_ = content_hash(markdown)
            result.content_hash = hash_
            output_path = self._storage.write_page(
                url=url,
                normalized_url=norm,
                title=result.title,
                markdown=markdown,
                extractor=extractor_name,
                elapsed_ms=elapsed,
                hash_=hash_,
            )
            result.output_path = str(output_path)
            result.status = "ok"
            log.info("[ok] (%s) %s → %s", extractor_name, url, output_path.name)

            # Discover links — stash on result so worker can enqueue them
            try:
                links = await self._profile.get_links(page, self._config)
                result.__dict__["_links"] = links
            except Exception as exc:
                log.debug("Link discovery failed for %s: %s", url, exc)
                result.__dict__["_links"] = []

        finally:
            await page.close()

        return result
