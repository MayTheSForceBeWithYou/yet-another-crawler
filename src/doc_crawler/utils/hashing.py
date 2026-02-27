import hashlib


def content_hash(text: str) -> str:
    """Return 'sha256:<hex>' hash of the given text."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
