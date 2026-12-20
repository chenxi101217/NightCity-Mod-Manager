"""Test-only observations. Never forward local files or log text to a model."""
from itertools import islice
import os
import re
import stat

import cp2077_mods as mods
from native_evidence import STATES
from runtime_cache import CACHE_PATHS

# Independent expected bindings from the test archive. These are never used
# to select a generator, set platform options or authorize deployment.
BINDINGS = {"inputcontextfile": "r6/cache/inputContexts.xml",
            "inputmappingfile": "r6/cache/inputUserMappings.xml"}
EVENTS = tuple(f"{i}{phase}" for i in range(len(STATES)) for phase in (0, 2))
MAX_FILE = 512 * 1024


def read_text(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
            raise ValueError("Invalid observation file")
        data = source.read(MAX_FILE + 1)
        if len(data) > MAX_FILE or b"\0" in data:
            raise ValueError("Invalid observation data")
        return data.decode("utf-8-sig")


def recorded_events(root):
    """Only accept one complete sequence. Never execute text from a log."""
    try:
        path = mods.game_path(root, "red4ext/logs/milestones.log")
        lines = read_text(path).splitlines()
    except (OSError, ValueError, mods.ModError):
        return ()
    events = []
    for line in lines:
        if not re.search(r"\b(?:ENTER|EXIT)\b", line):
            continue
        match = re.fullmatch(r"[0-9]+ (ENTER|EXIT) ([A-Za-z]+)", line)
        if not match or match[2] not in STATES:
            return ()
        phase = "0" if match[1] == "ENTER" else "2"
        events.append(str(STATES.index(match[2])) + phase)
        if len(events) > len(EVENTS):
            return ()
    return EVENTS if tuple(events) == EVENTS else ()


def references(text):
    active = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            active = line.casefold() == "[player/input]"
        if not active or line.startswith((";", "#", "//")):
            continue
        key, sep, value = line.partition("=")
        key = key.strip().casefold()
        if sep and key in BINDINGS:
            value = value.strip()
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            value = value.replace("\\", "/")
            if value.startswith("cache/"):
                value = "r6/" + value
            yield key, value


def routing(root):
    """A matching setting is a hint only. Never claim the engine opened it."""
    found = {}
    count = 0
    status = "absent"
    try:
        folder = mods.game_path(root, "engine/config/platform/mac")
        if folder.exists():
            items = list(islice(folder.iterdir(), 129))
            if len(items) > 128:
                raise ValueError("Too many platform entries")
            for path in sorted(items):
                if path.suffix.casefold() != ".ini":
                    continue
                text = read_text(path)
                count += 1
                for key, value in references(text):
                    if key in found or value != BINDINGS[key] or value not in CACHE_PATHS:
                        status = "ambiguous"
                    found[key] = value
            if status != "ambiguous" and found:
                status = "referenced" if found == BINDINGS else "partial"
    except (OSError, ValueError, mods.ModError):
        status = "unreadable"
    return {"status": status, "files_checked": count, "consumption_verified": False}
