#!/bin/bash
# Build a standalone Apple Silicon app with its own Python runtime.
set -euo pipefail
proj="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
app="$work/Night City Mod Manager Preview.app"
apple_dir="$app/Contents"
resources="$apple_dir/Resources"
runtime="$resources/Runtime"
stdlib="$runtime/lib/python3.14"
prefix="$(/opt/homebrew/bin/python3.14 -c 'import sys;print(sys.prefix)')"

version=$(/usr/libexec/PlistBuddy -c 'Print :NightCityReleaseVersion' "$proj/app/Info.plist")
short=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$proj/app/Info.plist")
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-(alpha|beta|rc)\.[1-9][0-9]*)?$ && "${version%%-*}" == "$short" ]] || {
  echo "Inconsistent release metadata in Info.plist" >&2
  exit 1
}
artifact="NightCity-Mod-Manager-${version}-arm64.zip"

cd "$proj/app"
swiftc -target arm64-apple-macos26.0 -O -module-cache-path "$work/swift-cache" -parse-as-library NightCity.swift -o "$work/NightCity"

mkdir -p "$apple_dir/MacOS" "$resources/Licenses" "$runtime/bin" "$stdlib/lib-dynload"
cp "$work/NightCity" "$apple_dir/MacOS/NightCity"
cp bridge.py "$proj/installer/mod_library.py" "$proj/installer/ai_port.py" "$proj/installer/cp2077_mods.py" "$proj/installer/i18n.py" "$proj/installer/messages.en.json" "$resources/"
cp "$prefix/Resources/Python.app/Contents/MacOS/Python" "$runtime/bin/python3.14"
cp "$prefix/Python" "$runtime/lib/libpython3.14.dylib"
python_reference="$(otool -L "$runtime/bin/python3.14" | awk '$1 ~ /^\/opt\/homebrew\/.*\/Python$/ {print $1}')"
install_name_tool -change "$python_reference" '@executable_path/../lib/libpython3.14.dylib' "$runtime/bin/python3.14"
install_name_tool -id '@loader_path/libpython3.14.dylib' "$runtime/lib/libpython3.14.dylib"
rsync -a --exclude lib-dynload --exclude __pycache__ --exclude '*.pyc' --exclude '/test/' \
  --exclude '/site-packages' --exclude '/ensurepip/' --exclude '/idlelib/' --exclude '/tkinter/' \
  --exclude '/turtledemo/' --exclude '/config-*/' "$prefix/lib/python3.14/" "$stdlib/"
for module in _bisect _blake2 _bz2 _codecs_cn _codecs_hk _codecs_iso2022 _codecs_jp _codecs_kr \
    _codecs_tw _csv _decimal _heapq _json _lzma _md5 _multibytecodec _posixsubprocess \
    _random _sqlite3 _sha1 _sha2 _sha3 _struct _uuid _zstd array binascii fcntl grp math select \
    unicodedata zlib pyexpat; do
  cp "$prefix/lib/python3.14/lib-dynload/"$module.*.so "$stdlib/lib-dynload/"
done
sqlite_module=("$stdlib"/lib-dynload/_sqlite3*.so)
sqlite_reference="$(otool -L "$sqlite_module" | awk '$1 ~ /^\/opt\/homebrew\/.*libsqlite3/ {print $1; exit}')"
if [[ -n "$sqlite_reference" ]]; then
  cp "$sqlite_reference" "$runtime/lib/libsqlite3.dylib"
  install_name_tool -id '@loader_path/libsqlite3.dylib' "$runtime/lib/libsqlite3.dylib"
  install_name_tool -change "$sqlite_reference" '@loader_path/../../libsqlite3.dylib' "$sqlite_module"
fi
cp /opt/homebrew/opt/mpdecimal/COPYRIGHT.txt "$resources/Licenses/mpdecimal.txt"
cp /opt/homebrew/opt/mpdecimal/lib/libmpdec.4.dylib /opt/homebrew/opt/xz/lib/liblzma.5.dylib /opt/homebrew/opt/zstd/lib/libzstd.1.dylib "$runtime/lib/"
install_name_tool -id '@loader_path/libmpdec.4.dylib' "$runtime/lib/libmpdec.4.dylib"
install_name_tool -id '@loader_path/liblzma.5.dylib' "$runtime/lib/liblzma.5.dylib"
install_name_tool -id '@loader_path/libzstd.1.dylib' "$runtime/lib/libzstd.1.dylib"
cp "$prefix/lib/python3.14/LICENSE.txt" "$resources/Licenses/Python.txt"
cp /opt/homebrew/opt/xz/COPYING "$resources/Licenses/xz-COPYING.txt"
cp /opt/homebrew/opt/zstd/LICENSE "$resources/Licenses/zstd.txt"
cp AppIcon.icns "$resources/"
cp -R en.lproj zh-Hans.lproj "$resources/"
cp "$proj/LICENSE" "$proj/licenses/"* "$resources/Licenses/"
cp /opt/homebrew/opt/xz/share/doc/xz/COPYING.0BSD "$resources/Licenses/xz-0BSD.txt"
for module in "$stdlib"/lib-dynload/_decimal*.so "$stdlib"/lib-dynload/_lzma*.so "$stdlib"/lib-dynload/_zstd*.so; do
  dependency=$(otool -L "$module" | awk '$1 ~ /^\/opt\/homebrew\// {print $1; exit}')
  if [[ -n "$dependency" ]]; then
    install_name_tool -change "$dependency" "@loader_path/../../${dependency##*/}" "$module"
  fi
done
cp Info.plist "$apple_dir/"
/opt/homebrew/bin/python3.14 -B "$proj/scripts/bundle_local_ai.py" "$resources"

mkdir -p "$resources/port-kit/ports"
rsync -a --exclude .DS_Store "$proj/port-kit/sdk" "$resources/port-kit/"
rsync -a --exclude build --exclude .DS_Store "$proj/port-kit/ports/nightcitycheck" "$resources/port-kit/ports/"

for member in "$runtime/lib/"*.dylib "$stdlib/lib-dynload/"*.so "$runtime/bin/python3.14"; do
  codesign --force --sign - "$member" >/dev/null
done
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
/usr/bin/python3 "$proj/scripts/verify_bundle.py" "$app"
mkdir -p "$proj/dist"
ditto -c -k --keepParent --norsrc "$app" "$work/$artifact"
mv "$work/$artifact" "$proj/dist/"
mkdir -p "$proj/dist/Night City Mod Manager Preview.app"
rsync -a --delete "$app/" "$proj/dist/Night City Mod Manager Preview.app/"
codesign --verify --deep --strict "$proj/dist/Night City Mod Manager Preview.app"
(cd "$proj/dist" && shasum -a 256 "$artifact" > SHA256SUMS)
echo "Built $proj/dist"
