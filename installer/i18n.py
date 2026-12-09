"""Translate application-owned templates before inserting filenames or reports."""
import json
import os
from pathlib import Path

_language = os.environ.get("NIGHTCITY_LANG") or os.environ.get("LANG", "en")
_messages = {} if _language.lower().startswith("zh") else json.loads(
    Path(__file__).with_name("messages.en.json").read_text(encoding="utf-8")
)


def tr(template):
    return _messages.get(template, template)
