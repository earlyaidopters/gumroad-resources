#!/usr/bin/env bash
# Builds and launch-checks Hover inside an Ubuntu 24.04 container. Run from
# the repository root on any machine with Docker:
#
#   scripts/linux-container-check.sh
#
# It proves the Linux build compiles, its tests pass, and the interface starts
# under a virtual display. It does not prove desktop control, which Linux does
# not have yet, and it says nothing about a real Wayland or X11 session.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
docker run --rm \
  -v "$root":/src:ro \
  -v hover-linux-cargo:/root/.cargo/registry \
  -v hover-linux-target:/work/target \
  -e CARGO_TARGET_DIR=/work/target \
  ubuntu:24.04 bash -euo pipefail -c '
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends ca-certificates curl build-essential pkg-config file git \
      libwebkit2gtk-4.1-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev patchelf \
      xvfb xauth xdg-utils dbus-x11 >/dev/null
    curl -fsSL https://deb.nodesource.com/setup_24.x | bash - >/dev/null
    apt-get install -y -qq nodejs >/dev/null
    curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --component clippy --default-toolchain "${HOVER_RUST:-1.100.0}" >/dev/null
    . "$HOME/.cargo/env"
    mkdir -p /work/app && cd /work/app
    tar -C /src --exclude=./src-rust/target --exclude=./node_modules --exclude=./dist --exclude=./.git -cf - . | tar -xf -
    npm ci --ignore-scripts --no-audit --no-fund >/dev/null
    npm run build
    npm test 2>&1 | tail -8
    cd src-rust
    failed=0
    cargo clippy --locked --all-targets -- -D warnings || failed=1
    cargo test --locked --no-fail-fast -j 2 > /tmp/test.log 2>&1 || { failed=1; grep -v "Compiling\|Running\|\.\.\. ok$" /tmp/test.log | tail -60 || true; }
    grep -E "^test result|FAILED|panicked|^error" /tmp/test.log || true
    cargo build --locked --bin reflexdesk
    cd ..
    node scripts/launch-smoke.mjs /work/target/debug/reflexdesk --timeout 120 || failed=1
    exit $failed
  '
