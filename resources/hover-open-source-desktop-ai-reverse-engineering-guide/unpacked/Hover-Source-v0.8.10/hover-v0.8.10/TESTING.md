<a href="README.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/hover-dark.svg">
    <img src="docs/img/hover-light.svg" width="126" alt="Hover home">
  </picture>
</a>

# Testing and Verification

Hover includes offline unit tests, Rust backend/policy tests, MCP client integration suites (Node.js and Python), Playwright multi-engine UI/contrast audits, and macOS native Objective-C checks.

## Prerequisites

- **Node.js 24+**
- **Rust 1.95+** (`rustfmt`, `clippy`)
- **macOS:** Xcode Command Line Tools (`clang`) and Python 3.12+
- **Optional:** `uv` (for Python MCP tests) and Playwright browsers (`npx playwright install chromium webkit`)

## 1. Fast Local Suite (Offline, No API Keys Required)

Run these from the repository root:

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
npm test
npm run check:installer
npm run check:claims

cargo fmt --manifest-path src-rust/Cargo.toml --check
cargo clippy --locked --manifest-path src-rust/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path src-rust/Cargo.toml
cargo check --locked --manifest-path src-rust/Cargo.toml --no-default-features --all-targets
```

What this verifies:
- **Node unit suite (`npm test`):** covering audio framing/AEC, Duplex WebRTC/WebSocket state machines, voice receipts, MCP config generation, diff patching, accessibility prompts, and desktop idle logic.
- **Installer staging (`npm run check:installer`):** Confirms that the packaged installer exposes only the single desktop executable.
- **Rust suite (`cargo test`):** Unit, boundary, desktop-loop, and transport regression tests covering `guard.rs`, `store.rs`, `settings.rs`, `engine/`, `voice/`, `mcp.rs`, and `workflow.rs`.

## 2. MCP Bridge Integration Tests (Loopback, No API Keys Required)

Exercises the real loopback MCP bridge over both stdio relay and Streamable HTTP, including concurrent clients and permission-scope denial/recovery:

```sh
npm run test:mcp
node scripts/mcp-sdk.mjs --parallel-clients
uv run --no-project --python 3.12 scripts/mcp-python.py
```

Check exported CSV/TSV/JSON/NDJSON/SQLite records with independent Python parsers:

```sh
cargo build --locked --manifest-path src-rust/Cargo.toml --example export_check
python3 scripts/import-check.py
```

## 3. UI Layout, Accessibility, and Contrast Audit

Runs all four Tauri webviews (`widget`, `console`, `overlay`, `confirm`) in Chromium and WebKit, checking `axe-core` accessibility rules, pointer hit targets, and sampled background contrast (4.5:1 normal text, 3:1 large text):

```sh
npx playwright install chromium webkit
npm run audit:ui -- artifacts/visual --contrast
```

## 4. macOS Native Objective-C Checks

Verify microphone consent flow without touching system permissions or starting a device:

```sh
clang -fobjc-arc -fblocks -Wall -Wextra -Werror \
  -framework AVFoundation -framework Foundation \
  scripts/direct-permission-test.m -o /tmp/check-direct
/tmp/check-direct
```

Verify the physical input listener recovery state machine against simulated Mach ports:

```sh
scripts/check-input-monitor.sh
```

Verify local macOS code-signing upgrade/rollback checks (requires an initialized signing identity via `python3 scripts/macos-signing.py init`):

```sh
python3 scripts/test-macos-signing.py
```

## 5. Opt-in Live Provider Checks

The Cargo examples in `src-rust/examples/` (`audio_check`, `discovery`, `shop_check`, `workflow`) call live configured providers using keys from `~/.env` and can incur API charges. Run them explicitly only when testing live integrations.

## 6. Launch, Platform and Measurement Checks

| Command | What it proves | Needs |
| --- | --- | --- |
| `node scripts/launch-smoke.mjs src-rust/target/debug/reflexdesk` | The built app starts on a throwaway isolated profile and the interface itself reports ready. A blank or crashed view fails | A desktop session, or `xvfb-run` on Linux |
| `scripts/linux-container-check.sh` | The Linux build compiles, lints, passes its tests and starts under a virtual display | Docker |
| `cargo run --bin reflexdesk -- doctor` | Prints what this copy can do on this machine and which providers it can see | Nothing |
| `cargo run --example routing_eval` | Scores the local routing rules on a frozen request set. Add `--decision` to include the Decision 2 intent check | A Google key for `--decision` |
| `cargo test --test decision_trace` | The real router against mock Decision and model services: when each is asked, and that failures never weaken review | Nothing |
| `cargo run --example decision_bench` | Decision 2 latency and cost with the app's own request | A Google key |
| `cargo run --example decision_eval -- tests/fixtures/decision-heldout-frames.json` | Decision 2's answers and the guard's verdicts on labeled screens | A Google key |
| `cargo run --example provider_check -- openrouter` or `-- local` | A plain, structured and image reply from a provider, and wrong-key handling | The provider |
| `cargo run --example native_check -- /tmp/hover-fixture` | Real desktop control against a fixture window, with and without Decision 2 (macOS) | macOS permissions, see the file header |
| `node scripts/check-claims.mjs` | Every evidence mark in the README names a row in `docs/VERIFICATION.md`, and no platform is overclaimed | Nothing |

What each of these has shown so far is recorded in [docs/VERIFICATION.md](docs/VERIFICATION.md). The fixture sets under `src-rust/tests/fixtures` are labeled development or held-out. A held-out set is scored once.
