#!/bin/bash
# 下载 RED4ext.SDK-macos 头文件到 port-kit/sdk/
# 用法：scripts/fetch_sdk.sh <commit>
# commit 取新版本 RED4ext-macos 发布内 red4ext/BUILD_INFO.json 的 commits["RED4ext.SDK-macos"]。
set -euo pipefail
commit="${1:?用法: scripts/fetch_sdk.sh <commit>}"
repo="https://github.com/codeman101/RED4ext.SDK-macos"
sdk_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/port-kit/sdk"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
echo "下载 $repo @ $commit …"
curl -fsSL "$repo/archive/$commit.tar.gz" -o "$tmp/sdk.tar.gz"
tar -xzf "$tmp/sdk.tar.gz" -C "$tmp"
rm -rf "$sdk_dir/include"
mkdir -p "$sdk_dir/include"
mv "$tmp"/*/include/* "$sdk_dir/include/"
echo "完成：$sdk_dir/include（commit $commit）"
