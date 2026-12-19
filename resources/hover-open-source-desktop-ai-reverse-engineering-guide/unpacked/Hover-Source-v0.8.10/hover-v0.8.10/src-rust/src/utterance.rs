//! One place that removes the conversational wrapping around a command:
//! "Okay, um, could you ... please?" Routes match on the core and keep the
//! original text for anything they pass on. Speech recognition adds these
//! words freely, so every route that reads a command verb starts here.
use regex::Regex;
use std::sync::LazyLock;

static LEAD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"(?i)^(?:(?:okay|ok|great|alright|all right|cool|nice|perfect|awesome|thanks|thank you|",
        r"now|so|and|well|hey|yo|um+|uh+|er+|yeah|yes|yep|sure|hover|please|kindly|",
        r"can you|could you|would you|will you|i want you to|i need you to|i'd like you to|",
        r"i would like you to|go ahead and|let's|just|then|never ?mind)\b[\s,.!]*)+"
    ))
    .unwrap()
});
static TAIL: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"(?i)(?:[\s,]+(?:please|for me|right now|now|real quick|thanks|thank you|if you can|okay|ok))*",
        r"[\s.!?]*$"
    ))
    .unwrap()
});

/// The text after leading fillers and politeness. Never returns an empty
/// string for non-empty input: "thanks" stays "thanks".
pub fn lead(text: &str) -> &str {
    let text = text.trim();
    match LEAD.find(text) {
        Some(found) if found.end() < text.len() => text[found.end()..].trim_start(),
        _ => text,
    }
}

/// The text before trailing politeness and punctuation.
pub fn tail(text: &str) -> &str {
    let text = text.trim();
    match TAIL.find(text) {
        Some(found) if found.start() > 0 => &text[..found.start()],
        _ => text,
    }
}

/// The command itself, with the wrapping removed from both ends.
pub fn core(text: &str) -> &str {
    tail(lead(text))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wrapping_is_removed_and_the_command_is_kept_intact() {
        for (said, expected) in [
            (
                "Okay, save this workflow as Daily Digest.",
                "save this workflow as Daily Digest",
            ),
            ("Great, close all the tabs now.", "close all the tabs"),
            ("um could you open Notes please?", "open Notes"),
            ("Hey Hover, please stop", "stop"),
            ("never mind cancel that", "cancel that"),
            (
                "alright close those tabs you just opened please",
                "close those tabs you just opened",
            ),
            ("Click Save", "Click Save"),
            ("thanks", "thanks"),
            ("okay", "okay"),
            ("Open the Now Playing window", "Open the Now Playing window"),
        ] {
            assert_eq!(core(said), expected, "{said}");
        }
    }
}
