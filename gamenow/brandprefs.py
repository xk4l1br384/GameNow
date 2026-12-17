"""Obsidian brand logo and icon preferences (D-89).

Pure: no Windows calls, no files, no UI imports. The page renders the SVG marks itself
(web/brand.js); Python validates and persists the two choices under settings["brand"].
"""
from __future__ import annotations

BRAND_CHOICES = {
    "logo": (
        ("precision", "Precision"),
        ("plate", "Plate"),
        ("tokyo", "Tokyo Masthead"),
        ("compact", "Compact"),
    ),
    "icon": (
        ("ring", "Obsidian Ring"),
        ("signal", "Signal Plate"),
        ("archival", "Archival Core"),
        ("reticle", "Target Reticle"),
    ),
}
BRAND_DEFAULTS = {"logo": "precision", "icon": "ring"}
BRAND_LABELS = {"logo": "Logo style", "icon": "Icon style"}


def brand_prefs(stored) -> dict[str, str]:
    """Valid brand choices from stored settings; defaults for anything missing or unknown."""
    prefs = dict(BRAND_DEFAULTS)
    if isinstance(stored, dict):
        for key, choices in BRAND_CHOICES.items():
            if stored.get(key) in {c[0] for c in choices}:
                prefs[key] = stored[key]
    return prefs


def is_valid_pair(logo: str, icon: str) -> bool:
    """True when both logo and icon ids are in the strict allow-list."""
    return (logo in {c[0] for c in BRAND_CHOICES["logo"]}
            and icon in {c[0] for c in BRAND_CHOICES["icon"]})


def brand_label(prefs: dict, key: str) -> str:
    current = brand_prefs(prefs)[key]
    return next(c[1] for c in BRAND_CHOICES[key] if c[0] == current)


def brand_options() -> dict[str, list[dict[str, str]]]:
    """Allow-listed logo and icon options for the controller picker."""
    return {
        key: [{"id": cid, "label": label} for cid, label in choices]
        for key, choices in BRAND_CHOICES.items()
    }


def brand_summary(prefs: dict) -> str:
    """The Settings row's value, e.g. 'Precision · Obsidian Ring'."""
    p = brand_prefs(prefs)
    return f"{brand_label(p, 'logo')} \u00B7 {brand_label(p, 'icon')}"
