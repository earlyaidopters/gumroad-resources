<a href="../README.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../docs/img/hover-dark.svg">
    <img src="../docs/img/hover-light.svg" width="126" alt="Hover home">
  </picture>
</a>

# Hover on Linux

Linux is a preview. The app builds, its tests pass and the interface starts. **Hover cannot read or control other windows on Linux yet.** It says so in the interface and in `reflexdesk doctor`, and requests that need the desktop get a plain message instead of a platform-specific failure.

## What works today

| Area | Linux | Evidence |
| --- | --- | --- |
| Build from source, unit and integration tests | Yes | Ubuntu 24.04 container and CI runner |
| The interface starts and reports ready | Yes, under a virtual display | Launch check, see [VERIFICATION.md](VERIFICATION.md) |
| Chat with any execution model, memory, research, Studio, Code, the local MCP bridge | Expected to work, not exercised on a Linux desktop | Shared code, not verified on Linux |
| Voice | Depends on your WebKitGTK build's microphone and WebRTC support | Not verified |
| Reading windows, clicking, typing, tab batches, displays, window and system commands | No | No adapter exists |
| Takeover pause and double Escape | No | They belong to desktop control |
| Saving keys in the app | No. Keys come from the environment or `~/.env` | No credential store adapter |
| Global shortcut | X11 only (Ctrl+Alt+Space). Wayland compositors do not allow it | Not verified |

## Build

Ubuntu or Debian:

```sh
sudo apt-get install -y build-essential pkg-config file curl \
  libwebkit2gtk-4.1-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev patchelf xdg-utils
git clone https://github.com/promptadvisers/hover.git && cd hover
npm ci --ignore-scripts --no-audit --no-fund
npm run dev
```

Fedora: `webkit2gtk4.1-devel openssl-devel libappindicator-gtk3-devel librsvg2-devel libxdo-devel` plus the C development group. Arch: `webkit2gtk-4.1 base-devel openssl libappindicator-gtk3 librsvg xdotool`.

Node.js 24 and Rust 1.95 or newer are required, as on every platform.

To check a build without a desktop session, from the repository root on any machine with Docker:

```sh
scripts/linux-container-check.sh
```

It builds, lints and tests in an Ubuntu 24.04 container and starts the interface under a virtual display. If the window is blank on your machine, try `WEBKIT_DISABLE_COMPOSITING_MODE=1` and `WEBKIT_DISABLE_DMABUF_RENDERER=1`.

## What a real adapter needs

`src-rust/src/platform/unsupported.rs` is the placeholder. A real adapter implements the `DesktopDriver` trait the way `macos.rs` and `windows.rs` do:

| Capability | X11 | Wayland |
| --- | --- | --- |
| Accessibility tree | AT-SPI2 over D-Bus (`atspi` or `zbus`) | Same |
| Input | XTest (`x11rb`) | The RemoteDesktop portal (`ashpd`) or `libei` (`reis`), with a user prompt |
| Screen capture | X11 `GetImage` | The ScreenCast portal and PipeWire |
| Takeover detection and stop key | XInput2 raw events | No portable way to observe global input. This is the hard part |
| Overlay and always on top | Works | `wlr-layer-shell` on compositors that have it. GNOME has none |
| Global shortcut | Works | The GlobalShortcuts portal where the compositor offers it |

The honest order is X11 first. Hover's safety model depends on noticing when you take the mouse back, and Wayland does not let an ordinary application see that. Until there is an answer for that, Wayland desktop control should stay off.

Contributions are welcome. Start from the capability table in `src-rust/src/platform/mod.rs`: turn a capability on only when its adapter and a test exist.
