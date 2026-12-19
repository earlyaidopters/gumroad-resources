## Summary

- What changed and why?

## Safety and Permissions Impact

- [ ] No changes to `src-rust/src/guard.rs`, approval cards, or MCP/Browser Guard boundaries
- [ ] Security boundaries updated and reviewed (describe below)

## Verification

- [ ] `npm run build && npm test && npm run check:installer`
- [ ] `cargo fmt --manifest-path src-rust/Cargo.toml --check`
- [ ] `cargo clippy --locked --manifest-path src-rust/Cargo.toml --all-targets -- -D warnings`
- [ ] `cargo test --locked --manifest-path src-rust/Cargo.toml`
- [ ] `cargo check --locked --manifest-path src-rust/Cargo.toml --no-default-features --all-targets`
