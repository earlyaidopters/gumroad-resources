//! Checks an execution-model connection end to end with the same calls Hover
//! makes: a plain reply, a structured JSON reply, a reply about an image, and
//! a wrong credential. It reads no screen and sends no input.
//!
//! cargo run --example provider_check -- openrouter [model]
//! cargo run --example provider_check -- local [model] [base url]
//! cargo run --example provider_check -- compatible <base url> <model>
//!
//! Keys come from the environment or ~/.env (OPENROUTER_API_KEY, or
//! COMPATIBLE_BASE_URL with COMPATIBLE_API_KEY). A local server needs none.
use anyhow::{Context, Result};
use reflexdesk::{
    providers,
    settings::{http, Keys, Prefs, Vessel, ROUTER_BASE},
};
use serde_json::{json, Value};
use std::time::Instant;

/// A 16 by 16 solid red JPEG, so the image check needs no file or screen.
fn red_square() -> String {
    use base64::{engine::general_purpose::STANDARD, Engine};
    let mut data = Vec::new();
    let mut picture = image::RgbImage::new(16, 16);
    for pixel in picture.pixels_mut() {
        *pixel = image::Rgb([230, 20, 20]);
    }
    image::codecs::jpeg::JpegEncoder::new(&mut data)
        .encode_image(&picture)
        .expect("encode");
    STANDARD.encode(data)
}

async fn timed(run: impl std::future::Future<Output = Result<String>>) -> (Result<String>, u128) {
    let start = Instant::now();
    let out = run.await;
    (out, start.elapsed().as_millis())
}

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let kind = args.first().map(String::as_str).unwrap_or("openrouter");
    let mut prefs = Prefs {
        pixels: true,
        ..Default::default()
    };
    match kind {
        "openrouter" => {
            prefs.vessel = Vessel::Compatible;
            prefs.compatible_url = ROUTER_BASE.into();
            if let Some(model) = args.get(1) {
                prefs.compatible_model = model.clone();
            }
        }
        "compatible" => {
            prefs.vessel = Vessel::Compatible;
            prefs.compatible_url = args.get(1).context("Pass a base URL")?.clone();
            prefs.compatible_model = args.get(2).context("Pass a model")?.clone();
        }
        "local" => {
            prefs.vessel = Vessel::Local;
            if let Some(model) = args.get(1) {
                prefs.local_model = model.clone();
            }
            if let Some(base) = args.get(2) {
                prefs.local_url = base.clone();
            }
        }
        other => anyhow::bail!("Unknown connection kind {other}"),
    }
    prefs.validate()?;
    let keys = Keys::for_prefs(false, &prefs)?;
    let client = http();
    let mut report = serde_json::Map::new();
    report.insert("connection".into(), json!(prefs.executor()));

    let (plain, ms) = timed(providers::generate(
        &client,
        &keys,
        &prefs,
        "A connection test. Reply with only the single word READY in upper case.",
        None,
        false,
    ))
    .await;
    report.insert(
        "plain".into(),
        json!({"ok": plain.as_ref().is_ok_and(|t| t.to_uppercase().contains("READY")), "ms": ms,
               "error": plain.as_ref().err().map(|e| e.to_string())}),
    );

    let (structured, ms) = timed(providers::generate(
        &client,
        &keys,
        &prefs,
        r#"Return only JSON {"choice":"el_002","confidence":0.9}. Choose the Save button. Options: {"el_001":"button Cancel","el_002":"button Save"}."#,
        None,
        true,
    ))
    .await;
    let parsed = structured
        .as_ref()
        .ok()
        .and_then(|text| providers::object(text).ok());
    report.insert(
        "structured".into(),
        json!({"ok": parsed.as_ref().is_some_and(|v: &Value| v["choice"] == "el_002"), "ms": ms,
               "error": structured.as_ref().err().map(|e| e.to_string())}),
    );

    let square = red_square();
    let (seen, ms) = timed(providers::generate(
        &client,
        &keys,
        &prefs,
        "What single colour fills this image? Reply with one word.",
        Some(&square),
        false,
    ))
    .await;
    report.insert(
        "image".into(),
        json!({"ok": seen.as_ref().is_ok_and(|t| t.to_lowercase().contains("red")), "ms": ms,
               "error": seen.as_ref().err().map(|e| e.to_string())}),
    );

    if kind != "local" {
        // A wrong key must fail with advice and without echoing the key.
        let wrong = "sk-or-v1-0000000000000000000000000000000000000000000000000000000000000000";
        std::env::set_var("OPENROUTER_API_KEY", wrong);
        std::env::set_var("COMPATIBLE_API_KEY", wrong);
        std::env::set_var(
            "HOVER_DATA_DIR",
            std::env::temp_dir().join("hover-provider-check"),
        );
        let bad = Keys::for_prefs(false, &prefs)?;
        let (denied, ms) = timed(providers::generate(
            &client,
            &bad,
            &prefs,
            "Say READY.",
            None,
            false,
        ))
        .await;
        let message = denied
            .as_ref()
            .err()
            .map(|e| e.to_string())
            .unwrap_or_default();
        report.insert(
            "wrong_key".into(),
            json!({"ok": denied.is_err() && !message.contains(wrong) && message.contains("credentials"),
                   "ms": ms, "message": message}),
        );
    }
    println!("{}", serde_json::to_string_pretty(&Value::Object(report))?);
    Ok(())
}
