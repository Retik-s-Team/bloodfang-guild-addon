//! When the app fetches the site feed (contract/SPEC.md 3.7) and what it does with the answer.
//! The fetch itself, the Feed.lua writer and the due rule are in `core::feed`; these helpers decide
//! the app's part and are kept pure so they can be tested without a window.
//!
//! - After every upload pass (the watcher's and the window's), on its own thread, so the feed never
//!   delays or fails the upload result.
//! - On a timer while signed in: the timer only asks "is it due?" each minute; the due rule fetches at
//!   most every 15 minutes unless an upload pass sent something.
//! - Only `401 bad_token` drops the saved token, as for ingest.

use guild_uploader_core as core;
use std::path::PathBuf;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use crate::config::Prefs;

/// How often the timer thread asks whether a fetch is due.
pub const TICK: Duration = Duration::from_secs(60);

/// Whether an upload pass should be followed by a feed fetch, and whether it sent anything
/// (`Some(sent_something)`). `None` when the token is dead or couldn't be read: nothing to fetch with.
pub fn after_upload(result: &Result<crate::upload_gate::SavedUpload, core::UploadError>) -> Option<bool> {
    match result {
        Ok(upload) => Some(upload.requested),
        Err(err) if core::drops_saved_token(err) => None,
        Err(core::UploadError::Local(_)) => None,
        Err(_) => Some(false),
    }
}

/// Where the feed goes: the game folder and the addon folder name, when both are set.
pub struct Target {
    pub game: PathBuf,
    pub addon: String,
    /// The kept feed, next to the upload state file.
    pub store: PathBuf,
}

pub fn target(prefs: &Prefs, state_path: &std::path::Path) -> Option<Target> {
    if prefs.game_folder.trim().is_empty() || prefs.addon_name.trim().is_empty() {
        return None;
    }
    Some(Target { game: PathBuf::from(&prefs.game_folder), addon: prefs.addon_name.clone(), store: core::feed::store_path(state_path) })
}

/// After a feed answer, drop the saved token only for `401 bad_token`, and only when the saved token
/// is still the one the feed used (a new sign-in meanwhile is kept).
pub fn drop_token_after_feed(result: &core::feed::FeedResult, used: &str, saved_now: Option<&str>) -> bool {
    result.drops_saved_token() && saved_now == Some(used)
}

pub fn unix_now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use guild_uploader_core::feed::FeedResult;

    fn upload(requested: bool) -> crate::upload_gate::SavedUpload {
        crate::upload_gate::SavedUpload { found: 1, sent: 1, lines: vec![], counts: vec![], at: "1".into(), status: "sent 1".into(), requested }
    }

    #[test]
    fn a_pass_that_sent_something_makes_the_feed_due_and_a_dead_token_skips_it() {
        assert_eq!(after_upload(&Ok(upload(true))), Some(true));
        assert_eq!(after_upload(&Ok(upload(false))), Some(false));
        assert_eq!(after_upload(&Err(core::UploadError::BadToken)), None);
        assert_eq!(after_upload(&Err(core::UploadError::Local("keychain".into()))), None);
        assert_eq!(after_upload(&Err(core::UploadError::Network("offline".into()))), Some(false));
        assert_eq!(after_upload(&Err(core::UploadError::RateLimited)), Some(false));
        assert_eq!(after_upload(&Err(core::UploadError::NoSavedVariables("Addon".into()))), Some(false), "the addon folder may exist before its first save");
        assert_eq!(after_upload(&Err(core::UploadError::Http(500, "x".into()))), Some(false));
    }

    #[test]
    fn only_a_bad_token_answer_drops_the_token_it_was_sent_with() {
        assert!(drop_token_after_feed(&FeedResult::BadToken, "upl_a", Some("upl_a")));
        assert!(!drop_token_after_feed(&FeedResult::BadToken, "upl_a", Some("upl_b")), "a new sign-in meanwhile is kept");
        assert!(!drop_token_after_feed(&FeedResult::BadToken, "upl_a", None));
        for r in [FeedResult::RateLimited, FeedResult::NotConfigured, FeedResult::Retry("offline".into()), FeedResult::Invalid("x".into()), FeedResult::WriteFailed("x".into()), FeedResult::NotDue] {
            assert!(!drop_token_after_feed(&r, "upl_a", Some("upl_a")), "{r:?}");
        }
    }

    #[test]
    fn target_needs_a_game_folder_and_an_addon_name() {
        let state = std::path::Path::new("/data/Example-upload-state.json");
        assert!(target(&Prefs::default(), state).is_none());
        let prefs = Prefs { game_folder: "/games/wow/_classic_era_".into(), addon_name: "Example".into(), ..Prefs::default() };
        let t = target(&prefs, state).unwrap();
        assert_eq!((t.game, t.addon.as_str(), t.store), (PathBuf::from("/games/wow/_classic_era_"), "Example", PathBuf::from("/data/Example-upload-state.feed.json")));
        let no_addon = Prefs { addon_name: " ".into(), ..prefs };
        assert!(target(&no_addon, state).is_none());
    }

    #[test]
    fn the_timer_ticks_well_inside_the_fetch_interval() {
        assert!(TICK.as_secs() * 10 <= core::feed::FEED_EVERY_SECS);
        assert!(unix_now() > 1_700_000_000);
    }
}
