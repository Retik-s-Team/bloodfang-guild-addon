//! Uploader core (SPEC §19). Files only: reads `WTF/Account/*/SavedVariables/<addon>.lua` and posts the
//! signed export strings it finds to the site's `/api/uploader/ingest`. It never reads, writes or talks to
//! the game process, and it never edits SavedVariables. The one file it writes into the game folder is the
//! site data file `Interface/AddOns/<addon>/Feed.lua` (`feed.rs`, contract/SPEC.md 3.7.5).
pub mod browser_auth;
pub mod detect;
mod envelope;
pub mod feed;
pub mod http;
pub mod launch;
pub mod log;
pub mod process;
pub mod ranks;
pub mod report;
pub mod update;
use regex::Regex;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};

pub use envelope::envelope_count;
pub use detect::{candidates, folder_acceptable, looks_like_game_dir, probe_explicit, probe_game_folder, FolderProbe, FolderSource};
pub use launch::quote_windows_run;
pub use process::{background_command, game_seems_running, is_game_process, CREATE_NO_WINDOW};
pub use ranks::{newest_guild_ranks, parse_guild_block, post_ranks, GuildRanks, RanksMark, RanksOutcome};
pub use update::{latest_addon, latest_addon_any, latest_app, install_addon, installed_version, addons_dir, download_bytes, download_text, sha256_hex, sums_entry, AddonRelease, UpdateError};

/// Types the uploader may post to the site's uploader endpoint (contract/SPEC.md 3.1 and 4.3).
pub const TYPES: &[&str] = &["gbank", "recipes", "ranks", "signup", "loot", "link"];
/// The versions of each type in `TYPES` that the site's uploader path reads. `signup` v1 is for the
/// calendar paste form only and `link` v1 needs the `link-ok` answer pasted back, so neither is posted.
/// `loot` v1 and v2 are both posted (v2 adds the master-loot decision fields, contract/SPEC.md 3.8).
pub const VERSIONS: &[(&str, &str)] = &[("gbank", "1"), ("recipes", "1"), ("ranks", "1"), ("signup", "2"), ("loot", "1"), ("loot", "2"), ("link", "2")];
const BATCH: usize = 20;
/// Stay safely under the site's 2 MiB `/api/uploader/ingest` body cap (contract/SPEC.md 2.3, A13).
const MAX_BATCH_BYTES: usize = 1_500_000;

/// Whether the uploader posts `!BF:<ty>:v<ver>:` strings.
pub fn accepted_version(ty: &str, ver: &str) -> bool { VERSIONS.iter().any(|(t, v)| *t == ty && *v == ver) }

/// Every `!BF:` string of an accepted type and version, in file order, without repeats, and how many
/// `!BF:` strings of another type or version were passed over. Strings can be anywhere in the file:
/// the outbox (`["signup:2"] = { s = "!BF:..." }`), the relay list (`relay = { { s = "!BF:..." } }`) or
/// any other field.
pub fn extract_counted(text: &str) -> (Vec<String>, usize) {
    let re = Regex::new(r"!BF:([a-z-]+):v([0-9]+):[A-Za-z0-9()]+").unwrap();
    let mut seen = BTreeSet::new();
    let mut out = vec![];
    let mut skipped = 0usize;
    for c in re.captures_iter(text) {
        let (Some(all), Some(ty), Some(ver)) = (c.get(0), c.get(1), c.get(2)) else { continue };
        if !accepted_version(ty.as_str(), ver.as_str()) {
            skipped += 1;
            continue;
        }
        let s = all.as_str().to_string();
        if seen.insert(s.clone()) { out.push(s) }
    }
    (out, skipped)
}

/// Every `!BF:` string of an accepted type and version (`VERSIONS`), in file order, without repeats.
pub fn extract(text: &str) -> Vec<String> { extract_counted(text).0 }

/// SavedVariables files for `addon` under a game folder such as `.../World of Warcraft/_classic_era_`.
pub fn saved_variables(game_dir: &Path, addon: &str) -> Vec<PathBuf> {
    let mut out = vec![];
    let Ok(accounts) = fs::read_dir(game_dir.join("WTF").join("Account")) else { return out };
    for a in accounts.flatten() {
        let f = a.path().join("SavedVariables").join(format!("{addon}.lua"));
        if f.is_file() { out.push(f) }
    }
    out.sort();
    out
}

pub fn digest(s: &str) -> String { Sha256::digest(s.as_bytes()).iter().map(|b| format!("{b:02x}")).collect() }

/// Hashes of strings already handled (accepted, duplicate or a final refusal, see `done`), so restarts don't resend them.
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
pub struct State {
    pub sent: BTreeSet<String>,
    /// Last guild rank-name block the site gave a final answer for (`ranks.rs`).
    pub ranks_last: Option<RanksMark>,
}
impl State {
    pub fn load(p: &Path) -> State { fs::read_to_string(p).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default() }
    /// Atomic: write a temp file, then rename over the old one.
    pub fn save(&self, p: &Path) -> std::io::Result<()> {
        if let Some(d) = p.parent() { fs::create_dir_all(d)? }
        let tmp = p.with_extension("tmp");
        fs::write(&tmp, serde_json::to_vec(self).unwrap())?;
        fs::rename(tmp, p)
    }
}

/// One `results[]` item of an ingest answer (SPEC 4.2, contract/SPEC.md 3.1 and 4.3). `reason` comes with a
/// `signup` refusal, `applied` and `entries` with a `loot` result. Unknown fields are ignored, and a
/// field of an unexpected shape reads as absent instead of failing the whole answer.
#[derive(Debug, Deserialize, Serialize, Clone, Default, PartialEq, Eq)]
pub struct Outcome {
    #[serde(rename = "type")]
    pub ty: Option<String>,
    pub ok: bool,
    pub error: Option<String>,
    #[serde(default, deserialize_with = "lenient", skip_serializing_if = "Option::is_none")]
    pub reason: Option<String>,
    /// When `error` is `"duplicate"` for a previously rejected envelope, the original refusal error code
    /// (contract/SPEC.md 4.3, C3). Never treated as accepted / "Sent".
    #[serde(default, deserialize_with = "lenient", skip_serializing_if = "Option::is_none")]
    pub prior: Option<String>,
    #[serde(default, deserialize_with = "lenient", skip_serializing_if = "Option::is_none")]
    pub applied: Option<u64>,
    #[serde(default, deserialize_with = "lenient", skip_serializing_if = "Option::is_none")]
    pub entries: Option<Vec<EntryError>>,
    /// The site chose not to use this string and does not want it again (`"not_officer"`: rank names from a
    /// member with no officer character). Done, silent, and not counted as sent (contract/SPEC.md 4.3).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub skipped: Option<String>,
}

/// A refused entry of a `loot` list: its `k` (null when the entry had no usable one) and the error code.
#[derive(Debug, Deserialize, Serialize, Clone, Default, PartialEq, Eq)]
pub struct EntryError {
    #[serde(default)]
    pub k: Option<String>,
    #[serde(default)]
    pub error: String,
}

/// Read an optional field; a value of another shape (or `null`) is `None`.
fn lenient<'de, D, T>(d: D) -> Result<Option<T>, D::Error>
where
    D: serde::Deserializer<'de>,
    T: serde::de::DeserializeOwned,
{
    let v = serde_json::Value::deserialize(d)?;
    Ok(serde_json::from_value(v).ok())
}

/// Per-string errors the site gives a final answer with (contract/SPEC.md 3.1 and 4.3): the string is marked
/// handled and never resent. The feed's `receipts` section tells the addon what happened.
pub const FINAL_ERRORS: &[&str] = &[
    "duplicate",
    "refused",
    "superseded",
    "no_event",
    "taken",
    "rate_limited",
    "forbidden",
    "bad_envelope",
];

impl Outcome {
    /// The site took the string (or already had an accepted copy). A string the site skipped on purpose
    /// or a duplicate whose stored row was rejected (`prior`) was not taken.
    pub fn accepted(&self) -> bool {
        if self.skipped.is_some() {
            return false;
        }
        if self.ok {
            return true;
        }
        self.error.as_deref() == Some("duplicate")
            && self.prior.as_deref().map(|p| p.trim().is_empty()).unwrap_or(true)
    }

    /// Distinct sanitized per-entry error codes on a `loot` result (A14).
    pub fn entry_error_codes(&self) -> Vec<String> {
        let mut out = Vec::new();
        if let Some(entries) = &self.entries {
            for e in entries {
                if is_code(&e.error) && !out.iter().any(|x| x == &e.error) {
                    out.push(e.error.clone());
                }
            }
        }
        out
    }

    /// One short line for the window, `<type> <result>`: `signup accepted`,
    /// `loot accepted 2 (1 entry refused)`, `signup refused level`, `link taken`, `gbank bad_sig`,
    /// `ranks skipped (not_officer)`.
    pub fn line(&self) -> String {
        let ty = self.ty.as_deref().unwrap_or("?");
        if let Some(code) = &self.skipped {
            return format!("{ty} skipped ({code})");
        }
        if self.ok {
            let mut out = format!("{ty} accepted");
            if let Some(n) = self.applied { out.push_str(&format!(" {n}")) }
            let refused = self.entries.as_ref().map(|e| e.len()).unwrap_or(0);
            if refused > 0 {
                out.push_str(&format!(" ({refused} {} refused)", if refused == 1 { "entry" } else { "entries" }));
            }
            return out;
        }
        let error = self.error.clone().unwrap_or_default();
        if error == "duplicate" {
            if let Some(prior) = self.prior.as_deref().map(str::trim).filter(|p| !p.is_empty()) {
                if is_code(prior) {
                    if prior == "refused" {
                        if let Some(reason) = self.reason.as_deref().filter(|r| is_code(r)) {
                            return format!("{ty} refused {reason}");
                        }
                    }
                    return format!("{ty} {prior}");
                }
                return format!("{ty} refused");
            }
        }
        match self.reason.as_deref().filter(|r| is_code(r)) {
            Some(reason) if error == "refused" => format!("{ty} refused {reason}"),
            _ => format!("{ty} {error}"),
        }
    }
}

/// A site code such as `level`, `dpsType` or `not_allowed`: short ASCII letters and `_`.
fn is_code(s: &str) -> bool { !s.is_empty() && s.len() <= 40 && s.bytes().all(|b| b.is_ascii_alphabetic() || b == b'_') }

/// A site reason code we are willing to keep and log (`is_code`).
pub(crate) fn reason_code(s: &str) -> Option<String> { is_code(s).then(|| s.to_string()) }

/// One result as the log shows it: `gbank ok`, `recipes bad_sig`, `ranks skipped (not_officer)`.
fn outcome_log(o: &Outcome) -> String {
    let ty = o.ty.as_deref().unwrap_or("?");
    match &o.skipped {
        Some(code) => format!("{ty} skipped ({code})"),
        None if o.ok => {
            let codes = o.entry_error_codes();
            if codes.is_empty() {
                format!("{ty} ok")
            } else {
                format!("{ty} ok (applied {}, refused: {})", o.applied.unwrap_or(0), codes.join(", "))
            }
        }
        None if o.error.as_deref() == Some("duplicate") && o.prior.is_some() => {
            format!("{ty} duplicate (prior {})", o.prior.as_deref().unwrap_or("refused"))
        }
        None => format!("{ty} {}", o.error.as_deref().unwrap_or("refused")),
    }
}

#[derive(Debug)]
pub enum UploadError {
    BadToken,
    RateLimited,
    Http(u16, String),
    Network(String),
    /// SavedVariables file was locked or unreadable (retried like a transient error, A11).
    Io(String),
    /// No SavedVariables file yet: the addon hasn't run (or saved) on this computer.
    NoSavedVariables(String),
    /// A problem on this computer before anything was sent (credential store, build settings).
    Local(String),
}
impl std::fmt::Display for UploadError {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        match self {
            UploadError::BadToken => write!(f, "the site rejected the uploader token; make a new one on the site's Uploader tokens page"),
            UploadError::RateLimited => write!(f, "the site asked us to slow down; try again in a minute"),
            UploadError::Http(c, b) => write!(f, "the site answered {c}: {b}"),
            UploadError::Network(e) => write!(f, "couldn't reach the site: {e}"),
            UploadError::Io(e) => write!(f, "couldn't read SavedVariables: {e}"),
            UploadError::NoSavedVariables(addon) => write!(f, "no SavedVariables for {addon} yet. Log in with the addon, then /reload"),
            UploadError::Local(e) => write!(f, "{e}"),
        }
    }
}

/// A string is finished when the site accepted it, already had it, gave a final answer
/// (`FINAL_ERRORS`: refused, superseded, no_event, taken, rate_limited), or skipped it on purpose.
/// Any other per-string refusal (including guild-bank permission) stays unfinished, is resent on the
/// next pass, and does not discard the saved token.
pub fn done(o: &Outcome) -> bool {
    o.ok || o.skipped.is_some() || o.error.as_deref().map(|e| FINAL_ERRORS.contains(&e)).unwrap_or(false)
}

/// The site skipped this string on purpose: done, but neither sent nor refused, and never shown.
pub fn skipped(o: &Outcome) -> bool { o.skipped.is_some() }

/// Only a no-longer-member `401 {"error":"bad_token"}` drops the saved token.
pub fn drops_saved_token(err: &UploadError) -> bool {
    matches!(err, UploadError::BadToken)
}

/// Map an ingest HTTP status and body. `401` with `bad_token` is the dead-member
/// case. A guild-bank permission failure arrives as HTTP 200 `results`, so this
/// does not rewrite HTTP 403 into a batch-wide role sentence.
pub fn interpret_ingest(status: u16, body: &str) -> Result<Vec<Outcome>, UploadError> {
    match status {
        200 => {
            #[derive(Deserialize)] struct Body { results: Vec<Outcome> }
            let parsed = serde_json::from_str::<Body>(body).map_err(|e| UploadError::Http(200, format!("unreadable answer ({e})")))?;
            Ok(parsed.results.into_iter().map(redact_outcome).collect())
        }
        401 => {
            #[derive(Deserialize)] struct ErrBody { error: String }
            match serde_json::from_str::<ErrBody>(body) {
                Ok(b) if b.error == "bad_token" => Err(UploadError::BadToken),
                _ => Err(UploadError::Http(401, redact_uploader_token(body))),
            }
        }
        429 => Err(UploadError::RateLimited),
        code => Err(UploadError::Http(code, redact_uploader_token(body))),
    }
}

fn redact_outcome(mut o: Outcome) -> Outcome {
    if let Some(error) = o.error.take() {
        o.error = Some(redact_uploader_token(&error));
    }
    if let Some(reason) = o.reason.take() {
        o.reason = Some(redact_uploader_token(&reason));
    }
    if let Some(prior) = o.prior.take() {
        let cleaned = redact_uploader_token(&prior);
        if !cleaned.trim().is_empty() {
            o.prior = Some(cleaned);
        }
    }
    if let Some(entries) = o.entries.as_mut() {
        for e in entries.iter_mut() {
            e.error = redact_uploader_token(&e.error);
        }
    }
    // A `skipped` that isn't a plain reason code still means "skipped"; only the text is replaced.
    if let Some(code) = o.skipped.take() {
        o.skipped = Some(reason_code(&code).unwrap_or_else(|| "other".into()));
    }
    o
}

/// Drop an `upl_` secret if a site error body echoes one. The UI shows this string.
fn redact_uploader_token(body: &str) -> String {
    let mut out = String::new();
    let mut rest = body;
    while let Some(i) = rest.find("upl_") {
        out.push_str(&rest[..i]);
        out.push_str("upl_…");
        rest = &rest[i + 4..];
        let skip = rest.find(|c: char| c.is_whitespace() || c == '"' || c == '\'' || c == ',' || c == '}').unwrap_or(rest.len());
        rest = &rest[skip..];
    }
    out.push_str(rest);
    out.chars().take(200).collect()
}

/// Body of `POST /api/uploader/ingest` (contract/SPEC.md 4.2).
pub fn ingest_body(strings: &[String]) -> serde_json::Value { serde_json::json!({ "strings": strings }) }

pub fn post(site: &str, token: &str, strings: &[String]) -> Result<Vec<Outcome>, UploadError> {
    let url = format!("{}/api/uploader/ingest", site.trim_end_matches('/'));
    let res = http::site_agent()
        .post(&url)
        .set("Authorization", &format!("Bearer {token}"))
        .send_json(ingest_body(strings));
    let out = match res {
        Ok(r) => interpret_ingest(200, &r.into_string().unwrap_or_default()),
        Err(ureq::Error::Status(code, r)) => interpret_ingest(code, &r.into_string().unwrap_or_default()),
        Err(ureq::Error::Transport(t)) => Err(UploadError::Network(http::error_chain(&t))),
    };
    match &out {
        Ok(results) => log::info("upload", &format!("ingest {} string(s): {}", strings.len(), results.iter().map(outcome_log).collect::<Vec<_>>().join(", "))),
        Err(e) => log::error("upload", &format!("ingest {} string(s) failed: {e}", strings.len())),
    }
    out
}

#[derive(Debug)]
pub struct Report {
    pub found: usize,
    pub sent: usize,
    pub results: Vec<(String, Outcome)>,
    /// Rank names, when a block was sent on this pass.
    pub ranks: Option<RanksOutcome>,
    /// How many names were in the accepted rank-name block, if one was stored.
    pub ranks_count: Option<usize>,
}

impl Report {
    /// Whether this pass sent anything the site used or refused. Strings and rank names the site skipped
    /// on purpose (`skipped`) don't count: a pass of only those is "nothing new".
    pub fn requested(&self) -> bool {
        let quiet = self.results.iter().filter(|(_, o)| skipped(o)).count();
        self.sent > quiet || self.ranks.as_ref().is_some_and(|r| !r.is_skipped())
    }
}

/// Where to look for the guild rank-name block: the addon folder name and the configured guild
/// (empty accepts any guild name; the site checks it).
pub struct RanksSource<'a> { pub addon: &'a str, pub guild: &'a str }

/// One pass: read files, skip what's been handled, upload the rest in batches, remember what finished.
pub fn run(files: &[PathBuf], site: &str, token: &str, state_path: &Path) -> Result<Report, UploadError> {
    run_all(files, site, token, state_path, None)
}

/// `run`, then the newest guild rank-name block when `ranks` is given and the site hasn't answered
/// for that exact block yet. A dead token stops the pass like an ingest `401 bad_token`.
pub fn run_all(files: &[PathBuf], site: &str, token: &str, state_path: &Path, ranks: Option<RanksSource>) -> Result<Report, UploadError> {
    let mut report = run_strings(files, site, token, state_path)?;
    let Some(src) = ranks else { return Ok(report) };
    let Some(block) = newest_guild_ranks(files, src.addon, src.guild) else { return Ok(report) };
    let mark = RanksMark { t: block.t, hash: block.hash() };
    let mut state = State::load(state_path);
    if state.ranks_last.as_ref() == Some(&mark) { return Ok(report) }
    let outcome = post_ranks(site, token, &block);
    if outcome == RanksOutcome::BadToken { return Err(UploadError::BadToken) }
    if outcome.is_final() {
        state.ranks_last = Some(mark);
        let _ = state.save(state_path);
    }
    if matches!(outcome, RanksOutcome::Stored(_)) {
        report.ranks_count = Some(block.ranks.len());
    }
    report.ranks = Some(outcome);
    Ok(report)
}

/// Read a SavedVariables file as UTF-8 (lossy on stray invalid bytes), retrying on Windows sharing locks (A11).
fn read_saved_variables(path: &Path, retry: &update::Retry) -> std::io::Result<String> {
    let mut attempt = 0u32;
    loop {
        match fs::read(path) {
            Ok(bytes) => return Ok(String::from_utf8_lossy(&bytes).into_owned()),
            Err(e) if update::is_lock_error(&e) && attempt + 1 < retry.attempts => {
                std::thread::sleep(std::time::Duration::from_millis(retry.base_ms.saturating_mul(1u64 << attempt.min(10))));
                attempt += 1;
            }
            Err(e) => return Err(e),
        }
    }
}

/// Split outbound strings into batches capped by both string count and JSON body byte length (A13).
pub fn chunk_batches(todo: &[String], max_count: usize, max_bytes: usize) -> Vec<Vec<String>> {
    let cap_count = max_count.max(1);
    let mut batches: Vec<Vec<String>> = vec![];
    let mut cur: Vec<String> = vec![];
    let mut cur_bytes: usize = 16; // {"strings":[]}
    for s in todo {
        let add = s.len() + 3; // quotes + comma
        if !cur.is_empty() && (cur.len() >= cap_count || cur_bytes.saturating_add(add) > max_bytes) {
            batches.push(std::mem::take(&mut cur));
            cur_bytes = 16;
        }
        cur_bytes = cur_bytes.saturating_add(add);
        cur.push(s.clone());
    }
    if !cur.is_empty() {
        batches.push(cur);
    }
    batches
}

fn post_chunk(
    site: &str,
    token: &str,
    chunk: &[String],
    state: &mut State,
    state_path: &Path,
    results: &mut Vec<(String, Outcome)>,
) -> Result<(), UploadError> {
    match post(site, token, chunk) {
        Ok(out) => {
            for (s, o) in chunk.iter().zip(out) {
                if done(&o) { state.sent.insert(digest(s)); }
                results.push((s.clone(), o));
            }
            let _ = state.save(state_path);
            Ok(())
        }
        Err(UploadError::Http(413, _)) if chunk.len() > 1 => {
            let mid = chunk.len() / 2;
            post_chunk(site, token, &chunk[..mid], state, state_path, results)?;
            post_chunk(site, token, &chunk[mid..], state, state_path, results)
        }
        Err(e) => Err(e),
    }
}

fn run_strings(files: &[PathBuf], site: &str, token: &str, state_path: &Path) -> Result<Report, UploadError> {
    let mut state = State::load(state_path);
    let mut all: Vec<String> = vec![];
    let mut seen = BTreeSet::new();
    let mut skipped = 0usize;
    let mut read_err: Option<String> = None;
    let retry = update::Retry::production();
    for f in files {
        match read_saved_variables(f, &retry) {
            Ok(t) => {
                let (strings, other) = extract_counted(&t);
                skipped += other;
                all.extend(strings.into_iter().filter(|s| seen.insert(s.clone())));
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                log::warn("upload", &format!("SavedVariables disappeared before read: {e}"));
            }
            Err(e) => {
                log::warn("upload", &format!("couldn't read SavedVariables: {e}"));
                read_err = Some(e.to_string());
            }
        }
    }
    if skipped > 0 {
        // SPEC gap 6: say so instead of skipping in silence. Not an error: the site doesn't take them here.
        log::info("upload", &format!("skipped {skipped} string(s) of a type or version the uploader doesn't send"));
    }
    let found = all.len();
    let todo: Vec<String> = all.into_iter().filter(|s| !state.sent.contains(&digest(s))).collect();
    if todo.is_empty() {
        if let Some(err) = read_err {
            return Err(UploadError::Io(err));
        }
    }
    let mut results = vec![];
    for batch in chunk_batches(&todo, BATCH, MAX_BATCH_BYTES) {
        if let Err(err) = post_chunk(site, token, &batch, &mut state, state_path, &mut results) {
            if drops_saved_token(&err) || results.is_empty() {
                return Err(err);
            }
            // Earlier batches were accepted and persisted; keep their results so the UI and Feed.lua reflect them (A13).
            log::warn("upload", &format!("later batch failed after {} result(s); keeping earlier progress: {err}", results.len()));
            break;
        }
    }
    let sent = results.len();
    Ok(Report { found, sent, results, ranks: None, ranks_count: None })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn extracts_only_known_types_once() {
        let sv = "X = {\n [\"gbank\"] = { s = \"!BF:gbank:v1:ab(c)9\" },\n y = \"!BF:link:v1:zz\", z = \"!BF:gbank:v1:ab(c)9\", r = \"!BF:recipes:v1:Q\" }";
        assert_eq!(extract(sv), vec!["!BF:gbank:v1:ab(c)9", "!BF:recipes:v1:Q"]);
        let with_ranks = "o = { [\"ranks\"] = { s = \"!BF:ranks:v1:Zz9\" } }";
        assert_eq!(extract(with_ranks), vec!["!BF:ranks:v1:Zz9"]);
        assert!(TYPES.contains(&"ranks"));
    }
    #[test]
    fn duplicate_counts_as_done() {
        assert!(done(&Outcome { ty: None, ok: false, error: Some("duplicate".into()), ..Default::default() }));
        assert!(!done(&Outcome { ty: None, ok: false, error: Some("bad_sig".into()), ..Default::default() }));
    }

    #[test]
    fn extracts_the_versions_the_site_takes_from_outbox_and_relay() {
        // Shape of a SavedVariables file with an outbox keyed `type:version` and the relay list.
        let sv = concat!(
            "ExampleDB = {\n",
            "\t[\"outbox\"] = {\n",
            "\t\t[\"signup:2\"] = { [\"type\"] = \"signup\", [\"s\"] = \"!BF:signup:v2:Sg2\", [\"state\"] = \"Pending\" },\n",
            "\t\t[\"link\"] = { [\"type\"] = \"link\", [\"s\"] = \"!BF:link:v1:Lk1\" },\n",
            "\t\t[\"link:2\"] = { [\"type\"] = \"link\", [\"s\"] = \"!BF:link:v2:Lk2\" },\n",
            "\t\t[\"loot\"] = { [\"type\"] = \"loot\", [\"s\"] = \"!BF:loot:v1:Lt1\" },\n",
            "\t},\n",
            "\t[\"relay\"] = {\n",
            "\t\t{ [\"s\"] = \"!BF:signup:v1:Old1\", [\"from\"] = \"Testchar\" }, -- [1]\n",
            "\t\t{ [\"s\"] = \"!BF:loot:v1:Rl9\" }, -- [2]\n",
            "\t\t{ [\"s\"] = \"!BF:signup:v2:Sg2\" }, -- [3]\n",
            "\t\t{ [\"s\"] = \"!BF:signup:v20:Big\" }, -- [4]\n",
            "\t\t{ [\"s\"] = \"!BF:link-ok:v1:Ok1\" }, -- [5]\n",
            "\t\t{ [\"s\"] = \"!BF:loot:v2:Lv2\" }, -- [6]\n",
            "\t\t{ [\"s\"] = \"!BF:loot:v3:Lv3\" }, -- [7]\n",
            "\t},\n",
            "}\n",
        );
        let (got, skipped) = extract_counted(sv);
        assert_eq!(got, vec!["!BF:signup:v2:Sg2", "!BF:link:v2:Lk2", "!BF:loot:v1:Lt1", "!BF:loot:v1:Rl9", "!BF:loot:v2:Lv2"]);
        // link v1, signup v1, signup v20, link-ok and loot v3 are passed over (and counted), never posted.
        assert_eq!(skipped, 5);
        assert_eq!(extract(sv), got);
        for (ty, ver) in VERSIONS {
            assert!(TYPES.contains(ty), "{ty} is in TYPES");
            assert!(accepted_version(ty, ver));
        }
        assert!(!accepted_version("signup", "1") && !accepted_version("link", "1") && !accepted_version("gbank", "2"));
        assert!(!accepted_version("loot", "01"));
        // loot v2 (master-loot decisions, contract/SPEC.md 3.8) is posted next to v1; v3 isn't.
        assert!(accepted_version("loot", "1") && accepted_version("loot", "2") && !accepted_version("loot", "3"));
    }

    #[test]
    fn final_site_answers_are_done_and_others_are_resent() {
        let o = |e: &str| Outcome { ty: Some("signup".into()), ok: false, error: Some(e.into()), ..Default::default() };
        for e in ["duplicate", "refused", "superseded", "no_event", "taken", "rate_limited", "forbidden", "bad_envelope"] {
            assert!(done(&o(e)), "{e} is final");
        }
        for e in ["bad_sig", "stale", "not_linked", "not_allowed", "unsupported_version"] {
            assert!(!done(&o(e)), "{e} is resent");
        }
        assert!(o("duplicate").accepted());
        let dup_prior = Outcome { ty: Some("loot".into()), ok: false, error: Some("duplicate".into()), prior: Some("forbidden".into()), ..Default::default() };
        assert!(done(&dup_prior), "duplicate with prior is final");
        assert!(!dup_prior.accepted(), "duplicate with prior is never counted as accepted");
        assert_eq!(dup_prior.line(), "loot forbidden");
        assert!(!o("refused").accepted());
        assert!(done(&Outcome { ok: true, ..Default::default() }));
    }

    #[test]
    fn new_result_fields_are_read_and_unknown_or_odd_fields_ignored() {
        let body = r#"{"results":[
            {"type":"signup","ok":false,"error":"refused","reason":"level","extra":1},
            {"type":"loot","ok":true,"applied":2,"entries":[{"k":"fedcba9876543210","error":"superseded"},{"k":null,"error":"bad_entry"}]},
            {"type":"link","ok":false,"error":"taken"},
            {"type":"loot","ok":true,"applied":"two","entries":{"k":"x"}},
            {"type":"signup","ok":false,"error":"refused","reason":"Not A Code"},
            {"type":"signup","ok":false,"error":"refused","reason":null}
        ]}"#;
        let r = interpret_ingest(200, body).unwrap();
        assert_eq!(r.len(), 6);
        assert_eq!(r[0].reason.as_deref(), Some("level"));
        assert_eq!(r[1].applied, Some(2));
        assert_eq!(r[1].entries.as_ref().unwrap(), &vec![
            EntryError { k: Some("fedcba9876543210".into()), error: "superseded".into() },
            EntryError { k: None, error: "bad_entry".into() },
        ]);
        assert_eq!((r[3].applied, r[3].entries.is_none()), (None, true), "odd shapes read as absent");
        let lines: Vec<String> = r.iter().map(Outcome::line).collect();
        assert_eq!(lines, vec![
            "signup refused level",
            "loot accepted 2 (2 entries refused)",
            "link taken",
            "loot accepted",
            "signup refused",
            "signup refused",
        ]);
        let one = Outcome { ty: Some("loot".into()), ok: true, applied: Some(0), entries: Some(vec![EntryError { k: None, error: "bad_entry".into() }]), ..Default::default() };
        assert_eq!(one.line(), "loot accepted 0 (1 entry refused)");
        assert_eq!(Outcome { ty: Some("gbank".into()), ok: false, error: Some("bad_sig".into()), ..Default::default() }.line(), "gbank bad_sig");
        assert_eq!(Outcome { ty: None, ok: true, ..Default::default() }.line(), "? accepted");
        // Old answers (no new fields) still read.
        let old = interpret_ingest(200, r#"{"results":[{"type":"gbank","ok":true}]}"#).unwrap();
        assert_eq!(old[0], Outcome { ty: Some("gbank".into()), ok: true, ..Default::default() });
    }

    #[test]
    fn a_refused_or_forbidden_string_is_not_resent_and_a_transient_error_is() {
        let dir = tempfile::tempdir().unwrap();
        let sv = dir.path().join("WTF").join("Account").join("A").join("SavedVariables");
        fs::create_dir_all(&sv).unwrap();
        fs::write(sv.join("Example.lua"), "ExampleDB = { outbox = { [\"signup:2\"] = { s = \"!BF:signup:v2:Aa1\" }, [\"loot\"] = { s = \"!BF:loot:v1:Bb2\" }, [\"gbank\"] = { s = \"!BF:gbank:v1:Cc3\" } } }\n").unwrap();
        // A second account relays the same signup string: sent once.
        let sv2 = dir.path().join("WTF").join("Account").join("B").join("SavedVariables");
        fs::create_dir_all(&sv2).unwrap();
        fs::write(sv2.join("Example.lua"), "ExampleDB = { relay = { { s = \"!BF:signup:v2:Aa1\" } } }\n").unwrap();
        let files = saved_variables(dir.path(), "Example");
        let state = dir.path().join("state.json");
        let (site, seen) = serve(vec![
            (200, r#"{"results":[{"type":"signup","ok":false,"error":"refused","reason":"level"},{"type":"loot","ok":false,"error":"forbidden"},{"type":"gbank","ok":false,"error":"bad_sig"}]}"#),
            (200, r#"{"results":[{"type":"gbank","ok":false,"error":"duplicate","prior":"bad_envelope"}]}"#),
        ]);
        let r = run(&files, &site, "upl_test", &state).unwrap();
        assert_eq!((r.found, r.sent), (3, 3));
        assert_eq!(r.results.iter().map(|(_, o)| o.line()).collect::<Vec<_>>(), vec!["signup refused level", "loot forbidden", "gbank bad_sig"]);
        let again = run(&files, &site, "upl_test", &state).unwrap();
        assert_eq!(again.sent, 1, "only the non-final bad_sig string is sent again; forbidden is final");
        assert_eq!(again.results[0].0, "!BF:gbank:v1:Cc3");
        assert!(!again.results[0].1.accepted(), "duplicate with prior is refused, never accepted");
        assert_eq!(again.results[0].1.line(), "gbank bad_envelope");
        let reqs = seen.lock().unwrap().clone();
        assert_eq!(reqs.len(), 2);
        let body: serde_json::Value = serde_json::from_str(&reqs[0][reqs[0].find("\r\n\r\n").unwrap() + 4..]).unwrap();
        assert_eq!(body, serde_json::json!({ "strings": ["!BF:signup:v2:Aa1", "!BF:loot:v1:Bb2", "!BF:gbank:v1:Cc3"] }));
        let third = run(&files, &site, "upl_test", &state).unwrap();
        assert_eq!(third.sent, 0, "duplicate with prior is final too");
    }
    #[test]
    fn r1_a_skipped_ingest_result_is_done_silent_and_not_sent() {
        let body = r#"{"results":[{"type":"ranks","ok":true,"skipped":"not_officer"},{"type":"gbank","ok":true},{"type":"recipes","ok":false,"error":"bad_sig"}]}"#;
        let out = interpret_ingest(200, body).unwrap();
        assert_eq!(out[0].skipped.as_deref(), Some("not_officer"));
        assert!(done(&out[0]) && skipped(&out[0]), "skipped is done: never resent");
        // Old answers are unchanged: no `skipped` means accepted or refused as before.
        assert!(done(&out[1]) && !skipped(&out[1]) && out[1].skipped.is_none());
        assert!(!done(&out[2]) && !skipped(&out[2]));
        assert_eq!(outcome_log(&out[0]), "ranks skipped (not_officer)");
        assert_eq!(outcome_log(&out[1]), "gbank ok");
        assert!(!out[0].accepted() && out[1].accepted(), "a skipped string is not counted as sent");
        // Only short [a-z_] codes are kept; anything else is still a skip, with neutral text.
        let odd = interpret_ingest(200, r#"{"results":[{"type":"ranks","ok":true,"skipped":"upl_secret Not Officer"}]}"#).unwrap();
        assert_eq!(odd[0].skipped.as_deref(), Some("other"));
        let null = interpret_ingest(200, r#"{"results":[{"type":"ranks","ok":true,"skipped":null}]}"#).unwrap();
        assert!(null[0].skipped.is_none());
        // Serializing an old-shape result adds no field.
        assert_eq!(serde_json::to_value(&out[1]).unwrap(), serde_json::json!({ "type": "gbank", "ok": true, "error": null }));
    }
    #[test]
    fn r1_a_pass_of_only_skipped_results_requested_nothing() {
        let skip = Outcome { ty: Some("ranks".into()), ok: true, skipped: Some("not_officer".into()), ..Default::default() };
        let only = Report { found: 1, sent: 1, results: vec![("a".into(), skip.clone())], ranks: None, ranks_count: None };
        assert!(!only.requested());
        let ok = Outcome { ty: Some("gbank".into()), ok: true, ..Default::default() };
        let mixed = Report { found: 2, sent: 2, results: vec![("a".into(), skip), ("b".into(), ok)], ranks: None, ranks_count: None };
        assert!(mixed.requested());
        let ranks = Report { found: 0, sent: 0, results: vec![], ranks: Some(RanksOutcome::Skipped("not_officer".into())), ranks_count: None };
        assert!(!ranks.requested());
    }
    #[test]
    fn bad_token_401_drops_the_saved_token() {
        let err = interpret_ingest(401, r#"{"error":"bad_token"}"#).unwrap_err();
        assert!(drops_saved_token(&err));
        assert!(!err.to_string().contains("upl_"));
    }

    #[test]
    fn other_401_does_not_pretend_the_token_is_dead() {
        let err = interpret_ingest(401, r#"{"error":"nope","token":"upl_secret"}"#).unwrap_err();
        assert!(!drops_saved_token(&err));
        assert!(!err.to_string().contains("upl_secret"));
        assert!(err.to_string().contains("upl_…"));
    }

    #[test]
    fn http_200_keeps_a_bank_refusal_on_that_string() {
        let body = r#"{"results":[{"type":"gbank","ok":false,"error":"site_refused"},{"type":"recipes","ok":true}]}"#;
        let out = interpret_ingest(200, body).unwrap();
        assert_eq!(out.len(), 2);
        assert!(!done(&out[0]));
        assert_eq!(out[0].error.as_deref(), Some("site_refused"));
        assert!(done(&out[1]));
        assert_eq!(out[1].ty.as_deref(), Some("recipes"));
    }

    #[test]
    fn http_403_is_not_rewritten_as_an_officer_batch() {
        let err = interpret_ingest(403, r#"{"error":"forbidden","token":"upl_secret"}"#).unwrap_err();
        assert!(!drops_saved_token(&err));
        let text = err.to_string();
        assert!(!text.contains("Officer"));
        assert!(!text.contains("Webmaster"));
        assert!(!text.contains("upl_secret"));
        assert!(text.contains("403"));
    }
    #[test]
    fn http_errors_do_not_keep_an_uploader_token() {
        let shown = redact_uploader_token(r#"{"error":"bad","token":"upl_supersecretvalue"}"#);
        assert!(!shown.contains("supersecret"));
        assert!(shown.contains("upl_…"));
    }
    /// Answers each request with the next (status, body) and records request lines and bodies.
    pub(crate) fn serve(answers: Vec<(u16, &'static str)>) -> (String, std::sync::Arc<std::sync::Mutex<Vec<String>>>) {
        use std::io::{Read, Write};
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let site = format!("http://{}", l.local_addr().unwrap());
        let seen = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        let log = seen.clone();
        std::thread::spawn(move || {
            for (code, body) in answers {
                let Ok((mut c, _)) = l.accept() else { return };
                let mut buf = Vec::new();
                let mut chunk = [0u8; 4096];
                loop {
                    let n = c.read(&mut chunk).unwrap_or(0);
                    if n == 0 { break }
                    buf.extend_from_slice(&chunk[..n]);
                    let text = String::from_utf8_lossy(&buf).to_string();
                    if let Some(h) = text.find("\r\n\r\n") {
                        let len = text[..h].lines().find_map(|l| l.to_ascii_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap_or(0))).unwrap_or(0);
                        if buf.len() >= h + 4 + len { break }
                    }
                }
                log.lock().unwrap().push(String::from_utf8_lossy(&buf).to_string());
                let _ = write!(c, "HTTP/1.1 {code} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
            }
        });
        (site, seen)
    }

    fn two_account_shape(dir: &Path, t1: i64, t2: i64) -> Vec<PathBuf> {
        for (acct, t) in [("300769113#1", t1), ("300769113#2", t2)] {
            let sv = dir.join("WTF").join("Account").join(acct).join("SavedVariables");
            fs::create_dir_all(&sv).unwrap();
            fs::write(sv.join("Example.lua"), crate::ranks::tests::fixture(t)).unwrap();
        }
        saved_variables(dir, "Example")
    }

    #[test]
    fn empty_chars_and_outbox_still_send_rank_names_once() {
        let dir = tempfile::tempdir().unwrap();
        let files = two_account_shape(dir.path(), 1794100000, 1794100500);
        let state = dir.path().join("state.json");
        let (site, seen) = serve(vec![(200, r#"{"stored":"stored"}"#)]);
        let src = || Some(RanksSource { addon: "Example", guild: "Example" });
        let r = run_all(&files, &site, "upl_test", &state, src()).unwrap();
        assert_eq!((r.found, r.sent), (0, 0));
        assert_eq!(r.ranks, Some(RanksOutcome::Stored("stored".into())));
        assert!(r.requested());
        {
            let req = seen.lock().unwrap()[0].clone();
            assert!(req.starts_with("POST /api/uploader/ranks "));
            assert!(req.contains("Authorization: Bearer upl_test") || req.contains("authorization: Bearer upl_test"));
            let body: serde_json::Value = serde_json::from_str(&req[req.find("\r\n\r\n").unwrap() + 4..]).unwrap();
            assert_eq!(body, serde_json::json!({ "guild": "Example", "t": 1794100500, "ranks": ["Guild Master", "Officer", "Veteran", "Member", "Initiate"] }));
        }
        // Unchanged block: no request at all, so nothing to report as sent.
        let again = run_all(&files, &site, "upl_test", &state, src()).unwrap();
        assert!(again.ranks.is_none());
        assert!(!again.requested());
        assert_eq!(seen.lock().unwrap().len(), 1);
    }

    #[test]
    fn officer_refusal_is_final_for_that_block_and_a_new_capture_retries() {
        let dir = tempfile::tempdir().unwrap();
        let state = dir.path().join("state.json");
        let files = two_account_shape(dir.path(), 10, 20);
        let (site, seen) = serve(vec![(403, r#"{"error":"forbidden"}"#), (404, "{}"), (200, r#"{"stored":"unchanged"}"#)]);
        let src = || Some(RanksSource { addon: "Example", guild: "Example" });
        let r = run_all(&files, &site, "upl_test", &state, src()).unwrap();
        assert_eq!(r.ranks.unwrap().line(), format!("ranks {}", ranks::NEEDS_OFFICER));
        assert!(run_all(&files, &site, "upl_test", &state, src()).unwrap().ranks.is_none());
        // /reload writes a newer t: try again. 404 is not final, so the next pass retries it.
        let files = two_account_shape(dir.path(), 10, 30);
        assert!(!run_all(&files, &site, "upl_test", &state, src()).unwrap().ranks.unwrap().is_final());
        assert!(run_all(&files, &site, "upl_test", &state, src()).unwrap().ranks.unwrap().is_final());
        assert_eq!(seen.lock().unwrap().len(), 3);
    }

    #[test]
    fn r2_a_skipped_ranks_answer_is_final_silent_and_not_counted() {
        let dir = tempfile::tempdir().unwrap();
        let files = two_account_shape(dir.path(), 1794100000, 1794100500);
        let state = dir.path().join("state.json");
        let (site, seen) = serve(vec![(200, r#"{"stored":false,"skipped":"not_officer"}"#)]);
        let src = || Some(RanksSource { addon: "Example", guild: "Example" });
        let r = run_all(&files, &site, "upl_test", &state, src()).unwrap();
        assert_eq!(r.ranks, Some(RanksOutcome::Skipped("not_officer".into())));
        assert_eq!(r.ranks_count, None);
        assert!(!r.requested(), "a skipped block is not an upload");
        // Final for this block: the next pass sends nothing.
        assert!(run_all(&files, &site, "upl_test", &state, src()).unwrap().ranks.is_none());
        assert_eq!(seen.lock().unwrap().len(), 1);
    }

    #[test]
    fn rank_names_with_a_dead_token_stop_the_pass() {
        let dir = tempfile::tempdir().unwrap();
        let files = two_account_shape(dir.path(), 1, 2);
        let (site, _) = serve(vec![(401, r#"{"error":"bad_token"}"#)]);
        let err = run_all(&files, &site, "upl_x", &dir.path().join("s.json"), Some(RanksSource { addon: "Example", guild: "" })).unwrap_err();
        assert!(drops_saved_token(&err));
    }

    #[test]
    fn plain_run_never_sends_rank_names() {
        let dir = tempfile::tempdir().unwrap();
        let files = two_account_shape(dir.path(), 1, 2);
        let r = run(&files, "http://127.0.0.1:9", "upl_x", &dir.path().join("s.json")).unwrap();
        assert!(!r.requested());
    }

    #[test]
    fn old_state_files_still_load() {
        let p = std::env::temp_dir().join(format!("gu-old-state-{}.json", std::process::id()));
        fs::write(&p, r#"{"sent":["a"]}"#).unwrap();
        let s = State::load(&p);
        assert!(s.sent.contains("a") && s.ranks_last.is_none());
        let _ = fs::remove_file(p);
    }

    #[test]
    fn state_roundtrip() {
        let p = std::env::temp_dir().join(format!("gu-state-{}.json", std::process::id()));
        let mut s = State::default(); s.sent.insert("a".into()); s.save(&p).unwrap();
        assert!(State::load(&p).sent.contains("a")); let _ = fs::remove_file(p);
    }

    #[test]
    fn a11_reads_invalid_utf8_saved_variables_lossily() {
        let dir = tempfile::tempdir().unwrap();
        let sv = dir.path().join("WTF").join("Account").join("A").join("SavedVariables");
        fs::create_dir_all(&sv).unwrap();
        let mut bytes = b"ExampleDB = { note = \"".to_vec();
        bytes.extend_from_slice(&[0xff, 0xfe]);
        bytes.extend_from_slice(b"\", s = \"!BF:loot:v2:Ab9\" }\n");
        let file = sv.join("Example.lua");
        fs::write(&file, &bytes).unwrap();
        let (site, _) = serve(vec![(200, r#"{"results":[{"type":"loot","ok":true,"applied":1}]}"#)]);
        let r = run(&[file], &site, "upl_test", &dir.path().join("state.json")).unwrap();
        assert_eq!((r.found, r.sent), (1, 1));
    }

    #[test]
    fn a13_chunk_batches_respects_byte_limit_and_bisects_on_413() {
        let big_a = format!("!BF:loot:v2:{}", "a".repeat(100));
        let big_b = format!("!BF:loot:v2:{}", "b".repeat(100));
        let batches = chunk_batches(&[big_a.clone(), big_b.clone()], 20, 150);
        assert_eq!(batches.len(), 2);
        // 413 on a 2-string batch bisects into two 1-string requests and persists both.
        let dir = tempfile::tempdir().unwrap();
        let sv = dir.path().join("Example.lua");
        fs::write(&sv, "a = \"!BF:loot:v2:Aa1\" b = \"!BF:loot:v2:Bb2\"\n").unwrap();
        let state = dir.path().join("state.json");
        let (site, seen) = serve(vec![
            (413, r#"{"error":"too_large"}"#),
            (200, r#"{"results":[{"type":"loot","ok":true,"applied":1}]}"#),
            (200, r#"{"results":[{"type":"loot","ok":true,"applied":1}]}"#),
        ]);
        let r = run(&[sv], &site, "upl_test", &state).unwrap();
        assert_eq!(r.sent, 2);
        assert_eq!(seen.lock().unwrap().len(), 3);
        assert_eq!(State::load(&state).sent.len(), 2);
    }

    #[test]
    fn c5_is_code_accepts_camel_case_signup_reasons_and_a14_entry_codes() {
        assert!(is_code("dpsType"));
        assert!(is_code("role"));
        assert!(!is_code("Not A Code"));
        let o = Outcome {
            ty: Some("signup".into()),
            ok: false,
            error: Some("refused".into()),
            reason: Some("dpsType".into()),
            ..Default::default()
        };
        assert_eq!(o.line(), "signup refused dpsType");
        let loot_ref = Outcome {
            ty: Some("loot".into()),
            ok: true,
            applied: Some(0),
            entries: Some(vec![
                EntryError { k: Some("1".into()), error: "no_priority".into() },
                EntryError { k: Some("2".into()), error: "unknown_winner".into() },
                EntryError { k: Some("3".into()), error: "no_priority".into() },
            ]),
            ..Default::default()
        };
        assert_eq!(loot_ref.entry_error_codes(), vec!["no_priority".to_string(), "unknown_winner".to_string()]);
        assert_eq!(outcome_log(&loot_ref), "loot ok (applied 0, refused: no_priority, unknown_winner)");
    }
}

#[cfg(test)]
mod golden;
