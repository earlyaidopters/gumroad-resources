//! Explicit, single-destination requests do not depend on whatever is behind
//! the widget. Complex tasks and references to the current page stay with the planner.
use crate::{model::Step, youtube::VideoQuery};
use regex::Regex;
use reqwest::Url;
use std::sync::LazyLock;
#[cfg(target_os = "macos")]
use std::{
    collections::HashMap,
    sync::RwLock,
    time::{Duration, Instant},
};

pub(crate) const GROK_URL: &str = "https://x.com/i/grok";

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Destination {
    Url(String),
    App(String),
}
#[derive(Debug, Clone)]
pub struct Navigation {
    pub destination: Destination,
    pub browser: Option<&'static str>,
    pub video: Option<VideoQuery>,
    pub(crate) compare: Option<String>,
    pub(crate) observed_post: Option<u32>,
    pub label: String,
}

impl Navigation {
    pub fn app(name: &str) -> Self {
        Self {
            destination: Destination::App(name.into()),
            browser: None,
            label: name.into(),
            video: None,
            observed_post: None,
            compare: None,
        }
    }
    pub fn web(url: &str, browser: Option<&'static str>) -> Self {
        Self {
            destination: Destination::Url(url.into()),
            browser,
            label: url.into(),
            observed_post: None,
            video: None,
            compare: None,
        }
    }
    pub(crate) fn activity(&self) -> String {
        if let Destination::App(app) = &self.destination {
            return format!("Opening {app}");
        }
        if self.video.is_some() {
            return "Searching YouTube".into();
        }
        if self.label.starts_with("Amazon.") {
            return if self.label.contains(" search for ") {
                "Searching Amazon"
            } else {
                "Opening Amazon"
            }
            .into();
        }
        if self.label.starts_with("Google search") {
            return "Searching Google".into();
        }
        self.browser
            .map(|name| format!("Opening {name}"))
            .unwrap_or_else(|| "Opening page".into())
    }
    pub fn step(&self) -> Step {
        let mut s = Step::new(format!("Open {}", self.label));
        match &self.destination {
            Destination::Url(url) => s.open_url = Some(url.clone()),
            Destination::App(name) => s.open_app = Some(name.clone()),
        }
        s
    }
    pub fn target(&self) -> &str {
        match &self.destination {
            Destination::Url(url) => url,
            Destination::App(app) => app,
        }
    }
}

pub(crate) fn application(raw: &str) -> Option<&'static str> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "safari" => Some("Safari"),
        "chrome" | "google chrome" => Some("Google Chrome"),
        "edge" | "microsoft edge" => Some("Microsoft Edge"),
        "firefox" | "mozilla firefox" => Some("Firefox"),
        "brave" | "brave browser" => Some("Brave Browser"),
        "arc" => Some("Arc"),
        "notes" | "apple notes" => Some("Notes"),
        "calendar" | "apple calendar" => Some("Calendar"),
        "calculator" => Some("Calculator"),
        "finder" => Some("Finder"),
        "mail" | "apple mail" => Some("Mail"),
        "spotify" => Some("Spotify"),
        "messages" | "imessage" => Some("Messages"),
        "music" | "apple music" => Some("Music"),
        "slack" => Some("Slack"),
        "discord" => Some("Discord"),
        "textedit" | "text edit" => Some("TextEdit"),
        "notepad" => Some("Notepad"),
        "preview" => Some("Preview"),
        "photos" => Some("Photos"),
        "reminders" => Some("Reminders"),
        "zoom" => Some("zoom.us"),
        "facetime" => Some("FaceTime"),
        "maps" => Some("Maps"),
        "clock" => Some("Clock"),
        "weather" => Some("Weather"),
        "terminal" => Some("Terminal"),
        "system settings" => Some("System Settings"),
        "1password" => Some("1Password"),
        "cursor" => Some("Cursor"),
        "vscode" | "vs code" | "visual studio code" => Some("Visual Studio Code"),
        "notion" => Some("Notion"),
        "obsidian" => Some("Obsidian"),
        "figma" => Some("Figma"),
        "linear" => Some("Linear"),
        "screen studio" => Some("Screen Studio"),
        "codex" => Some("Codex"),
        "claude" => Some("Claude"),
        "warp" => Some("Warp"),
        "ghostty" => Some("Ghostty"),
        "zed" => Some("Zed"),
        "iterm" | "iterm2" => Some("iTerm"),
        "xcode" => Some("Xcode"),
        "chatgpt" => Some("ChatGPT"),
        "whatsapp" => Some("WhatsApp"),
        "telegram" => Some("Telegram"),
        "loom" => Some("Loom"),
        "raycast" => Some("Raycast"),
        "docker" => Some("Docker"),
        "obs" | "obs studio" => Some("OBS"),
        "vlc" => Some("VLC"),
        "capcut" => Some("CapCut"),
        "davinci resolve" => Some("DaVinci Resolve"),
        "final cut" | "final cut pro" => Some("Final Cut Pro"),
        "t3 code" => Some("T3 Code"),
        "antigravity" => Some("Antigravity"),
        _ => None,
    }
}

/// Cached index of locally installed macOS `.app` bundles so opening any installed
/// app resolves in <1ms without an LLM round-trip.
pub(crate) fn installed_application(raw: &str) -> Option<String> {
    if let Some(known) = application(raw) {
        return Some(known.to_owned());
    }
    #[cfg(target_os = "macos")]
    {
        static APP_INDEX: LazyLock<RwLock<(Instant, HashMap<String, String>)>> =
            LazyLock::new(|| {
                RwLock::new((
                    Instant::now()
                        .checked_sub(Duration::from_secs(120))
                        .unwrap_or_else(Instant::now),
                    HashMap::new(),
                ))
            });
        let needle = raw.trim().trim_end_matches(".app").to_ascii_lowercase();
        if needle.len() < 2 || needle.len() > 48 || needle.contains('/') || needle.contains("..") {
            return None;
        }
        let fresh = APP_INDEX
            .read()
            .ok()
            .filter(|guard| !guard.1.is_empty() && guard.0.elapsed() < Duration::from_secs(60))
            .map(|guard| guard.1.get(&needle).cloned());
        if let Some(hit) = fresh {
            return hit;
        }
        let mut map = HashMap::new();
        let mut roots = vec![
            std::path::PathBuf::from("/Applications"),
            std::path::PathBuf::from("/System/Applications"),
            std::path::PathBuf::from("/System/Applications/Utilities"),
        ];
        if let Some(home) = dirs::home_dir() {
            roots.push(home.join("Applications"));
        }
        for root in roots {
            let Ok(entries) = std::fs::read_dir(root) else {
                continue;
            };
            for entry in entries.flatten().take(256) {
                let name = entry.file_name();
                let Some(name_str) = name.to_str() else {
                    continue;
                };
                if let Some(stem) = name_str.strip_suffix(".app") {
                    let key = stem.to_ascii_lowercase();
                    map.entry(key).or_insert_with(|| stem.to_owned());
                }
            }
        }
        let found = map.get(&needle).cloned();
        if let Ok(mut guard) = APP_INDEX.write() {
            *guard = (Instant::now(), map);
        }
        found
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = raw;
        None
    }
}

static BROWSER: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:in|using|with|on|via) (?:the )?((?:google )?chrome|safari|firefox|brave(?: browser)?|(?:microsoft )?edge|arc)(?: browser)?(?:$|,\s*|\s+and\s+)").unwrap()
});
static BROWSER_FIRST: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:open(?: up)?|go (?:to|on|open)|launch|use) ((?:google )?chrome|safari|firefox|brave(?: browser)?|(?:microsoft )?edge|arc)(?: browser)?(?:,\s*| (?:and |to )(?:then )?)").unwrap()
});
pub fn requested_browser(goal: &str) -> Option<&'static str> {
    BROWSER
        .captures(goal)
        .or_else(|| BROWSER_FIRST.captures(goal))
        .and_then(|c| application(&c[1]))
}

static OPEN: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:(?:go )?open(?: up)?|go (?:to|on|onto)|visit|navigate to|launch|bring up|pull up|switch (?:over )?to|focus|show me|start) (?:the )?(.+)$").unwrap()
});
static PREFIX: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:(?:(?:can|could|would) you |please |go ahead and |go (?:(?:ahead|out) and )?please |go and )+)").unwrap()
});
static DOMAIN: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,}(?:[/?#][^\s]*)?$").unwrap()
});
static MORE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:then|afterwards|unless|before|after that|followed by|and (?:also |then )?(?:click|type|like|hit|select|copy|post|send|subscribe|share|save|press|comment|delete|download|open|play|watch|summari[sz]e|report|extract|tell|make|create))\b|[;\r\n]").unwrap()
});
static DATA: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:firecrawl|scrape|csv|dataset|spreadsheet|research sources|collect (?:all|the)|export to)\b").unwrap()
});
static GOOGLE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:(?:go (?:on|to) |open )?google (?:and )?(?:(?:search|look) (?:for |up )?)?|(?:go )?search (?:on )?google (?:for )?|(?:go )?(?:search (?:for )?|look up )(.+) on google$)(.*)$").unwrap()
});

pub(crate) fn without_prefix(input: &str) -> std::borrow::Cow<'_, str> {
    PREFIX.replace(crate::utterance::lead(input), "")
}

// Separate requests for a recommendation from literal search commands.
// Never send an instruction to purchase, sign in or change an account as a query.
fn amazon(q: &str, browser: Option<&'static str>, region: &str) -> Option<Navigation> {
    static SEARCH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(concat!(
            r"(?ix)^(?:(?:go\ (?:to|on|onto)|visit|open(?:\ up)?|show\ me|search(?:\ on)?)\ )?",
            r"(?:www\.)?amazon(?<site>\.ca|\.com|\.co\.uk|\ canada|\ uk|\ us)?",
            r"(?:\ (?:and\ )?(?:search(?:\ for)?|find(?:\ me)?|look\ (?:up|for)|for)\ (?<terms>.+?)(?:\ on\ (?:the\ )?(?:site|website))?)?$"
        )).unwrap()
    });
    static REVERSE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:(?:go )?(?:find(?: me)?|recommend(?: me)?|pick(?: me)?|choose(?: me)?)|search(?: for)?|look (?:up|for)|show me) (.+) (?:on|at|from) ((?:www\.)?amazon(?:\.ca|\.com|\.co\.uk| canada| uk| us)?)$").unwrap()
    });
    static COMPOUND: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:and|also|or|compare|explain|buy|order|purchase|checkout|cart|add to|check out|recommend|tell me|show me|summari[sz]e|choose|pick|review the|my account|my orders)\b|[;:?!\r\n]").unwrap()
    });
    static QUALITY: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:(?:a|an|the) )?(?:good|great|best|top[- ]rated|highly[- ]rated|well[- ]reviewed) (.+)$").unwrap()
    });
    static RECOMMEND: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"(?i)\b(?:find|recommend|pick|choose)\b").unwrap());
    static ARTICLE: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"(?i)^(?:(?:a|an|the) )?(?:brand[- ]new |new )?").unwrap());
    let normalized = REVERSE.replace(q, "$2 search for $1");
    let m = SEARCH.captures(&normalized)?;
    let site = m
        .name("site")
        .map_or("", |v| v.as_str())
        .to_ascii_lowercase();
    let suffix = match site.as_str() {
        ".com" | " us" => "com",
        ".ca" | " canada" => "ca",
        ".co.uk" | " uk" => "co.uk",
        _ => match region {
            "CA" => "ca",
            "GB" => "co.uk",
            "AU" => "com.au",
            "DE" => "de",
            "FR" => "fr",
            "ES" => "es",
            "IT" => "it",
            "IN" => "in",
            "JP" => "co.jp",
            _ => "com",
        },
    };
    let mut url = Url::parse(&format!("https://www.amazon.{suffix}/")).ok()?;
    let mut label = format!("Amazon.{suffix}");
    let mut compare = None;
    if let Some(terms) = m.name("terms") {
        let query = terms.as_str().trim();
        if query.is_empty() || query.len() > 240 || COMPOUND.is_match(query) {
            return None;
        }
        let quality = QUALITY.captures(query);
        let recommend = quality.is_some() || RECOMMEND.is_match(q);
        let product = quality
            .as_ref()
            .map_or(query, |m| m.get(1).unwrap().as_str());
        let normalized = ARTICLE.replace(product, "");
        let product = if recommend
            && !normalized.is_empty()
            && !product.to_ascii_lowercase().starts_with("new balance ")
        {
            normalized.trim()
        } else {
            product
        };
        if product.is_empty() {
            return None;
        }
        url.set_path("s");
        url.query_pairs_mut().append_pair("k", product);
        label.push_str(&format!(" search for “{product}”"));
        if recommend {
            compare = Some(product.to_owned());
            url.query_pairs_mut().append_pair("s", "review-rank");
            label.push_str(" sorted by customer reviews");
        }
    }
    let mut nav = Navigation::web(url.as_str(), browser);
    nav.label = label;
    nav.compare = compare;
    Some(nav)
}

pub(crate) fn wants_selection_here(goal: &str) -> bool {
    static HERE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:go )?(?:find|pick|choose|recommend)(?: me)? (?:the )?(?:best|top[- ]rated)(?: one| item| thing| option| product)? (?:here|on this page|out of these)[.!?]?$").unwrap()
    });
    HERE.is_match(&without_prefix(goal))
}

// Reconstruct a search from the visible public results page. Never copy
// browser tracking parameters, referral paths or unrelated document URLs.
pub(crate) fn visible_results(document: &str, app: &str) -> Option<Navigation> {
    let site = Url::parse(document).ok()?;
    if site.scheme() != "https"
        || !site.username().is_empty()
        || site.password().is_some()
        || site.port().is_some()
        || site.path() != "/s"
    {
        return None;
    }
    let suffix = site.host_str()?.strip_prefix("www.amazon.")?;
    if !matches!(
        suffix,
        "com" | "ca" | "co.uk" | "com.au" | "in" | "de" | "fr" | "es" | "it" | "co.jp"
    ) {
        return None;
    }
    let mut terms = site.query_pairs().filter(|(k, _)| k == "k");
    let (_, query) = terms.next()?;
    if terms.next().is_some()
        || query.trim().is_empty()
        || query.len() > 160
        || !query
            .chars()
            .all(|c| c.is_alphanumeric() || " +-.&".contains(c))
        || crate::guard::injected(&query)
    {
        return None;
    }
    let mut url = Url::parse(&format!("https://www.amazon.{suffix}/s")).ok()?;
    url.query_pairs_mut()
        .append_pair("k", &query)
        .append_pair("s", "review-rank");
    let mut nav = Navigation::web(url.as_str(), Some(application(app)?));
    nav.label = format!("Amazon.{suffix} search for “{query}” sorted by customer reviews");
    nav.compare = Some(query.into_owned());
    Some(nav)
}

/// "Search Twitter for the Raptors game" opens the site's own search. It is
/// a navigation, not a research job: nothing is typed into an assistant and
/// nothing is ranked.
pub(crate) fn x_search(input: &str) -> Option<Navigation> {
    static SEARCH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(concat!(
            r"(?i)^(?:search|look)(?: on| up on)? (?:twitter|x|x\.com)(?: for)?(?: posts?| tweets?)?(?: about| on| for)? (?<a>.+)$",
            r"|^search (?:for )?(?<b>.+) on (?:twitter|x|x\.com)$"
        ))
        .unwrap()
    });
    static RESEARCH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:rank|compare|summari[sz]e|trending|viral|most (?:liked|shared|viewed)|popular|best|top (?:(?:\d+|three|five|ten) )?(?:posts?|tweets?|threads?)|top (?:\d+|three|five|ten)|then|and (?:click|open|reply|like|send|tell|give|show))\b").unwrap()
    });
    let text = crate::utterance::core(input);
    if text.contains(['\r', '\n']) || RESEARCH.is_match(text) {
        return None;
    }
    let found = SEARCH.captures(text)?;
    let terms = found.name("a").or_else(|| found.name("b"))?.as_str().trim();
    if terms.is_empty() || terms.len() > 200 {
        return None;
    }
    let mut url = Url::parse("https://x.com/search").ok()?;
    url.query_pairs_mut().append_pair("q", terms);
    let mut nav = Navigation::web(url.as_str(), requested_browser(input));
    nav.label = format!("X search for {terms}");
    Some(nav)
}

pub fn parse(input: &str) -> Option<Navigation> {
    let trimmed = crate::utterance::tail(input.trim().trim_end_matches(['.', '!']));
    if trimmed.contains(['\r', '\n']) {
        return None;
    }
    if let Some(search) = x_search(trimmed) {
        return Some(search);
    }
    let mut q = without_prefix(trimmed).into_owned();
    if !q.contains("://") && !q.contains('?') {
        q = q.split_whitespace().collect::<Vec<_>>().join(" ");
    }
    if !q.contains("://") && q.ends_with('?') && trimmed.len() != q.len() {
        q.pop();
    }
    let browser = requested_browser(&q);
    if browser.is_some() {
        q = BROWSER_FIRST.replace(&q, "").into_owned();
        q = BROWSER.replace(&q, "").trim().to_string();
    }
    static NEW_GROK_CHAT: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(concat!(
            r"(?i)^(?:okay,? )?(?:(?:can|could|would) you )?(?:go and )?(?:uh,? )?",
            r"(?:create|start|open) (?:a )?(?:brand[- ]new|new|fresh) ",
            r"(?:grok chat|chat (?:with|in|on) grok)(?: on x)?",
            r"(?:[.?!] it(?:'s| is) on screen)?[.?!]?$"
        ))
        .unwrap()
    });
    if NEW_GROK_CHAT.is_match(&q) {
        let mut nav = Navigation::web(GROK_URL, browser);
        nav.label = "a new Grok chat".into();
        return Some(nav);
    }
    // “Open YouTube and play ...” is a single watch request. Subsequent
    // steps such as a click, download or summary still require the planner.
    static WATCH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(
      r"(?i)^(?:go (?:on|to|onto)|open(?: up)?|visit|launch) you ?tube(?:\.com)? and (play|watch) (.+)$").unwrap()
    });
    q = WATCH.replace(&q, "$1 $2 on YouTube").into_owned();
    let open = OPEN.captures(&q);
    let raw = open.as_ref().map(|m| m[1].trim()).unwrap_or(&q);
    if raw.starts_with("https://") || raw.starts_with("http://") || DOMAIN.is_match(raw) {
        if raw.contains(char::is_whitespace) {
            return None;
        }
        let url = if raw.contains("://") {
            raw.to_owned()
        } else {
            format!("https://{raw}")
        };
        return Some(Navigation::web(&url, browser));
    }
    // A review request is part of the comparison. Only consume an exact,
    // read-only suffix. Other compound tasks still go to the planner.
    static REVIEWS: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)(?:,? (?:and|then|and then) )(?:(?:go through|read|check|compare|look at|open|click on|show me) (?:the |its )?(?:customer )?reviews)(?: and (?:tell me why|pick (?:one|the best)))?[.!?]?$").unwrap()
    });
    if q.to_ascii_lowercase().contains("amazon") {
        let base = REVIEWS.replace(&q, "");
        if !MORE.is_match(&base) && !DATA.is_match(&base) {
            if let Some(mut nav) = amazon(&base, browser, &crate::platform::region()) {
                if base == q {
                    return Some(nav);
                }
                if nav.compare.is_some() {
                    return Some(nav);
                }
                if let Some((_, term)) = Url::parse(nav.target())
                    .ok()?
                    .query_pairs()
                    .find(|(k, _)| k == "k")
                {
                    nav.compare = Some(term.into_owned());
                    nav.destination = Destination::Url(format!("{}&s=review-rank", nav.target()));
                    nav.label.push_str(" sorted by customer reviews");
                    return Some(nav);
                }
            }
        }
    }
    if MORE.is_match(&q) || DATA.is_match(&q) {
        return None;
    }
    if open.is_some() {
        let candidate = raw.trim_end_matches(" app");
        if let Some(app) = application(candidate) {
            return Some(Navigation::app(app));
        }
        let site = match raw.to_lowercase().as_str() {
            "youtube" | "you tube" => "https://www.youtube.com/",
            "youtube studio" => "https://studio.youtube.com/",
            "google" => "https://www.google.com/",
            "gmail" => "https://mail.google.com/",
            "google calendar" => "https://calendar.google.com/",
            "google drive" => "https://drive.google.com/",
            "github" => "https://github.com",
            "reddit" => "https://www.reddit.com/",
            "linkedin" => "https://www.linkedin.com/",
            "google docs" => "https://docs.google.com/",
            _ => "",
        };
        if !site.is_empty() {
            let mut nav = Navigation::web(site, browser);
            nav.label = raw.into();
            return Some(nav);
        }
        if browser.is_none() {
            if let Some(app) = installed_application(candidate) {
                return Some(Navigation::app(&app));
            }
        }
    }
    if let Some(video) = VideoQuery::parse(&q) {
        let mut nav = Navigation::web(video.search_url().as_str(), browser);
        nav.label = format!("YouTube search for “{}”", video.terms);
        nav.video = Some(video);
        return Some(nav);
    }
    static WEB_SEARCH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:search(?: the web)?(?: for)?|look up) (.+)$").unwrap()
    });
    if let Some(m) = GOOGLE
        .captures(&q)
        .or_else(|| browser.and_then(|_| WEB_SEARCH.captures(&q)))
    {
        let terms = m.get(1).or_else(|| m.get(2))?.as_str().trim();
        if terms.is_empty() {
            return None;
        }
        let mut url = Url::parse("https://www.google.com/search").ok()?;
        url.query_pairs_mut().append_pair("q", terms);
        let mut nav = Navigation::web(url.as_str(), browser);
        nav.label = format!("Google search for “{terms}”");
        return Some(nav);
    }
    None
}

pub(crate) fn is_browser(app: &str) -> bool {
    let trimmed = app.trim();
    let trimmed = trimmed
        .strip_suffix(".app")
        .or_else(|| trimmed.strip_suffix(".exe"))
        .unwrap_or(trimmed);
    [
        "Safari",
        "Google Chrome",
        "Chrome",
        "Firefox",
        "Microsoft Edge",
        "msedge",
        "Brave Browser",
        "Brave",
        "Arc",
        "Chromium",
        "Opera",
        "Vivaldi",
        "Orion",
        "Zen",
        "Safari Technology Preview",
    ]
    .iter()
    .any(|name| trimmed.eq_ignore_ascii_case(name))
}

pub fn same_app(expected: &str, actual: &str) -> bool {
    let normalize = |s: &str| {
        let lower = s.trim().to_lowercase();
        let name = lower.trim_end_matches(".app").trim_end_matches(".exe");
        match name {
            "chrome" => "google chrome".into(),
            "msedge" => "microsoft edge".into(),
            "brave" => "brave browser".into(),
            "calculatorapp" | "calc" => "calculator".into(),
            _ => name.to_string(),
        }
    };
    normalize(expected) == normalize(actual)
}
/// Local verification only. Never send an address bar or unrelated tabs to a provider.
pub fn same_page(expected: &str, actual: &str) -> bool {
    let (Ok(a), Ok(b)) = (Url::parse(expected), Url::parse(actual)) else {
        return false;
    };
    if a.origin() != b.origin() {
        return false;
    }
    // Bare root destinations (e.g. Gmail, Drive, Docs, Calendar, LinkedIn)
    // immediately redirect to an inbox/feed path on the same origin.
    if a.path() == "/" && a.query().is_none() && a.fragment().is_none() {
        return true;
    }
    if a.path() != b.path() || a.fragment() != b.fragment() {
        return false;
    }
    if a.host_str() == Some("www.youtube.com") {
        let key = match a.path() {
            "/watch" => "v",
            "/results" => "search_query",
            _ => return a.query() == b.query(),
        };
        let mut requested = a.query_pairs().filter(|(k, _)| k == key);
        let mut actual = b.query_pairs().filter(|(k, _)| k == key);
        let Some((_, wanted)) = requested.next() else {
            return false;
        };
        return !wanted.is_empty()
            && requested.next().is_none()
            && actual.next().is_some_and(|(_, value)| value == wanted)
            && actual.next().is_none();
    }
    a.query() == b.query()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn new_grok_chat_is_an_explicit_destination() {
        for goal in [
            "Create a brand new chat with Grok on X.",
            "Okay, can you go and uh, create a brand new chat with Grok? It's on screen.",
        ] {
            let nav = parse(goal).unwrap();
            assert_eq!(nav.target(), GROK_URL);
            assert_eq!(nav.label, "a new Grok chat");
        }
        let nav = parse("Start a fresh Grok chat in Chrome").unwrap();
        assert_eq!(nav.browser, Some("Google Chrome"));
        assert!(parse("Start a new Grok chat and ask it about solar eclipses").is_none());
        assert!(same_page(
            "https://mail.google.com/",
            "https://mail.google.com/mail/u/0/#inbox"
        ));
        assert!(same_page(
            "https://drive.google.com/",
            "https://drive.google.com/drive/my-drive"
        ));
        assert!(!same_page(
            "https://mail.google.com/",
            "https://evil.example.com/mail/u/0/#inbox"
        ));
        assert_eq!(application("vscode"), Some("Visual Studio Code"));
        assert_eq!(application("cursor"), Some("Cursor"));
        assert!(is_browser("Google Chrome"));
        assert!(is_browser("Safari.app"));
        assert!(!is_browser("Calculator"));
    }
    #[test]
    fn shopping_is_a_single_region_aware_search_not_a_purchase() {
        let goal = "go to amazon and find me a good drone on the site";
        assert_eq!(
            amazon(goal, None, "CA").unwrap().target(),
            "https://www.amazon.ca/s?k=drone&s=review-rank"
        );
        assert_eq!(
            amazon("open Amazon", None, "GB").unwrap().target(),
            "https://www.amazon.co.uk/"
        );
        assert_eq!(
            amazon("open Amazon US", None, "CA").unwrap().target(),
            "https://www.amazon.com/"
        );
        for (goal, url) in [
            (
                "Go to Amazon.com and find me a good drone on the site in Safari",
                "https://www.amazon.com/s?k=drone&s=review-rank",
            ),
            (
                "Please look up DJI Mini 4 Pro on Amazon Canada in Safari",
                "https://www.amazon.ca/s?k=DJI+Mini+4+Pro",
            ),
            (
                "Open Safari and search Amazon.ca for USB-C & HDMI",
                "https://www.amazon.ca/s?k=USB-C+%26+HDMI",
            ),
            (
                "Find me a top-rated air fryer on Amazon UK in Safari",
                "https://www.amazon.co.uk/s?k=air+fryer&s=review-rank",
            ),
        ] {
            let nav = parse(goal).unwrap_or_else(|| panic!("{goal}"));
            assert_eq!(nav.target(), url, "{goal}");
            assert_eq!(nav.browser, Some("Safari"));
            assert!(nav.step().valid().is_ok());
        }
        for goal in [
            "Go to Amazon and find a drone then buy it",
            "Find a drone on Amazon and add it to my cart",
            "Go to Amazon and search for a laptop and compare prices",
            "Go to Amazon and find my orders",
            "Do not open Amazon",
            "Buy me a laptop on Amazon",
            "Open Amazon and select the second result",
            "Open Amazon and find the best drone and tell me why",
        ] {
            assert!(parse(goal).is_none(), "{goal}");
        }
    }
    #[test]
    fn selection_uses_only_the_current_search_term() {
        assert!(wants_selection_here("Go find me the best thing here."));
        assert!(!wants_selection_here("Find the best one here then buy it"));
        let nav = visible_results(
            "https://www.amazon.ca/s?k=camera+drone&ref=hidden",
            "Safari",
        )
        .unwrap();
        assert_eq!(
            nav.target(),
            "https://www.amazon.ca/s?k=camera+drone&s=review-rank"
        );
        for url in [
            "https://www.amazon.ca.bad/s?k=drone",
            "https://a@www.amazon.ca/s?k=drone",
            "https://www.amazon.ca/s?k=x&k=y",
            "https://www.amazon.ca/cart?k=drone",
        ] {
            assert!(visible_results(url, "Safari").is_none());
        }
    }
    #[test]
    fn requests_for_a_pick_are_not_literal_search_strings() {
        for q in [
            "find me a new drone on amazon.ca",
            "Go find me a drone on Amazon Canada",
            "find me the best drone on Amazon.ca and click on the reviews",
            "recommend a drone on Amazon.ca",
            "Amazon.ca find a brand-new drone",
            "search Amazon.ca for drone and check the reviews",
        ] {
            let n = parse(q).unwrap_or_else(|| panic!("{q}"));
            assert_eq!(n.compare.as_deref(), Some("drone"), "{q}");
            assert_eq!(
                n.target(),
                "https://www.amazon.ca/s?k=drone&s=review-rank",
                "{q}"
            );
        }
        for q in [
            "search Amazon.ca for new balance shoes",
            "look up a drone on Amazon.ca",
        ] {
            assert!(parse(q).unwrap().compare.is_none());
        }
        assert!(parse("find a drone on Amazon and read the reviews and order one").is_none());
    }

    #[test]
    fn browser_choices_and_queries_stay_separate() {
        for (goal, target) in [
            ("Open YouTube in Safari", "https://www.youtube.com/"),
            (
                "Can you open YouTube in Safari?",
                "https://www.youtube.com/",
            ),
            (
                "go open Safari and search YouTube for lunar eclipse",
                "https://www.youtube.com/results?search_query=lunar+eclipse",
            ),
            (
                "go to Safari and search for lunar eclipse",
                "https://www.google.com/search?q=lunar+eclipse",
            ),
            (
                "Open YouTube and play lunar eclipse in Safari",
                "https://www.youtube.com/results?search_query=lunar+eclipse",
            ),
            ("in Safari, open YouTube", "https://www.youtube.com/"),
            ("Open Safari and go to youtube.com", "https://youtube.com"),
            (
                "Can you open https://example.org/a?b=1&c=2 in Safari",
                "https://example.org/a?b=1&c=2",
            ),
            (
                "Search Google for tea & toast in Safari",
                "https://www.google.com/search?q=tea+%26+toast",
            ),
            (
                "Look up tea on Google in Safari",
                "https://www.google.com/search?q=tea",
            ),
            (
                "open YouTube Studio in Safari",
                "https://studio.youtube.com/",
            ),
        ] {
            let n = parse(goal).unwrap_or_else(|| panic!("{goal}"));
            assert_eq!(n.target(), target, "{goal}");
            assert_eq!(n.browser, Some("Safari"), "{goal}");
        }
        for goal in [
            "open Calendar and click Next",
            "do not open mail",
            "Can you explain YouTube?",
            "research sources on YouTube",
            "open YouTube and then subscribe",
            "scrape YouTube into a CSV",
        ] {
            assert!(parse(goal).is_none(), "{goal}");
        }
        assert_eq!(parse("open chrome").unwrap().target(), "Google Chrome");
    }
    #[test]
    fn url_confirmation_requires_the_requested_video_or_query() {
        let url = "https://www.youtube.com/watch?v=abcdefgh123";
        assert!(same_page(url, &format!("{url}&t=1")));
        assert!(!same_page(url, &format!("{url}&v=other")));
        assert!(!same_page(
            "https://www.youtube.com/watch?v=",
            "https://www.youtube.com/watch?v="
        ));
        assert!(!same_page(
            url,
            "https://www.youtube.com/watch?v=abcdefgh345"
        ));
        assert!(!same_page(
            url,
            "https://www.youtube.com.example.org/watch?v=abcdefgh123"
        ));
        assert!(same_app("Google Chrome", "chrome.exe"));
        assert!(!same_app("Calendar", "Not Calendar"));
    }
}
