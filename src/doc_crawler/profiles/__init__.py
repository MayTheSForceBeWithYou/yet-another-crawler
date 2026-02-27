from .base import SiteProfile
from .microsoft_learn import MicrosoftLearnProfile

REGISTRY: dict[str, type[SiteProfile]] = {
    "microsoft_learn": MicrosoftLearnProfile,
}


def get_profile(name: str) -> SiteProfile:
    """Instantiate a registered site profile by name."""
    cls = REGISTRY.get(name)
    if cls is None:
        available = ", ".join(REGISTRY.keys())
        raise ValueError(f"Unknown profile {name!r}. Available: {available}")
    return cls()


__all__ = ["SiteProfile", "MicrosoftLearnProfile", "REGISTRY", "get_profile"]
