//! Site feed (contract/SPEC.md 3.7): `GET /api/uploader/feed` with the uploader token, then the
//! addon's `Interface/AddOns/<addon>/Feed.lua`. The uploader never verifies the Ed25519 signatures (the
//! addon does, with the key it ships); it checks the shape of every section, that `rev` is the body's
//! hash, and writes each body unchanged. The last good feed is kept next to the upload state file so
//! `have=` and `same` sections work across restarts. Files only: nothing talks to the game process,
//! and Feed.lua is the only file written into the game folder.
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Duration;

use crate::update::{addons_dir, Retry};

/// The uploader fetches the feed after each upload pass that sent something and otherwise at most
/// every 15 minutes (the site allows 60 calls an hour per token).
pub const FEED_EVERY_SECS: u64 = 900;
/// Short retry backoff after a transient feed failure (network, 5xx, file lock, missing addon folder, A15).
pub const FEED_RETRY_SECS: u64 = 60;
/// File name inside the addon folder. The addon's `.toc` lists it; the addon update never replaces it.
pub const FEED_FILE: &str = "Feed.lua";

/// One signed feed section, as the site sent it (or as kept from an earlier fetch for a `same` answer).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Section {
    pub name: String,
    pub scope: String,
    pub rev: String,
    pub t: u64,
    pub body: String,
    pub sig: String,
}

/// A feed whose sections have all passed `check_section`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Feed {
    pub feed: u64,
    pub t: u64,
    pub kid: String,
    pub sections: Vec<Section>,
}

impl Feed {
    /// `have` query value: `<name>.<rev>` of every section held, comma separated.
    pub fn have(&self) -> String { self.sections.iter().map(|s| format!("{}.{}", s.name, s.rev)).collect::<Vec<_>>().join(",") }
}

fn lower_hex(s: &str, len: usize) -> bool { s.len() == len && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) }

/// `Player-<1..5 digits>-<8 upper hex>`.
fn valid_guid(g: &str) -> bool {
    let Some(rest) = g.strip_prefix("Player-") else { return false };
    let Some((server, id)) = rest.split_once('-') else { return false };
    (1..=5).contains(&server.len())
        && server.bytes().all(|b| b.is_ascii_digit())
        && id.len() == 8
        && id.bytes().all(|b| b.is_ascii_digit() || (b'A'..=b'F').contains(&b))
}

/// `guild`, or `chars:` and a comma list of Player GUIDs.
pub fn valid_scope(scope: &str) -> bool {
    if scope == "guild" { return true }
    match scope.strip_prefix("chars:") {
        Some(list) => list.split(',').all(valid_guid),
        None => false,
    }
}

/// `[a-z]{1,32}`.
pub fn valid_name(name: &str) -> bool { (1..=32).contains(&name.len()) && name.bytes().all(|b| b.is_ascii_lowercase()) }

/// The first 16 lower-hex characters of SHA-256(body): a section's `rev`.
pub fn body_rev(body: &str) -> String { Sha256::digest(body.as_bytes()).iter().take(8).map(|b| format!("{b:02x}")).collect() }

/// Why a section can't be used, or `Ok` when it can (SPEC 3.7.2, 3.7.5).
pub fn check_section(s: &Section) -> Result<(), &'static str> {
    if !valid_name(&s.name) { return Err("bad name") }
    if !valid_scope(&s.scope) { return Err("bad scope") }
    if !lower_hex(&s.rev, 16) { return Err("bad rev") }
    if !lower_hex(&s.sig, 128) { return Err("bad sig") }
    if !s.body.starts_with('{') || s.body.contains('\r') || s.body.contains('\0') { return Err("bad body") }
    if body_rev(&s.body) != s.rev { return Err("rev doesn't match the body") }
    Ok(())
}

/// A 200 body read and merged with the feed kept from the last fetch.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Parsed {
    pub feed: Feed,
    /// Sections the site answered `same` for that were taken from the kept feed.
    pub same: usize,
    /// Names of sections left out: failed a check, or `same` without a kept copy.
    pub dropped: Vec<String>,
}

fn text(v: &Value, key: &str) -> Option<String> { v.get(key).and_then(Value::as_str).map(str::to_string) }

/// Read a `GET /api/uploader/feed` 200 body. `feed` must be 1 and `kid` 16 lower hex, else the whole
/// answer is unusable (`Err`). A section that fails a check is dropped. A `same: true` section takes
/// the body, sig and t of the kept section with the same name, scope and rev; without one it is dropped
/// (so it is not listed in `have` next time and the site sends it in full).
pub fn parse_feed(body: &str, previous: Option<&Feed>) -> Result<Parsed, String> {
    let v: Value = serde_json::from_str(body).map_err(|e| format!("unreadable feed ({e})"))?;
    if v.get("feed").and_then(Value::as_u64) != Some(1) { return Err("not a version 1 feed".into()) }
    let kid = text(&v, "kid").filter(|k| lower_hex(k, 16)).ok_or("bad kid")?;
    let t = v.get("t").and_then(Value::as_u64).ok_or("bad t")?;
    let list = v.get("sections").and_then(Value::as_array).ok_or("no sections")?;
    let mut sections: Vec<Section> = vec![];
    let mut same = 0usize;
    let mut dropped: Vec<String> = vec![];
    for item in list {
        let name = text(item, "name").unwrap_or_default();
        if !valid_name(&name) || sections.iter().any(|s| s.name == name) {
            dropped.push(if name.is_empty() { "?".into() } else { name.chars().take(32).collect() });
            continue;
        }
        let scope = text(item, "scope").unwrap_or_default();
        let rev = text(item, "rev").unwrap_or_default();
        if item.get("same").and_then(Value::as_bool) == Some(true) {
            // Require the kept feed's signing key id to match the response `kid` (A15: safe across key rotations).
            let kept = previous
                .filter(|p| p.kid == kid)
                .and_then(|p| p.sections.iter().find(|s| s.name == name && s.scope == scope && s.rev == rev));
            match kept {
                Some(s) if check_section(s).is_ok() => {
                    sections.push(s.clone());
                    same += 1;
                }
                _ => dropped.push(name),
            }
            continue;
        }
        let section = Section {
            name: name.clone(),
            scope,
            rev,
            t: item.get("t").and_then(Value::as_u64).unwrap_or(u64::MAX),
            body: text(item, "body").unwrap_or_default(),
            sig: text(item, "sig").unwrap_or_default(),
        };
        if section.t == u64::MAX || check_section(&section).is_err() {
            dropped.push(name);
            continue;
        }
        sections.push(section);
    }
    Ok(Parsed { feed: Feed { feed: 1, t, kid, sections }, same, dropped })
}

/// What one `GET /api/uploader/feed` gave.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FeedOutcome {
    /// 200, merged with the kept feed.
    Fetched(Parsed),
    /// `401 {"error":"bad_token"}`: the saved token is dead (the same rule as ingest).
    BadToken,
    /// 429: wait for the next due time.
    RateLimited,
    /// `503 {"error":"not_configured"}`: the site has no feed signing key. Keep any old Feed.lua.
    NotConfigured,
    /// A 200 that can't be used (bad JSON, wrong `feed` or `kid`). Keep any old Feed.lua.
    Invalid(String),
    /// Network trouble or another status: try again next time.
    Retry(String),
}

/// Map a feed answer (SPEC 3.7.1).
pub fn interpret_feed(status: u16, body: &str, previous: Option<&Feed>) -> FeedOutcome {
    let err = || serde_json::from_str::<Value>(body).ok().and_then(|v| text(&v, "error"));
    match status {
        200 => match parse_feed(body, previous) {
            Ok(p) => FeedOutcome::Fetched(p),
            Err(e) => FeedOutcome::Invalid(e),
        },
        401 if err().as_deref() == Some("bad_token") => FeedOutcome::BadToken,
        401 => FeedOutcome::Retry("the site didn't accept this sign-in for the feed".into()),
        429 => FeedOutcome::RateLimited,
        503 if err().as_deref() == Some("not_configured") => FeedOutcome::NotConfigured,
        code => FeedOutcome::Retry(format!("the site answered {code} for the feed")),
    }
}

/// Path and query of the feed request: `/api/uploader/feed` or `/api/uploader/feed?have=raids.<rev>,...`.
/// Names are `[a-z]` and revs hex, so the list needs no escaping.
pub fn feed_path(have: &str) -> String {
    if have.is_empty() { "/api/uploader/feed".into() } else { format!("/api/uploader/feed?have={have}") }
}

/// `GET {site}/api/uploader/feed[?have=...]` with the Bearer uploader token.
pub fn fetch_feed(site: &str, token: &str, previous: Option<&Feed>) -> FeedOutcome {
    let have = previous.map(Feed::have).unwrap_or_default();
    let url = format!("{}{}", site.trim_end_matches('/'), feed_path(&have));
    let res = crate::http::site_agent()
        .get(&url)
        .set("Authorization", &format!("Bearer {token}"))
        .set("Accept", "application/json")
        .call();
    match res {
        Ok(r) => {
            let status = r.status();
            interpret_feed(status, &r.into_string().unwrap_or_default(), previous)
        }
        Err(ureq::Error::Status(code, r)) => interpret_feed(code, &r.into_string().unwrap_or_default(), previous),
        Err(ureq::Error::Transport(t)) => FeedOutcome::Retry(format!("couldn't reach the site for the feed: {}", crate::http::error_chain(&t))),
    }
}

/// Is a feed fetch due? After a pass that sent something, when never fetched, when the clock went
/// back, or 15 minutes after the last fetch.
pub fn feed_due(last_fetch: Option<u64>, now: u64, sent_something: bool) -> bool {
    match last_fetch {
        _ if sent_something => true,
        None => true,
        Some(t) if now < t => true,
        Some(t) => now - t >= FEED_EVERY_SECS,
    }
}

/// Kept between fetches, next to the upload state file (`store_path`).
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct FeedStore {
    /// Unix seconds of the last fetch attempt.
    pub last_fetch: Option<u64>,
    /// Short retry time after a transient failure (Retry / WriteFailed / NoAddonFolder, A15).
    pub retry_after: Option<u64>,
    /// After a 429: no fetch before this time, even after an upload pass.
    pub wait_until: Option<u64>,
    /// The site answered `not_configured` last time (logged once).
    pub not_configured: bool,
    /// The last good merged feed.
    pub feed: Option<Feed>,
}

impl FeedStore {
    /// A missing or unreadable file is an empty store. Kept sections are checked again.
    pub fn load(p: &Path) -> FeedStore {
        let mut s: FeedStore = fs::read_to_string(p).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        if let Some(f) = s.feed.as_mut() {
            f.sections.retain(|sec| check_section(sec).is_ok());
        }
        s
    }
    /// Atomic: write a temp file, then rename over the old one.
    pub fn save(&self, p: &Path) -> std::io::Result<()> {
        if let Some(d) = p.parent() { fs::create_dir_all(d)? }
        let tmp = p.with_extension("tmp");
        fs::write(&tmp, serde_json::to_vec(self).map_err(std::io::Error::other)?)?;
        fs::rename(tmp, p)
    }
    /// `feed_due`, respecting the 429 hold-off and short transient retry backoff (`retry_after`).
    pub fn due(&self, now: u64, sent_something: bool) -> bool {
        if let Some(until) = self.wait_until {
            if now < until && until - now <= FEED_EVERY_SECS { return false }
        }
        if sent_something {
            return true;
        }
        if let Some(at) = self.retry_after {
            if now < at && at - now <= FEED_EVERY_SECS {
                return false;
            }
            return true;
        }
        feed_due(self.last_fetch, now, sent_something)
    }
}

/// The feed store next to the upload state file: `<addon>-upload-state.feed.json`.
pub fn store_path(state_path: &Path) -> PathBuf { state_path.with_extension("feed.json") }

/// Lowest long-bracket level `n` such that `]` + n `=` + `]` occurs nowhere in `body + "]"` (so a body
/// ending in `]` is safe), and for level 0 the body has no `[[` (the Lua 5.1 lexer refuses `[[` inside a
/// level-0 long string). Same rule as `tests/golden.py` `long_level`.
pub fn long_level(body: &str) -> usize {
    let hay = format!("{body}]");
    let mut n = 0usize;
    loop {
        let close = format!("]{}]", "=".repeat(n));
        if hay.contains(&close) || (n == 0 && body.contains("[[")) {
            n += 1;
        } else {
            return n;
        }
    }
}

/// The Feed.lua text for a checked feed (SPEC 3.7.5, byte for byte `tests/golden.py` `feed_lua`).
pub fn feed_lua(feed: &Feed, fetched: u64, addon: &str) -> String {
    let mut out = String::from("-- Written by the uploader. Do not edit.\n");
    out.push_str(&format!("{addon}Feed = {{ feed = 1, fetched = {fetched}, kid = \"{kid}\", sections = {{\n", addon = addon, fetched = fetched, kid = feed.kid));
    for s in &feed.sections {
        let eq = "=".repeat(long_level(&s.body));
        out.push_str(&format!(
            "  {{ name = \"{name}\", scope = \"{scope}\", rev = \"{rev}\", t = {t}, sig = \"{sig}\", body = [{eq}[{body}]{eq}] }},\n",
            name = s.name,
            scope = s.scope,
            rev = s.rev,
            t = s.t,
            sig = s.sig,
            eq = eq,
            body = s.body,
        ));
    }
    out.push_str("} }\n");
    out
}

/// The addon name becomes the Lua global `<addon>Feed`, so it must be a Lua name.
pub fn lua_name_ok(addon: &str) -> bool {
    let mut b = addon.bytes();
    matches!(b.next(), Some(c) if c == b'_' || c.is_ascii_alphabetic()) && b.all(|c| c == b'_' || c.is_ascii_alphanumeric())
}

type RenameFn<'a> = &'a dyn Fn(&Path, &Path) -> std::io::Result<()>;

/// Write Feed.lua into `<game>/Interface/AddOns/<addon>/`, only when that folder exists (the addon is
/// installed). Atomic: a temporary file in the same folder, then a rename over Feed.lua, retried while
/// the game holds the file. `Ok(false)` when the addon folder isn't there.
pub fn write_feed_lua(game_dir: &Path, addon: &str, text: &str) -> std::io::Result<bool> {
    write_feed_lua_with(game_dir, addon, text, &Retry::production(), &|from: &Path, to: &Path| fs::rename(from, to))
}

fn write_feed_lua_with(game_dir: &Path, addon: &str, text: &str, retry: &Retry, rename: RenameFn) -> std::io::Result<bool> {
    if addon.is_empty() || addon.contains(['/', '\\']) || addon == "." || addon == ".." {
        return Err(std::io::Error::other("no usable addon folder name"));
    }
    let dir = addons_dir(game_dir).join(addon);
    if !dir.is_dir() {
        return Ok(false);
    }
    let target = dir.join(FEED_FILE);
    let tmp = dir.join(format!(".{FEED_FILE}.uploader-tmp"));
    if let Err(e) = fs::write(&tmp, text) {
        let _ = fs::remove_file(&tmp);
        return Err(e);
    }
    let mut attempt = 0u32;
    loop {
        match rename(&tmp, &target) {
            Ok(()) => return Ok(true),
            Err(e) if crate::update::is_lock_error(&e) && attempt + 1 < retry.attempts => {
                std::thread::sleep(Duration::from_millis(retry.base_ms.saturating_mul(1u64 << attempt.min(10))));
                attempt += 1;
            }
            Err(e) => {
                let _ = fs::remove_file(&tmp);
                return Err(e);
            }
        }
    }
}

/// What one feed step did, for the log and the app.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FeedResult {
    /// Not due yet (or inside the wait after a 429); nothing was sent.
    NotDue,
    /// Fetched and Feed.lua written.
    Written { sections: usize, same: usize, dropped: Vec<String> },
    /// Fetched and kept, but the addon folder doesn't exist, so no Feed.lua was written.
    NoAddonFolder { sections: usize },
    /// Fetched and kept, but Feed.lua couldn't be written; the old one stays.
    WriteFailed(String),
    BadToken,
    RateLimited,
    NotConfigured,
    Invalid(String),
    Retry(String),
}

impl FeedResult {
    /// Only `401 bad_token` drops the saved token (the same rule as ingest).
    pub fn drops_saved_token(&self) -> bool { matches!(self, FeedResult::BadToken) }

    pub fn line(&self) -> String {
        match self {
            FeedResult::NotDue => "feed not due".into(),
            FeedResult::Written { sections, same, dropped } if dropped.is_empty() => format!("feed written: {sections} section(s), {same} unchanged"),
            FeedResult::Written { sections, same, dropped } => format!("feed written: {sections} section(s), {same} unchanged, dropped {}", dropped.join(", ")),
            FeedResult::NoAddonFolder { sections } => format!("feed kept ({sections} section(s)); the addon folder isn't there, so Feed.lua was not written"),
            FeedResult::WriteFailed(e) => format!("feed fetched but Feed.lua couldn't be written: {e}"),
            FeedResult::BadToken => "feed: the site rejected the uploader token".into(),
            FeedResult::RateLimited => "feed: the site asked us to slow down; next try in 15 minutes".into(),
            FeedResult::NotConfigured => "feed: the site has no feed yet (not_configured); the old Feed.lua stays".into(),
            FeedResult::Invalid(e) => format!("feed unusable ({e}); the old Feed.lua stays"),
            FeedResult::Retry(e) => format!("feed not fetched: {e}"),
        }
    }
}

/// One store, one fetch at a time (the timer and an upload pass may meet).
static SYNC: Mutex<()> = Mutex::new(());

/// When due, fetch the feed with the kept sections in `have`, keep the merged feed in `store`, and write
/// Feed.lua into the installed addon folder. Never touches SavedVariables. Every outcome is logged
/// (`not_configured` once until the feed works).
pub fn sync_feed(site: &str, token: &str, store: &Path, game_dir: &Path, addon: &str, now: u64, sent_something: bool) -> FeedResult {
    let _guard = SYNC.lock().unwrap_or_else(|e| e.into_inner());
    let mut kept = FeedStore::load(store);
    if !kept.due(now, sent_something) {
        return FeedResult::NotDue;
    }
    if !lua_name_ok(addon) {
        return FeedResult::WriteFailed(format!("the addon name {addon:?} can't be used in Feed.lua"));
    }
    kept.last_fetch = Some(now);
    let mut log_it = true;
    let first_outcome = fetch_feed(site, token, kept.feed.as_ref());
    // If a key rotation made `same: true` drop sections, refetch once without `have=` so the new key's sections arrive (A15).
    let outcome = match first_outcome {
        FeedOutcome::Fetched(ref p)
            if kept.feed.as_ref().is_some_and(|prev| prev.kid != p.feed.kid) && !p.dropped.is_empty() =>
        {
            fetch_feed(site, token, None)
        }
        other => other,
    };
    let result = match outcome {
        FeedOutcome::Fetched(p) => {
            kept.not_configured = false;
            kept.wait_until = None;
            let sections = p.feed.sections.len();
            let text = feed_lua(&p.feed, now, addon);
            kept.feed = Some(p.feed);
            match write_feed_lua(game_dir, addon, &text) {
                Ok(true) => {
                    kept.retry_after = None;
                    FeedResult::Written { sections, same: p.same, dropped: p.dropped }
                }
                Ok(false) => {
                    kept.retry_after = Some(now.saturating_add(FEED_RETRY_SECS));
                    FeedResult::NoAddonFolder { sections }
                }
                Err(e) => {
                    kept.retry_after = Some(now.saturating_add(FEED_RETRY_SECS));
                    FeedResult::WriteFailed(e.to_string())
                }
            }
        }
        FeedOutcome::RateLimited => {
            kept.retry_after = None;
            kept.wait_until = Some(now.saturating_add(FEED_EVERY_SECS));
            FeedResult::RateLimited
        }
        FeedOutcome::NotConfigured => {
            kept.retry_after = None;
            log_it = !kept.not_configured;
            kept.not_configured = true;
            FeedResult::NotConfigured
        }
        FeedOutcome::BadToken => {
            kept.retry_after = None;
            FeedResult::BadToken
        }
        FeedOutcome::Invalid(e) => {
            kept.retry_after = None;
            FeedResult::Invalid(e)
        }
        FeedOutcome::Retry(e) => {
            kept.retry_after = Some(now.saturating_add(FEED_RETRY_SECS));
            FeedResult::Retry(e)
        }
    };
    if let Err(e) = kept.save(store) {
        crate::log::warn("feed", &format!("couldn't save the feed state: {e}"));
    }
    if log_it {
        match &result {
            FeedResult::Written { .. } | FeedResult::NoAddonFolder { .. } | FeedResult::NotConfigured => crate::log::info("feed", &result.line()),
            _ => crate::log::warn("feed", &result.line()),
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hex(c: char, n: usize) -> String { std::iter::repeat(c).take(n).collect() }

    fn section(name: &str, body: &str) -> Section {
        Section { name: name.into(), scope: "guild".into(), rev: body_rev(body), t: 1764547200, body: body.into(), sig: hex('a', 128) }
    }

    fn wire(sections: &[Value]) -> String {
        serde_json::json!({ "feed": 1, "t": 1764547200, "kid": "56475aa75463474c", "sections": sections }).to_string()
    }

    fn full(s: &Section) -> Value {
        serde_json::json!({ "name": s.name, "scope": s.scope, "rev": s.rev, "t": s.t, "body": s.body, "sig": s.sig })
    }

    fn same(s: &Section) -> Value { serde_json::json!({ "name": s.name, "scope": s.scope, "rev": s.rev, "same": true }) }

    fn leak(s: String) -> &'static str { Box::leak(s.into_boxed_str()) }

    #[test]
    fn long_level_edge_cases() {
        assert_eq!(long_level(r#"{"a":1}"#), 0);
        assert_eq!(long_level(r#"{"a":"]]"}"#), 1, "]] in the body");
        assert_eq!(long_level(r#"{"a":"[["}"#), 1, "[[ in the body (Lua 5.1 refuses it at level 0)");
        assert_eq!(long_level(r#"{"a":["x"]"#), 1, "a body ending in ] would close a level-0 string early");
        assert_eq!(long_level(r#"{"a":[1]}"#), 0, "] then }} is fine");
        assert_eq!(long_level(r#"{"a":"]]","b":"]=]"}"#), 2);
        assert_eq!(long_level(r#"{"a":"]]","b":"]="}"#), 1, "]= followed by more text is no ]=]");
        assert_eq!(long_level("x]]]="), 2, "]= at the very end becomes ]=] with the closing bracket");
        assert_eq!(long_level(r#"{"a":"[[ ]=]"}"#), 2, "[[ forces level 1 or more, ]=] then forces 2");
        assert_eq!(long_level(r#"{"a":"[=["}"#), 0, "[=[ is fine at level 0");
    }

    #[test]
    fn feed_lua_shape_and_long_strings() {
        let a = section("raids", r#"{"a":"]]"}"#);
        let b = section("chars", r#"{"b":1}"#);
        let feed = Feed { feed: 1, t: 1, kid: "0123456789abcdef".into(), sections: vec![a.clone(), b.clone()] };
        let lua = feed_lua(&feed, 1764547200, "Example");
        let want = format!(
            "-- Written by the uploader. Do not edit.\nExampleFeed = {{ feed = 1, fetched = 1764547200, kid = \"0123456789abcdef\", sections = {{\n  {{ name = \"raids\", scope = \"guild\", rev = \"{}\", t = 1764547200, sig = \"{}\", body = [=[{{\"a\":\"]]\"}}]=] }},\n  {{ name = \"chars\", scope = \"guild\", rev = \"{}\", t = 1764547200, sig = \"{}\", body = [[{{\"b\":1}}]] }},\n}} }}\n",
            a.rev, a.sig, b.rev, b.sig
        );
        assert_eq!(lua, want);
        let empty = Feed { feed: 1, t: 1, kid: "0123456789abcdef".into(), sections: vec![] };
        assert_eq!(feed_lua(&empty, 5, "X"), "-- Written by the uploader. Do not edit.\nXFeed = { feed = 1, fetched = 5, kid = \"0123456789abcdef\", sections = {\n} }\n");
    }

    #[test]
    fn every_section_rule_is_checked() {
        let good = section("raids", r#"{"raids":[]}"#);
        assert_eq!(check_section(&good), Ok(()));
        let with = |f: &dyn Fn(&mut Section)| { let mut s = good.clone(); f(&mut s); check_section(&s) };
        assert_eq!(with(&|s| s.name = String::new()), Err("bad name"));
        assert_eq!(with(&|s| s.name = "Raids".into()), Err("bad name"));
        assert_eq!(with(&|s| s.name = "raids2".into()), Err("bad name"));
        assert_eq!(with(&|s| s.name = hex('a', 33)), Err("bad name"));
        assert_eq!(with(&|s| s.name = hex('a', 32)), Ok(()));
        assert_eq!(with(&|s| s.scope = "chars:Player-1234-0ABCDEF1".into()), Ok(()));
        assert_eq!(with(&|s| s.scope = "chars:Player-1234-0ABCDEF1,Player-12345-0ABCDEF2".into()), Ok(()));
        for bad in ["", "Guild", "chars:", "chars:Player-1234-0abcdef1", "chars:Player-123456-0ABCDEF1", "chars:Player--0ABCDEF1", "chars:Player-1234-0ABCDEF", "chars:Player-1234-0ABCDEF1,", "chars:Creature-1234-0ABCDEF1", "chars:Player-1234-0ABCDEF1 "] {
            assert_eq!(with(&|s| s.scope = bad.into()), Err("bad scope"), "{bad:?}");
        }
        assert_eq!(with(&|s| s.rev = "ABCDEF0123456789".into()), Err("bad rev"));
        assert_eq!(with(&|s| s.rev = hex('0', 15)), Err("bad rev"));
        assert_eq!(with(&|s| s.rev = hex('0', 16)), Err("rev doesn't match the body"));
        assert_eq!(with(&|s| s.sig = hex('a', 127)), Err("bad sig"));
        assert_eq!(with(&|s| s.sig = hex('A', 128)), Err("bad sig"));
        assert_eq!(with(&|s| s.sig = hex('g', 128)), Err("bad sig"));
        for body in ["[1]", " {}", "{\r}", "{\u{0}}", ""] {
            assert_eq!(with(&|s| { s.body = body.into(); s.rev = body_rev(body); }), Err("bad body"), "{body:?}");
        }
        assert_eq!(body_rev(""), "e3b0c44298fc1c14");
    }

    #[test]
    fn parse_keeps_good_sections_and_drops_bad_ones() {
        let a = section("raids", r#"{"raids":[]}"#);
        let b = section("chars", r#"{"chars":[]}"#);
        let mut bad_rev = full(&section("loot", r#"{"loot":[]}"#));
        bad_rev["rev"] = Value::from("0000000000000000");
        let no_t = serde_json::json!({ "name": "specs", "scope": "guild", "rev": body_rev("{}"), "body": "{}", "sig": hex('a', 128) });
        let body = wire(&[full(&a), bad_rev, no_t, serde_json::json!({ "name": "BAD" }), full(&b), full(&a)]);
        let p = parse_feed(&body, None).unwrap();
        assert_eq!(p.feed.sections, vec![a, b]);
        assert_eq!(p.dropped, vec!["loot", "specs", "BAD", "raids"], "a repeated name is dropped too");
        assert_eq!((p.feed.feed, p.feed.t, p.feed.kid.as_str(), p.same), (1, 1764547200, "56475aa75463474c", 0));
    }

    #[test]
    fn parse_refuses_a_feed_with_a_bad_version_or_kid() {
        let ok = wire(&[]);
        assert!(parse_feed(&ok, None).is_ok());
        assert!(parse_feed(&ok.replace("\"feed\":1", "\"feed\":2"), None).is_err());
        assert!(parse_feed(&ok.replace("56475aa75463474c", "56475AA75463474C"), None).is_err());
        assert!(parse_feed(&ok.replace("56475aa75463474c", "56475aa7546347"), None).is_err());
        assert!(parse_feed("{", None).is_err());
        assert!(parse_feed(r#"{"feed":1,"t":1,"kid":"56475aa75463474c"}"#, None).is_err());
        assert!(matches!(interpret_feed(200, "nope", None), FeedOutcome::Invalid(_)));
    }

    #[test]
    fn same_sections_come_from_the_kept_feed() {
        let a = section("raids", r#"{"raids":[1]}"#);
        let b = section("chars", r#"{"chars":[1]}"#);
        let kept = Feed { feed: 1, t: 1, kid: "56475aa75463474c".into(), sections: vec![a.clone(), b.clone()] };
        assert_eq!(kept.have(), format!("raids.{},chars.{}", a.rev, b.rev));
        let b2 = section("chars", r#"{"chars":[2]}"#);
        let mut other_scope = same(&a);
        other_scope["scope"] = Value::from("chars:Player-1234-0ABCDEF1");
        let missing = section("loot", r#"{"loot":[]}"#);
        let body = wire(&[same(&a), full(&b2), same(&missing)]);
        let p = parse_feed(&body, Some(&kept)).unwrap();
        assert_eq!(p.feed.sections, vec![a.clone(), b2.clone()]);
        assert_eq!((p.same, p.dropped.clone()), (1, vec!["loot".to_string()]));
        assert!(!p.feed.have().contains("loot"), "a dropped name is not in have next time");
        // `same` with no kept feed at all, or for another scope or rev: dropped.
        assert_eq!(parse_feed(&body, None).unwrap().feed.sections, vec![b2.clone()]);
        let p = parse_feed(&wire(&[other_scope]), Some(&kept)).unwrap();
        assert!(p.feed.sections.is_empty());
        let mut stale = same(&b);
        stale["rev"] = Value::from(b2.rev.clone());
        assert!(parse_feed(&wire(&[stale]), Some(&kept)).unwrap().feed.sections.is_empty());
    }

    #[test]
    fn statuses_map_to_outcomes() {
        assert_eq!(interpret_feed(401, r#"{"error":"bad_token"}"#, None), FeedOutcome::BadToken);
        assert!(matches!(interpret_feed(401, "{}", None), FeedOutcome::Retry(_)));
        assert_eq!(interpret_feed(429, r#"{"error":"rate_limited"}"#, None), FeedOutcome::RateLimited);
        assert_eq!(interpret_feed(503, r#"{"error":"not_configured"}"#, None), FeedOutcome::NotConfigured);
        assert!(matches!(interpret_feed(503, "", None), FeedOutcome::Retry(_)));
        assert!(matches!(interpret_feed(500, "{}", None), FeedOutcome::Retry(_)));
        assert!(FeedResult::BadToken.drops_saved_token());
        for r in [FeedResult::RateLimited, FeedResult::NotConfigured, FeedResult::Retry("x".into()), FeedResult::Invalid("x".into()), FeedResult::NotDue] {
            assert!(!r.drops_saved_token(), "{r:?}");
        }
    }

    #[test]
    fn due_rule() {
        assert!(feed_due(None, 1000, false));
        assert!(feed_due(Some(1000), 1001, true), "a pass that sent something");
        assert!(!feed_due(Some(1000), 1000 + FEED_EVERY_SECS - 1, false));
        assert!(feed_due(Some(1000), 1000 + FEED_EVERY_SECS, false));
        assert!(feed_due(Some(5000), 1000, false), "clock went back");
        let mut s = FeedStore { last_fetch: Some(1000), wait_until: Some(1000 + FEED_EVERY_SECS), ..FeedStore::default() };
        assert!(!s.due(1001, true), "a 429 holds off even a pass that sent something");
        assert!(s.due(1000 + FEED_EVERY_SECS, false));
        s.wait_until = Some(1_000_000);
        assert!(s.due(1001, true), "a wait far in the future (clock trouble) is ignored");
        assert_eq!(store_path(Path::new("/x/Example-upload-state.json")), PathBuf::from("/x/Example-upload-state.feed.json"));
    }

    #[test]
    fn store_roundtrip_and_bad_kept_sections_are_dropped() {
        let dir = tempfile::tempdir().unwrap();
        let p = dir.path().join("s.feed.json");
        assert_eq!(FeedStore::load(&p), FeedStore::default());
        let a = section("raids", r#"{"raids":[]}"#);
        let mut broken = section("chars", r#"{"chars":[]}"#);
        broken.body = r#"{"chars":[1]}"#.into();
        let s = FeedStore { last_fetch: Some(7), retry_after: None, wait_until: None, not_configured: true, feed: Some(Feed { feed: 1, t: 2, kid: hex('b', 16), sections: vec![a.clone(), broken] }) };
        s.save(&p).unwrap();
        let back = FeedStore::load(&p);
        assert_eq!(back.last_fetch, Some(7));
        assert!(back.not_configured);
        assert_eq!(back.feed.unwrap().sections, vec![a]);
        fs::write(&p, "{").unwrap();
        assert_eq!(FeedStore::load(&p), FeedStore::default());
    }

    #[test]
    fn writes_only_into_an_installed_addon_folder_and_atomically() {
        let game = tempfile::tempdir().unwrap();
        assert_eq!(write_feed_lua(game.path(), "Example", "x").unwrap(), false, "no addon folder: nothing written");
        assert!(!addons_dir(game.path()).join("Example").exists());
        let dir = addons_dir(game.path()).join("Example");
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join(FEED_FILE), "old").unwrap();
        assert!(write_feed_lua(game.path(), "Example", "new").unwrap());
        assert_eq!(fs::read_to_string(dir.join(FEED_FILE)).unwrap(), "new");
        let names: Vec<String> = fs::read_dir(&dir).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().to_string()).collect();
        assert_eq!(names, vec![FEED_FILE.to_string()], "no temporary file left");
        assert!(write_feed_lua(game.path(), "../x", "y").is_err());
        assert!(write_feed_lua(game.path(), "", "y").is_err());
    }

    #[test]
    fn a_held_feed_file_is_retried_and_a_lasting_failure_keeps_the_old_one() {
        let game = tempfile::tempdir().unwrap();
        let dir = addons_dir(game.path()).join("Example");
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join(FEED_FILE), "old").unwrap();
        let tries = std::sync::atomic::AtomicU32::new(0);
        let held_twice = |from: &Path, to: &Path| {
            if tries.fetch_add(1, std::sync::atomic::Ordering::SeqCst) < 2 {
                return Err(std::io::Error::from(std::io::ErrorKind::PermissionDenied));
            }
            fs::rename(from, to)
        };
        let fast = Retry { attempts: 4, base_ms: 1 };
        assert!(write_feed_lua_with(game.path(), "Example", "new", &fast, &held_twice).unwrap());
        assert_eq!(tries.load(std::sync::atomic::Ordering::SeqCst), 3);
        assert_eq!(fs::read_to_string(dir.join(FEED_FILE)).unwrap(), "new");
        let always = |_: &Path, _: &Path| -> std::io::Result<()> { Err(std::io::Error::from(std::io::ErrorKind::PermissionDenied)) };
        assert!(write_feed_lua_with(game.path(), "Example", "newer", &fast, &always).is_err());
        assert_eq!(fs::read_to_string(dir.join(FEED_FILE)).unwrap(), "new", "the old Feed.lua stays");
        assert!(!dir.join(format!(".{FEED_FILE}.uploader-tmp")).exists(), "temporary file removed");
    }

    #[test]
    fn lua_names() {
        assert!(lua_name_ok("Guildaddon") && lua_name_ok("_A1"));
        assert!(!lua_name_ok("") && !lua_name_ok("1A") && !lua_name_ok("A-B") && !lua_name_ok("A B"));
    }

    // ---------------------------------------------------------------- HTTP

    fn game_with_addon() -> tempfile::TempDir {
        let game = tempfile::tempdir().unwrap();
        fs::create_dir_all(addons_dir(game.path()).join("Example")).unwrap();
        game
    }

    fn request_line(req: &str) -> &str { req.lines().next().unwrap_or("") }

    fn has_bearer(req: &str, token: &str) -> bool { req.to_ascii_lowercase().contains(&format!("authorization: bearer {}", token.to_ascii_lowercase())) }

    #[test]
    fn http_full_then_same_then_bad_rev() {
        let game = game_with_addon();
        let store = game.path().join("Example-upload-state.feed.json");
        let a = section("raids", r#"{"raids":[]}"#);
        let mut b = section("me", r#"{"me":1}"#);
        b.scope = "chars:Player-1234-0ABCDEF1".into();
        let mut bad = full(&section("loot", r#"{"loot":[]}"#));
        bad["body"] = Value::from(r#"{"loot":[1]}"#);
        let first = leak(wire(&[full(&a), full(&b), bad]));
        let second = leak(wire(&[same(&a), same(&b)]));
        let (site, seen) = crate::tests::serve(vec![(200, first), (200, second)]);
        let r = sync_feed(&site, "upl_test", &store, game.path(), "Example", 1764547200, false);
        assert_eq!(r, FeedResult::Written { sections: 2, same: 0, dropped: vec!["loot".into()] });
        let lua_path = addons_dir(game.path()).join("Example").join(FEED_FILE);
        let want = feed_lua(&Feed { feed: 1, t: 1764547200, kid: "56475aa75463474c".into(), sections: vec![a.clone(), b.clone()] }, 1764547200, "Example");
        assert_eq!(fs::read_to_string(&lua_path).unwrap(), want);
        // Not due again until 15 minutes later (nothing sent): no request.
        assert_eq!(sync_feed(&site, "upl_test", &store, game.path(), "Example", 1764547200 + 60, false), FeedResult::NotDue);
        // An upload pass that sent something: due. The kept sections go in `have` and come back `same`.
        let r = sync_feed(&site, "upl_test", &store, game.path(), "Example", 1764547200 + 120, true);
        assert_eq!(r, FeedResult::Written { sections: 2, same: 2, dropped: vec![] });
        let want = feed_lua(&Feed { feed: 1, t: 1764547200, kid: "56475aa75463474c".into(), sections: vec![a.clone(), b.clone()] }, 1764547200 + 120, "Example");
        assert_eq!(fs::read_to_string(&lua_path).unwrap(), want);
        let reqs = seen.lock().unwrap().clone();
        assert_eq!(reqs.len(), 2);
        assert_eq!(request_line(&reqs[0]), "GET /api/uploader/feed HTTP/1.1");
        assert_eq!(request_line(&reqs[1]), format!("GET /api/uploader/feed?have=raids.{},me.{} HTTP/1.1", a.rev, b.rev));
        assert!(has_bearer(&reqs[0], "upl_test") && has_bearer(&reqs[1], "upl_test"));
    }

    #[test]
    fn http_bad_token_rate_limit_and_not_configured_keep_the_old_feed() {
        let game = game_with_addon();
        let store = game.path().join("s.feed.json");
        let lua_path = addons_dir(game.path()).join("Example").join(FEED_FILE);
        fs::write(&lua_path, "old feed").unwrap();
        let (site, seen) = crate::tests::serve(vec![
            (401, r#"{"error":"bad_token"}"#),
            (429, r#"{"error":"rate_limited"}"#),
            (503, r#"{"error":"not_configured"}"#),
            (503, r#"{"error":"not_configured"}"#),
        ]);
        let t0 = 1764547200;
        let r = sync_feed(&site, "upl_x", &store, game.path(), "Example", t0, false);
        assert_eq!(r, FeedResult::BadToken);
        assert!(r.drops_saved_token());
        let r = sync_feed(&site, "upl_x", &store, game.path(), "Example", t0 + 1, true);
        assert_eq!(r, FeedResult::RateLimited);
        assert!(!r.drops_saved_token());
        // Inside the wait after a 429: not even a pass that sent something fetches.
        assert_eq!(sync_feed(&site, "upl_x", &store, game.path(), "Example", t0 + 2, true), FeedResult::NotDue);
        let later = t0 + 1 + FEED_EVERY_SECS;
        assert_eq!(sync_feed(&site, "upl_x", &store, game.path(), "Example", later, false), FeedResult::NotConfigured);
        assert!(FeedStore::load(&store).not_configured);
        assert_eq!(sync_feed(&site, "upl_x", &store, game.path(), "Example", later + FEED_EVERY_SECS, false), FeedResult::NotConfigured);
        assert_eq!(fs::read_to_string(&lua_path).unwrap(), "old feed", "no answer here replaces Feed.lua");
        assert_eq!(seen.lock().unwrap().len(), 4);
        assert!(FeedStore::load(&store).feed.is_none());
    }

    #[test]
    fn http_network_failure_retries_next_time_and_no_addon_folder_still_keeps_the_feed() {
        let game = tempfile::tempdir().unwrap();
        let store = game.path().join("s.feed.json");
        let r = sync_feed("http://127.0.0.1:9", "upl_x", &store, game.path(), "Example", 100, false);
        assert!(matches!(r, FeedResult::Retry(_)), "{r:?}");
        assert!(!r.drops_saved_token());
        assert_eq!(FeedStore::load(&store).last_fetch, Some(100));
        let a = section("raids", r#"{"raids":[]}"#);
        let (site, _) = crate::tests::serve(vec![(200, leak(wire(&[full(&a)])))]);
        let r = sync_feed(&site, "upl_x", &store, game.path(), "Example", 100 + FEED_EVERY_SECS, false);
        assert_eq!(r, FeedResult::NoAddonFolder { sections: 1 });
        assert!(!addons_dir(game.path()).exists(), "nothing was created in the game folder");
        assert_eq!(FeedStore::load(&store).feed.unwrap().sections, vec![a]);
    }

    #[test]
    fn a15_transient_retry_uses_short_backoff_and_same_checks_kid() {
        let game = tempfile::tempdir().unwrap();
        let store = game.path().join("s.feed.json");
        let r = sync_feed("http://127.0.0.1:9", "upl_x", &store, game.path(), "Example", 100, false);
        assert!(matches!(r, FeedResult::Retry(_)));
        let kept = FeedStore::load(&store);
        assert_eq!(kept.last_fetch, Some(100));
        assert!(!kept.due(100 + FEED_RETRY_SECS - 1, false));
        assert!(kept.due(100 + FEED_RETRY_SECS, false), "retries after 60s, not 15 min");

        // Key rotation: `same: true` must not reuse a section signed under a different `kid`.
        let a = section("raids", r#"{"raids":[1]}"#);
        let old_kid = Feed { feed: 1, t: 1, kid: "0000000000000000".into(), sections: vec![a.clone()] };
        let body = wire(&[same(&a)]); // wire() uses kid 56475aa75463474c
        let p = parse_feed(&body, Some(&old_kid)).unwrap();
        assert!(p.feed.sections.is_empty() && p.dropped == vec!["raids".to_string()]);
    }
}
