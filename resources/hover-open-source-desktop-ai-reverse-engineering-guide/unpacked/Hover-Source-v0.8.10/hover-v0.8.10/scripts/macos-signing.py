#!/usr/bin/env python3
"""Keep the local Mac app's code identity independent of its changing executable.

Only the explicit 'init' command imports a new code-signing identity. No trust
settings or privacy permissions are written. The cached pin is public data.
"""
import fcntl
import hashlib
import os
from pathlib import Path
import plistlib
import re
import secrets
import shlex
import subprocess
import sys
import tempfile

BUNDLE = "app.reflexdesk.desktop"
COMMON_NAME = "Hover Local Development (" + BUNDLE + ")"
PIN = Path.home() / "Library/Application Support/Hover Signing/identity.sha1"
SECURITY = "/usr/bin/security"
OPENSSL = "/usr/bin/openssl"
CODESIGN = "/usr/bin/codesign"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def run(*args, data=None, pass_fds=()):
    result = subprocess.run(args, input=data, capture_output=True, pass_fds=pass_fds, timeout=35)
    # Key material and import commands must never appear in the log.
    require(result.returncode == 0, f"{Path(args[0]).name} {args[1]} failed.")
    return result.stdout


def identities(valid_only=False):
    args = ["-v"] if valid_only else []
    listing = run(SECURITY, "find-identity", *args, "-p", "codesigning").decode()
    return {fp.upper(): name for fp, name in re.findall(r'\b([0-9a-fA-F]{40}) "([^"]+)"', listing)}


def select():
    preferred = os.getenv("HOVER_SIGN_IDENTITY")
    if preferred:
        if preferred == "-":
            require(not PIN.exists(), "Refusing ad hoc signing on a Mac configured for stable Hover builds.")
            return "-"
        require(re.fullmatch("[0-9a-fA-F]{40}", preferred) and preferred.upper() in identities(True),
                "HOVER_SIGN_IDENTITY must name a valid signing identity.")
        return preferred.upper()
    require(PIN.is_file(), "Run python3 scripts/macos-signing.py init once or set HOVER_SIGN_IDENTITY.")
    fp = PIN.read_text().strip().upper()
    require(re.fullmatch("[A-F0-9]{40}", fp) and identities().get(fp) == COMMON_NAME,
            "The pinned Hover key is unavailable. Unlock or restore the login keychain. The app was not replaced.")
    return fp


def provision(keychain):
    # A single purpose leaf, never a CA. The raw key stays in memory until its
    # non-exportable import. No passphrase in argv, environment, logs or files.
    with tempfile.TemporaryDirectory(prefix="hover-sign-", dir="/private/tmp") as work:
        temp = Path(work)
        config = temp / "certificate.cnf"
        config.write_text(f"""[req]
distinguished_name = dn
prompt = no
x509_extensions = extensions
[dn]
CN = {COMMON_NAME}
[extensions]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
subjectKeyIdentifier = hash
""")
        cert = temp / "leaf.crt"
        key = run(OPENSSL, "req", "-newkey", "rsa:3072", "-x509", "-sha256", "-days", "7300",
                  "-config", config, "-nodes", "-keyout", "/dev/stdout", "-out", cert)
        digest = hashlib.sha1(run(OPENSSL, "x509", "-in", cert, "-outform", "DER")).hexdigest().upper()
        password = secrets.token_hex(32)
        wrapped = temp / "import.p12"
        fd, write = os.pipe()
        with os.fdopen(write, "wb") as writer:
            writer.write((password + "\n").encode())
        try:
            run(OPENSSL, "pkcs12", "-export", "-inkey", "/dev/stdin", "-in", cert, "-out", wrapped,
                "-passout", f"fd:{fd}", data=key, pass_fds=(fd,))
        finally:
            os.close(fd)
        # Use the current user's login keychain only. Do not alter the search
        # list, default keychain, system keychain, or any certificate trust.
        require(not re.search(r'["\\\r\n]', str(keychain)), "Unsupported keychain path.")
        op = f'import {wrapped} -k "{keychain}" -x -T {CODESIGN} -f pkcs12 -P {password}\n'
        run(SECURITY, "-i", data=op.encode())
        require(identities().get(digest) == COMMON_NAME,
                "The local signing identity was not imported. Check login keychain access.")
        return digest


def initialize():
    os.umask(0o077)
    PIN.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (PIN.parent / ".setup.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if PIN.exists():
            select()
            print("The original Hover signing identity is still available.")
            return
        entries = [fp for fp, name in identities().items() if name == COMMON_NAME]
        require(len(entries) <= 1, "Multiple Hover identities exist. Restore the original public pin.")
        if entries:
            fp = entries[0]
        else:
            login = shlex.split(run(SECURITY, "default-keychain", "-d", "user").decode())
            require(len(login) == 1 and Path(login[0]).parent == Path.home() / "Library/Keychains"
                    and Path(login[0]).name in ("login.keychain-db", "login.keychain"),
                    "Use an unlocked login keychain or specify an existing Apple signing identity.")
            fp = provision(login[0])
        with PIN.open("x") as pin:
            pin.write(fp + "\n")
        print("Pinned the Hover local signing identity. No system trust or privacy settings changed.")


def requirement(app):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    require(info["CFBundleIdentifier"] == BUNDLE, "Unexpected application ID.")
    run(CODESIGN, "--verify", "--strict", "--deep", app)
    result = subprocess.run([CODESIGN, "-dvv", "-r-", app], capture_output=True, timeout=10)
    match = re.search(rb"designated => ([^\r\n]+)", result.stdout + result.stderr)
    require(result.returncode == 0 and match, "Could not read the signed app's designated requirement.")
    return match[1].decode(), b"Signature=adhoc" in result.stderr.splitlines()


def matches(app, rule):
    return subprocess.run([CODESIGN, "-v", "-R=" + rule, app], capture_output=True, timeout=15).returncode == 0


def verify_update(previous, candidate, signer):
    new, ad_hoc = requirement(candidate)
    require(ad_hoc == (signer == "-"), "The signature does not match the requested signing mode.")
    if signer != "-":
        require("cdhash" not in new and "identifier " in new and BUNDLE in new
                and re.fullmatch("[A-Fa-f0-9]{40}", signer)
                and matches(candidate, f'identifier "{BUNDLE}" and certificate leaf = H"{signer}"'),
                "The new Hover app lacks the expected stable signing identity.")
    if previous.exists():
        old, was_ad_hoc = requirement(previous)
        if not was_ad_hoc:
            require(signer != "-" and matches(candidate, old) and matches(previous, new),
                    "This update would change Hover's signing identity. Keeping the installed app.")
        elif signer != "-":
            print("Migrating from an ad hoc build. macOS may require one new approval.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["init"]:
        require(not os.getenv("HOVER_SIGN_IDENTITY"), "Remove the signing override before initializing a local identity.")
        initialize()
    elif args == ["select"]:
        print(select())
    elif len(args) == 4 and args[0] == "check":
        verify_update(Path(args[1]), Path(args[2]), args[3])
    else:
        raise SystemExit("Usage: macos-signing.py init | select | check OLD NEW SIGNER")
