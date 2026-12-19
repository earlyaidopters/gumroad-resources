//! Write fixtures using the shipping exporter. Only the test runner selects a directory.
use anyhow::{ensure, Context, Result};
use reflexdesk::research;
use serde_json::Value;
use std::{io::Read, path::PathBuf};

fn main() -> Result<()> {
    let dir = PathBuf::from(
        std::env::args_os()
            .nth(1)
            .context("Provide an empty directory")?,
    );
    ensure!(
        dir.read_dir()?.next().is_none(),
        "Choose an empty directory"
    );
    let records: Vec<Value> = serde_json::from_reader(std::io::stdin().take(1_000_000))?;
    for format in ["json", "ndjson", "csv", "tsv"] {
        research::export(&dir, &records, format)?;
    }
    Ok(())
}
