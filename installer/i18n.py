"""Translate application-owned templates before inserting filenames or reports."""
import json
import os
from pathlib import Path

_language = os.environ.get("NIGHTCITY_LANG") or os.environ.get("LANG", "en")
try:
    _messages = {} if _language.lower().startswith("zh") else json.loads(
        Path(__file__).with_name("messages.en.json").read_text(encoding="utf-8"))
except (OSError, ValueError):  # a missing or corrupt table must never break the app
    _messages = {}


def current_language():
    """UI language code used by this process ("zh" or "en")."""
    return "zh" if _language.lower().startswith("zh") else "en"


def tr(template):
    return _messages.get(template, template)
