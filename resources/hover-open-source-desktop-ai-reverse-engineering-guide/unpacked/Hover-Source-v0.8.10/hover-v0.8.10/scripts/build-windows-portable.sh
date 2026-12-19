#!/bin/bash
# Cross-link a portable Windows binary with a matching Rust target and MinGW toolchain.
# Use Windows for MSIs.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$(pwd -P)
case "${1:-}" in
  ''|--x64) arch=x64; target=x86_64-pc-windows-gnu; prefix=x86_64-w64-mingw32 ;;
  --arm64) arch=arm64; target=aarch64-pc-windows-gnullvm; prefix=aarch64-w64-mingw32 ;;
  *) echo 'Usage: scripts/build-windows-portable.sh [--x64|--arm64]' >&2; exit 2 ;;
esac
for item in cargo python3 zip unzip "$prefix-gcc" "$prefix-strip" "$prefix-objdump"; do
  command -v "$item" >/dev/null || { echo "Missing $item" >&2; exit 1; }
done
stage=$(mktemp -d /tmp/reflexdesk-win.XXXXXXXX)
stage=$(cd "$stage" && pwd -P)
cleanup_stage() {
  case "$stage" in /private/tmp/reflexdesk-win.*|/tmp/reflexdesk-win.*) rm -rf -- "$stage";; esac
}
trap cleanup_stage EXIT
node scripts/build.mjs --stage "$stage"
mkdir -p "$stage/src-rust"
for file in Cargo.toml Cargo.lock build.rs tauri.conf.json Info.plist capabilities icons native src; do
  cp -R "src-rust/$file" "$stage/src-rust/"
done
touch "$stage/.desktop-bundle-stage"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$stage/target}"
mkdir -p "$CARGO_TARGET_DIR"
CARGO_TARGET_DIR="$(cd "$CARGO_TARGET_DIR" && pwd -P)"
if [[ "$arch" = arm64 ]]; then
  export CC_aarch64_pc_windows_gnullvm="$prefix-gcc"
  export AR_aarch64_pc_windows_gnullvm="$prefix-ar"
  export CARGO_TARGET_AARCH64_PC_WINDOWS_GNULLVM_LINKER="$prefix-gcc"
else
  export CC_x86_64_pc_windows_gnu="$prefix-gcc"
  export AR_x86_64_pc_windows_gnu="$prefix-ar"
  export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER="$prefix-gcc"
fi
export CARGO_PROFILE_RELEASE_STRIP=none
export CARGO_ENCODED_RUSTFLAGS="--remap-path-prefix=$HOME=/builder"$'\x1f'"--remap-path-prefix=/private/tmp=/stage"$'\x1f'"--remap-path-prefix=/tmp=/stage"
cd "$stage/src-rust"
python3 "$root/scripts/stage-dependencies.py"
build=(cargo rustc --locked --release --target "$target" --features custom-protocol --bin reflexdesk)
if [[ "$arch" = arm64 ]]; then
  # Some prebuilt ARM runtimes include the build host directory in one
  # assertion. Remap only its filename in a temporary archive before linking.
  # Keep object sizes and archive offsets intact. Never change the compiler.
  runtime=$("$prefix-gcc" -print-file-name=libunwind.a)
  if [[ -f "$runtime" ]]; then
    mkdir "$stage/runtime"
    python3 - "$runtime" "$stage/runtime/libunwind.a" <<'RUNTIME'
from pathlib import Path
import re, sys
source = Path(sys.argv[1]).read_bytes()
prefix = b"/" + b"Users" + b"/"
pattern = re.compile(re.escape(prefix) + rb"[^\x00\r\n]+/libunwind/src/Registers\.hpp(?=\x00)")
def remap(match):
    tail = b"/libunwind/src/Registers.hpp"
    return b"/runtime".ljust(len(match[0]) - len(tail), b"/") + tail
staged = pattern.sub(remap, source)
if len(source) != len(staged) or prefix in staged:
    raise SystemExit("Unknown source reference in the ARM runtime")
Path(sys.argv[2]).write_bytes(staged)
RUNTIME
    build+=(-- "-Lnative=$stage/runtime")
  fi
fi
"${build[@]}"
cd "$stage"
bin="$CARGO_TARGET_DIR/$target/release"
cp "$bin/reflexdesk.exe" Hover.exe
cp "$bin/WebView2Loader.dll" .
"$prefix-strip" --strip-all Hover.exe
"$prefix-objdump" -p Hover.exe > imports.txt
grep -q 'WebView2Loader.dll' imports.txt
if grep -Ei 'DLL Name: (libgcc|libwinpthread|libstdc|libunwind)' imports.txt; then
  echo 'Missing runtime dependencies' >&2
  exit 1
fi
python3 - "$arch" <<'PY'
import os, pathlib, struct, sys
machine = {'x64': 0x8664, 'arm64': 0xaa64}[sys.argv[1]]
for name in ("Hover.exe", "WebView2Loader.dll"):
    data = pathlib.Path(name).read_bytes()
    off = struct.unpack_from("<I", data, 60)[0]
    if data[off:off+6] != b"PE\0\0" + struct.pack("<H", machine):
        raise SystemExit("Windows executable and loader must match the requested architecture")
    if name.endswith(".exe") and struct.unpack_from("<H", data, off+24+68)[0] != 2:
        raise SystemExit("Expected a GUI executable")
    for text in ("/"+"Users"+"/", os.path.expanduser("~")):
        if any(text.encode(enc) in data for enc in ("utf-8","utf-16-le")):
            raise SystemExit("Non-neutral build")
PY
file="Hover-Windows-$arch.zip"
zip -q -X "$file" Hover.exe WebView2Loader.dll
unzip -q "$file" -d readback
cmp Hover.exe readback/Hover.exe
cmp WebView2Loader.dll readback/WebView2Loader.dll
mkdir -p "$root/release"
if test -e "$root/release/$file"; then
  archive=$(mktemp -d "$root/release/previous.XXXXXXXX")
  mv "$root/release/$file" "$archive/"
fi
mv "$file" "$root/release/"
echo "Verified $file"
