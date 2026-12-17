"""Profiles from the page: list, add, switch (restarts GameNow), remove."""
from __future__ import annotations

from .. import log, profiles, supervision


class ProfilesMixin:
    """Settings > Profile."""

    profiles_file = profiles.FILE

    def _profiles(self) -> dict:
        data = profiles.load(self.profiles_file)
        return {"current": data["current"], "profiles": data["profiles"],
                "max": profiles.MAX_PROFILES}

    def _profile_name(self) -> str:
        data = profiles.load(self.profiles_file)
        return next((p["name"] for p in data["profiles"] if p["id"] == data["current"]), "Player 1")

    def profile_add(self, name: str) -> dict:
        data, error = profiles.add(profiles.load(self.profiles_file), str(name))
        if error:
            return {"ok": False, "message": error}
        profiles.save(data, self.profiles_file)
        log.write("profiles: added a profile")
        return {"ok": True, "message": f"Added {profiles._clean_name(name)}.", "profiles": self._profiles()}

    def _profile_action(self, action: str, profile_id: str) -> dict:
        data = profiles.load(self.profiles_file)
        if action == "remove":
            data, error = profiles.remove(data, profile_id)
            if error:
                return {"message": error, "refresh": False}
            profiles.save(data, self.profiles_file)
            log.write("profiles: removed a profile (its files are kept)")
            return {"message": "Profile removed. Its files are kept in %APPDATA%\\GameNow\\profiles.",
                    "profiles": self._profiles(), "refresh": False}
        if action == "switch":
            if profile_id == data["current"]:
                return {"refresh": False}
            data, error = profiles.switch(data, profile_id)
            if error:
                return {"message": error, "refresh": False}
            self.steam_setup_cancel()
            self._steam_catalog.cancel_pending()
            self._save()                       # this profile's state, before leaving it
            profiles.save(data, self.profiles_file)
            log.write("profiles: switching profile; restarting")
            self.exit_code = supervision.restart_code()
            if self.window is not None:
                self.window.destroy()
            return {"refresh": False}
        return {"message": "Unknown action.", "refresh": False}
