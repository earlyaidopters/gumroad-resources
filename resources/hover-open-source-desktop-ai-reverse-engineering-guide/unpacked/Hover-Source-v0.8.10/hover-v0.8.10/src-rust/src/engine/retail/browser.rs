//! Isolated public store view. Only the exact search and the verified
//! product page may navigate here. Never navigate to a URL supplied by a model.
use super::*;
use tauri::{
    webview::{NewWindowResponse, PermissionResponse},
    AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};

const SCRIPT: &str = include_str!("catalog.js");
#[derive(Default, serde::Deserialize)]
#[serde(default)]
pub(super) struct Page {
    pub items: Vec<RawItem>,
    pub empty: bool,
}
impl Page {
    pub(super) fn loaded(&self) -> bool {
        // A sponsored strip can occupy the first few positions and never
        // render availability. Check the full visible sample as it fills.
        self.items
            .iter()
            .filter(|row| !row.price.is_empty() && !row.availability.is_empty())
            .take(2)
            .count()
            == 2
            || (self.empty && self.items.is_empty())
    }
}
#[derive(Debug)]
pub(super) struct StoreDenied;
impl std::fmt::Display for StoreDenied {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Best Buy declined the live page request.")
    }
}
impl std::error::Error for StoreDenied {}
pub(super) struct Catalog {
    window: WebviewWindow,
    current: Url,
    allowed: Arc<RwLock<Url>>,
    keep: bool,
}
impl Drop for Catalog {
    fn drop(&mut self) {
        if !self.keep {
            let _ = self.window.destroy();
        }
    }
}
impl Catalog {
    pub(super) fn open(app: &AppHandle, search: Url) -> Result<Self> {
        ensure!(
            search.origin().ascii_serialization() == ORIGIN && search.path() == "/en-ca/search",
            "Expected a public store search"
        );
        // WebKit unregisters destroyed windows on its event loop. Reusing
        // the old label would race that callback on a second request.
        let label = format!("catalog-{}", uuid::Uuid::new_v4());
        for (key, prior) in app.webview_windows() {
            if key.starts_with("catalog-") {
                prior.destroy()?;
            }
        }
        let allowed = Arc::new(RwLock::new(search.clone()));
        let routes = allowed.clone();
        let window = WebviewWindowBuilder::new(app, &label, WebviewUrl::External(search.clone()))
            .title("www.bestbuy.ca  ·  Finding products")
            .inner_size(1180., 800.)
            .min_inner_size(710., 530.)
            .center()
            .incognito(true)
            .initialization_script(format!(
                "window.__hoverReadStore = window.__hoverReadStore || ({SCRIPT});"
            ))
            .disable_drag_drop_handler()
            .on_navigation(move |url| matches_url(url, &routes.read().unwrap()))
            .on_permission_request(|_, _| PermissionResponse::Deny)
            .on_new_window(|_, _| NewWindowResponse::Deny)
            .on_download(|_, _| false)
            .build()
            .context("Could not open the private store view")?;
        Ok(Self {
            window,
            current: search,
            allowed,
            keep: false,
        })
    }
    pub(super) fn keep_open(&mut self) {
        self.keep = true;
    }
    pub(super) fn dismiss(&mut self) {
        self.keep = false;
        let _ = self.window.destroy();
    }
    pub(super) fn caption(&self, label: &str) {
        let _ = self
            .window
            .set_title(&format!("www.bestbuy.ca  ·  {label}"));
    }
    // All arguments are serialized data. Never evaluate page strings or the
    // text of the user's request. A stalled renderer cannot pin a task.
    async fn read(&self, step: &str, selected: Value, paths: &[&str]) -> Result<Value> {
        let args = json!({"expected":self.current.path(),"step":step,"selected":selected,"shortlist":paths});
        let (tx, mut rx) = tokio::sync::mpsc::channel(1);
        let call = format!(
            "(() => {{try {{ if (!window.__hoverReadStore) return {{missing:true}}; return {{payload:window.__hoverReadStore({args})}} }} catch {{return {{failed:true}}}} }})()"
        );
        self.window
            .eval_with_callback(call, move |s| {
                let _ = tx.try_send(s);
            })
            .context("The store window was closed")?;
        let mut raw = match tokio::time::timeout(Duration::from_millis(1250), rx.recv())
            .await
            .context("The store stopped responding")?
        {
            Some(s) => s,
            None => {
                // WebKit can discard an evaluation while committing a new document.
                if self.window.is_visible().unwrap_or(false) {
                    return Ok(Value::Null);
                }
                bail!("The store window was closed")
            }
        };
        let missing = serde_json::from_str::<Value>(&raw)
            .ok()
            .is_some_and(|v| v["missing"] == true);
        if missing {
            let (tx2, mut rx2) = tokio::sync::mpsc::channel(1);
            self.window
                .eval_with_callback(
                    format!(
                        "(() => {{try {{ window.__hoverReadStore = ({SCRIPT}); return {{payload:window.__hoverReadStore({args})}} }} catch {{return {{failed:true}}}} }})()"
                    ),
                    move |s| {
                        let _ = tx2.try_send(s);
                    },
                )
                .context("The store window was closed")?;
            raw = match tokio::time::timeout(Duration::from_millis(1250), rx2.recv())
                .await
                .context("The store stopped responding")?
            {
                Some(s) => s,
                None => {
                    if self.window.is_visible().unwrap_or(false) {
                        return Ok(Value::Null);
                    }
                    bail!("The store window was closed")
                }
            };
        }
        ensure!(raw.len() < 90_000, "Unexpected page result");
        let mut response: Value = serde_json::from_str(&raw).unwrap_or_default();
        ensure!(
            response["failed"] != true,
            "The store changed its page layout"
        );
        let result = response["payload"].take();
        if !result.is_null() {
            ensure!(
                matches_url(&self.window.url()?, &self.current),
                "The product page changed"
            );
        }
        if result["storeDenied"] == true {
            return Err(StoreDenied.into());
        }
        Ok(result)
    }
    pub(super) async fn poll<T: serde::de::DeserializeOwned>(
        &self,
        step: &str,
        ms: u64,
        fit: impl Fn(&T) -> bool,
    ) -> Result<Option<T>> {
        let start = Instant::now();
        let mut last = None;
        let mut wait = 60;
        loop {
            if let Ok(data) = serde_json::from_value(self.read(step, Value::Null, &[]).await?) {
                if fit(&data) {
                    return Ok(Some(data));
                }
                last = Some(data);
            }
            if start.elapsed() >= Duration::from_millis(ms) {
                return Ok(last);
            }
            tokio::time::sleep(Duration::from_millis(wait)).await;
            wait = (wait + 15).min(170);
        }
    }
    pub(super) async fn compare(&self, items: &[Item]) -> Result<bool> {
        let paths = items.iter().map(|i| i.path.as_str()).collect::<Vec<_>>();
        let visible = self.read("compare", Value::Null, &paths).await?;
        Ok(all_present(&paths, &visible))
    }
    pub(super) async fn mark(&self, step: &str, selected: Value) -> Result<bool> {
        Ok(self.read(step, selected, &[]).await? == true)
    }
    pub(super) fn open_item(&mut self, item: &Item) -> Result<()> {
        ensure!(
            product_path(&item.path) && matches_url(&self.window.url()?, &self.current),
            "The search page changed"
        );
        let next = Url::parse(&format!("{ORIGIN}{}", item.path))?;
        *self.allowed.write().unwrap() = next.clone();
        self.window.navigate(next.clone())?;
        self.current = next;
        Ok(())
    }
}
// A duplicated promotional card cannot stand in for a missing product.
fn all_present(paths: &[&str], visible: &Value) -> bool {
    visible.as_array().is_some_and(|rows| {
        !paths.is_empty()
            && rows.len() <= 32
            && paths
                .iter()
                .all(|path| rows.iter().any(|row| row.as_str() == Some(*path)))
    })
}
fn matches_url(url: &Url, expected: &Url) -> bool {
    url.origin() == expected.origin()
        && url.username().is_empty()
        && url.password().is_none()
        && url.path() == expected.path()
        && url.query_pairs().eq(expected.query_pairs())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn promoted_cards_neither_block_a_loaded_list_nor_replace_a_missing_product() {
        let mut page = Page::default();
        for _ in 0..3 {
            page.items.push(RawItem::default());
        }
        assert!(!page.loaded());
        for _ in 0..2 {
            page.items.push(RawItem {
                price: "19.99".into(),
                availability: "Available to ship".into(),
                ..Default::default()
            });
        }
        assert!(page.loaded());
        assert!(all_present(&["a", "b"], &json!(["b", "a", "a"])));
        assert!(!all_present(&["a", "b"], &json!(["a", "a"])));
        assert!(!all_present(&["a", "b"], &json!(2)));
        assert!(!all_present(&[], &json!([])));
    }
    #[test]
    fn only_the_bound_product_or_the_bound_search_is_allowed() {
        let expected =
            Url::parse("https://www.bestbuy.ca/en-ca/search?search=portable+monitor").unwrap();
        assert!(matches_url(
            &Url::parse("https://www.bestbuy.ca/en-ca/search?search=portable%20monitor").unwrap(),
            &expected
        ));
        for u in [
            "tauri://localhost/index.html",
            "https://www.bestbuy.ca/en-ca/search?search=tablet",
            "https://www.bestbuy.ca/en-ca/search?search=portable+monitor&return=evil",
            "https://attacker@www.bestbuy.ca/en-ca/search?search=portable+monitor",
            "https://www.bestbuy.ca/en-ca/cart",
            "https://www.bestbuy.ca.fake.com/en-ca/search?search=portable+monitor",
        ] {
            assert!(!matches_url(&Url::parse(u).unwrap(), &expected));
        }
    }
}
