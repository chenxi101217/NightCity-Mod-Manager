#!/bin/bash
set -eu
base="$(cd "$(dirname "$0")" && pwd -P)"
case "$base" in
  /private/tmp/nc-oracle.????????) ;;
  *) echo "A private temporary test prefix is required" >&2; exit 1 ;;
esac
realhome="$HOME"
sock="/private/tmp/.wine-$(id -u)"
profile='(version 1)(allow default)
(deny network*)
(allow network* (local unix-socket (subpath (param "LAB"))) (remote unix-socket (subpath (param "LAB"))))
(allow network* (local unix-socket (subpath (param "SOCK"))) (remote unix-socket (subpath (param "SOCK"))))
(deny file-write*)
(allow file-write* (subpath (param "SOCK")))
(allow file-write* (subpath (param "LAB")) (literal "/dev/null"))
(deny file-read* (subpath "/Users"))
(allow file-read* (subpath (param "LAB")) (subpath (param "APP")))
(allow file-read-metadata (literal "/Users") (literal (param "USERHOME")) (literal (param "APPS")))
(deny appleevent-send)
(deny process-info* (target others))
(deny mach-lookup (global-name "com.apple.securityd"))'
cd "$base"
export HOME="$base/home" TMPDIR="$base/temp/" CX_BOTTLE_PATH="$base/bottles" CX_BOTTLE="Compare" WINEDEBUG="err+all"
exec /usr/bin/env -i HOME="$HOME" PATH="/usr/bin:/bin:/usr/sbin:/sbin" USER="$USER" TMPDIR="$TMPDIR" CX_BOTTLE_PATH="$CX_BOTTLE_PATH" CX_BOTTLE="$CX_BOTTLE" WINEDEBUG="$WINEDEBUG" \
 /usr/bin/sandbox-exec -D "USERHOME=$realhome" -D "APPS=$realhome/Applications" -D "SOCK=$sock" -D "LAB=$base" -D "APP=$realhome/Applications/CrossOver.app" -p "$profile" "$@"
