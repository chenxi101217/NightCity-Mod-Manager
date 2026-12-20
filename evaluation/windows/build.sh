#!/bin/bash
# Cross-build the test executable using Clang, LLVM dlltool and LLD.
set -euo pipefail
cd "$(dirname "$0")/../.."
out="$PWD/.local-ai/win-compare"
llvm=/opt/homebrew/opt/llvm@21/bin
mkdir -p "$out"
cat > "$out/kernel32.def" <<'DEF'
LIBRARY KERNEL32.dll
EXPORTS
CreateFileW
WriteFile
ExitProcess
LoadLibraryW
GetProcAddress
FreeLibrary
GetFileAttributesW
CopyFileW
SetCurrentDirectoryW
DEF
"$llvm/llvm-dlltool" -m i386:x86-64 -d "$out/kernel32.def" -l "$out/kernel32.lib"
"$llvm/clang" --target=x86_64-pc-windows-msvc -std=c11 -O2 -Werror -Wall -c evaluation/windows/fixture.c -o "$out/fixture.obj"
DYLD_LIBRARY_PATH="$NC_LLD_LIB" "$LLD_LINK" /nologo /Brepro /subsystem:console /entry:mainCRTStartup /nodefaultlib \
    /out:"$out/FixtureHost.exe" "$out/fixture.obj" "$out/kernel32.lib"
for name in peer additional; do
  "$llvm/clang" --target=x86_64-pc-windows-msvc -std=c11 -O2 -Werror -Wall -c "evaluation/windows/$name.c" -o "$out/$name.obj"
done
DYLD_LIBRARY_PATH="$NC_LLD_LIB" "$LLD_LINK" /nologo /Brepro /nodefaultlib /dll /noentry /out:"$out/Peer.dll" "$out/peer.obj"
DYLD_LIBRARY_PATH="$NC_LLD_LIB" "$LLD_LINK" /nologo /Brepro /nodefaultlib /subsystem:console /entry:mainCRTStartup \
    /out:"$out/ExtraHost.exe" "$out/additional.obj" "$out/kernel32.lib"
