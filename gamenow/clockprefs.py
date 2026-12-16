"""Clock options: 12 or 24 hour, an optional day and date, and a larger style (ConsolePC plan
idea #16, D-84). Pure: no Windows calls, no files, no clock. The page draws the clock itself
(web/clockfmt.js); Python only keeps and checks the three choices.

Stored under settings["clock"] as {"format": ..., "date": ..., "size": ...}, the same shape as the
mouse preferences (padmodes.MOUSE_CHOICES), so one setting key holds all three.
"""

CLOCK_CHOICES = {
    # "auto" is what GameNow always did: the hour style of the display language.
    "format": (("auto", "Automatic"), ("12", "12-hour"), ("24", "24-hour")),
    "date": (("off", "Off"), ("day", "Day"), ("date", "Day and date")),
    "size": (("normal", "Normal"), ("large", "Large")),
}
CLOCK_DEFAULTS = {"format": "auto", "date": "off", "size": "normal"}
CLOCK_LABELS = {"format": "Time format", "date": "Show the date", "size": "Clock size"}


def clock_prefs(stored) -> dict:
    """Valid clock choices from stored settings; defaults for anything missing or unknown."""
    prefs = dict(CLOCK_DEFAULTS)
    if isinstance(stored, dict):
        for key, choices in CLOCK_CHOICES.items():
            if stored.get(key) in {c[0] for c in choices}:
                prefs[key] = stored[key]
    return prefs


def cycle_clock(prefs: dict, key: str, step: int = 1) -> dict:
    """The next (step 1) or previous (step -1) choice for one key; the others stay as they are."""
    choices = [c[0] for c in CLOCK_CHOICES[key]]
    current = clock_prefs(prefs)[key]
    return {**clock_prefs(prefs), key: choices[(choices.index(current) + step) % len(choices)]}


def clock_label(prefs: dict, key: str) -> str:
    return next(c[1] for c in CLOCK_CHOICES[key] if c[0] == clock_prefs(prefs)[key])


def clock_rows(prefs: dict) -> list[dict]:
    """The rows of the Clock dialog, in order."""
    return [{"key": k, "label": CLOCK_LABELS[k], "value": clock_label(prefs, k)} for k in CLOCK_LABELS]


def clock_summary(prefs: dict) -> str:
    """The Settings row's value, such as "24-hour · Day and date · Large"."""
    p = clock_prefs(prefs)
    parts = [clock_label(p, "format")]
    if p["date"] != "off":
        parts.append(clock_label(p, "date"))
    if p["size"] != "normal":
        parts.append(clock_label(p, "size"))
    return " · ".join(parts)
