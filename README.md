# doc-crawler

Async Playwright-based documentation site crawler. Saves clean Markdown files locally with YAML front matter.

## Quick Start

```bash
pip install -e .
playwright install chromium

# Crawl first 5 pages (headful for debugging)
python -m doc_crawler crawl --config configs/ado_rest.yaml --max-pages 5 --headful

# Full crawl
python -m doc_crawler crawl --config configs/ado_rest.yaml

# Resume an interrupted crawl
python -m doc_crawler crawl --config configs/ado_rest.yaml --resume
```

## Output

- `output/<site_name>/<slug>.md` — Markdown files with YAML front matter
- `output/<site_name>/manifest.jsonl` — Crawl log (one JSON line per page)
- `output/<site_name>/failures.jsonl` — Failed pages

## Configuration

See `configs/ado_rest.yaml` for a full annotated example.

Key options:
- `profile` — site profile (`microsoft_learn`)
- `seed_urls` — starting URLs
- `url_rules` — domain/include/exclude filters
- `navigation.strategy` — `toc`, `in_page_links`
- `extraction.preferred` — `copy_markdown`, `html_to_md`
- `crawl.concurrency` — parallel workers
