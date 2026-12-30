# Addon changelog

The release version is the top heading below, `## X.Y.Z (Mon D, YYYY)`; nothing in the source carries it. Merging a PR
publishes that version once (GitHub release, tag `addon-vX.Y.Z` and CurseForge; see `.github/workflows/addon-publish.yml`),
so a PR that changes the addon adds a new dated section at the top. CI fails it otherwise.

## 0.3.12 (Dec 29, 2026)

- New: Wishlist award confirmation popup. When a wishlist item is awarded (from a single-player rank or a wishlist rank roll-off), the item is no longer given immediately: the winner gets a popup to choose **Want it** or **Pass** with no time limit, while the master looter sees who is waiting and can **Confirm for them** or **Pass for them** in both the boss master-loot popup and `Loot in your bags` (`<cmd> loot`). Passing posts one short raid-chat line and advances to the next-highest roller at that rank, then the next wishlist rank (starting a roll-off when multiple raiders share the next rank), and falls back to MS / OS, bank, and disenchant once the last wishlist candidate passes. Confirmation is skipped and the item is awarded directly only when no addon message has been seen from that player this raid; MS / OS rolls, council awards, bank, and disenchant are unchanged (not verified in game).
- New: Raid roster **Invite all** now automatically sets the loot method to Master Loot (with the leader as master looter) and the loot threshold to Rare once the party finishes converting to a raid. Applies once per conversion initiated by the group leader and never overwrites later manual loot-method or threshold changes (not verified in game).
- New: Boss items looted or traded to the raid leader before switching to Master Loot in a scheduled guild raid are tracked in the in-bag loot queue and surfaced on Loot > This raid and in `Loot in your bags` once Master Loot is enabled, so the master looter can add them into the normal wishlist, MS / OS roll, auto-trade, and upload flow while excluding expired BoP items, unrelated bag items, and already-recorded awards (not verified in game).
- Fix: Switching from Group Loot to Master Loot after zoning into a raid now initializes or resumes tonight's raid session immediately, requests missing guild feed sections (such as `wishlists`) over the guild relay when no local uploader is running, and refreshes open loot popups once wishlists or the guild roster load. When in an active raid session without `wishlists` loaded, a visible `No wishlist data. /reload to load it` warning is shown in the loot session UI (Loot > This raid, boss master-loot popup, and `Loot in your bags`) and on the Sync page, hiding automatically once wishlists are loaded or outside a raid session (not verified in game).
- Change: Single-player wishlist award announcements in raid and party chat are shortened to `<item> goes to <winner> (rank N).` (not verified in game).
- Fix: Addon versions audit now checks `C_ChatInfo.SendAddonMessage` return codes, falls back to guild `VREQ` when raid/party sends are throttled or locked down, retries automatically after leaving combat, and displays cached guild versions with a stale indicator when a live check cannot complete (not verified in game).

## 0.3.11 (Dec 27, 2026)

- Fix: the All raids table gives the RAID column more space so long raid names no longer overlap neighboring columns. Labels that still do not fit show the instance name on the first line and the raid name on a second line, with an ellipsis and a hover tooltip if needed (not verified in game).

## 0.3.10 (Dec 24, 2026)

- New: officers can edit who an item went to in Loot > History. Each Site loot history row gets a gold "Edit" button that opens a side panel listing only people from that raid, plus Guild bank and Disenchant, with a required reason (3 to 200 characters). Saved edits show on the row with a note icon for the reason and stay "pending upload" until the site accepts them; an edit the site refuses shows "Edit refused" instead of silently reverting. Members still see History read-only (not verified in game).
- Change: the This raid edit panel no longer has the "Override…" button. The officer changes Destination directly, and the note is the reason: when the destination changes, the note label reads "Note · required: why it changes" and Save only stays off until the note says why (a note already there counts). Saving records the change with the note as the reason, the same way an override was recorded and uploaded (not verified in game).
- Change: This raid rows use a gold "Edit" button instead of the pen icon, and the word "override" is gone from the Loot tabs: Review & send shows "changed, with a reason", "CHANGES" and "No changes.", and This raid rows show "Changed · was X" (not verified in game).
- Change: when you are out of a raid and the last saved raid is fully uploaded, This raid, Review & send and the Home "Loot tracker" card no longer show that old raid. A raid that is not uploaded yet, or that has edits or removals made after upload, still shows until it is sent. Saved raids stay in History > Saved on this PC (not verified in game).
- Fix: UI polish in the Loot window. The History edit Reason box keeps a fixed height with all four borders, so Save and Cancel sit right below it instead of after a large blank gap; the two helper texts under the Reason box are removed. The gold Edit buttons on History and This raid have more padding and room from the right edge, the History header text no longer touches the edge, the Review & send stat cards and "Needs a decision" headers line up, and the This raid "older rows" footer line is no longer cut off (not verified in game).

## 0.3.9 (Dec 23, 2026)

- Fix: loot recording, the master looter popup, and the raid icon now work in The Barrow Deeps whether the site lists the instance as "The Barrow Deeps" or "Barrow Deeps" (not verified in game).

## 0.3.8 (Dec 22, 2026)

- New: Addon versions audit. A new "Addon versions" tab in Raids & Signups lists each player in the current raid or party with their class icon, addon version, and status (`Up to date`, `Out of date`, `No response`, `Checking...`), shows "Newest version seen in the guild", counts, and a "Check again" button. The slash command `<cmd> audit` prints the same list in chat, and `<cmd> help` lists it (not verified in game).
- New: hovering an item shows the game item tooltip across the master-loot corpse popup rows (active, undecided, decided, and the decided-loot Change view), the Loot in your bags dialog rows, the roll prompt (expanded and minimized), loot toasts, and the Loot tab (This raid, Review & send, History, Edit and Override side panels) (not verified in game).
- New: a Change button on decided master-loot items that are still on the corpse and not given yet opens a Change view where the master looter can pick another player, Bank, or Disenchant, with the rolls heard listed. A note (3 to 140 characters) is required when the destination changes; saving records the new choice as the decision rather than an override, and nothing is given until Give is pressed (not verified in game).
- Change: master-loot roll prompt countdown is halved to half of the client's group-loot roll time, or 30 s when unknown, rounded half up and never below 5 s (not verified in game).
- Change: loot rolls skip players who cannot use the item (wishlist rank rolls, including single-raider auto-awards, and MS / OS rounds) based on the item's `Classes:` line and armor/shield proficiency; fails open when usability or class is unknown, omits excluded players from "Left out", and keeps everyone if filtering would leave nobody (not verified in game).
- Change: loot toasts are on by default for everyone (previously on only for the master looter, raid leader, and officers unless changed in Settings); Settings can still turn them off (not verified in game).
- Fix: Master Looter now announces single-player wishlist awards with no roll in raid/party chat (`<item> goes to <winner> (rank <N>, only one listed, no roll).`) for both initial rank awards and later ranks after earlier ranks pass, and announces once when an open roll prompt is closed early by a decision with a winner and recorded reason without double-announcing normal roll finishes (not verified in game).
- Fix: Assign Loot (`MasterLooterFrame`) backdrop is drawn on a mouse-transparent child frame so UI skins that fade or hide frame textures no longer leave the dialog see-through (not verified in game).

## 0.3.7 (Dec 15, 2026)

- Change: Loot > Review & send now removes the redundant Back button, persists the "Ready to send." / "Uploaded." banner across tab switches based on actual unsent changes (`loot.readyState`), switches the primary footer action from "Mark ready to send" to "Sync now (reloads UI)" once the list is ready, and shows "Mark ready to send" only when items or edits still need to be marked ready (not verified in game).
- Fix: Master Looter in-bag loot dialog now auto-opens after closing a mob loot window only when `Loot to me` or `Loot all to me` was clicked, auto-closes once the queue becomes empty, and docks to the right of `TradeFrame` while trading (restoring its position on close); `TRADE_SHOW` auto-slotting resolves WoW Forever surname recipients via `UnitIsUnit`, GUID, Trade intent, or given-name fallback (with a short deferred retry if `TradeFrame` initializes after `TRADE_SHOW`); traded or removed items are detected automatically via `TRADE_PLAYER_ITEM_CHANGED` and bag reconciliation (removing the manual "Mark traded" button); and the Roll for loot prompt is draggable and uses `FULLSCREEN_DIALOG` strata above `Loot in your bags` so the two windows never interleave (not verified in game).
- Fix: Master Looter MS / OS roll rounds now resolve immediately once all online raiders have rolled or passed (deduplicating the master looter when `UnitName` and `GetRaidRosterInfo` differ in surname and excluding offline members), add an Award / Give button on rolled MS / OS rows so the master looter can award without waiting for the roll timer, close open prompts automatically whenever an item is decided or removed, resolve item binding via item link fallback and `GET_ITEM_INFO_RECEIVED` (with a BoP tooltip on the disabled Bank button), and disable "Start MS / OS roll" with a clear reason (instead of silently doing nothing) when another item's roll is still open, including for non-wishlist recipes and patterns (not verified in game).
- Fix: Master Looter MS / OS roll timer expiry on in-bag items now accepts non-secret `/roll` and `pass` lines even when other raid members' unit names are secret/unreadable (preventing non-ML top rolls from being dropped and self-awarding the item to the ML), runs overdue prompt expiry outside UI canvas redraws so Ready to trade renders cleanly without re-entrant corruption, clears stale winner GUIDs on `loot.edit` reassignment, and resolves self-recipient checks cleanly without false positives (not verified in game).
- Fix: Master Looter in-bag loot queue now preserves full character names with spaces (stripping `-Realm` only) across candidate lookup, self-recipient checks, recipient grouping, raid unit lookup and Trade auto-slotting; survives `LOOT_CLOSED`-before-`LOOT_SLOT_CLEARED`, secret `CHAT_MSG_LOOT`, `LOOT_ITEM_PUSHED_SELF`, Blizzard MasterLooterFrame self-loot and corpse-popup winner races; automatically opens `<cmd> loot` when the corpse loot closes with unresolved (Decide) or ready-to-trade items; and switches directly to (or opens) Ready to trade as soon as Decide hits 0 so the Trade button is immediately visible (not verified in game).
- New: Master Looter loot-to-self, in-bag decision queue and post-decision auto-trade flow: the corpse popup adds "Loot all to me" and per-item "Loot to me" buttons that move items into a persisted bag queue without recording the master looter as winner; a reopenable two-tab dialog (`<cmd> loot` or the new Loot > This raid top banner) lets the master looter decide held items (with a 2-hour BoP trade timer badge on BoP items only), groups decided items by recipient under Ready to trade with range checks and `InitiateTrade`, and auto-slots up to 6 items (including duplicate copies) into WoW's Trade window on `TRADE_SHOW` without auto-accepting, clearing them on trade completion and preserving them on cancel (not verified in game).
- Fix: Loot > This raid table columns are rebalanced so normal decisions (such as "Rank 2 roll · 81" and "Rank 10 roll · 100") stay on one line without wrapping and character names in Destination no longer truncate early, without starving Item (not verified in game).
- Fix: Raid roster rows (group slots, SIGNUPS/BENCH pool and Signups tab) now use the same role and melee/ranged resolution as the roster counts, so healers (including spec-only entries) show the healer icon and ranged DPS (Priests, Mages, Warlocks, Hunters and ranged hybrids) show the ranged icon instead of the melee sword icon (not verified in game).
- Fix: `feed.load` now evicts stale cached guild feed sections (such as `wishlists`) when a newer `Feed.lua` snapshot omits them, while keeping sections from older snapshots and newer relayed sections intact, so Master Loot shows "No wishlist data" instead of an outdated wishlist snapshot (not verified in game).
- Change: Raid roster now drops the redundant "You" chip on your own row (the red border already marks it on group slots, SIGNUPS/BENCH and the Signups tab, and group/pool rows show your role icon again) and drops the redundant "Signed up" chip in the SIGNUPS pool so character names get the reclaimed width without truncating (not verified in game).
- Fix: master looter detection in a raid now checks the raid looter index before the party index, so non-looter raid members on the WoW Forever client recognize the real master looter and receive roll prompts instead of dropping them (not verified in game).
- Fix: clicking Start MS / OS roll now always opens the roll prompt for the master looter too, even when raid roster unit names are unavailable or secret, and errors in one loot-change handler no longer hide the prompt (not verified in game).
- Fix: the Bank and Disenchant buttons on the master-loot popup now draw their icons, labels and target names on top of the button instead of behind it (not verified in game).
- Change: simplified the master-loot popup (removed the "Only you see this window", wishlist sync source, MS / OS rule, Bank / Disenchant help and footer explainer lines, keeping "Lists frozen until <local time>" only during a raid lock window) and placed the item binding text under the item name so it never overlaps the "Prompt open" badge (not verified in game).
- Master loot: any guild member in the raid with a wishlist is now eligible for wishlist priority, even if they are not on tonight's raid group roster (raiders outside the guild are skipped with "is not in the guild"; not verified in game).

- Fix: Reload on the Sync now dialog works on clients where reloading the UI is protected (not verified in game).
- Fix: the repair warning, Sync now and loot list delete confirmation use the addon's own dialog instead of the game's popups (not verified in game).
- Loot is now recorded only by the master looter, and only in a scheduled guild raid: the loot method is Master loot, you are the looter, you are in the raid instance, and the site has a raid night for that instance on now (from 1 hour before it starts to 4 hours after it ends) that the addon has synced. In any other group (a pug, a raid with another looter, an instance nothing is scheduled for) nothing is recorded or queued for upload, and Home and Loot say why. "X receives loot" chat lines no longer add rows or start a list; they only complete a row the master looter's loot window already made (not verified in game).
- Fix: greens (and anything below the group's loot threshold) no longer reach the list through chat lines, and a threshold the client can't give as a usable number falls back to Rare. The threshold is read from `C_PartyInfo.GetLootThreshold`, then `GetLootThreshold`.
- Fix: items below the group's current master loot threshold are now refused on manual "Add an item" too (reading quality from shift-clicked link colours and `GetItemInfo` without assuming Epic for uncached IDs), and any rows already recorded below the current threshold are hidden from Loot, Home, History, review counts, the master-loot popup and uploads so they never block sending (not verified in game).
- New: Loot > History lists the loot lists saved on this PC, each with a Delete button (asks first). Delete removes the list and its pending upload.
- Change: the repair warning is now only a popup reading "Your gear is not fully repaired" (no chat line), and only in a scheduled guild raid you are signed up for (or on the roster of), not in any raid that is mostly guildmates.
- Fix: the repair warning now fires at most once per scheduled guild raid night (remembered per character by raid group, event id and raid night across /reload, zoning, deaths/releases, transient roster/guild states and re-entering the same raid group), checking durability at the initial join moment so dying mid-raid never triggers the popup (not verified in game).
- Test builds only: the loot gate applies to test raids too, so Ragefire Chasm and Lower Blackrock Spire are recorded only when the site has a raid night for that same instance on now.

- Fix: a boss kill no longer raises "attempt to index local ... (a secret string value)" when the target's name or GUID is a secret value on the WoW Forever client (the error stopped the kill from being counted and could stop the loot list from starting). Unit names, GUIDs, loot sources and chat text are now checked before use, and secret values are never saved (not verified in game).
- Fix: the Raid roster "Invite all" button now shows for anyone who is the raid leader or has raid assist in game, without requiring the local site officer feed section. Secret return values from `UnitIsGroupLeader` / `UnitIsGroupAssistant` are handled safely with a `GetRaidRosterInfo` rank fallback (not verified in game).
- Wishlists relay & raid lock window: removes the `viewers` relay gate so the guild `wishlists` feed section is relayed to and accepted by every guild member (ignoring the deprecated `viewers` field while keeping signature and scope checks), and accepts the optional `window` field during pre-deadline raid lock windows (showing "Lists frozen until <local time>" in the master-loot popup when present; not verified in game).
- Test build: no longer listens to the combat log (the WoW Forever client forbids it, which showed an ADDON_ACTION_FORBIDDEN error at login). Test-raid bosses are detected from ENCOUNTER_END, BOSS_KILL, the loot source creature ID and the target.
- Master loot and loot tracking now work in a 5-man party as well as a raid (shared group helper for the roster, master looter and chat channel; not verified in game).
- The loot threshold is read from the group and Uncommon is honoured exactly: an Uncommon item is recorded at an Uncommon threshold and ignored at Rare.
- Test builds only (off by default; the flag is stamped by the build script with --test-raids, or toggled in game with /bfr testraid on): Ragefire Chasm is recorded as a test raid, and Lower Blackrock Spire is told apart from Upper Blackrock Spire (same instance map) by boss and subzone. Normal builds behave as 0.3.6.

## 0.3.6 (Dec 14, 2026)

- Loot tracker and master loot fixes (not verified in game):
  - Tracks loot at or above the group's loot threshold (`C_PartyInfo.GetLootThreshold` / `GetLootThreshold`, falling back to Rare when unreadable) instead of a fixed Epic minimum.
  - Uses modern `C_PartyInfo`, `C_ChatInfo`, and `C_Item` APIs with Classic global fallbacks for master loot detection, loot threshold, item info, and raid chat announcements.
  - Prevents duplicate rows after rolls lasting 60 seconds or more, preserves winnerless Bank / Disenchant rows when looted by hand, and reuses existing rows when loot window slot numbers shift on corpse reopen.
  - Starts recording automatically on the first eligible loot in a raid instance as well as on the first boss kill.
  - Matches overlapping guild raids by current raid instance and roster membership, records master looter / raid leader status during the raid so lists can still be sent after disbanding, and attributes trash drops as `"Trash"` (expiring the previous boss and identifying UBRS non-encounter bosses by creature ID).
  - Recognizes Classic Forever raids (`Hyjal Summit`, `Barrow Deeps`) so `/reload` and corpse runs keep the session active.
  - Updates the in-line wishlist rank list for items already awarded earlier in the same raid night before `/reload`.
  - Checks party members (`party1..4`) and compares names case-insensitively in `loot.member` and `loot.give` (stripping `-Realm` on cross-realm candidates).
  - Fixes changing a decided row to Bank or Disenchant via the Loot panel, shows the required override reason box on manual "Add an item" when skipping listed raiders, skips "not linked" warnings on winnerless Bank / Disenchant rows, and re-matches the raid before "Mark ready to send".
  - Evicts stale cached character-scoped feed sections (`officer`, `me`) when a newer `Feed.lua` omits them.
  - Shows loot notes from the guild `loot` feed to all members once a raid's wishlist phase is locked, gates relayed `wishlists` sections on `viewers` (owner decision Dec 14, 2026), strips `-Realm` and NFC-normalizes winner names before signing, and adds refusal messages for `role` and `dpsType` sign-up errors.

## 0.3.5 (Dec 14, 2026)

- Guild-raid repair warning: when you join a guild raid (a raid group where at least half the members are in your guild) and any equipped item is below 100% durability, a dismissible popup and a chat line remind you to repair (not verified in game). Fires once per raid join (survives a `/reload` while in the raid, and resets when you leave). Can be turned off in Settings > General ("Warn me to repair when I join a guild raid", on by default).

## 0.3.4 (Dec 10, 2026)

- Raid roster, Invite all: invites now go out one at a time, about 0.3 s apart, instead of all in the same moment. Testing on a Classic-era client showed that inviting everyone at once didn't work (not verified in game).
  - While it runs, the button reads "Stop · 7/12" and a click stops it. Clicking Invite all on another raid's roster stops the current run and starts that raid's. Chat shows a line at the start and a summary at the end.
  - Anyone who joins while the invites go out is skipped. On your own with more than 5 to invite, the first 4 go out, the party becomes a raid once someone joins, and the rest follow when the client reports the raid. A fight pauses the run and it carries on afterwards, with a chat line for each. If you stop being the leader or an assistant, the run stops.
  - A missing or failing invite call prints a chat line instead of failing silently. Names on your own realm are invited without the realm. "Already in your group" ignores the realm and upper or lower case.
  - Characters on other (connected) realms are now invited as Name-Realm. The realm comes from the character's GUID, else from the guild roster; a click asks for the guild roster when it is empty or a few minutes old. Chat shows each invite with the exact name sent ("Invite all: inviting Testwin-OtherRealm (3/12)"). The client's "No player named ... is currently playing" and "already in a group" replies are counted in the summary ("3 not found (wrong realm or offline)"), with a hint about the guild roster the first time a name isn't found. A name the client won't let addons read is skipped and counted (not verified in game).
- Raid roster: characters already in your party or raid get a green tint and a green bar at the left of their row, on the groups board and on the Signups tab. Names keep their class colour. A note under the board says how many are in your group. The marks update as people join or leave (not verified in game).
- Raid roster: your own row now has a thin red border all the way round, with a red "You" chip, instead of the gold tint. The name keeps its class colour and the row has no background colour, also when you're in a group. This applies to the groups board, the Signups or Bench list and the Signups tab (not verified in game).

## 0.3.3 (Dec 9, 2026)

- Raids & Signups: the "Past raids" tab is gone. It only said that past raids are on the site. The page has the Raids and My signups tabs (not verified in game).
- Raid roster: an "Invite all" button next to "Back to raids" (not verified in game). Only guild officers see it, and only when they are not in a group, lead the party or raid, or are a raid assistant. It follows group changes. It invites everyone signed up (open signups) or placed in a group (static roster) who isn't already in your group, skips the Bench, and prints one line such as "Invite all: invited 12, skipped 3 already in group, skipped 2 bench."
  - When more people are coming than a party holds, a party you lead becomes a raid first. If you're on your own, the first 4 are invited, the party becomes a raid when someone joins, and then the rest are invited. Nothing runs in combat. If the party can't become a raid, a chat line says how to do it.
- Characters is now a tab in Settings (Settings > Characters), with the character list and Link this character switched at the top right. The sidebar no longer has a Characters item, and the count of characters to link or relink shows on Settings. Links from Home and Raids & Signups, and `show chars`, open the new tab (not verified in game).

## 0.3.2

- Relay: a bulk feed transfer no longer throws when the compression library is already loaded by another addon (the relay looked only at its own table, not LibStub). If the library is missing entirely, the transfer is sent uncompressed and one warning is written to the sync log, instead of an error. Export strings also return nothing instead of throwing in that case (not verified in game).
- Chat and system lines the client has marked secret (during a raid encounter or other chat lockdown on WoW Forever) are skipped instead of throwing when the addon tries to read them. That includes /roll parse, loot award chat, "has come online", raid-chat "pass", and addon whispers. Rolls and loot chat still parse when the line is not secret. Not verified in game.
- "Link pending" now clears for a member without the uploader (not verified in game). The site's answer used to reach only the player's own uploader (the `me` section is never relayed), so a guildmate who linked a character on the site stayed on "Link pending" until they ran the uploader. The addon now also reads the guild site data that a guildmate's uploader relays: once it lists the character with a link time after the link string was made, the chip turns green with no `/reload` on the receiving PC.
  - Needs a site that sends the link time (`linkedAt`) for a character that was already linked before (a relink). Against an older site, a first link still clears, and a relink waits for the uploader's data, as before.
  - Someone has to be online whose own uploader fetched the link after it happened, and has logged in or `/reload`ed since: relays pass on what their addon had at login.

## 0.3.1 (Dec 4, 2026)
- Home and Sync layout (not verified in game):
  - The Sync "Site data" freshness chip keeps the same left inset as "Running" and "You're a relay", and 12 px of padding from the card's right edge. The wording is "Fresh · N min ago" so the chip fits inside the card.
  - The Home "Next raid" tile puts the signup count ("1 signed up") on its own line under the date and time.
  - The Home "Loot tracker" tile says "Not recording" on the first line and "Starts in a raid" on the second; a last-list count, when there is one, is on its own third line.
  - Home "Your characters" lists every linked character on the site account (including characters on another WoW account), in the same order as the Characters tab, marks the current one "playing now", and the header reads e.g. "3 linked characters".
- Loot > Review & send: the four stat boxes share the same 12 px inner padding, so "overridden, with a reason" no longer runs to the box edge (not verified in game).
- Raid cards: a seated or signed-up member with no role is flagged as "N without a role" on its own line under the role counts, instead of leaving every role count at 0 with no explanation. A class alone is not treated as a role (a Warrior is not guessed as melee or tank) (not verified in game).
- Raid icons: Hyjal Summit and Barrow Deeps have mappings, so they no longer fall back to the question-mark icon. The other instances on the site's raid list already had one (not verified in game).

## 0.3.0 (Dec 4, 2026)
- Raid roles are Tank, Healer and DPS, as on the site (not verified in game):
  - The sign-up dialog has a Role row under Spec: Tank, Healer and DPS buttons with their icons. The chosen one is
    crimson; the other two are normal bright buttons. A new sign-up starts with the spec's role (Shadow is DPS, Holy is
    Healer, Protection is Tank); editing a sign-up starts with that sign-up's role. Changing the spec changes the role too,
    until you pick a role yourself; picking another character starts over. Sign up and Save stay off until a character,
    a spec and a role are set. The role is for that raid only and is not remembered anywhere else.
  - The sign-up string carries the chosen role (`role`: TANK, HEALER or DPS) next to the spec. Sites that don't know the
    field ignore it and use the spec's role. A pending sign-up saved by an older addon (no role) still loads and sends.
  - The Sync page's outbox row shows the role after the spec (for example "Testchar · Shadow · DPS").
  - An old Melee or Ranged role from the site shows as DPS: in the sign-up dialog and as the DPS icon on roster rows and
    the Signups tab.
  - The golden feed sample now carries a DPS count; the addon shows that count (0 is 0, not melee + ranged).
  - A DPS sign-up also carries `dpsType` (`melee` or `ranged`) so the site can count melee vs ranged DPS. Druid and Shaman
    see a Melee or Ranged row under Role when DPS is picked, starting from the spec (Feral and Enhancement are melee,
    Balance and Elemental are ranged). Every other class is derived automatically. Hunters are always ranged (every
    spec, Survival included) and do not get the choice.
- Loot recording is only on inside a raid instance (not verified in game):
  - A session starts at the first boss kill when you are in a raid instance (`IsInInstance` type "raid", or a known raid
    map id). Being in a raid group in the open world does not start one. A continent or zone (Kalimdor, Eastern Kingdoms)
    is never a session and is never shown on the Home Loot tracker card or the Loot page.
  - The session pauses when you leave the instance and resumes if you re-enter the same raid the same night.
  - On load, a leftover list whose place is not a raid instance is closed (and dropped if it has no items); a real raid
    list goes idle until you are back in that instance.
  - When not recording, the Home card says "Not recording, starts in a raid" with no red chip, and still mentions the
    last list's item count if it has any, with no location. While recording it shows the raid instance name (from
    GetInstanceInfo, never GetRealZoneText).
- Relink dialog: no divider line under the last step (only the footer line sits below it).
- Fixes from the test7 feedback (not verified in game):
  - Every close X (main window, dialogs, Add an item) is drawn centred in its button. Hovering the X in the site's Link
    page dialog highlights the button only; it no longer dims the dialog's background or shows a "Close (Esc)" tip.
  - Link tab, linked: "Relink this character" is a normal button next to the other actions, with a readable wrapped
    tooltip. It opens the relink steps in a dialog over the linked view; Cancel, X or Esc come back to it. The Linked row
    shows the link date (the site's, else the date this PC made the link) and is hidden when none is known. A character
    the site lists stays on its linked view while a new string waits.
  - "Roster set by officers" is gone from raid cards, rows and the roster page.
  - Raid cards and the roster header show tank, healer, melee and ranged counts. The site's MELEE and RANGED are used when
    present; zeros or missing counts are derived from the roster (also for 0).
  - Loot: recording is automatic (first boss kill in a raid group, ends by itself after 12 hours), so there is no Start
    button; the status says so. "+ Add a row" is "Add an item". The count in each filter pill shares its word's line. The
    loot threshold is labelled and shown only in a group; an empty list says so.
  - Review & send: with no raid on the site for the night it says "No raid is scheduled on the site for tonight." (or that
    the raid list hasn't reached the addon) with what to do. A session without a raid looks again when it is opened.
    A page that fails to draw no longer takes the sidebar with it.
  - Sync: a section's time is the later of its own time and the uploader's last fetch for sections Feed.lua carried (a
    quiet section keeps an old own time). The status table has one chip column, one line saying what the age means and
    what to do. The Log's "Verified site data" shows names and times; version and source are behind "Show details".
- The main window stays one size on every page and tab (not verified in game): 940×640 (the user's scale still applies
  if they drag the corner). The Link tab's linked view, and any other page taller than the pane, scroll inside the
  window instead of growing it.
- Contrast and buttons (not verified in game):
  - Every enabled button looks enabled: ghost buttons (Roster in the All raids table, Edit, Back to raids, Keep site,
    Cancel, the window footer's Sync now, the close x) now have the default look, white text on a light edge; danger
    buttons (Withdraw, Remove) get a red edge. Only disabled buttons are dim (Sign up when you can't sign up, Sync now in
    combat).
  - Higher contrast across the window, same dark and gold look: brighter body, secondary and muted text (muted text now
    7:1 on the background, was 4.4:1), column headers, subtitles and unselected tabs, and more visible dividers, panel
    and input edges. Done in the colour table, so every page follows.
  - Characters: the Last upload column shows only a date and time in one style (for example Dec 3, 8:26 AM), or a dash, and is wider. It no longer says what was uploaded. Hovering a row (name, level, chip or
    last upload) shows the full last upload (type, date, time, state). A character on your other WoW account shows a
    dash, since the site data has no upload time for it; its tooltip says it is on another WoW account and its uploads
    come from there.
  - Characters: a correctly linked current character has no Relink button on its row. Relinking is a quiet "Relink this
    character..." action on the Link this character tab. Link... still shows on the row when the character isn't linked.
  - Raid cards and the roster counts line show tank, healer and dps. Dps is the feed's DPS count when present, otherwise melee + ranged. A static roster is not treated as having no roles.
  - Sync: the Site data tile shows one time: "Received 5:26 PM." when the uploader on this PC wrote the data, else
    "Updated 5:26 PM." (the newest site data). It no longer mixes the site's build time with another section's time.
- UI polish (not verified in game):
  - Buttons: a disabled button of any kind is dim (muted fill, grey edge and text), so a disabled crimson Sign up no
    longer looks clickable. A button that turns on as you type (a reason) takes its normal colours at once. Default
    buttons such as Roster have a light edge and white text, so they no longer look disabled.
  - Static raids (officers set the roster) have no Sign up anywhere: Home tile and list, Raids cards and table, and the
    roster's header. They show "Roster set by officers" in grey, or an "On roster" chip when one of your characters is
    placed. Bench and pending chips are unchanged. The crimson Sign up and the Raids badge go to open raids only.
  - Fonts: Friz Quadrata (the game's default) for headings, labels, body text, chips, button labels, and dates and times
    in rows. Arial Narrow only for dense numbers: levels, role counts, "31/40", ranks, rolls, tab and badge counts, step
    numbers, and code and address boxes. A few lines wrap or have a wider column to fit the wider font (page footer
    text, override hints, raider loot notes, the loot tracker's Decision column). The minimized roll prompt drops the
    roll kind when your answer doesn't fit beside it.
  - Raid cards: the subtitle stays on one line. When "Raid 1 · 40 players · Open signups" doesn't fit, it shortens
    (down to "40 · Static").
  - Sync: the Site data tile reads "Fresh · updated 10 min ago" (also Aging and Stale, any duration). The table rows
    keep the short chip beside their time column.
  - The Link page's "Main character is set on the site" tick is green like the others. The Past raids tab has its own
    subtitle ("Raids that have ended").
  - The sidebar's status block (dot and "Synced 7:31 PM", then "Uploader on this PC") is centred across and down the
    sidebar footer. A line too wide for the sidebar wraps, still centred.
  - Raid cards show the role counts the site feed gives. For a static roster the site counts officer-placed
    characters (no sign-up) as no role, so the counts read 0 with the right total. That needs a site change (no
    addon change).
- Window tabs have even padding (11 px) on both sides of the label; the underline and click area span it.
- The Characters page lists every character on your site account (not verified in game). Characters from another WoW account
  that shares this addon folder (the site feed's `me.chars`) now show after this account's ones as Linked (Linked · main
  for your main), with no Relink button, since linking needs that character logged in (their last-upload
  column now shows a dash; see above). Rows of this WoW account, their link secrets and the Home page are unchanged.
- Uploader app 0.1.6: the first release that fetches the site feed and writes `Feed.lua` into the addon folder (release tag `uploader-app-v0.1.6`).
- Minimap button (not verified in game): the addon's icon on the minimap's edge, with the client's round border.
  Left-click opens or closes the window, right-click opens Settings, drag moves it around the edge (square minimaps
  too). Its place is kept for the WoW account (`settings.minimap`, 215 degrees by default). Settings > General >
  Show minimap button hides or shows it at once; on by default. Without a minimap (another UI) there is no button.
- Release builds get the site's public key from the `ADDON_SITE_PUBKEY` repo variable, so they can check site data and
  pasted site strings (Q9). Without the variable set, a release still builds without the key, as before.
- Master loot by the guild's loot rules (`contract/SPEC.md` §3.8; not verified in game). Only the master looter, and only
  while the loot method is Master loot, sees the loot popup. It shows who is in line for each item from the site's locked
  wishlists: present raid members with wishlist priority, best rank first, and who is left out and why. One raider at the
  best rank gets the item without a roll. Tied raiders get a Roll / Pass prompt with a countdown; ties at the top roll
  again; Pass or no answer drops a raider and the next rank is prompted. MS / OS (/roll 100 beats every /roll 99) opens
  when nobody listed is left, or earlier with a required reason. Council items go to the council's choice of any raider
  present. Bank (bind on equip only) and Disenchant give to the Banker and Enchanter picked in Settings > Loot. A
  character without wishlist priority gets an ordinary item only as MS / OS. Outcome overrides need a reason (3-200
  characters), shown in the tracker, Review & send and the site's public loot record. So does recording MS / OS, Bank
  or Disenchant by hand before every listed raider present has passed, or a wishlist rank below the best one left.
- Raiders get the roll prompt (minimizable, not closable; it closes when the time is up) or a one-line note. Raiders
  without the addon are named in one raid-chat line per round and may type `pass`; the result is one line in raid chat.
  The roll window is the game's own Need/Greed roll time (60 s until the client reports one).
- Loot lists go to the site as `loot` v2 (the decision, its reason and the rank or roll). **The site must accept `loot` v2
  before this ships.** The uploader and relays take v1 and v2.
- Review & send lists only the items that still need a decision, each with its fixes, then every override with its reason.
- A window (`<cmd>` with no argument): Home, Characters, Raids & Signups, Loot, Sync and Settings, built from the approved
  mockups (flat dark, gold edges, crimson buttons, the client's own fonts). Drag the grip in its bottom-right corner to
  scale it (60% to 140%, kept for the whole WoW account).
- Raid sign-ups in game: sign up, edit or withdraw for a site raid with a character linked on this account, its spec
  (the active talent tree preselected; the raid role follows from the spec) and an optional note only officers see. Each one is a signed
  `signup` v2 string the uploader posts (`contract/SPEC.md` §3.5).
- Loot tracker: records who got what in a raid (loot window, "receives loot" chat lines, `/roll` results (/roll 100
  main spec, /roll 99 off spec), the boss from the encounter), lets the master looter, raid leader or an officer fix rows
  and send the night's list as one signed `loot` v1 string, and docks Roll / Give / Bank / DE buttons to the master
  looter's loot window. A one-line loot toast is on for senders and off by default for everyone else (§3.6).
- Site data in game: the uploader writes the site feed to `Feed.lua` in the addon folder; the addon checks every
  section's Ed25519 signature with the site key from the build config before using it, and keeps what it checked
  (§3.7). Guildmates without the uploader get the guild-wide sections from one who runs it, and hand their sign-ups and
  loot lists to that guildmate's uploader (the relay), over addon messages within the client's limits. Personal
  sections and notes are never relayed.
- Linking: the link string also goes to the outbox, so the uploader on this PC posts it; pasting on the site still works.
  The window has a paste-the-code flow.
- Site strings pasted with `<cmd> import` (`link-ok`, `signups`) are accepted only with the site's signature (plan A9).
  A build without the site key (`ADDON_SITE_PUBKEY`) refuses them and says so.
- Outbox states for sign-ups, loot lists and links: Pending, Relayed, Sent, Accepted, Refused (with the site's reason),
  Conflict (the site has a newer change: keep the site's or send yours again) and Expired.
- Owner review, round 3:
  - Settings: the roll convention and window scale rows are gone. Loot keeps /roll 100 = main spec and /roll 99 = off
    spec; the window scales by its resize grip, saved once for the WoW account (an old Settings scale carries over).
  - Sync: sign-ups and loot lists that find no guildmate with the uploader stay queued and are retried when one comes
    online and on a backing-off timer, one transfer at a time, marked Relayed only on that guildmate's answer. The
    Outbox says "Waiting for uploader" with when it retries; the Log tab lists every try.
  - Raid roster: no Read-only banner; your own character has a gold name, a gold tint and a You chip.
  - Sign-up: a close X, Cancel and Esc close the dialog; no role choice (the role comes from the spec; the sign-up string
    is unchanged).
  - Linking: the button says "Link character"; "Open link page" shows the site's `/settings/link` address to copy
    (build config `ADDON_SITE_URL`, else the origin of the icon URL; without either, the path alone). The linked page has
    no Done button.
  - Home: the first run has "Link this character" as its main button, beside what linking does, and an overview of linked
    characters, the next raid night and sync. The linked Home shows "This WoW account: N characters" and scrolls
    through up to 50 or more.
  - Saved data stays account-wide; outbox entries, relayed strings, characters and loot recordings name the character's
    GUID and the WoW account (a random id), so several accounts' files merge without doubt.
- Owner review, round 4:
  - The window and its dialogs have no bottom Close button. The X at the top and Esc still close them (a dialog first,
    then the window).
  - First-run Home shows a "Get the uploader" button when the build has a site address (`ADDON_SITE_URL`, else the
    origin of an https `ADDON_ICON`). It shows that address to copy. Without an address the button is hidden. The
    release workflow passes the `ADDON_SITE_URL` repo variable, like `ADDON_ICON`.
- Uploader: posts `signup` v2, `loot` v1 and `link` v2 strings (its own and relayed ones), reads the new result fields
  and treats the new final answers as handled, fetches the feed after each upload and every 15 minutes, writes
  `Feed.lua`, and keeps `Feed.lua` through addon updates. Its window says it writes that file.

## 0.2.4 (Nov 30, 2026)
- No changes to the addon itself since 0.2.3. This is the first release also published to CurseForge, uploaded by the
  release workflow's new curseforge job.

## 0.2.3 (Nov 21, 2026)
- Linking takes two steps instead of three (link v2, `contract/SPEC.md` §3.3). With the long 26-character code the site
  will show, `<cmd> link <code>` derives the character's signing secret from the code (HKDF-SHA256, bound to the
  character) and shows a `!BF:link:v2:` string signed with it. Pasting that on the site finishes the link; there is no
  string to import back. The string carries a lookup id for the code, never the code or the secret. The code may be
  typed in lower case or grouped with spaces or hyphens.
- The 8-character code and the `<cmd> import` step keep working unchanged, and characters already linked keep their
  secret. The site accepts link v2 in a later update; until then it gives 8-character codes only.
- Linking again with a new code replaces the character's secret at once. If that string is never pasted on the site,
  the character's uploads are refused until it is linked again; the addon says so when it relinks a linked character.

## 0.2.2 (Nov 20, 2026)
- Recipes save from the profession window on the WoW Forever client (interface 16001). That client has no
  `GetTradeSkill*` / `GetCraft*` globals, so opening a profession window raised an error and saved nothing. The
  recipe list is now read through `C_TradeSkillUI` (learned recipes only, retried while the list is still loading);
  Classic Era keeps the old path.
- Guild bank capture works on the WoW Forever client (interface 16001). That client announces the bank window with
  `PLAYER_INTERACTION_MANAGER_FRAME_SHOW` / `_HIDE` (the GuildBanker type) and never fires `GUILDBANKFRAME_OPENED`,
  so nothing was captured. Both kinds are handled now, one capture per visit.
- Events a client doesn't know are skipped instead of raising an error.
- Linking a character while the guild bank is open captures it straight away. `export` with nothing saved says why:
  the character isn't linked, or the bank is still being read, or it should be reopened.

## 0.2.1 (Nov 10, 2026)
- Slash commands come from the build config: the short command (`ADDON_SLASH`) and the addon name in lower case are both
  registered, generated into `Config.lua` at package time. `/bf` is no longer registered. Help text and every printed
  hint use the short command.
- AddOns list icon: the build converts the guild logo (`ADDON_ICON`, a PNG path or https URL) to a 64x64 TGA and sets
  `## IconTexture` in the TOC. No logo file is in the source.
- Rank names are read without opening the guild window: a few seconds after login or a /reload the addon requests
  the guild roster (`C_GuildInfo.GuildRoster` or `GuildRoster`) and reads the ranks again shortly after. The guild
  window capture stays.
- `tests/package-check.sh` (run in CI before the build) checks a built zip registers both commands and not `/bf`, and
  ships the icon with the right TOC line.

## 0.2.0 (Nov 9, 2026)
- Reads the guild's rank names in game (`GuildControlGetNumRanks` / `GuildControlGetRankName`, 1-based, Guild Master
  first) on `PLAYER_GUILD_UPDATE` and `GUILD_ROSTER_UPDATE`, and keeps them in SavedVariables as
  `guild = { name, ranks, t }` (`t` = server time when read). Calls are guarded, so a client without them captures nothing.
- Signed `gbank` and `recipes` exports carry that block in their envelope, so the existing uploader sends rank names with
  no change. A separate `!BF:ranks:v1:` string is kept in the outbox (`ranks`) for an uploader that knows that type.
- `/bf ranks` shows the names read.

## 0.1.1
- Last published release.

# Uploader app changelog

The version the app reports comes from `uploader/app/src-tauri/tauri.conf.json` (with `Cargo.toml` and `Cargo.lock`);
the release file names come from the `uploader-app-v<version>` tag (`.github/workflows/uploader-app-release.yml`).
Nothing checks that they match, so bump them together. The tag builds a draft release, which is signed with
`scripts/uploader-sign-release.sh` and then published.

## 0.1.7 (Dec 14, 2026)
- Treats `forbidden` and `bad_envelope` ingest refusals as final and surfaces `duplicate` responses carrying a `prior` rejection code as refused, never as "Sent" (not verified natively).
- Retries SavedVariables reads on Windows file-lock errors and decodes invalid UTF-8 bytes lossily instead of silently skipping files (not verified natively).
- Adds a background retry timer (10 s → 30 s → 2 min) after transient upload failures, rebinds the file watcher and resets kept feed revisions when the game folder changes, and watches `WTF/Account` and all account `SavedVariables` folders (not verified natively).
- Caps ingest batches by JSON byte size (1.5 MiB) as well as count, bisects on HTTP 413, and preserves earlier batch progress if a later batch fails (not verified natively).
- Surfaces per-entry loot refusal codes when 0 entries apply instead of showing "Sent", improves refusal messages (`role`, `dpsType`, `bad_sig`, `stale`, `not_linked`, `not_allowed`), uses a 60 s retry backoff on transient feed failures, and verifies `kid` on `same: true` feed sections (not verified natively).

## 0.1.5 (Nov 20, 2026)
- Update now on Windows is one click: the verified installer runs in update mode with only a progress bar, keeps the
  installed app's shortcuts, start-at-login setting, settings and sign-in, and reopens the app when it is done (hidden
  in the tray if it was hidden). It no longer offers to uninstall the old version or walks through the setup pages.
- Before updating, the app waits up to two minutes for a running upload to finish and holds new uploads until it
  closes. If the installer doesn't start, the held uploads run and the app stays open.
- The download, SHA256SUMS and signature checks are unchanged.
- Updating from 0.1.4 to 0.1.5 still opens the setup wizard one last time, because 0.1.4 runs the old Update now code.
  Choose "Do not uninstall" there (or run the new setup as `setup.exe /P /UPDATE /R`). Later updates take one click.
- The Windows installer hook takes the product, publisher and executable names from the packaging config instead of
  spelling them out. The compiled installer behaves as before.

## 0.1.4 (Nov 11, 2026)
- Last published release.
