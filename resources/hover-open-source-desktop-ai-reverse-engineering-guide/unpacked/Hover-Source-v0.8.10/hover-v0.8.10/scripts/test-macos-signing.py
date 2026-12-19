#!/usr/bin/env python3
"""Development-only rotation tests with two tiny, different executables.
Use an existing local identity. Never provision one or change any system grant.
"""
from pathlib import Path
import os
import plistlib
import runpy
import subprocess
import sys
import tempfile

sign = runpy.run_path(str(Path(__file__).with_name("macos-signing.py")))
run, check, require = (sign[name] for name in ("run", "verify_update", "require"))
real = sign["select"]()
require(real != "-", "Run this regression check with a stable signing identity.")


def package(root, version, signer, bundle=sign["BUNDLE"]):
    app = root / f"Build{version}.app"
    contents = app / "Contents"
    folder = contents / "MacOS"
    folder.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
        CFBundleIdentifier=bundle, CFBundleExecutable="probe",
        CFBundlePackageType="APPL", CFBundleVersion=str(version))))
    run("/usr/bin/xcrun", "clang", "-x", "c", "-", "-o", folder / "probe",
        data=f"int main(void) {{ return {version}; }}\n".encode())
    run(sign["CODESIGN"], "--force", "--timestamp=none", "-s", signer, app)
    return app


def rejected(before, after, signer, message):
    try:
        check(before, after, signer)
    except SystemExit as error:
        require(message in str(error), f"Unexpected verification failure: {error}")
        return
    raise SystemExit("Rejected update was accepted.")


with tempfile.TemporaryDirectory(prefix="hover-identity-test-") as temp:
    root = Path(temp)
    first = package(root, 1, real)
    second = package(root, 2, real)
    old = package(root, 3, "-")
    other = package(root, 4, real, "local.hover.negative")
    require((first / "Contents/MacOS/probe").read_bytes() != (second / "Contents/MacOS/probe").read_bytes(),
            "The test requires different binaries.")
    check(root / "absent.app", old, "-")
    check(old, first, real)
    check(first, second, real)
    check(second, first, real)
    rejected(first, old, "-", "would change")
    rejected(first, second, "0" * 40, "expected stable")
    rejected(first, other, real, "Unexpected application ID")
    with (second / "Contents/MacOS/probe").open("ab") as handle:
        handle.write(b"altered")
    rejected(first, second, real, "verify failed")
    # An empty CI home may explicitly opt in. Never silently replace a missing key.
    args = [sys.executable, str(Path(__file__).with_name("macos-signing.py")), "select"]
    env = {**os.environ, "HOME": str(root), "HOVER_SIGN_IDENTITY": "-"}
    test = subprocess.run(args, env=env, capture_output=True)
    require(test.returncode == 0 and test.stdout.strip() == b"-", "Explicit CI signing failed.")
    pin = root / sign["PIN"].relative_to(Path.home())
    pin.parent.mkdir(parents=True)
    pin.write_text("invalid")
    test = subprocess.run(args, env=env, capture_output=True)
    require(test.returncode != 0 and b"Refusing ad hoc" in test.stderr, "Ad hoc downgrade was allowed.")
    del env["HOVER_SIGN_IDENTITY"]
    test = subprocess.run(args, env=env, capture_output=True)
    require(test.returncode != 0 and b"pinned Hover key" in test.stderr, "Invalid pin accepted.")
    print("PASS: migration, upgrade, rollback, downgrade guard, signer, bundle ID and tamper checks.")
