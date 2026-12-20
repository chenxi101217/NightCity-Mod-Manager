#!/bin/bash
# Build matching binary and source archives from the current local commit.
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"
if [[ -n "$(git status --porcelain --untracked-files=normal)" ]]; then
  echo "Commit the release sources first so the app and source archive match." >&2
  exit 1
fi
if git ls-files -- port-kit/ports/ | grep -v '^port-kit/ports/nightcitycheck/' > /dev/null; then
  echo "Unexpected port project in release sources." >&2
  exit 1
fi
version=$(/usr/libexec/PlistBuddy -c 'Print :NightCityReleaseVersion' app/Info.plist)
bash app/build.sh
name="NightCity-Mod-Manager-$version"
tmp=$(mktemp -d "$repo/dist/.package.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
git archive --format=zip --prefix="$name/" -o "$tmp/$name-source.zip" HEAD
unzip -tq "$tmp/$name-source.zip"
ditto -x -k "dist/$name-arm64.zip" "$tmp"
codesign --verify --deep --strict "$tmp/Night City Mod Manager Preview.app"
/usr/bin/python3 scripts/verify_bundle.py "$tmp/Night City Mod Manager Preview.app"
mv "$tmp/$name-source.zip" dist/
(cd dist && shasum -a 256 "$name-arm64.zip" "$name-source.zip") > "$tmp/SHA256SUMS"
mv "$tmp/SHA256SUMS" dist/
(cd dist && shasum -a 256 -c SHA256SUMS)
