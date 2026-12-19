// Local HTTP fixture only. The tests use no real credentials, displays or cloud services.
use axum::{
    body::Bytes,
    extract::State,
    http::{HeaderMap, Method, StatusCode, Uri},
    response::{IntoResponse, Response},
    Json, Router,
};
use reflexdesk::{
    connections::Connections,
    endpoint::Target,
    engine::{Network, Runtime},
    guard::Redactor,
    model::{signature, Origin},
    platform::Native,
    providers,
    settings::{self, Keys, Prefs, Protocol, Speech, Vessel},
};
use serde_json::{json, Value};
use std::{
    sync::{Arc, Mutex},
    time::Duration,
};
use tokio::{sync::Notify, time::timeout};
const WIRES: [Protocol; 4] = [
    Protocol::Chat,
    Protocol::Responses,
    Protocol::Messages,
    Protocol::Ollama,
];
const MARKER: &str = "private-fixture-marker";
const PIXELS: &str = "bm90LXNlbnNpdGl2ZQ==";
#[derive(Default)]
struct StateLog {
    requests: Mutex<Vec<(String, bool, bool, bool)>>,
    waiting: Notify,
    release: Notify,
}
struct Fixture {
    base: String,
    log: Arc<StateLog>,
    handle: tokio::task::JoinHandle<()>,
}
impl Drop for Fixture {
    fn drop(&mut self) {
        self.handle.abort()
    }
}
impl Fixture {
    async fn start() -> Self {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let base = format!("http://localhost:{}", listener.local_addr().unwrap().port());
        let log = Arc::new(StateLog::default());
        let app = Router::new().fallback(gateway).with_state(log.clone());
        let handle = tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
        Self { base, log, handle }
    }
    fn settings(&self, protocol: Protocol, model: &str) -> Prefs {
        Prefs {
            local_only: true,
            vessel: Vessel::Local,
            voice: Speech::Text,
            reflex: false,
            local_protocol: protocol,
            local_url: format!("{}/v1", self.base),
            local_model: model.into(),
            ..Default::default()
        }
    }
    fn count(&self) -> usize {
        self.log.requests.lock().unwrap().len()
    }
}
async fn gateway(
    State(log): State<Arc<StateLog>>,
    method: Method,
    uri: Uri,
    headers: HeaderMap,
    body: Bytes,
) -> Response {
    let path = uri.path();
    let text = String::from_utf8_lossy(&body);
    log.requests.lock().unwrap().push((
        uri.to_string(),
        headers.contains_key("authorization")
            || headers.contains_key("x-api-key")
            || headers.contains_key("cookie"),
        text.contains(MARKER),
        text.contains(PIXELS),
    ));
    if method == Method::GET && path == "/api/tags" {
        return Json(json!({"models":[{"name":"local"},{"name":"local"},{"model":"abc:1"}]}))
            .into_response();
    }
    if method == Method::GET && path == "/v1/models" {
        return Json(
            json!({"data":[{"id":"local"},"abc:1",{"id":"bad\nid"},{"id":"local"},{"id":MARKER}]}),
        )
        .into_response();
    }
    let parsed: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
    let model = parsed["model"].as_str().unwrap_or("");
    match model {
        "401" | "403" | "429" | "503" => {
            return (
                StatusCode::from_u16(model.parse().unwrap()).unwrap(),
                format!("never echo {MARKER}"),
            )
                .into_response();
        }
        "redirect" => {
            return (
                StatusCode::TEMPORARY_REDIRECT,
                [("location", "/should-not-be-called")],
                "",
            )
                .into_response()
        }
        "invalid" => return (StatusCode::OK, format!("{{{MARKER}")).into_response(),
        "error" => return Json(json!({"error":{"message":MARKER}})).into_response(),
        "delayed" => {
            log.waiting.notify_one();
            log.release.notified().await;
        }
        _ => {}
    }
    let interrupted = model == "cutoff";
    let value = match path {
        "/v1/chat/completions" => {
            json!({"choices":[{"message":{"role":"assistant","content":"READY"},"finish_reason":if interrupted{"length"}else{"stop"}}]})
        }
        "/v1/responses" => {
            json!({"status":if interrupted{"incomplete"}else{"completed"},"output":[{"type":"message","role":"assistant","content":[{"type":"output_text","text":"READY"}]}]})
        }
        "/v1/messages" => {
            json!({"type":"message","role":"assistant","stop_reason":if interrupted{"max_tokens"}else{"end_turn"},"content":[{"type":"text","text":"READY"}]})
        }
        "/api/chat" => {
            json!({"done":!interrupted,"message":{"role":"assistant","content":"READY"}})
        }
        _ => return StatusCode::NOT_FOUND.into_response(),
    };
    Json(value).into_response()
}
fn keys() -> Keys {
    let mut keys = Keys::default();
    keys.redactor = Redactor::new(vec![MARKER.to_string()]);
    keys
}
#[tokio::test]
async fn model_discovery_and_screen_privacy_across_four_wire_formats() {
    let host = Fixture::start().await;
    let k = keys();
    let http = settings::http();
    for protocol in WIRES {
        let mut p = host.settings(protocol, "local");
        let options = Target::new(&p, &k)
            .unwrap()
            .models(&http, &k)
            .await
            .unwrap();
        assert_eq!(options, ["abc:1", "local"]);
        for (pixels, secret) in [(false, false), (true, false), (true, true)] {
            p.pixels = pixels;
            p.screen = pixels;
            let prompt = if secret { MARKER } else { "Read this sample." };
            assert_eq!(
                providers::generate(&http, &k, &p, prompt, Some(PIXELS), true)
                    .await
                    .unwrap(),
                "READY"
            );
            let log = host.log.requests.lock().unwrap();
            let (path, credentials, exposed, image) = log.last().unwrap();
            assert!(!credentials && !exposed);
            assert_eq!(*image, pixels && !secret);
            assert!(!path.contains('?'))
        }
    }
    assert_eq!(host.count(), 16);
    assert!(host
        .log
        .requests
        .lock()
        .unwrap()
        .iter()
        .all(|(_, key, raw, _)| !*key && !*raw));
}
#[tokio::test]
async fn gateway_rejections_and_truncated_replies_never_retry_or_echo() {
    let host = Fixture::start().await;
    let k = keys();
    let http = settings::http();
    for protocol in WIRES {
        for model in [
            "401", "403", "429", "503", "redirect", "invalid", "error", "cutoff",
        ] {
            let p = host.settings(protocol, model);
            let count = host.count();
            let failure = providers::generate(&http, &k, &p, "Check", None, false)
                .await
                .unwrap_err()
                .to_string();
            assert!(!failure.contains(MARKER));
            assert!(!failure.contains("localhost"));
            assert_eq!(host.count(), count + 1);
        }
        let p = host.settings(protocol, "local");
        assert_eq!(
            providers::generate(&http, &k, &p, "Check", None, false)
                .await
                .unwrap(),
            "READY"
        )
    }
    assert_eq!(host.count(), 36);
}
#[tokio::test]
async fn cancelled_provider_check_releases_profile_and_never_saves_its_draft() {
    let host = Fixture::start().await;
    let dir = tempfile::tempdir().unwrap();
    let original = host.settings(Protocol::Ollama, "local");
    let rt = Arc::new(
        Runtime::new(
            dir.path().into(),
            Arc::new(Native),
            keys(),
            original.clone(),
            Arc::new(Network),
            Arc::new(|_, _| {}),
        )
        .unwrap(),
    );
    let panel = Arc::new(Connections::new(false));
    let work = rt.clone();
    let test_panel = panel.clone();
    let draft = host.settings(Protocol::Chat, "delayed");
    let job = tokio::spawn(async move {
        work.interruptible(test_panel.handle(&work, "test_provider", json!({"draft":draft})))
            .await
    });
    timeout(Duration::from_secs(2), host.log.waiting.notified())
        .await
        .unwrap();
    assert!(rt.edit().is_err());
    assert_eq!(rt.preferences(), original);
    rt.stop();
    assert!(timeout(Duration::from_secs(1), job)
        .await
        .unwrap()
        .unwrap()
        .is_err());
    host.log.release.notify_one();
    assert!(rt.edit().is_ok());
    assert!(!dir.path().join("settings.json").exists());
    let next = host.settings(Protocol::Messages, "local");
    panel
        .handle(
            &rt,
            "prefs",
            json!({"draft":next,"expected":signature(&original)}),
        )
        .await
        .unwrap();
    assert_eq!(
        panel.handle(&rt, "test_provider", json!({})).await.unwrap()["ok"],
        true
    );
    assert_eq!(host.count(), 2);
    let remote = Prefs {
        vessel: Vessel::Compatible,
        local_only: false,
        compatible_url: "https://example.com/v1".into(),
        ..next.clone()
    };
    for op in ["test_provider", "list_models", "login"] {
        let err = panel
            .handle(
                &rt,
                op,
                json!({"name":"codex","id":"unused","draft":remote}),
            )
            .await
            .unwrap_err();
        assert!(err.to_string().contains("Device only"));
    }
    assert!(rt
        .collect("https://example.com", "scrape", 1, "", Origin::Mcp)
        .await
        .is_err());
    assert_eq!(
        panel
            .handle(&rt, "auth_status", json!({"draft":remote}))
            .await
            .unwrap()["offline"],
        true
    );
    assert_eq!(rt.preferences(), next);
    assert_eq!(host.count(), 2);
}
