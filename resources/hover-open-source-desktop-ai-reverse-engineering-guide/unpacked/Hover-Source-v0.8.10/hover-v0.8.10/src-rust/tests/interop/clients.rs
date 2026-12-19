use super::{Lab, TestWindow};
use reflexdesk::{bridge, mcp, model::Origin};
use serde_json::{json, Value};
use std::time::Duration;
use tokio::{
    io::{
        duplex, split, AsyncBufReadExt, AsyncWriteExt, BufReader, DuplexStream, Lines, ReadHalf,
        WriteHalf,
    },
    task::JoinHandle,
    time::{sleep, timeout},
};

const TIMEOUT: Duration = Duration::from_secs(3);
struct Client {
    input: WriteHalf<DuplexStream>,
    replies: Lines<BufReader<ReadHalf<DuplexStream>>>,
    handle: JoinHandle<()>,
}
impl Client {
    fn start(lab: &Lab) -> Self {
        let (pipe, client) = duplex(65536);
        let (reader, writer) = split(pipe);
        let (responses, input) = split(client);
        let path = lab.rt.dir.clone();
        let handle =
            tokio::spawn(async move { bridge::pipe_rpc(&path, reader, writer).await.unwrap() });
        Self {
            input,
            replies: BufReader::new(responses).lines(),
            handle,
        }
    }
    async fn send(&mut self, v: Value) {
        self.input
            .write_all(format!("{v}\n").as_bytes())
            .await
            .unwrap()
    }
    async fn reply(&mut self) -> Value {
        let raw = timeout(TIMEOUT, self.replies.next_line())
            .await
            .unwrap()
            .unwrap()
            .unwrap();
        serde_json::from_str(&raw).unwrap()
    }
    async fn close(mut self) {
        self.input.shutdown().await.unwrap();
        timeout(TIMEOUT, self.handle)
            .await
            .expect("proxy must promptly exit on EOF")
            .unwrap()
    }
}
fn call(id: impl Into<Value>, name: &str, args: Value) -> Value {
    json!({"jsonrpc":"2.0","id":id.into(),"method":"tools/call","params":{"name":name,"arguments":args}})
}
fn desktop(id: i32) -> Value {
    call(id, "run_desktop_task", json!({"goal":"Click refresh"}))
}
fn cancel(id: i32) -> Value {
    json!({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":id}})
}
async fn inert(lab: &Lab, nonce: &str) {
    timeout(TIMEOUT, async {
        while lab.rt.card().is_some() || lab.rt.lock.state() != "idle" || lab.rt.edit().is_err() {
            sleep(Duration::from_millis(4)).await;
        }
    })
    .await
    .expect("a closed request still owned a confirmation or profile");
    assert!(lab.rt.respond(nonce, true).is_err());
    assert_eq!(lab.count(), 0);
}
#[tokio::test]
async fn stdio_cancel_is_scoped_and_never_replays_a_pending_input() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let _link = bridge::start(lab.rt.clone()).await.unwrap();
    let mut a = Client::start(&lab);
    let mut b = Client::start(&lab);
    a.send(desktop(9)).await;
    let card = lab.pending().await;
    assert!(lab.rt.edit().is_err());
    b.send(cancel(9)).await;
    b.send(call(9, "status", json!({}))).await;
    assert_eq!(
        b.reply().await["result"]["structuredContent"]["state"],
        "review"
    );
    b.close().await;
    a.send(desktop(9)).await;
    assert_eq!(a.reply().await["error"]["code"], -32600);
    assert_eq!(lab.rt.card().unwrap().nonce, card.nonce);
    a.send(cancel(9)).await;
    inert(&lab, &card.nonce).await;
    a.send(call(10, "status", json!({}))).await;
    let reply = a.reply().await;
    assert_eq!(reply["id"], 10);
    assert_eq!(reply["result"]["structuredContent"]["state"], "idle");
    a.send(desktop(11)).await;
    let fresh = lab.pending().await;
    assert_ne!(fresh.nonce, card.nonce);
    assert!(lab.rt.respond(&card.nonce, true).is_err());
    a.close().await;
    inert(&lab, &fresh.nonce).await;
}
fn token(lab: &Lab) -> String {
    let value: Value =
        serde_json::from_slice(&std::fs::read(lab.rt.dir.join("bridge.json")).unwrap()).unwrap();
    value["token"].as_str().unwrap().into()
}
fn post(server: &bridge::Server, key: &str) -> reqwest::RequestBuilder {
    reqwest::Client::builder()
        .no_proxy()
        .timeout(TIMEOUT)
        .build()
        .unwrap()
        .post(format!("http://127.0.0.1:{}/mcp", server.port))
        .bearer_auth(key)
}
#[tokio::test]
async fn http_disconnect_and_bridge_rotation_cancel_owned_work_only() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let server = bridge::start(lab.rt.clone()).await.unwrap();
    let old_token = token(&lab);
    let old_guard = server.guard.clone();
    let task = tokio::spawn(post(&server, &old_token).json(&desktop(1)).send());
    let card = lab.pending().await;
    task.abort();
    let _ = task.await;
    inert(&lab, &card.nonce).await;
    let task = tokio::spawn(post(&server, &old_token).json(&desktop(2)).send());
    let card = lab.pending().await;
    drop(server);
    inert(&lab, &card.nonce).await;
    let _ = task.await.unwrap();
    let server = bridge::start(lab.rt.clone()).await.unwrap();
    assert_ne!(old_guard, server.guard);
    for key in [&old_guard, &old_token, &server.guard] {
        assert_eq!(
            post(&server, key)
                .json(&desktop(1))
                .send()
                .await
                .unwrap()
                .status(),
            401
        );
    }
    let job = lab.start(Origin::Mcp);
    let card = lab.pending().await;
    drop(server);
    assert_eq!(lab.rt.card().unwrap().nonce, card.nonce);
    lab.rt.respond(&card.nonce, false).unwrap();
    assert!(job.await.unwrap().is_err());
    inert(&lab, &card.nonce).await;
}
#[tokio::test]
async fn framing_errors_recover_without_accidentally_performing_work() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let _link = bridge::start(lab.rt.clone()).await.unwrap();
    let mut a = Client::start(&lab);
    for bytes in [
        b"{\n".to_vec(),
        vec![0xff, 0xfe, 10],
        format!("{}\n", "x".repeat(33000)).into_bytes(),
    ] {
        a.input.write_all(&bytes).await.unwrap();
        assert_eq!(a.reply().await["error"]["code"], -32700);
    }
    for invalid in [
        json!([]),
        json!({"jsonrpc":"2.0","id":false,"method":"tools/list"}),
        json!({"jsonrpc":"2.0","id":{},"method":"ping"}),
        json!({"jsonrpc":"2.0","id":null,"method":"ping"}),
    ] {
        a.send(invalid).await;
        assert_eq!(a.reply().await["error"]["code"], -32600);
    }
    for args in [
        json!({"goal":"Click refresh","allow":true}),
        json!({"goal":null}),
        json!({"goal":" "}),
        json!({"goal":"a".repeat(1601)}),
        json!({"goal":"prohibited\u{0}byte"}),
    ] {
        a.send(call(10, "run_desktop_task", args)).await;
        assert_eq!(a.reply().await["error"]["code"], -32602);
    }
    a.send(json!({"jsonrpc":"2.0","method":"tools/call","params":{"name":"run_desktop_task","arguments":{"goal":"Press"}}})).await;
    a.send(call("fresh", "status", json!({}))).await;
    assert_eq!(
        a.reply().await["result"]["structuredContent"]["state"],
        "idle"
    );
    a.close().await;
    assert_eq!(lab.b.calls.load(std::sync::atomic::Ordering::SeqCst), 0);
}
#[tokio::test]
async fn tools_are_checked_again_at_invocation_and_request_headers_must_match() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let link = bridge::start_with(
        lab.rt.clone(),
        mcp::Access {
            desktop: false,
            research: true,
        },
    )
    .await
    .unwrap();
    let key = token(&lab);
    let request = || post(&link, &key);
    let mut body = call(7, "status", json!({}));
    body["params"]["_meta"] =
        json!({(mcp::VERSION_KEY):mcp::MODERN,"io.modelcontextprotocol/clientCapabilities":{}});
    for (version, method, name, code) in [
        (mcp::MODERN, "tools/call", "stop", -32020),
        (mcp::MODERN, "tools/list", "status", -32020),
        ("2025-11-25", "tools/call", "status", -32020),
        ("unknown", "tools/call", "status", -32022),
    ] {
        let mut data = body.clone();
        if version == "unknown" {
            data["params"]["_meta"][mcp::VERSION_KEY] = json!(version)
        }
        let resp = request()
            .header("mcp-protocol-version", version)
            .header("mcp-method", method)
            .header("mcp-name", name)
            .json(&data)
            .send()
            .await
            .unwrap();
        assert_eq!(resp.status(), 400);
        assert_eq!(resp.json::<Value>().await.unwrap()["error"]["code"], code);
    }
    let research = |extra: Value| {
        let mut args = json!({"query_or_url":"a public source"});
        args.as_object_mut()
            .unwrap()
            .extend(extra.as_object().unwrap().clone());
        call(5, "research_with_firecrawl", args)
    };
    for data in [
        desktop(1),
        research(json!({"mode":"memory"})),
        research(json!({"limit":0})),
        research(json!({"limit":6})),
        research(json!({"columns":null})),
        research(json!({"approve":true})),
        research(json!({"mode":"search","columns":"q".repeat(241)})),
    ] {
        let reply = request().json(&data).send().await.unwrap();
        assert_eq!(reply.status(), 200);
        let error = reply.json::<Value>().await.unwrap();
        assert_eq!(error["id"], data["id"]);
        assert_eq!(error["error"]["code"], -32602);
        assert!(error.get("result").is_none());
    }
    assert_eq!(request().body("bad").send().await.unwrap().status(), 415);
    assert_eq!(
        request()
            .header("content-type", "application/json")
            .body("a".repeat(33000))
            .send()
            .await
            .unwrap()
            .status(),
        413
    );
    let reply = request()
        .json(&research(json!({"limit":5})))
        .send()
        .await
        .unwrap()
        .json::<Value>()
        .await
        .unwrap();
    assert_eq!(reply["result"]["isError"], true);
    assert!(!reply.to_string().contains("FIRECRAWL"));
    assert_eq!(lab.count(), 0);
}

#[tokio::test]
async fn rejected_tools_leave_all_http_clients_ready_for_the_next_valid_request() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let link = bridge::start(lab.rt.clone()).await.unwrap();
    let key = token(&lab);
    for version in mcp::SUPPORTED {
        let modern = version == mcp::MODERN;
        let send = |mut data: Value| {
            let mut req = post(&link, &key).header("MCP-Protocol-Version", version);
            if modern {
                data["params"]["_meta"] = json!({ (mcp::VERSION_KEY): version,
                    "io.modelcontextprotocol/clientCapabilities":{} });
                req = req.header("Mcp-Method", data["method"].as_str().unwrap());
                if let Some(name) = mcp::mirror_name(&data) {
                    req = req.header("Mcp-Name", mcp::encoded_name(name));
                }
            }
            req.json(&data).send()
        };
        for (body, status, code) in [
            (call(17, "approve", json!({})), 200, -32602),
            (call(18, "stop", json!({"allow":true})), 200, -32602),
            (
                json!({"id":19,"jsonrpc":"2.0","method":"unknown","params":{}}),
                if modern { 404 } else { 200 },
                -32601,
            ),
        ] {
            let resp = send(body.clone()).await.unwrap();
            assert_eq!(resp.status(), status);
            let rejection = resp.json::<Value>().await.unwrap();
            assert_eq!(rejection["id"], body["id"]);
            assert_eq!(rejection["error"]["code"], code);
            assert!(rejection.get("result").is_none());
        }
        let resp = send(call(20, "status", json!({}))).await.unwrap();
        assert_eq!(resp.status(), 200);
        let ok = resp.json::<Value>().await.unwrap();
        assert_eq!(ok["id"], 20);
        assert_eq!(ok["result"]["structuredContent"]["state"], "idle");
    }
    assert_eq!(lab.b.calls.load(std::sync::atomic::Ordering::SeqCst), 0);
}
