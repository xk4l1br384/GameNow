"""Isolated Obsidian Preview executable: set distribution policy before launcher imports."""
import sys
from gamenow import preview_mode

if __name__ == "__main__":
    preview_mode.ENABLED = True
    if "--self-test" not in sys.argv:
        import ctypes
        try:
            mutex = preview_mode.acquire_mutex()
            problem = (f"{preview_mode.TITLE} is already running." if mutex is None else preview_mode.check_running())
        except Exception as exc:
            problem = f"Could not check for another launcher: {exc}"
        if problem:
            ctypes.windll.user32.MessageBoxW(None, problem, preview_mode.TITLE, 0x30)
            sys.exit(1)
    from gamenow.web_app import main
    main()
