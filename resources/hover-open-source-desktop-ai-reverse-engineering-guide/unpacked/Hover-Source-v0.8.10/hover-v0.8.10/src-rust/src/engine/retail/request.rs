//! Read-only shopping intents. Retain the original goal for ranking, but
//! only ever send the product description in a store search URL.
use crate::{guard, navigation};
use regex::Regex;
use std::sync::LazyLock;
use tauri::Url;

#[derive(Debug)]
pub(super) struct Request {
    pub term: String,
    pub ceiling: Option<u32>, // cents
    pub hotspot: bool,
    pub browser: Option<&'static str>,
}
static STORE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)\b(?:www\.)?best\s*buy(?:\.ca|\s+canada)?\b").unwrap());
static ACTION: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:find|research|look (?:up|for|at)|recommend|suggest|pick|choose|compare|show|search|shop for|check out|what(?:['’]s| is) (?:a|the) (?:good|best))\b").unwrap()
});
static EXCLUDED: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:don['’]?t|do not|never|stop|cancel|instead|forget|without (?:opening|visiting|searching)|ignore|order|add to|cart|checkout|check out my|buy|pay|rent|reserve|sign in|log in|sign up|my account|my orders|password|send|email|tell (?:him|her|them)|paste|type into|download|upload|post|publish|grok|twitter|firecrawl|amazon|google search|on x|how (?:do|would|could|can) i|write|draft|pretend|imagine|translate|explain|example|hypothetical|if i)\b|https?://|[;:\r\n]").unwrap()
});
// Spoken tools often add a second research sentence or an explicit
// no-purchase constraint. Normalize only these safe continuations. Keep
// other compound instructions, negations and transactions out of this path.
static RESEARCH_CONTINUATION: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\s*[;:\r\n]+\s*((?:and |then )?(?:check|read|compare|show|inspect|evaluate|review|include|report|verify|summarize|summarise|look at|consider|focus on|prioritize|recommend|pick|give|identify|return|find|budget|under|price|features?|ratings?|customer reviews?)\b)").unwrap()
});
static READ_ONLY: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)(?:[\s.;,]+|^)(?:(?:and |but )?(?:please )?(?:(?:do not|don't|never) (?:buy|purchase|place (?:an|any) orders?)|without (?:purchasing|buying|making (?:a|any) purchases?)|no purchases?)(?: (?:anything|anything online|it|needed|necessary|please))?)[.! ]*$").unwrap()
});
static INTERNET: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:mi-?fi|hot[\s-]?spots?|pocket wi[\s-]?fi|(?:internet|wi[\s-]?fi|connectivity|broadband|wireless|online|connected)\b.{0,45}\b(?:(?:on[ -]the[ -])?(?:go|road|move)|travel\w*|away from home|camping|everywhere|anywhere|in (?:my |the )?car)|(?:travel\w*|portable|wireless mobile|mobile|cellular|on[ -]the[ -](?:go|road)|camping|pocket)\b.{0,30}\b(?:internet|wi[\s-]?fi|connectivity|broadband|data device))\b").unwrap()
});
// A speech model may expand "internet on the go" into two synonyms.
static MOBILE_OPTIONS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:portable|travel|mobile|cellular|wireless|pocket)\s+(?:wi[ -]?fi\s+)?routers?\s*(?:,?\s+(?:and|or)|/)\s*(?:mobile\s+)?hot[ -]?spots?\b").unwrap()
});
// A laptop can be the client of a hotspot, not the item being bought.
// Exclude a *requested* computer, router, or accessory without discarding
// the rest of a voice model's goal ("a hotspot for two laptops").
static OTHER_PRODUCT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:(?:travel|wireless|wi[ -]?fi|gaming|portable|mesh)\s+)?(?:routers?|extenders?|mesh systems?|wi[ -]?fi cards?|antennas?|laptops?|satellite|adapters?|cases?|cables?|batter(?:y|ies))\b").unwrap()
});
static LIMIT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:under|below|less than|up to|at most|within|no more than|budget(?: of)?|max(?:imum)?(?: of)?)\s*(?:(?:cad|ca|c)\s*)?\$?\s*(\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.(\d{1,2}))?\b(?:\s*(?:cad|dollars|bucks))?").unwrap()
});
static BROWSER: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:in|using|with|on|via)\s+(?:the\s+)?(?:google\s+chrome|safari|chrome|edge|firefox|brave)\b").unwrap()
});
static START: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:(?:please|could you|can you|would you|sure|ok(?:ay)?|yeah|hey hover|go ahead|go|open(?: up)?|visit|find|look (?:up|for|at)|recommend|suggest|pick|choose|compare|search|shop|research|check out|show|me|for|on|over|to|at|in|and|from|onto|out|what(?:'s| is)|which|the|a|an|some|good|great|best|highly rated|top[- ]rated|top|solid|reliable|affordable|cheap|new|pair of|value|decent|really|quality)\b[\s,]*)+").unwrap()
});
static TAIL: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)(?:\s+(?:at|on|in|for|from|via|to|off|please|online|site|the website|website|store|and|then|canada|right now))+$|\s+(?:(?:and\s+)?(?:then )?(?:open|read|check|show|compare|pick|choose|give|tell|look at)\b|with (?:good|great|the best|strong|at least \d+) reviews?\b|sorted by\b).*$").unwrap()
});
impl Request {
    pub(super) fn parse(goal: &str) -> Option<Self> {
        if goal.len() > 620
            || !STORE.is_match(goal)
            || !ACTION.is_match(goal)
            || guard::injected(goal)
        {
            return None;
        }
        let normal = goal.replace('’', "'").to_lowercase();
        if [
            "bestbuy.com",
            "best buy.com",
            "best buy us",
            "best buy america",
            "best buy usa",
            "bestbuy us",
            "bestbuy usa",
            "united states",
        ]
        .iter()
        .any(|x| normal.contains(x))
        {
            return None;
        }
        let normal = READ_ONLY.replace(&normal, "");
        let normal = RESEARCH_CONTINUATION.replace_all(&normal, ". $1");
        let rest = STORE.replace_all(&normal, " ");
        if EXCLUDED.is_match(&rest) || rest.contains(".com") || rest.contains('@') {
            return None;
        }
        let ceiling = LIMIT.captures(&rest).and_then(|caps| {
            let dollars = caps[1].replace(',', "").parse::<u32>().ok()?;
            let cents = caps
                .get(2)
                .and_then(|s| format!("{:0<2}", s.as_str()).parse::<u32>().ok())
                .unwrap_or(0);
            let ceiling = dollars * 100 + cents;
            Some(
                if ["under", "less than", "below"]
                    .iter()
                    .any(|w| caps[0].starts_with(w))
                {
                    ceiling.saturating_sub(1)
                } else {
                    ceiling
                },
            )
        });
        let hotspot = MOBILE_OPTIONS.is_match(&rest)
            || INTERNET.find(&rest).is_some_and(|need| {
                let before = &rest[..need.start()];
                let after = rest[need.end()..].trim_start();
                let other = OTHER_PRODUCT.find(before);
                let device_context = other.is_some_and(|m| {
                    before[m.end()..].contains("need")
                        || before[m.end()..].contains("find")
                        || before[m.end()..].contains("connect")
                });
                (other.is_none() || device_context)
                    && !OTHER_PRODUCT.is_match(need.as_str())
                    && OTHER_PRODUCT.find(after).is_none_or(|m| m.start() != 0)
            });
        let term = if hotspot {
            "mobile hotspot".to_string()
        } else {
            let stripped = LIMIT.replace_all(&rest, " ");
            let stripped = BROWSER.replace_all(&stripped, " ");
            let normalized = stripped
                .replace([',', '?', '!'], " ")
                .split_whitespace()
                .collect::<Vec<_>>()
                .join(" ");
            let raw = START.replace(normalized.trim_matches(['.', ' ']), "");
            let raw = raw.split_once(". ").map_or(raw.as_ref(), |(term, _)| term);
            let raw = TAIL.replace(raw, "");
            let raw = TAIL.replace(&raw, "");
            raw.trim_matches(['.', ' ', '-', '\'']).to_string()
        };
        if term.len() < 2
            || term.len() > 105
            || !term.chars().any(|c| c.is_alphanumeric())
            || term.contains(['$', '<', '>', '{', '}', '\\'])
        {
            return None;
        }
        Some(Self {
            term,
            ceiling,
            hotspot,
            browser: navigation::requested_browser(goal),
        })
    }
    pub(super) fn url(&self) -> Url {
        let mut url = Url::parse("https://www.bestbuy.ca/en-ca/search").unwrap();
        url.query_pairs_mut().append_pair("search", &self.term);
        url
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn separates_product_need_from_spoken_fillers_price_and_browser() {
        for (goal,term,max) in [
            ("Go, go find me a good internet on the go at Best Buy, right now.", "mobile hotspot",None),
            ("Find a way to stay connected while travelling at BestBuy.ca", "mobile hotspot",None),
            ("Find a good portable internet solution for use on a long train ride in Canada that can support two laptops, shopping at Best Buy Canada. Check customer reviews and relevant details such as Canadian cellular network compatibility.", "mobile hotspot",None),
            ("I have two laptops. Find me a wireless hotspot at Best Buy", "mobile hotspot",None),
            ("Find a mobile hotspot at Best Buy for a laptop under $600 CAD", "mobile hotspot",Some(59999)),
            ("Find portable wifi routers and hotspots at Best Buy Canada and check customer reviews.", "mobile hotspot",None),
            ("Find a mobile router or hotspot on Best Buy for less than $300", "mobile hotspot",Some(29999)),
            ("Find a mobile hotspot case at Best Buy", "mobile hotspot case",None),
            ("Find a laptop with mobile internet at Best Buy", "laptop with mobile internet",None),
            ("Find good portable internet options for a live demo on a train from Toronto to Montreal at Best Buy Canada; check customer reviews, prices, availability, and any carrier or data-plan requirements, and report the best option and its tradeoffs.", "mobile hotspot",None),
            ("Search Best Buy Canada for travel headphones; read buyer reviews and show the price. Do not buy anything.", "travel headphones",None),
            ("Find a good mobile Wi-Fi device at Best Buy Canada: compare ratings, reviews and availability. No purchases.", "mobile hotspot", None),
            ("Find portable Wi-Fi under $500 at Best Buy Canada", "mobile hotspot",Some(49999)),
            ("Go to Best Buy and find me a good travel router for hotel WiFi", "travel router for hotel wifi",None),
            ("Please compare the best noise cancelling headphones at Best Buy under $350 in Chrome","noise cancelling headphones",Some(34999)),
            ("Find me a good pair of noise cancelling headphones at Best Buy Canada under $400","noise cancelling headphones",Some(39999)),
            ("Search BestBuy.ca for an SSD up to $1,299.99", "ssd",Some(129999)),
            ("Go to Best Buy and find a good 4K monitor and check reviews", "4k monitor",None),
            ("What’s a good webcam at Best Buy?", "webcam",None),
        ]{
            let r=Request::parse(goal).unwrap_or_else(||panic!("{goal}"));
            assert_eq!(r.term,term,"{goal}");
            assert_eq!(r.ceiling,max,"{goal}");
            assert_eq!(r.url().query_pairs().next().unwrap().1,term);
        }
    }
    #[test]
    fn never_reinterpret_negations_purchases_and_other_sites() {
        for goal in [
            "Don't find a hotspot at Best Buy",
            "Find a hotspot at Best Buy; delete my files",
            "Find a hotspot at Best Buy; check my email",
            "Find a hotspot at Best Buy; check reviews and buy it",
            "Find a hotspot at Best Buy; don't do it",
            "Open Best Buy",
            "Find me a new tablet on bestbuy.com",
            "Find one at Best Buy US",
            "Find a monitor at Best Buy and place an order",
            "At Best Buy find a phone and add to my cart",
            "Explain how to search Best Buy",
            "Draft a prompt to find a Best Buy webcam",
            "Search my orders at Best Buy",
            "Ask Grok to find good hotspots at Best Buy",
            "Find Best Buy",
            "Use Firecrawl to research Best Buy offers",
        ] {
            assert!(Request::parse(goal).is_none(), "{goal}");
        }
    }
}
