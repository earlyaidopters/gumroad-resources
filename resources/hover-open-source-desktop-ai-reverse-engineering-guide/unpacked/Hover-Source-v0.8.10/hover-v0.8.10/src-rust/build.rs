fn main() {
    #[cfg(feature = "desktop")]
    tauri_build::build();
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rerun-if-changed=native/desktop.m");
        println!("cargo:rerun-if-changed=native/studio-input.m");
        println!("cargo:rerun-if-changed=native/system-plane.h");
        cc::Build::new()
            .file("native/desktop.m")
            .file("native/studio-input.m")
            .flag("-fobjc-arc")
            .flag("-fblocks")
            .flag("-mmacosx-version-min=14.0")
            .compile("desktop");
        // Objective-C availability checks use the Apple compiler runtime on older deployment targets.
        let clang = std::process::Command::new("xcrun")
            .args(["clang", "-print-resource-dir"])
            .output()
            .expect("Apple command line tools required");
        assert!(
            clang.status.success(),
            "xcrun clang -print-resource-dir failed: {}",
            String::from_utf8_lossy(&clang.stderr)
        );
        let root = String::from_utf8(clang.stdout).expect("Toolchain location");
        let root = root.trim();
        assert!(!root.is_empty(), "Empty clang resource directory");
        println!("cargo:rustc-link-search=native={root}/lib/darwin");
        println!("cargo:rustc-link-lib=static=clang_rt.osx");
        for library in [
            "AppKit",
            "CoreGraphics",
            "QuartzCore",
            "Foundation",
            "ApplicationServices",
            "Vision",
            "ImageIO",
            "ScreenCaptureKit",
            "CoreMedia",
            "CoreVideo",
            "VideoToolbox",
            "AVFoundation",
            "CoreAudio",
            "AudioToolbox",
        ] {
            println!("cargo:rustc-link-lib=framework={library}");
        }
    }
}
