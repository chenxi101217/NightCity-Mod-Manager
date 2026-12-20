#!/bin/bash
# Only run on independent, offline QA inputs. Never auto-discover a game.
set -euo pipefail
cd "$(dirname "$0")/.."
python=/opt/homebrew/bin/python3.14
export TEST_APP="$PWD/dist/Night City Mod Manager Preview.app"
"$python" -I -B - <<'PY'
import os
from pathlib import Path
clean = Path(os.environ["NIGHTCITY_CLEAN_EXECUTABLE"])
offline = Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"])
if (not clean.is_absolute() or clean.parent.name != "clean-fixture" or clean.name != "Cyberpunk2077.orig"
        or not offline.is_absolute() or offline.name != "qa-offline"):
    raise SystemExit("Explicit clean-fixture and qa-offline inputs required")
for path in (clean, offline/"redscript-v0.5.32-macos.zip", offline/"RED4ext-macOS-arm64-0.3.0.zip"):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise SystemExit("Expected independent regular files")
if not (Path(os.environ["TEST_APP"])/"Contents/Resources/bridge.py").is_file():
    raise SystemExit("Build the app before running the offline regression")
PY
home=$(mktemp -d /private/tmp/nc-regress.XXXXXXXX)
trap 'rm -rf "$home"' EXIT
mkdir "$home/tmp"
export HOME="$home" TMPDIR="$home/tmp"
sample="${NIGHTCITY_SAMPLE_ZIP:-$PWD/.local-ai/eval/multifile-sample.zip}"
if [[ ! -f "$sample" ]]; then
    echo "Neutral full-mod sample ZIP not found. Set NIGHTCITY_SAMPLE_ZIP or place it at $PWD/.local-ai/eval/multifile-sample.zip" >&2
    exit 2
fi
export NIGHTCITY_SAMPLE_ZIP="$sample"
songbird="${NIGHTCITY_SONGBIRD_ZIP:-$PWD/.local-ai/eval/songbird.zip}"
if [[ ! -f "$songbird" ]]; then
    echo "Pure-archive Songbird fixture not found. Set NIGHTCITY_SONGBIRD_ZIP or place it at $PWD/.local-ai/eval/songbird.zip" >&2
    exit 2
fi
export NIGHTCITY_SONGBIRD_ZIP="$songbird"
profile='(version 1)(allow default)(deny network*)
(deny file-read* file-write* (subpath "/Users") (subpath "/Volumes"))
(allow file-read-metadata (subpath "/Users"))
(allow file-read* (subpath (param "ROOT")) (subpath (param "QA")) (literal (param "EXE")))
(allow file-write* (subpath (param "LAB")))'
before=$(shasum -a 256 "$NIGHTCITY_CLEAN_EXECUTABLE")
/usr/bin/sandbox-exec -D ROOT="$PWD" -D LAB="$PWD/.local-ai" -D QA="$NIGHTCITY_FRAMEWORK_ZIPS" \
    -D EXE="$NIGHTCITY_CLEAN_EXECUTABLE" -p "$profile" "$python" -B -m unittest discover -s tests -v \
    2>&1 | tee "$home/result"
[[ "$before" == "$(shasum -a 256 "$NIGHTCITY_CLEAN_EXECUTABLE")" ]]
grep -Eq '^test_setup_install_and_restore .*NativeSetupTest.* \.\.\. ok$' "$home/result"
grep -qx 'OK' "$home/result"
if grep -Eq '^(OK \(skipped=|test_.* \.\.\. skipped )' "$home/result"; then exit 1; fi
echo "Verified clean fixture and zero skipped tests."
