# Guild addon and uploader
A guild addon and optional uploader for WoW: Forever. Open source so anyone can review it. The source names no guild: a build gets its guild, site and names from the build config (repository variables, `uploader/app/site.url` and `uploader/app/src-tauri/tauri.conf.json`).

## What's here
- `addon/`: the in-game addon. Captures the guild bank (every tab you can view, with item icons and gold) when you open it, saves your profession recipes when you open a profession window, links your character to the site, signs you up for raids, records raid loot, and shares your zone with online guildmates (in game only; `<cmd> location off` to stop). `<cmd>` opens its window.
- `uploader/`: optional uploader. It reads the addon's SavedVariables (never edits them) and posts the signed strings to the site: guild bank, recipes, rank names, raid sign-ups, loot lists and character links, its own and the ones guildmates relayed to it in game. It also fetches the site feed and writes it to the addon's data file `Interface/AddOns/<addon>/Feed.lua`, which the addon reads at login and `/reload`. It never opens, inspects or talks to the game process.
- Releases are built by GitHub Actions with a SHA-256 file and a build provenance attestation: the addon when a merge to `main` brings a new top version in `CHANGELOG.md` (the release creates the tag `addon-vX.Y.Z`), the uploader from `uploader-vX.Y.Z` tags. Builds are unsigned for now. Each addon release also uploads that same GitHub-built zip to CurseForge (project 1842680); CurseForge's own packager isn't used.

## Site data and the guild relay
- `Feed.lua` is written by the uploader, listed in the addon's `.toc` and never shipped in a release, so an addon update keeps it. Every section is signed by the site (Ed25519); the addon checks it with the site key from the build config (`ADDON_SITE_PUBKEY`, the raw public key the site shows on its addon settings) before using it. A build without the key uses no site data and refuses pasted site strings (`contract/SPEC.md` §3.7).
- Members without the uploader: a guildmate whose uploader runs announces it in game; the addon asks that guildmate (by whisper) for the guild-wide site data it lacks and checks every signature itself. Its own sign-ups and loot lists go to that guildmate, whose uploader posts them unchanged (they are signed, so nobody can change them). Personal data (your characters, officer notes) and link strings are never relayed. When no guildmate with the uploader is online, or one doesn't confirm, the strings stay in the outbox ("Waiting for uploader") and are tried again when one comes online (their announcement, the guild roster, the "has come online" line) and on a timer that backs off from 1 to 15 minutes; the guild is asked at most every 2 minutes and the Sync page's Log lists each try. Fresh data still needs a `/reload` somewhere: the game writes SavedVariables and reads `Feed.lua` only then.
- Saved data is account-wide (`## SavedVariables`, one file per WoW account, nothing per character). Characters are keyed by GUID; outbox entries, relayed strings, characters and loot recordings also carry the character's GUID and a random id of the WoW account (`account`, made once), so files from several WoW accounts merge without doubt. The uploader reads every `WTF/Account/*/SavedVariables/<addon>.lua` and sends each string once.

## Install the addon
1. Download the zip from Releases and check it: `sha256sum -c <zip>.sha256` and `gh attestation verify <zip> --repo <owner>/<repo>`.
2. Unzip into `World of Warcraft/<client>/Interface/AddOns/`. You should get one addon folder.
3. In game: copy the `<cmd> link <code>` command from the site's Link page into the chat box, then paste the string the addon shows into the site. With the short 8-character code an older site gives, also paste the string the site gives back with `<cmd> import`.
4. Open the guild bank or a profession window. Then `/reload` (or log out) so the game writes the file, and either run the uploader or copy with `<cmd> export` and paste on the site.

Commands: `<cmd>` (window), `<cmd> link <code>`, `<cmd> import`, `<cmd> export [gbank|recipes]`, `<cmd> ranks`, `<cmd> location on|off`, `<cmd> where`, `<cmd> version`.

`<cmd>` is either slash command the build registers: `/<ADDON_SLASH>` (the short one hints show) or `/<addon name in lower case>`. Both come from the build config (repository variables `ADDON_SLASH` and `ADDON_NAME`), like the addon's name. `ADDON_SITE_PUBKEY` (64 hex) is the site's Ed25519 public key for site strings and the feed. `ADDON_ICON` (a PNG path or https URL, e.g. the site's header logo) becomes the AddOns list icon (`Icon.tga`, 64x64, `## IconTexture`). `ADDON_SITE_URL` (the site's https address, no trailing slash; the release workflow passes the repo variable, like `ADDON_ICON`) lets the window show site pages such as `<site>/settings/link` and a first-run "Get the uploader" button; unset, the build takes the origin of an https `ADDON_ICON`, and with neither the window hides that button and shows the page's path only. `tests/package-check.sh` builds a zip with test values and checks what ships.

## Uploader (command line)
Make a token on the site (Settings → Uploader tokens; guild bank uploads need an officer role). Then:
```
UPLOADER_SITE=https://<site> UPLOADER_TOKEN=<token> UPLOADER_ADDON=<addon folder name> guild-uploader "<path>/World of Warcraft/<client>"
```
It remembers what it already sent next to `WTF/`. The token is read from the environment only.

## Rebuild and compare
- Addon: `ADDON_NAME=<folder> scripts/build-addon.sh X.Y.Z` at the tag gives a byte-identical zip (timestamps come from the commit).
- Uploader: `cd uploader && cargo build --locked --release` with Rust 1.85.1.
- Tests: `python3 -m venv v && v/bin/pip install lupa && v/bin/python tests/run.py` (runs the addon under Lua 5.1 and LuaJIT), and `cargo test` in `uploader/`.
