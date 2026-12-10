#!/bin/bash
# Download the RED4ext.SDK-macos headers into port-kit/sdk/.
# Usage: scripts/fetch_sdk.sh <commit>
# Use the SDK commit listed under commits["RED4ext.SDK-macos"] in the loader release’s red4ext/BUILD_INFO.json.
set -euo pipefail
commit="${1:?Usage: scripts/fetch_sdk.sh <commit>}"
repo="https://github.com/codeman101/RED4ext.SDK-macos"
sdk_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/port-kit/sdk"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
echo "Downloading $repo at $commit…"
curl -fsSL "$repo/archive/$commit.tar.gz" -o "$tmp/sdk.tar.gz"
tar -xzf "$tmp/sdk.tar.gz" -C "$tmp"
rm -rf "$sdk_dir/include"
mkdir -p "$sdk_dir/include"
mv "$tmp"/*/include/* "$sdk_dir/include/"
echo "Installed headers in $sdk_dir/include (commit $commit)."
