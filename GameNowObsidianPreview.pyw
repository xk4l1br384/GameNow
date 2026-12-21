"""Isolated Obsidian Preview executable: set distribution policy before launcher imports."""
import sys
from gamenow import preview_mode

if __name__ == "__main__":
    preview_mode.ENABLED = True
    if "--update-helper" in sys.argv:
        # A copy of the current build, started by Update & Restart: swap in the verified new
        # build once GameNow has closed, and put the old one back if it never shows Home (#22).
        from gamenow import update_install
        sys.exit(update_install.helper_main(sys.argv))
    if "--self-test" not in sys.argv:
        import ctypes
        from pathlib import Path
        from gamenow import update_install
        update_install.wait_after_pid(sys.argv)
        if getattr(sys, "frozen", False) and \
                update_install.recover_interrupted(sys.argv, Path(sys.executable)) == "restored":
            sys.exit(0)   # the previous build was put back and started
        try:
            mutex = preview_mode.acquire_mutex()
            if mutex is None:
                # Same executable already running: ask it to come forward, then leave silently.
                # Only if it cannot be reached (hung, or never started its listener) tell the user.
                if preview_mode.request_restore():
                    sys.exit(0)
                problem = f"{preview_mode.TITLE} is already running."
            else:
                # Before the process scan, so a second launch finds the listener as early as possible.
                preview_mode.start_restore_listener()
                problem = preview_mode.check_running()
        except Exception as exc:
            problem = f"Could not check for another launcher: {exc}"
        if problem:
            ctypes.windll.user32.MessageBoxW(None, problem, preview_mode.TITLE, 0x30)
            sys.exit(1)
    from gamenow.web_app import main
    main()
