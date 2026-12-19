#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("mcp") => {
            if tokio::runtime::Runtime::new()
                .unwrap()
                .block_on(reflexdesk::bridge::stdio())
                .is_err()
            {
                eprintln!("Enable local clients in the app before running MCP.");
                std::process::exit(1)
            }
        }
        Some("doctor") => {
            attach_console();
            std::process::exit(reflexdesk::doctor::run(&args[1..]))
        }
        Some("--version" | "-V") => {
            attach_console();
            println!("Hover {}", env!("CARGO_PKG_VERSION"));
        }
        _ => reflexdesk::shell::run(),
    }
}

/// A release build on Windows is a windowed program with no console, so text
/// printed from an interactive shell would vanish. Borrow the parent's console
/// when there is one. Redirected output keeps working either way.
fn attach_console() {
    #[cfg(windows)]
    unsafe {
        use windows::Win32::System::Console::{AttachConsole, ATTACH_PARENT_PROCESS};
        let _ = AttachConsole(ATTACH_PARENT_PROCESS);
    }
}
