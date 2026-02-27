"""Post-processing rules applied to extracted markdown before saving."""
from __future__ import annotations

import re
import logging

log = logging.getLogger("doc_crawler.utils.postprocess")


def apply_postprocess(markdown: str, config: dict) -> str:
    """Apply all postprocess rules defined in config['postprocess']."""
    pp: dict = config.get("postprocess", {})
    if not pp:
        return markdown

    if pp.get("strip_embedded_frontmatter", False):
        markdown = _strip_embedded_frontmatter(markdown)

    for heading in pp.get("strip_sections", []):
        markdown = _strip_section(markdown, heading)

    if suffix_pattern := pp.get("strip_h1_suffix"):
        markdown = _strip_h1_suffix(markdown, suffix_pattern)

    return markdown


# ---------------------------------------------------------------------------
# Rule implementations
# ---------------------------------------------------------------------------

def _strip_embedded_frontmatter(text: str) -> str:
    """
    Remove a YAML front matter block (---...---) from the start of the content.

    MS Learn's Copy Markdown output begins with an internal metadata block that
    is not useful as agent context.
    """
    stripped = re.sub(r"^\s*---\n.*?\n---\s*\n", "", text, count=1, flags=re.DOTALL)
    return stripped.lstrip("\n")


def _strip_section(text: str, heading: str) -> str:
    """
    Remove a markdown section and everything after it.

    Matches an optional preceding horizontal rule, then ## <heading> through EOF.
    """
    pattern = rf"(\n---\n)?\n## {re.escape(heading)}\n[\s\S]*$"
    result = re.sub(pattern, "", text)
    return result.rstrip()


def _strip_h1_suffix(text: str, pattern: str) -> str:
    """Strip a regex pattern from the end of every H1 heading line."""
    return re.sub(rf"^(# .+?){pattern}$", r"\1", text, flags=re.MULTILINE)
