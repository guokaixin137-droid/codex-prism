"""Small, standard-library-only locale selector shared by the CLI and preview."""
import os
import re
import subprocess
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def system_language():
    if sys.platform == "darwin":
        # Terminal's LANG may reflect regional formats, not the user's UI language.
        try:
            value = subprocess.check_output(
                ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", timeout=2)
            first = re.search(r'\(\s*"?([A-Za-z]+)', value)
            if first:
                return "zh" if first.group(1).lower() == "zh" else "en"
        except (OSError, UnicodeError, subprocess.SubprocessError):
            pass
    for key in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = os.environ.get(key, "").strip().split(":")[0]
        if value:
            return "zh" if re.split(r"[-_.@]", value)[0].lower() == "zh" else "en"
    return "en"


def language():
    choice = os.environ.get("CODEX_PRISM_LANG", "auto").lower()
    return choice if choice in ("zh", "en") else system_language()


def tr(zh, en):
    return zh if language() == "zh" else en
