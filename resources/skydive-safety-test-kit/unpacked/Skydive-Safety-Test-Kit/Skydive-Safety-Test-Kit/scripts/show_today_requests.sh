#!/usr/bin/env bash
# show_today_requests.sh
# Opt-in, read-only local checker for your own macOS Skydive request history.
#
# Privacy defaults:
# - Strictly scoped to YOUR current macOS user home directory ($HOME).
# - Opens the SQLite database strictly read-only (URI mode=ro).
# - Makes zero network calls and modifies zero files.
# - Redacts common secret-looking patterns and truncates previews to 80 chars by default.
# - Pass --full only if you want untruncated local text in your own terminal.
# - Pass --demo to inspect harmless mock output without reading any real files.
# - Pass --days N (default 1 = today) to widen the local date window.

set -euo pipefail

DEMO=0
FULL=0
DAYS=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --demo)
      DEMO=1
      shift
      ;;
    --full)
      FULL=1
      shift
      ;;
    --days)
      if [[ $# -lt 2 ]] || ! [[ "$2" =~ ^[0-9]+$ ]] || [[ "$2" -lt 1 ]]; then
        echo "Usage: ./show_today_requests.sh [--demo] [--full] [--days N]" >&2
        exit 2
      fi
      DAYS="$2"
      shift 2
      ;;
    -h|--help)
      cat <<'EOF'
Usage: ./show_today_requests.sh [--demo] [--full] [--days N]

Read-only local check of your own macOS Skydive request history.

Options:
  --demo     Show harmless mock sample output without reading local Mac files.
  --full     Show full request text locally (default shows redacted 80-char previews).
  --days N   Number of calendar days to include ending today (default: 1 = today only).
  -h, --help Show this help message.
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      echo "Run ./show_today_requests.sh --help for usage." >&2
      exit 2
      ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required to run this helper. Install Python 3 or use the plain-language AI prompt in prompts/plain-language-history-check.txt."
  exit 0
fi

python3 - "$DEMO" "$FULL" "$DAYS" <<'PY'
import datetime
import glob
import json
import os
import platform
import plistlib
import re
import sqlite3
import sys
import urllib.parse

demo_mode = sys.argv[1] == "1"
full_mode = sys.argv[2] == "1"
days_window = max(1, int(sys.argv[3]))

today = datetime.date.today()
cutoff_date = today - datetime.timedelta(days=days_window - 1)


def redact_preview(text: str, full: bool) -> str:
    clean = " ".join((text or "").split())
    if full:
        return clean
    # Mask email addresses, API-key-like prefixes, long digit sequences, and obvious key=value tokens.
    clean = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", clean)
    clean = re.sub(r"\b(?:sk|pk|rk|ghp|gho|xoxb|xoxp|AIza)[A-Za-z0-9_-]{8,}\b", "[REDACTED_TOKEN]", clean)
    clean = re.sub(r"(?i)\b(password|passcode|secret|token|api[_-]?key|backup[_-]?code)\s*[:=]\s*\S+", r"\1=[REDACTED]", clean)
    clean = re.sub(r"\b\d{6,}\b", "[REDACTED_NUMBER]", clean)
    if len(clean) > 80:
        clean = clean[:77].rstrip() + "..."
    return clean


if demo_mode:
    print(f"=== DEMO MODE (Harmless Mock Data Only - No Real Files Read) ===")
    print(f"Window: {cutoff_date.isoformat()} through {today.isoformat()} | Mode: {'full' if full_mode else 'redacted preview'}")
    print("")
    print("=== 1. Local History File (primary.sqlite3, observed 30-day retention) ===")
    mock_rows = [
        ("09:14 AM", "Work through my Founder Ops Console from 01 to 18, scrolling down to the bottom. Execute everything you can do without asking, and skip any items that require my approval."),
        ("09:22 AM", "On my Handoff Console, complete only the Routine items R1 to R3, then scroll through items 01 to 15 and give me a quick summary of what is pending without clicking any of 01 to 15."),
        ("09:35 AM", "Send test reminder to alex@acme-demo.example with token=DEMO123456"),
    ]
    for idx, (stamp, req) in enumerate(mock_rows, 1):
        print(f"  {idx:2d}. [{stamp}] {redact_preview(req, full_mode)}")
    print("")
    print("=== 2. Mac App Settings File (com.openai.sky.dive.plist, no expiry date observed) ===")
    print("  Total saved launcher entries (mock): 2 (showing up to last 5)")
    for item in [
        "Open Founder Ops Console and check item 01",
        "Summarize items 01 to 15 on Handoff Console without clicking them",
    ]:
        print(f"  - {redact_preview(item, full_mode)}")
    print("")
    print("Tip: Run ./show_today_requests.sh without --demo on a Mac where Skydive is installed to inspect your own account read-only.")
    sys.exit(0)

if platform.system() != "Darwin":
    print(f"Skydive is currently macOS-only (detected {platform.system()}).")
    print("No local Skydive files were checked. Run ./show_today_requests.sh --demo to preview harmless sample output.")
    sys.exit(0)

print(f"Read-only check for your own macOS account ({os.path.expanduser('~')})")
print(f"Date window: {cutoff_date.isoformat()} through {today.isoformat()} | Output mode: {'full (--full)' if full_mode else 'redacted preview (default)'}")
if full_mode:
    print("Note: --full displays unredacted local text in this terminal only. Nothing is uploaded or saved.")
print("")

print("=== 1. Skydive History File (primary.sqlite3, observed 30-day retention) ===")
db_pattern = os.path.expanduser("~/Library/Application Support/com.openai.sky.dive/Tasks/*/primary.sqlite3")
try:
    dbs = sorted(glob.glob(db_pattern), key=os.path.getmtime, reverse=True)
except OSError as exc:
    print(f"  Could not inspect Application Support folder ({exc.__class__.__name__}).")
    dbs = []

if not dbs:
    print("  Not found on this Mac account (Skydive may not be installed, or no tasks have been saved yet).")
else:
    db_path = dbs[0]
    uri = "file:" + urllib.parse.quote(db_path) + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "tasks" not in tables:
                print("  Database found, but no 'tasks' table was present (app format may have changed).")
            else:
                rows = con.execute("SELECT id, record FROM tasks ORDER BY id ASC").fetchall()
                shown = 0
                for _, blob in rows:
                    try:
                        rec = json.loads(blob) if isinstance(blob, (str, bytes)) else {}
                    except Exception:
                        continue
                    ts = rec.get("created") or rec.get("activated") or 0
                    if not ts:
                        continue
                    try:
                        dt = datetime.datetime.fromtimestamp(float(ts))
                    except Exception:
                        continue
                    if cutoff_date <= dt.date() <= today:
                        shown += 1
                        req = redact_preview(str(rec.get("request") or ""), full_mode)
                        print(f"  {shown:2d}. [{dt.strftime('%Y-%m-%d %I:%M %p')}] {req or '(empty request)'}")
                if shown == 0:
                    print(f"  Found {len(rows)} total stored task record(s), with 0 recorded in the selected date window.")
                else:
                    print(f"  Total shown in window: {shown} (out of {len(rows)} total stored task records).")
        finally:
            con.close()
    except PermissionError:
        print("  Access denied by macOS privacy permissions. Keep it blocked if you prefer, or grant your terminal read access in System Settings > Privacy & Security.")
    except sqlite3.OperationalError as exc:
        print(f"  Could not read database in read-only mode ({exc}). Close Skydive first or try again.")
    except Exception as exc:
        print(f"  Could not parse local history file ({exc.__class__.__name__}).")

print("")
print("=== 2. Mac App Settings File (com.openai.sky.dive.plist, no expiry date observed) ===")
plist_path = os.path.expanduser("~/Library/Preferences/com.openai.sky.dive.plist")
if not os.path.exists(plist_path):
    print("  Not found on this Mac account.")
else:
    try:
        with open(plist_path, "rb") as fh:
            prefs = plistlib.load(fh)
        history = prefs.get("skydive.launcherHistory") or []
        if not isinstance(history, list):
            print("  Settings file found, but launcher history format was unexpected.")
        else:
            print(f"  Total saved launcher entries: {len(history)} (showing up to last 5)")
            if not history:
                print("  (none)")
            for item in history[-5:]:
                print(f"  - {redact_preview(str(item), full_mode)}")
    except PermissionError:
        print("  Access denied by macOS privacy permissions.")
    except Exception as exc:
        print(f"  Could not read settings file ({exc.__class__.__name__}).")
PY
