"""Settings → Light on resources: one switch for the heavier visual effects (D-83).

Pure logic with no Windows calls, so it is tested anywhere. Turning the switch on remembers
the five settings below and sets their light values. Turning it off puts back each one that is
still at its light value; a setting changed by hand while the switch was on is left as it is.
"""
from __future__ import annotations

# setting -> its light value. Each is still its own setting in Settings.
LIGHT = {
    "reduce_motion": True,        # no sliding, zooming or moving backgrounds
    "dynamic_bg": False,          # plain background instead of the selected game's art
    "boot_animation": False,      # no startup animation or video
    "idle_screen": "dim",         # dark screen with a clock instead of the artwork screensaver
    "glow": "off",                # no glow round the selected card (the focus outline stays)
}


def was_from(value, valid) -> dict:
    """The remembered values from a saved config, keeping only keys and values `valid` accepts."""
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if k in LIGHT and valid(k, v)}


def turn_on(settings: dict) -> int:
    """Remember the current values, set the light ones. Returns how many settings changed."""
    if settings.get("light_resources"):
        return 0
    settings["light_resources_was"] = {k: settings[k] for k in LIGHT}
    changed = sum(settings[k] != v for k, v in LIGHT.items())
    settings.update(LIGHT)
    settings["light_resources"] = True
    return changed


def turn_off(settings: dict) -> int:
    """Put back the remembered values that are still at their light value. Returns how many."""
    was = settings.get("light_resources_was") or {}
    restored = 0
    for key, light in LIGHT.items():
        if key in was and settings[key] == light and was[key] != light:
            settings[key] = was[key]
            restored += 1
    settings["light_resources"] = False
    settings["light_resources_was"] = {}
    return restored


def toggle(settings: dict) -> str:
    """Flip the switch; the short message the page shows."""
    if settings.get("light_resources"):
        restored = turn_off(settings)
        return ("Light on resources is off. Effects put back as they were." if restored
                else "Light on resources is off.")
    turn_on(settings)
    return "Light on resources is on. Heavier effects are off."
