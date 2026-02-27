import re
from urllib.parse import urlparse, urlunparse, urljoin, urlencode, parse_qs


def normalize_url(url: str) -> str:
    """Strip fragment, trailing ?, lowercase scheme+host, resolve relative."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    # Remove trailing slash except for root
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    # Drop fragment entirely; keep query if non-empty
    query = parsed.query
    fragment = ""
    normalized = urlunparse((scheme, netloc, path, "", query, fragment))
    # Strip bare trailing '?'
    return normalized.rstrip("?")


def url_to_slug(url: str, max_length: int = 120) -> str:
    """Convert URL path to a filesystem-safe slug."""
    parsed = urlparse(url)
    # Combine path + query for uniqueness when query matters
    path = parsed.path
    # Replace path separators and special chars with '-'
    slug = re.sub(r"[/\\]+", "-", path)
    slug = re.sub(r"[^a-zA-Z0-9\-_]", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")
    if not slug:
        slug = re.sub(r"[^a-zA-Z0-9\-_]", "-", parsed.netloc)
    return slug[:max_length]


def passes_url_rules(url: str, rules: dict) -> bool:
    """
    Check url against allowed_domains, include patterns, exclude patterns.
    Returns True if url should be crawled.
    """
    parsed = urlparse(url)

    # Check allowed_domains
    allowed_domains = rules.get("allowed_domains", [])
    if allowed_domains:
        host = parsed.netloc.lower()
        if not any(host == d.lower() or host.endswith("." + d.lower()) for d in allowed_domains):
            return False

    # Check exclude patterns (any match → reject)
    for pattern in rules.get("exclude", []):
        if re.search(pattern, url):
            return False

    # Check include patterns (at least one must match if list is non-empty)
    include_patterns = rules.get("include", [])
    if include_patterns:
        if not any(re.search(p, url) for p in include_patterns):
            return False

    return True


def resolve_relative(href: str, base_url: str) -> str:
    """Convert a relative href to an absolute URL using base_url."""
    return urljoin(base_url, href)
