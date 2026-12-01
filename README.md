# Guild addon and uploader
A guild addon and optional uploader for WoW: Forever. Open source so anyone can review it. The source names no guild: a build gets its guild, site and names from the build config (repository variables, `uploader/app/site.url` and `uploader/app/src-tauri/tauri.conf.json`).

## What's here
- `addon/`: the in-game addon. Captures the guild bank (every tab you can view, with item icons and gold) when you open it, saves your profession recipes when you open a profession window, links your character to the site, signs you up for raids, records raid loot, and shares your zone with online guildmates (in game only; `<cmd> location off` to stop). `<cmd>` opens its window.
- `uploader/`: optional uploader. It reads the addon's SavedVariables (never edits them) and posts the signed strings to the site: guild bank, recipes, rank names, raid sign-ups, loot lists and character links, its own and the ones guildmates relayed to it in game. It also fetches the site feed and writes it to the addon's data file `Interface/AddOns/<addon>/Feed.lua`, which the addon reads at login and `/reload`. It never opens, inspects or talks to the game process.
- Releases are built by GitHub Actions from tags (`addon-vX.Y.Z`, `uploader-vX.Y.Z`) with a SHA-256 file and a build provenance attestation. Builds are unsigned for now. Each addon release also uploads that same GitHub-built zip to CurseForge (project 1842680); CurseForge's own packager isn't used.

## Site data and the guild relay
- `Feed.lua` is written by the uploader, listed in the addon's `.toc` and never shipped in a release, so an addon update keeps it. Every section is signed by the site (Ed25519); the addon checks it with the site key from the build config (`ADDON_SITE_PUBKEY`, the raw public key the site shows on its addon settings) before using it. A build without the key uses no site data and refuses pasted site strings (`contract/SPEC.md` §3.7).
- Members without the uploader: a guildmate whose uploader runs announces it in game; the addon asks that guildmate (by whisper) for the guild-wide site data it lacks and checks every signature itself. Its own sign-ups and loot lists go to that guildmate, whose uploader posts them unchanged (they are signed, so nobody can change them). Personal data (your characters, officer notes) and link strings are never relayed. Fresh data still needs a `/reload` somewhere: the game writes SavedVariables and reads `Feed.lua` only then.

## Install the addon
1. Download the zip from Releases and check it: `sha256sum -c <zip>.sha256` and `gh attestation verify <zip> --repo <owner>/<repo>`.
2. Unzip into `World of Warcraft/<client>/Interface/AddOns/`. You should get one addon folder.
3. In game: copy the `<cmd> link <code>` command from the site's Link page into the chat box, then paste the string the addon shows into the site. With the short 8-character code an older site gives, also paste the string the site gives back with `<cmd> import`.
4. Open the guild bank or a profession window. Then `/reload` (or log out) so the game writes the file, and either run the uploader or copy with `<cmd> export` and paste on the site.

Commands: `<cmd>` (window), `<cmd> link <code>`, `<cmd> import`, `<cmd> export [gbank|recipes]`, `<cmd> ranks`, `<cmd> location on|off`, `<cmd> where`, `<cmd> version`.

`<cmd>` is either slash command the build registers: `/<ADDON_SLASH>` (the short one hints show) or `/<addon name in lower case>`. Both come from the build config (repository variables `ADDON_SLASH` and `ADDON_NAME`), like the addon's name. `ADDON_SITE_PUBKEY` (64 hex) is the site's Ed25519 public key for site strings and the feed. `ADDON_ICON` (a PNG path or https URL, e.g. the site's header logo) becomes the AddOns list icon (`Icon.tga`, 64x64, `## IconTexture`). `tests/package-check.sh` builds a zip with test values and checks what ships.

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
