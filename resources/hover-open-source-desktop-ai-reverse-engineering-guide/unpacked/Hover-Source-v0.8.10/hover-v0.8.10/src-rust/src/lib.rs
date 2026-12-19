//! The UI, speech sessions and local integrations share a single action boundary.
pub mod accounts;
pub mod connections;
pub mod controls;
pub mod decision;
pub mod doctor;
pub mod endpoint;
pub mod firecrawl;
pub mod guard;
pub mod mcp;
pub mod model;
pub mod navigation;
pub mod platform;
pub mod providers;
pub mod settings;
pub mod youtube;
pub use firecrawl as research;
pub mod bridge;
pub mod engine;
pub mod fish;
#[cfg(feature = "desktop")]
pub mod shell;
pub mod store;
pub mod tools;
pub mod trace;
pub mod utterance;
pub mod voice;
pub mod workspace;

pub mod workflow;
