use crate::providers::{cli, pipe};
use anyhow::{bail, ensure, Context, Result};
use serde_json::{json, Value};
use std::io::Write;

async fn gws(args: &[&str], params: Value) -> Result<Value> {
    let mut c = cli("gws")?;
    c.args(args).arg("--params").arg(params.to_string());
    let raw = pipe(c, "", 22).await?;
    serde_json::from_str(&raw).context("Sign in with the Workspace CLI first")
}
pub async fn calendar() -> Result<Value> {
    use time::format_description::well_known::Rfc3339;
    let now = time::OffsetDateTime::now_utc();
    let data=gws(&["calendar","events","list"],json!({"calendarId":"primary","singleEvents":true,"orderBy":"startTime","maxResults":20,"timeMin":now.format(&Rfc3339)?,"timeMax":(now+time::Duration::days(7)).format(&Rfc3339)?,"fields":"items(summary,start,end)"})).await?;
    let entries=data["items"].as_array().into_iter().flatten().map(|v|json!({"subject":v["summary"],"when":v["start"].get("dateTime").or(v["start"].get("date"))})).collect::<Vec<_>>();
    Ok(json!(entries))
}
async fn headers(id: &str) -> Result<Value> {
    ensure!(
        id.len() < 120 && id.chars().all(|c| c.is_ascii_alphanumeric()),
        "Invalid message ID"
    );
    let m=gws(&["gmail","users","messages","get"],json!({"userId":"me","id":id,"format":"metadata","metadataHeaders":["From","Subject","Message-ID","Date"]})).await?;
    let value = |key: &str| {
        m["payload"]["headers"]
            .as_array()
            .into_iter()
            .flatten()
            .find(|v| {
                v["name"]
                    .as_str()
                    .is_some_and(|s| s.eq_ignore_ascii_case(key))
            })
            .and_then(|v| v["value"].as_str())
            .unwrap_or("")
    };
    let from = value("from");
    let address = from
        .rsplit('<')
        .next()
        .unwrap_or("")
        .trim_end_matches('>')
        .trim();
    Ok(
        json!({"id":id,"thread":m["threadId"],"to":address,"from":from,"subject":value("subject"),"reply":value("message-id"),"when":value("date")}),
    )
}
pub async fn mail(q: &str) -> Result<Value> {
    let messages = gws(
        &["gmail", "users", "messages", "list"],
        json!({"userId":"me","q":q,"maxResults":5}),
    )
    .await?;
    let ids: Vec<&str> = messages["messages"]
        .as_array()
        .into_iter()
        .flatten()
        .map(|m| m["id"].as_str().unwrap_or_default())
        .collect();
    let entries = futures_util::future::try_join_all(ids.into_iter().map(headers)).await?;
    Ok(json!(entries))
}
pub async fn draft(id: &str, body: &str) -> Result<Value> {
    let body = body.trim();
    ensure!(
        !body.is_empty() && body.len() < 32000,
        "Enter a short reply"
    );
    let msg = headers(id).await?;
    let field = |n: &str| msg[n].as_str().unwrap_or("");
    let address = field("to");
    let reply = field("reply").trim();
    let thread = field("thread").trim();
    let valid_reply = reply.len() <= 254
        && reply.starts_with('<')
        && reply.ends_with('>')
        && reply.contains('@')
        && reply
            .bytes()
            .all(|b| (0x21..=0x7e).contains(&b) && !matches!(b, b'\\' | b'"'));
    let valid_thread = !thread.is_empty()
        && thread.len() <= 120
        && !thread.starts_with('-')
        && thread
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-'));
    if !address.contains('@')
        || address.starts_with('-')
        || address.contains([',', ';', ' ', '\r', '\n'])
        || !valid_reply
        || !valid_thread
    {
        bail!("Cannot verify reply address or thread")
    }
    let raw_subject = field("subject").trim();
    let subject = if raw_subject.to_ascii_lowercase().starts_with("re:") {
        raw_subject.to_owned()
    } else {
        format!("Re: {raw_subject}")
    };
    ensure!(
        !subject.starts_with('-') && !subject.chars().any(|c| c.is_control()),
        "Invalid subject"
    );
    let mut file = tempfile::NamedTempFile::new()?;
    file.write_all(body.as_bytes())?;
    let mut c = cli("gws-mail")?;
    c.args([
        "draft",
        "create",
        "--account",
        "primary",
        "--to",
        address,
        "--subject",
        &subject,
        "--thread-id",
        thread,
        "--in-reply-to",
        reply,
        "--references",
        reply,
        "--fluid",
        "--body-file",
    ])
    .arg(file.path());
    let response: Value = serde_json::from_str(&pipe(c, "", 35).await?)?;
    let draft_id = response["id"]
        .as_str()
        .context("Draft ID unavailable. Check Drafts before retrying.")?;
    let readback = gws(
        &["gmail", "users", "drafts", "get"],
        json!({"userId":"me","id":draft_id,"format":"full"}),
    )
    .await?;
    let m = &readback["message"];
    ensure!(
        m["labelIds"]
            .as_array()
            .is_some_and(|v| v.iter().any(|x| x == "DRAFT"))
            && m["threadId"] == msg["thread"],
        "Check Drafts. Could not verify the saved thread."
    );
    verify_parts(&m["payload"])?;
    Ok(json!({"draft":true,"to":address,"subject":subject,"body":body,"thread":field("thread")}))
}
fn verify_parts(payload: &Value) -> Result<()> {
    use base64::{
        engine::general_purpose::{URL_SAFE, URL_SAFE_NO_PAD},
        Engine,
    };
    let mut plain = false;
    let mut html = false;
    for part in payload["parts"].as_array().into_iter().flatten() {
        let Some(raw) = part["body"]["data"].as_str() else {
            continue;
        };
        let s = String::from_utf8(
            URL_SAFE
                .decode(raw)
                .or_else(|_| URL_SAFE_NO_PAD.decode(raw))?,
        )?;
        if part["mimeType"] == "text/plain" {
            plain = !s.is_empty() && !s.starts_with(char::is_whitespace);
        }
        if part["mimeType"] == "text/html" {
            let first = s
                .split("<body")
                .nth(1)
                .and_then(|b| b.split_once('>'))
                .map_or(s.as_str(), |(_, t)| t)
                .trim_start();
            html = !first.is_empty()
                && !first.to_lowercase().starts_with("<br")
                && !first.starts_with("<p></p>");
        }
    }
    ensure!(
        plain && html,
        "Check the saved draft formatting before continuing"
    );
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    use base64::{
        engine::general_purpose::{URL_SAFE, URL_SAFE_NO_PAD},
        Engine,
    };

    fn parts(plain: &str, html: &str) -> Value {
        json!({"parts":[
           {"mimeType":"text/plain","body":{"data":URL_SAFE_NO_PAD.encode(plain)}},
           {"mimeType":"text/html","body":{"data":URL_SAFE.encode(html)}}
        ]})
    }

    #[test]
    fn multipart_readback_checks_the_first_line_in_both_formats() {
        let body = r#"<html><body style="margin:0;padding:0"><div>Hi,</div></body></html>"#;
        assert!(verify_parts(&parts("Hi,\n\nHere is the note.", body)).is_ok());
        for bad in ["\nHi,", " Hi,", ""] {
            assert!(verify_parts(&parts(bad, body)).is_err())
        }
        for bad in ["<body><br>Hi,", "<p></p><p>Hi,</p>", ""] {
            assert!(verify_parts(&parts("Hi,", bad)).is_err())
        }
        assert!(verify_parts(&json!({})).is_err());
    }
}
