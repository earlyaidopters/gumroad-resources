"""Prepare release-only diagnostics without repository links.

This runs inside a disposable staging tree. The registry, source checkout and
license files are never edited. Cargo still checks the upstream lock before
the three presentation-only changes.
"""
from pathlib import Path
from collections import Counter
import json
import re
import shutil
import subprocess


def metadata(flag):
    target = next(line.split(": ")[1] for line in subprocess.check_output(
        ["rustc", "-vV"], text=True).splitlines() if line.startswith("host: "))
    return json.loads(subprocess.check_output([
        "cargo", "metadata", "--format-version", "1", "--filter-platform", target, flag
    ]))["packages"]


root = Path.cwd()
if not (root.parent / ".desktop-bundle-stage").is_file():
    raise SystemExit("Use the release script to create an isolated build stage.")
before = metadata("--locked")
patches = {
    "tauri": ["scripts/ipc.js", "scripts/ipc-protocol.js", "src/window/scripts/drag.js"],
    "global-hotkey": ["src/hotkey.rs", "src/error.rs"],
    "muda": ["src/accelerator/mod.rs"]
}
target = root.parent / "dependency-sources"
target.mkdir()
with (root / "Cargo.toml").open("a") as output:
    output.write("\n[patch.crates-io]\n")
    for name, paths in patches.items():
        candidates = [Path(p["manifest_path"]).parent for p in before
                      if p["name"] == name and p["source"] and p["source"].startswith("registry+")]
        if len(candidates) != 1:
            raise SystemExit("Check the dependency set for " + name)
        local = target / name
        shutil.copytree(candidates[0], local)
        output.write(f'{name} = {{path="../dependency-sources/{name}"}}\n')
        for path in paths:
            file = local / path
            text = file.read_text()
            if file.suffix == ".js":
                lines = text.splitlines(keepends=True)
                for i, line in enumerate(lines):
                    if line.lstrip().startswith("//") and "https://" in line:
                        lines[i] = re.sub(r"https://[^\s)]+", "upstream documentation", line)
                text = "".join(lines)
            else:
                text = re.sub(r", if you feel like it should be, please report this to https://[^\"\n]+", "", text)
            file.write_text(text)

after = metadata("--offline")
def versions(items):
    return Counter((p["name"], p["version"]) for p in items)
if versions(before) != versions(after):
    raise SystemExit("Release staging must preserve every dependency version.")
