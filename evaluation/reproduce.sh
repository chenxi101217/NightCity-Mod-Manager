#!/bin/bash
# Run the isolated generator first, then the independent holdout harness.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$(pwd -P)"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$root/.local-ai/cache" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$TMPDIR" "$root/.local-ai/eval"
work=$(mktemp -d "$root/.local-ai/generated-XXXXXXXX")
profile="(version 1)(allow default)(deny network*)(deny file-read* (subpath \"$root/evaluation\") (subpath \"$root/.local-ai/eval\") (subpath \"$root/.local-ai/win-compare\") (subpath \"$root/training\") (subpath \"$root/.local-ai/training\") (subpath \"$root/dist\") (subpath \"$root/.git\") (subpath \"$(dirname "$root")/NightCity-Mod-Manager-3.0.0-rc.5-AI\"))"
input=$1
mode=${2:-xml}
case "$mode" in
    xml) set -- ;;
    state) set -- --trial ;;
    *) echo "Expected xml or state" >&2; exit 2 ;;
esac
python="$root/.local-ai/venv/bin/python3"
# Confirm isolation using a harmless sentinel before passing any input.
echo sentinel > "$root/.local-ai/eval/isolation.txt"
/usr/bin/sandbox-exec -p "$profile" "$python" -B -c '
from pathlib import Path
for item in (".local-ai/eval/isolation.txt","evaluation/input_oracle.py"):
    try: Path(item).read_bytes()
    except PermissionError: continue
    raise SystemExit("isolation check failed")'
echo "Isolated project generation in $work"
/usr/bin/sandbox-exec -p "$profile" "$python" -B installer/behavior_model.py "$work/project" "$@" < "$input" > "$work/proposal.json"
mv "$work" "$root/.local-ai/eval/"
destination="$root/.local-ai/eval/$(basename "$work")"
if [[ "$mode" == state ]]; then
    "$python" -B evaluation/check_lifecycle.py "$destination" "$input"
else
    "$python" -B evaluation/run_candidate.py "$destination"
fi
