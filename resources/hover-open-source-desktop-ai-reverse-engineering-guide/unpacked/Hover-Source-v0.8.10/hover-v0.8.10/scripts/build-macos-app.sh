#!/bin/bash
set -euo pipefail
test "$(uname -s)" = Darwin || { echo "Build this bundle on macOS." >&2; exit 1; }
cd "$(dirname "$0")/.."
root=$(pwd -P)
case "${1:-}" in
  '') universal=0 ;;
  --universal) universal=1 ;;
  *) echo 'Usage: scripts/build-macos-app.sh [--universal]' >&2; exit 2 ;;
esac
if ((universal)); then
  for target in aarch64-apple-darwin x86_64-apple-darwin; do
    if [[ ! -d $(rustc --print target-libdir --target "$target") ]]; then
      echo "Install the Rust standard library for $target first." >&2
      exit 1
    fi
  done
fi
# A development update must retain its designated requirement. Only a
# disposable build on an unconfigured machine may opt in to ad hoc signing.
signer="$(python3 scripts/macos-signing.py select)"
ensure_closed() {
  if /bin/ps -ax -o comm= | grep -Fx "$root/release/Hover.app/Contents/MacOS/reflexdesk" >/dev/null; then
    echo "Quit this copy of Hover before replacing it. Its files are unchanged." >&2
    exit 1
  fi
}
ensure_closed
umask 022
stage=$(mktemp -d /tmp/reflexdesk.XXXXXXXX)
stage=$(cd "$stage" && pwd -P)
cleanup_stage() { case "$stage" in /private/tmp/reflexdesk.*|/tmp/reflexdesk.*) rm -rf -- "$stage";; esac; }
trap cleanup_stage EXIT
node scripts/build.mjs --stage "$stage"
mkdir -p "$stage/src-rust"
for file in Cargo.toml Cargo.lock build.rs tauri.conf.json Info.plist capabilities icons native src; do
  cp -R "src-rust/$file" "$stage/src-rust/"
done
export CARGO_TARGET_DIR="${REFLEX_TARGET:-$stage/target}"
mkdir -p "$CARGO_TARGET_DIR"
CARGO_TARGET_DIR="$(cd "$CARGO_TARGET_DIR" && pwd -P)"
export MACOSX_DEPLOYMENT_TARGET=14.0
# The stripping tool in a portable Rust toolchain resolves LLVM from this directory.
sysroot="$(rustc --print sysroot)"
if [[ -f "$sysroot/lib/libLLVM.dylib" ]]; then
  export DYLD_FALLBACK_LIBRARY_PATH="$sysroot/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi
export CARGO_ENCODED_RUSTFLAGS="--remap-path-prefix=$HOME=/builder"$'\x1f'"--remap-path-prefix=/private/tmp=/stage"$'\x1f'"--remap-path-prefix=/tmp=/stage"
export CFLAGS="-ffile-prefix-map=$HOME=/builder -ffile-prefix-map=/private/tmp=/stage"
touch "$stage/.desktop-bundle-stage"
cd "$stage/src-rust"
python3 "$root/scripts/stage-dependencies.py"
app="$stage/Hover.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
build=(cargo build --release --locked --features custom-protocol --bin reflexdesk)
executable="$app/Contents/MacOS/reflexdesk"
if ((universal)); then
  slices=()
  for target in aarch64-apple-darwin x86_64-apple-darwin; do
    "${build[@]}" --target "$target"
    slices+=("$CARGO_TARGET_DIR/$target/release/reflexdesk")
  done
  xcrun lipo -create "${slices[@]}" -output "$executable"
  xcrun lipo "$executable" -verify_arch arm64 x86_64
else
  "${build[@]}"
  cp "$CARGO_TARGET_DIR/release/reflexdesk" "$executable"
fi
cp icons/icon.icns "$app/Contents/Resources/"
python3 - "$app" <<'PY'
import json,plistlib,sys
from pathlib import Path
cfg=json.loads(Path('tauri.conf.json').read_text())
p=plistlib.loads(Path('Info.plist').read_bytes())
p.update(CFBundleName=cfg['productName'], CFBundleDisplayName=cfg['productName'],
         CFBundleExecutable='reflexdesk',CFBundleIconFile='icon.icns',CFBundleVersion=cfg['version'],
         CFBundleShortVersionString=cfg['version'],CFBundleIdentifier=cfg['identifier'],
         CFBundlePackageType='APPL',CFBundleInfoDictionaryVersion='6.0',
         CFBundleDevelopmentRegion='en',LSMinimumSystemVersion=cfg['bundle']['macOS']['minimumSystemVersion'],
         LSApplicationCategoryType='public.app-category.productivity')
(Path(sys.argv[1])/'Contents/Info.plist').write_bytes(plistlib.dumps(p))
PY
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign "$signer" --timestamp=none "$app"
python3 "$root/scripts/macos-signing.py" check "$root/release/Hover.app" "$app" "$signer"
python3 - "$app" "$stage/dist" <<'PY'
import sys,pathlib,os
prefix=bytes([47])+b'Users'+bytes([47])
for d in sys.argv[1:]:
    for f in pathlib.Path(d).rglob('*'):
        if f.is_file():
            b=f.read_bytes()
            if prefix in b or os.path.expanduser('~').encode() in b or b'github.com/' in b.lower():
                raise SystemExit('Non-neutral build in '+f.name)
PY
cd "$stage"
ditto -c -k --keepParent --norsrc "$app" Hover-macOS.zip
ditto -x -k Hover-macOS.zip "$stage/readback"
codesign --verify --deep --strict "$stage/readback/Hover.app"
diff -rq "$app" "$stage/readback/Hover.app"
cd "$root"
ensure_closed
mkdir -p release
if test -e release/Hover.app || test -e release/Hover-macOS.zip; then
  previous=$(mktemp -d "$root/release/previous.XXXXXXXX")
  # Launch Services discovers old .app bundles even in backup directories.
  # Preserve a byte-checked archive without leaving another launchable copy.
  if test -d release/Hover.app; then
    ditto -c -k --keepParent --norsrc release/Hover.app "$previous/Installed.zip"
    ditto -x -k "$previous/Installed.zip" "$stage/previous"
    diff -rq release/Hover.app "$stage/previous/Hover.app"
    mv release/Hover.app "$stage/replaced.app"
  fi
  for file in release/Hover-macOS.zip release/Hover-macOS.dmg release/SHA256SUMS; do
    if test -e "$file"; then mv "$file" "$previous/"; fi
  done
fi
mv "$app" "$stage/Hover-macOS.zip" release/
cd release
shasum -a 256 Hover.app/Contents/MacOS/reflexdesk Hover-macOS.zip > SHA256SUMS
shasum -a 256 -c SHA256SUMS
