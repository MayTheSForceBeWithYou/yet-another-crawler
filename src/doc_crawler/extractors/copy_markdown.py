"""Extractor that uses the 'Copy Markdown' option in the Microsoft Learn overflow menu."""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger("doc_crawler.extractors.copy_markdown")

MIN_LENGTH = 100  # minimum chars to consider content valid

# Defaults matching Microsoft Learn page structure
_DEFAULT_OVERFLOW_SEL = "summary[aria-label='More actions']"
_DEFAULT_BTN_SEL = "button[data-copy-markdown]"


class CopyMarkdownExtractor:
    """
    Open the '...' overflow menu, click 'Copy Markdown', read clipboard.

    Two-step flow:
      1. Click the overflow <summary> to open the popover.
      2. Click button[data-copy-markdown] inside the popover.
      3. Wait for data-copy-state="success" then read the clipboard.
    """

    @staticmethod
    async def extract(page: object, config: dict) -> str | None:
        """
        Returns markdown text from clipboard or None if unavailable.
        """
        cm_cfg: dict = config["extraction"]["copy_markdown"]
        overflow_sel: str = cm_cfg.get("overflow_button_selector", _DEFAULT_OVERFLOW_SEL)
        btn_sel: str = cm_cfg.get("button_selector", _DEFAULT_BTN_SEL)

        try:
            # Step 1: open the overflow menu
            overflow_btn = page.locator(overflow_sel).first  # type: ignore[attr-defined]
            await overflow_btn.click(timeout=5000)
            await asyncio.sleep(0.3)
        except Exception as exc:
            log.warning("Could not open overflow menu (%s): %s", overflow_sel, exc)
            return None

        try:
            # Step 2: click Copy Markdown
            copy_btn = page.locator(btn_sel).first  # type: ignore[attr-defined]
            if not await copy_btn.is_visible(timeout=3000):
                log.warning("Copy Markdown button not visible after opening overflow menu (%s)", btn_sel)
                return None
            await copy_btn.click()
        except Exception as exc:
            log.warning("Could not click Copy Markdown button: %s", exc)
            return None

        # Step 3: wait for the button to signal success
        success_sel = f"{btn_sel}[data-copy-state='success']"
        try:
            await page.wait_for_selector(success_sel, timeout=5000)  # type: ignore[attr-defined]
        except Exception:
            log.warning("Copy Markdown did not reach success state within timeout; proceeding anyway")
            await asyncio.sleep(0.8)

        # Attempt 1: Playwright clipboard API
        try:
            text: str = await page.evaluate("navigator.clipboard.readText()")  # type: ignore[attr-defined]
            if text and len(text) > MIN_LENGTH:
                log.debug("Got %d chars via clipboard API", len(text))
                return text
            log.warning("Clipboard API returned too-short content (%d chars)", len(text) if text else 0)
        except Exception as exc:
            log.warning("clipboard.readText() failed: %s", exc)

        # Attempt 2: pyperclip
        try:
            import pyperclip  # type: ignore[import]

            text = pyperclip.paste()
            if text and len(text) > MIN_LENGTH:
                log.debug("Got %d chars via pyperclip", len(text))
                return text
            log.warning("pyperclip returned too-short content (%d chars)", len(text) if text else 0)
        except Exception as exc:
            log.warning("pyperclip fallback failed: %s", exc)

        return None
