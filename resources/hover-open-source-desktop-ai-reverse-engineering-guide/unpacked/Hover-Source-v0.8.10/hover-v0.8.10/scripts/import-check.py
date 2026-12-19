"""Read the real Rust exports using independent Python and SQLite readers."""

import csv
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


def verify(path, source):
    files = {p.suffix: p for p in (path / "Hover").iterdir()}
    assert set(files) == {".json", ".ndjson", ".csv", ".tsv"}
    dataset = json.loads(files[".json"].read_bytes())
    with files[".ndjson"].open(encoding="utf-8") as stream:
        records = [json.loads(line) for line in stream]
    assert records == dataset == source
    db = sqlite3.connect(":memory:")
    try:
        db.execute(
            "CREATE TABLE items(id TEXT PRIMARY KEY, cost REAL, title TEXT, details TEXT)"
        )
        for record in records:
            db.execute(
                "INSERT INTO items VALUES (?, ?, ?, ?)",
                (
                    record["id"],
                    record["cost"],
                    record["title"],
                    json.dumps(record["details"]),
                ),
            )
        count, total = db.execute("SELECT count(*), sum(cost) FROM items").fetchone()
        assert count == len(source) and total == sum(row["cost"] for row in source)
        stored = db.execute(
            "SELECT id, title, details FROM items ORDER BY id"
        ).fetchall()
        assert [(key, name, json.loads(info)) for key, name, info in stored] == [
            (r["id"], r["title"], r["details"]) for r in source
        ]
    finally:
        db.close()
    previous = None
    for kind, delimiter in [(".csv", ","), (".tsv", "\t")]:
        with files[kind].open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter=delimiter, strict=True)
            table = list(reader)
            assert sorted(reader.fieldnames) == [
                "'=header",
                "active",
                "cost",
                "details",
                "id",
                "note",
                "optional",
                "title",
            ]
        assert len(table) == len(source)
        if previous is not None:
            assert table == previous
        previous = table
        for row, original in zip(table, source):
            assert row["id"] == original["id"]
            assert row["title"] == original["title"]
            assert row["note"] == original["note"]
            assert row["cost"] == str(original["cost"])
            assert row["optional"] == (original.get("optional") or "")
            assert row["active"] == str(original["active"]).lower()
            assert json.loads(row["details"]) == original["details"]
            assert row["'=header"] == "'" + original["=header"]


def main():
    if not __debug__:
        raise RuntimeError("Use an interpreter with assertions enabled")
    p = Path(os.environ.get("CARGO_TARGET_DIR", "src-rust/target"))
    program = (
        p
        / "debug"
        / "examples"
        / ("export_check.exe" if sys.platform == "win32" else "export_check")
    )
    formulas = ["=1+2", "+3", "-4", "@ref", "  =x", "\t12", "\ufeff=1", "＝2"]
    rows = []
    for i in range(256):
        row = {
            "id": f"{i:05d}",
            "title": f'Crème, "tea" · 日本語 · 🫖 {i}',
            "note": "Indoor\toutdoor\nSecond line\r\nThird line",
            "details": {"tags": ["A", "B"], "rank": i, "missing": None},
            "active": bool(i % 2),
            "cost": i - 12.25,
            "=header": formulas[i % len(formulas)],
        }
        if i % 3:
            row["optional"] = "More" if i % 2 else None
        rows.append(row)
    with tempfile.TemporaryDirectory(prefix="exchange α ") as temp:
        subprocess.run(
            [str(program.resolve()), temp], input=json.dumps(rows).encode(), check=True
        )
        verify(Path(temp), rows)
    print(
        json.dumps(
            {
                "scope": "development",
                "rows": len(rows),
                "columns": 8,
                "readers": ["csv", "tsv", "json", "ndjson", "sqlite"],
                "formulaVariants": len(formulas),
                "verified": True,
            }
        )
    )


if __name__ == "__main__":
    main()
