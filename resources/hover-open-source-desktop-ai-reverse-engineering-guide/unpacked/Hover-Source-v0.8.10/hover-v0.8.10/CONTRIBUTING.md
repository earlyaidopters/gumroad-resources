<a href="README.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/hover-dark.svg">
    <img src="docs/img/hover-light.svg" width="126" alt="Hover home">
  </picture>
</a>

# Contributing to Hover

Thanks for your interest in improving Hover. Every pull request should preserve the core safety boundary: the Rust policy gate (`src-rust/src/guard.rs`), local-only consent, and deterministic verification.

## Prerequisites

- **Node.js 24+** (`npm`)
- **Rust 1.95+** with `rustfmt` and `clippy`
- **macOS:** Xcode Command Line Tools (`xcode-select --install`) and Python 3.12+
- **Windows:** MSVC C++ Build Tools, Windows SDK, and WebView2 Runtime
- Optional for Python MCP client tests: `uv`

## Local Setup

```sh
git clone https://github.com/promptadvisers/hover.git
cd hover
npm ci --ignore-scripts --no-audit --no-fund
cp -n .env.example ~/.env   # Or append keys to an existing ~/.env
npm run dev
```

## Verification Checklist Before Opening a PR

Run these checks from the repository root:

```sh
npm run build
npm test
npm run check:installer
npm run check:claims
cargo fmt --manifest-path src-rust/Cargo.toml --check
cargo clippy --locked --manifest-path src-rust/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path src-rust/Cargo.toml
cargo check --locked --manifest-path src-rust/Cargo.toml --no-default-features --all-targets
```

For MCP and UI checks:

```sh
npm run test:mcp
node scripts/mcp-sdk.mjs --parallel-clients
npx playwright install chromium webkit
npm run audit:ui -- artifacts/visual --contrast
```

On macOS, you can also run the native Objective-C permission and input monitor unit checks:

```sh
scripts/check-input-monitor.sh
clang -fobjc-arc -fblocks -Wall -Wextra -Werror -framework AVFoundation -framework Foundation scripts/direct-permission-test.m -o /tmp/check-direct && /tmp/check-direct
```

## Guidelines

- Keep PRs focused and scoped to one bug fix, hardening pass, or feature.
- Never weaken `guard.rs`, approval expiry, injection detection, or loopback/origin enforcement without explicit security review.
- Never commit API keys, `.env` files, personal paths, or hardware-specific demo scripts.
- Add or update unit tests (`cargo test` / `npm test`) for behavioral changes.
- Run `cargo fmt` and ensure `cargo clippy --all-targets -- -D warnings` passes with zero warnings.
