# Wire-format contract: addon, uploader, site

Status: describes the code as it is today. It is not a redesign. Addon sync (plan A14, 2026-12-01): `signup` v2, `loot` v1,
`link` v2 by the uploader and the site feed (3.3.9-3.7) come from the site's addon sync contract v1 (site plan P6.3), which
the site built first and which this file now holds; the site side is live. Master loot (2026-12-02, site live 2026-12-14):
`loot` v2, the `wishlists` feed section and the master-loot addon messages (3.8) are built on both the addon and the site.
This file replaces `export-format.md`, which many files cite but which never existed (see Gap 1).

Path notation:
- Plain paths (`addon/Core.lua:36`, `uploader/core/src/lib.rs:34`) are in this repo.
- `site:` paths (`site:src/lib/ingest.ts:29`) are in the private site repo.
- Placeholders: "Example Guild", "Testchar", `https://guild.example`, `Player-1234-0ABCDEF1`.

---

## 1. Overview

Three parts:

| Part | Code | Role |
|---|---|---|
| Addon (Lua, in game) | `addon/*.lua` | Captures data, signs `!BF:` export strings (gbank, recipes, ranks, raid sign-ups, loot lists, links), keeps them in SavedVariables (`<Addon>DB.outbox`). Imports site strings by paste (Ed25519-checked). Reads the site feed from `Feed.lua` and relays guild sections and outgoing strings between guildmates in game. |
| Uploader (Rust core + Tauri app) | `uploader/core/src/`, `uploader/app/` | Reads SavedVariables files, posts export strings (also those guildmates relayed) and rank names to the site. Fetches the site feed and writes `Feed.lua` into the addon folder. Signs in with OAuth. Checks for addon/app updates. |
| Site (Next.js) | `site:src/lib/`, `site:src/app/api/` | Verifies strings, stores data. Issues per-character secrets and signed import strings. Publishes latest-release info. |

```
            in game                          desktop                            site
 +---------------------------+     +-------------------------+     +-----------------------------+
 | addon                     |     | uploader                |     | https://guild.example       |
 |  capture -> sign (HMAC)   |     |  read SavedVariables    |     |                             |
 |  outbox in SavedVariables |---->|  extract !BF: strings   |---->| POST /api/uploader/ingest   |
 |  Feed.lua (site feed)     |<----|  write Feed.lua         |<----| GET  /api/uploader/feed     |
 |  guild relay (in game)    |     |                         |     |   (Ed25519 per section)     |
 |                           |     |  read guild rank block  |---->| POST /api/uploader/ranks    |
 |                           |     |  error reports          |---->| POST /api/uploader/logs     |
 |                           |     |  OAuth loopback sign-in |<--->| /api/uploader/oauth/*       |
 |                           |     |  addon update check     |<----| GET  /api/addon/latest      |
 |  "/cmd export" copy box   |---- paste by hand ------------------>| Bank / Link / Calendar forms |
 |  "/cmd import" paste box  |<--- paste by hand ------------------| link-ok, signups (Ed25519)  |
 +---------------------------+     +-------------------------+     | GET /api/uploader/latest    |
                                                                   |   (not called by uploader)  |
                                                                   +-----------------------------+
```

Paths into the site:
- Uploader: `gbank`, `recipes`, `ranks`, `signup` v2, `loot` v1 and `link` v2 strings via `/api/uploader/ingest` (`uploader/core/src/lib.rs` `TYPES`, `site:src/app/api/uploader/ingest/route.ts`); the feed via `GET /api/uploader/feed` (3.7).
- Paste forms: `link` (`site:src/app/settings/link/actions.ts:51`), `gbank` (`site:src/app/bank/actions.ts:77`), `signup`, `attendance`, `kills` (`site:src/app/calendar/actions.ts:36,164-165`).
- Site to addon: `link-ok` (`site:src/app/settings/link/actions.ts:90`, link v1 only; link v2 has no import, section 3.3) and `signups` (`site:src/app/calendar/[id]/page.tsx:59`), pasted with `/cmd import` (`addon/Core.lua:136-150`).

In-game addon messages are not sent to the site. Prefix: addon folder name, upper case, 16 chars max (`addon/Core.lua:5`). Messages: `VER:<x.y.z>` (`addon/Comms.lua:24`), `VREQ` (`addon/Comms.lua:54,68`), `LOC:<zone>:<subzone>:<x>:<y>` with x and y in 0..1000 (`addon/Comms.lua:46`), and the guild relay's `HI`, `WHO`, `REQ`, `D`, `O`, `OK` (3.7.6).

---

## 2. Export string format

### 2.1 Shape

`!BF:<type>:v<n>:<body>`

| Part | Rule | Evidence |
|---|---|---|
| `<type>` | `[a-z-]+` | `addon/Codec.lua:179`, `site:src/lib/addon-codec.ts:51` |
| `<n>` | decimal integer. Every producer writes `1` today. | `addon/Core.lua:36,93`, `site:src/lib/addon-codec.ts:76` |
| `<body>` | LibDeflate `EncodeForPrint` of raw deflate (no zlib header) of the JSON envelope | `addon/Codec.lua:176`, `site:src/lib/addon-codec.ts:59,76` |
| Whitespace | Leading/trailing whitespace is trimmed before parsing | `addon/Codec.lua:179`, `site:src/lib/addon-codec.ts:49`, `uploader/core/src/envelope.rs:16` |

### 2.2 Body encoding

- Alphabet: `a-z A-Z 0-9 ( )`, 64 chars, index = 6-bit value (`site:src/lib/addon-codec.ts:6`, `uploader/core/src/envelope.rs:8`).
- Every 3 bytes become 4 chars, little-endian: `n = b0 + b1*256 + b2*65536`, chars `n&63, n>>6&63, n>>12&63, n>>18&63` (`site:src/lib/addon-codec.ts:34-37`).
- Tail: 1 byte gives 2 chars, 2 bytes give 3 chars (`site:src/lib/addon-codec.ts:38-43`). A 1-char body is invalid (`site:src/lib/addon-codec.ts:14`, `uploader/core/src/envelope.rs:53`).
- Compression: the addon uses `CompressDeflate(..., {level = 9})` (`addon/Codec.lua:176`); the site uses `deflateRawSync(level 9)` (`site:src/lib/addon-codec.ts:76`). Readers only need raw inflate.
- The uploader's extractor only matches `[A-Za-z0-9()]+` after the prefix (`uploader/core/src/lib.rs:34`).

### 2.3 Size limits

| Limit | Value | Where enforced |
|---|---|---|
| MAX_STRING (trimmed string) | 256 KiB | `site:src/lib/addon-codec.ts:8,50` (`too_large`); `uploader/core/src/envelope.rs:9,17` (count only) |
| MAX_DECODED (inflated JSON) | 512 KiB | `site:src/lib/addon-codec.ts:9,59` (`too_large`); `uploader/core/src/envelope.rs:10,90-95` |
| Ingest request body | 2 MiB (by `Content-Length` header) | `site:src/app/api/uploader/ingest/route.ts:18-19` |
| Strings per ingest request | 1..20 | `site:src/app/api/uploader/ingest/route.ts:22`, `uploader/core/src/lib.rs:30` |
| Addon decoder | none | `addon/Codec.lua:178-187` |

### 2.4 Envelope (addon to site)

The JSON is an object (`site:src/lib/addon-codec.ts:61`). Built at `addon/Core.lua:33-35`:

| Field | Type | Meaning | Site check |
|---|---|---|---|
| `id` | string, 32 lower hex | random envelope id (`addon/Codec.lua:167-171`) | `/^[0-9a-f-]{8,64}$/i`, dedupe (`site:src/lib/ingest.ts:32,43`) |
| `t` | integer, Unix seconds | `GetServerTime()` | number; 30 days back to 15 minutes ahead (owner decision, Dec 14 2026; all times are Unix epoch seconds in UTC, local time only at display) (`site:src/lib/ingest.ts:41`) |
| `addon` | string | addon version from the `.toc` (`addon/Core.lua:3`) | stored only if `^\d{1,4}\.\d{1,4}\.\d{1,4}$` (`site:src/lib/ingest.ts:47-49`) |
| `char` | object `{guid, name, realm}` | signing character (`addon/Core.lua:20-23`) | `char.guid` string, must be a linked character (`site:src/lib/ingest.ts:32,35`) |
| `p` | object | type payload (section 3) | object (`site:src/lib/ingest.ts:32`) |
| `guild` | object `{name, ranks[], t}` or absent | rank names; on every type except `ranks` (`addon/Core.lua:35`, `addon/Guild.lua:52-57`) | parsed best-effort, never fails the export (`site:src/lib/uploader.ts:72-74`) |
| `sig` | string, 64 lower hex | HMAC (2.5) | `/^[0-9a-f]{64}$/i` (`site:src/lib/ingest.ts:38`) |

### 2.5 Signing

Two schemes. Neither covers the `!BF:` prefix; both cover only JSON.

| Direction | Algorithm | Key | Signed bytes | Field | Verified by |
|---|---|---|---|---|---|
| Addon to site (all types except `link`) | HMAC-SHA256 | per-character 32-byte secret. Issued at link time, sent to the addon as 64 hex in `link-ok`, stored as `chars[guid].secret` (`addon/Core.lua:144`). Site stores it AES-256-GCM sealed (`site:src/lib/addon-codec.ts:105-122`). | UTF-8 canonical JSON of the envelope without `sig` (`addon/Codec.lua:174`) | `sig` at top level of the envelope | site: `site:src/lib/ingest.ts:36-39` (constant-time compare) |
| `link` v1 | none | - | - | no `sig` | site trusts the one-time link code (`site:src/app/settings/link/actions.ts:65-68`) |
| `link` v2 | HMAC-SHA256 | the per-character secret derived from the link code (section 3.3.2) | as for the other types | `sig` | site, after re-deriving the secret from its stored code (section 3.3.4) |
| Site to addon (`link-ok`, `signups`) | Ed25519 | site key `ADDON_SIGNING_KEY`, base64 PKCS#8 DER (`site:src/lib/addon-codec.ts:83-84`) | UTF-8 canonical JSON of `{id, t, char:{guid}, p}` (`site:src/lib/addon-codec.ts:99-100`); `null` values are kept (the addon decodes them as `ns.NULL` to rebuild the text) | `sig`, 128 hex, top level | the addon (A9, `addon/Core.lua` `verifyImport`), with the raw public key from the build config `ADDON_SITE_PUBKEY` (`ns.sitePubKey`); refused when missing or wrong, and refused when the build has no key |
| Site feed sections | Ed25519 | the same site key | `BF-FEED-1`, name, scope, t, body (3.7.3) | `sig` per section | the addon (`addon/Sync.lua`), before parsing |

The HMAC key is the raw 32 bytes (`ns.fromHex(secretHex)`, `addon/Codec.lua:174`; `openSecret()`, `site:src/lib/ingest.ts:37`). HMAC uses a 64-byte block (`addon/Codec.lua:157-163`).

### 2.6 Canonical JSON

The site does not verify the received bytes. It parses the JSON, removes `sig`, and re-serializes with `canonical()` (`site:src/lib/ingest.ts:36-37`). So the addon's encoder must produce exactly what `canonical()` produces.

| Rule | Lua (`addon/Codec.lua`) | TS (`site:src/lib/addon-codec.ts:69-73`) | Agree? |
|---|---|---|---|
| Object key order | `table.sort` byte order (`:36`) | `Object.keys().sort()` UTF-16 order | Yes for ASCII keys (all keys today) |
| Whitespace | none | none | Yes |
| Numbers | integers only, `|v| < 2^53`, `%.0f` (`:25-26`) | `JSON.stringify` | Yes, except `-0` (Lua `-0`, JS `0`) |
| Strings | raw UTF-8; escapes `" \ \b \f \n \r \t`, other `%c` as `\u00xx` (`:13-14`) | `JSON.stringify` | Yes, except DEL (0x7F): Lua escapes it, JS does not (Gap 12) |
| Invalid UTF-8 | passed through | decoded as U+FFFD | No: gives `bad_sig` |
| Arrays | tables marked by `ns.array()`, or `n == #t` with `n > 0` (`:15-20`) | `Array.isArray` | Yes. An empty plain Lua table encodes as `{}`. |
| `null` / `undefined` | never emitted; decoder maps `null` to `nil` (`:97`) | `undefined` keys dropped; `null` kept | Site imports can carry `null` (e.g. `role`, `party`) |
| `\u` escapes in decoder | BMP only, no surrogate pairs (`:63-67`) | full | Only matters for imports |

---

## 3. Type registry

### 3.1 Summary

| Type | Ver | Direction | Producer | Consumer(s) | Site accepts | Notes |
|---|---|---|---|---|---|---|
| `link` | 1 | addon to site (paste) | `addon/Core.lua` `linkV1` | `site:src/app/settings/link/actions.ts:51` | `{link:[1]}` | unsigned; 8-char code |
| `link` | 2 | addon to site (paste, or the player's own uploader) | `addon/Core.lua` `linkV2` | Link page; `/api/uploader/ingest` (3.3.9) | `{link:[1,2]}` on the Link page, `[2]` on ingest | HMAC with the derived secret; no `link-ok` (3.3); never relayed |
| `link-ok` | 1 | site to addon (paste) | `site:src/app/settings/link/actions.ts:90` | `addon/Core.lua` `import` | - | Ed25519, checked by the addon (A9) |
| `gbank` | 1 | addon to site (uploader or paste) | `addon/Bank.lua:54` | `site:src/lib/uploader.ts:37-51` | `{gbank:[1]}` (`site:src/lib/ingest.ts:29`) | officer roles |
| `recipes` | 1 | addon to site (uploader only) | `addon/Recipes.lua:21` | `site:src/lib/uploader.ts:54-69` | `{recipes:[1]}` | no paste form exists |
| `ranks` | 1 | addon to site (uploader only) | `addon/Guild.lua:72` | `site:src/lib/uploader.ts:77-86` | `{ranks:[1]}` | refused unless source is UPLOADER |
| `signup` | 1 | addon to site (paste) | **none in addon** | `site:src/app/calendar/actions.ts:31-47` | calendar paste form only | accepted, never produced |
| `signup` | 2 | addon to site (uploader, own or relayed) | `addon/Signup.lua` | `/api/uploader/ingest` (3.5) | ingest only (`ACCEPTED_VERSIONS.signup = [1, 2]`, `PATH_VERSIONS` narrows) | signed as the chosen character; site acts as its owner |
| `loot` | 1 | addon to site (uploader, own or relayed) | `addon/Loot.lua` until the master-loot release | `/api/uploader/ingest` (3.6) | `{loot:[1]}` | ML / raid lead / officer; merged by (event, boss, item, winner) |
| `loot` | 2 | addon to site (uploader, own or relayed) | `addon/Loot.lua` (master loot, 3.8) | `/api/uploader/ingest` (3.8.4), built on the site | `{loot:[1,2]}` | v1 entry plus the decision, its reason and the rank / roll it came from |
| `attendance` | 1 | addon to site (paste) | **none in addon** | `site:src/app/calendar/actions.ts:158-182`, `site:src/lib/raids.ts:67` | `{attendance:[1]}` | accepted, never produced |
| `kills` | 1 | addon to site (paste) | **none in addon** | `site:src/app/calendar/actions.ts:158-182`, `site:src/lib/raids.ts:105` | `{kills:[1]}` | accepted, never produced |
| `signups` | 1 | site to addon (paste) | `site:src/app/calendar/[id]/page.tsx:59-62` | `addon/Core.lua` `import`: signature checked, count noted; the raid list itself comes from the feed | - | Ed25519, checked by the addon (A9) |

The site keeps one accepted-versions map (`ACCEPTED_VERSIONS`) narrowed per reader (`PATH_VERSIONS`, site `contract-schemas.ts`). The uploader extracts exactly the type and version pairs ingest takes (`uploader/core/src/lib.rs` `TYPES`, `VERSIONS`): `gbank` v1, `recipes` v1, `ranks` v1, `signup` v2, `loot` v1 and v2, `link` v2, from the outbox and from `relay[]`, and logs how many other `!BF:` strings it skipped.

### 3.2 Payloads (`p`)

`link` (`addon/Core.lua:92`). Envelope has `id, t, addon, char{guid,name,realm}, p`, no `sig`, no `guild`.

| Field | Type | Site rule |
|---|---|---|
| `code` | string, 8 chars `[A-Z0-9]` (`addon/Core.lua:128`) | upper-cased, must be the user's live code (`site:src/app/settings/link/actions.ts:58,65-68`) |
| `class` | string, class file name e.g. `MAGE` | must be a playable class, else `unsupported_version` message (`:61`) |
| `race` | string | first 20 chars (`:63`) |
| `level` | integer | 1..60, else null (`:62`) |
| `char.guid` | string | `^Player-\d{1,5}-[0-9A-F]{8}$` (`:42,60`) |
| `char.name` | string | `^\p{L}{2,12}$` (`:43,60`) |
| `char.surname` or `char.realm` | string | surname falls back to `realm`; addon sends `realm` (`:56`) |

`link` v2 (`addon/Core.lua` `linkV2`). Envelope has `id, t, addon, char{guid,name,realm}, p, sig`, no `guild`. Rules: 3.3.

| Field | Type | Site rule |
|---|---|---|
| `lookup` | string, 32 lower hex | finds the link code: `lookup` of the stored code (3.3.2); must be the user's live code |
| `n` | string, 32 lower hex | addon nonce, input to the secret (3.3.2) |
| `class`, `race`, `level`, `char.*` | as `link` v1 | as `link` v1 |
| `sig` (envelope) | string, 64 lower hex | HMAC-SHA256 with the derived secret over the canonical envelope without `sig` (2.5) |

There is no `code` field: the code itself and the secret never appear in the string.

`link-ok` (`site:src/app/settings/link/actions.ts:90`). Envelope `{id, t, char:{guid}, p, sig}`. Link v1 only.

| Field | Type | Addon rule |
|---|---|---|
| `guid` | string | not read; `char.guid` must equal the player GUID (`addon/Core.lua:140`) |
| `secret` | string, 64 hex | must be 64 hex, stored lower case (`addon/Core.lua:143-144`) |

`gbank` (`addon/Bank.lua:10-31`).

| Field | Type | Site rule (`site:src/lib/bank.ts:65-83`) |
|---|---|---|
| `tabs` | array, at most 8 | `GBANK_TABS = 8` (`site:src/lib/bank.ts:37`) |
| `tabs[].tab` | integer 1..8 | required |
| `tabs[].name` | string | control chars and `|` removed, 32 chars, default `Tab <n>` |
| `tabs[].items` | array, at most 196 | required |
| `items[].itemId` | integer 1..1e6 | required |
| `items[].count` | integer 1..1e6 | summed per item (addon also sums, `addon/Bank.lua:18`) |
| `items[].icon` | integer file id, or string | optional; `iconKey()` (`site:src/lib/bank.ts:42-48`) |
| `copper` | integer >= 0 | optional (`addon/Bank.lua:29`) |

`recipes` (`addon/Recipes.lua:21`).

| Field | Type | Site rule (`site:src/lib/crafting.ts:15-20`) |
|---|---|---|
| `profession` | string, English name | one of 8 names (`site:src/lib/crafting.ts:12`; addon list `addon/Recipes.lua:4`) |
| `skill` | integer | ignored |
| `recipes` | sorted unique spell ids | at most 1000; non-integers dropped silently |

`ranks` (`addon/Guild.lua:72`, payload is the guild block from `addon/Guild.lua:56`). Envelope has no `guild` field.

| Field | Type | Site rule (`site:src/lib/rank-names.ts:40-48`) |
|---|---|---|
| `name` | string guild name | 1..64 chars, must match configured guild (`site:src/lib/rank-store.ts:36`) |
| `ranks` | array 1..10 strings, GM first | each cleaned, 1..40 chars (`site:src/lib/rank-names.ts:13-35`) |
| `t` | integer Unix seconds | > 0; newer than stored to replace (`site:src/lib/rank-names.ts:109-111`) |

`signup` v1 (site calendar paste form only, `site:src/app/calendar/actions.ts:38-43`): `eventId` (must equal page event), `status` (upper-cased, in `STATUSES`), `role` (optional), `note` (140 chars). `signup` v2: 3.5.1.

`loot` v1: 3.6.1.

`attendance` (site reader only, `site:src/lib/raids.ts:67-80`): `instanceId`, `firstPull` (Unix s, within event +/- 3 h), `members[]` `{guid, online}`, `snapshots[]` `{t, guids[]}`. Signer must be in the list. Ownership not required (`othersOk`, `site:src/app/calendar/actions.ts:165`).

`kills` (site reader only, `site:src/lib/raids.ts:105-121`): `instanceId`, `kills[]` `{encounterId, start, end, success}`, first 50 used.

`signups` (`site:src/app/calendar/[id]/page.tsx:59-62`): `eventId, instanceId, startsAt, raidGroup, roster[] {name, class, role, status, confirmed, party:null, slot:null}`.

### 3.3 Linking a character: v1 and v2

#### 3.3.1 Flows

| | v1 (three hand-offs) | v2 (two hand-offs) |
|---|---|---|
| 1 | Site shows an 8-character code. | Site shows the whole command `/<cmd> link <26-character code>` with a copy button. |
| 2 | `/<cmd> link <code>` in game shows `!BF:link:v1:` (carries the code). | Same command. The addon derives the character's secret from the code (3.3.2), keeps it (3.3.3) and shows `!BF:link:v2:` (carries a lookup id, never the code or the secret), signed with that secret. |
| 3 | Pasted on the site. The site checks the code, makes a random 32-byte secret, answers with `!BF:link-ok:v1:` carrying it. | Pasted on the site. The site finds the code by its lookup id, re-derives the secret, checks the signature, saves the character and seals the secret. Nothing comes back. |
| 4 | `/<cmd> import` in game stores the secret. | (gone) |

The addon picks the flow from the code's length after normalization (3.3.2): 8 characters is v1 (unchanged), 26 is v2,
anything else prints the usage line.

#### 3.3.2 Code, key derivation and signature (normative)

**Code.** 26 characters, each chosen uniformly with a CSPRNG (`crypto.randomInt(32)`) from Crockford base32
`0123456789ABCDEFGHJKMNPQRSTVWXYZ` (no `I`, `L`, `O`, `U`): 130 bits. Like v1 it is single use, expires after 10 minutes,
belongs to the user who asked for it, replaces that user's other unused codes, and is rate limited (10 codes and
20 pastes per user per hour).

**Normalization** (the addon, before anything else; the site only ever handles codes it generated):
1. Remove ASCII whitespace (TAB, LF, VT, FF, CR, space) and `-`.
2. If anything other than ASCII `0-9`, `A-Z`, `a-z` remains, the code is invalid. (Exactly 8 characters here: a v1 code, v1 rules.)
3. Upper-case (ASCII only), then map `O` to `0`, and `I` and `L` to `1`.
4. The result is a v2 code only if it is exactly 26 characters of the alphabet (`U` stays invalid).

**Derivation.** HKDF-SHA256 (RFC 5869). Every string is ASCII bytes; `||` is concatenation.

```
salt   = "BF-LINK-V2"                                          (10 bytes)
PRK    = HMAC-SHA256(key = salt, msg = code)                   HKDF-Extract
lookup = HKDF-Expand(PRK, info = "lookup", L = 16)
       = first 16 bytes of HMAC-SHA256(PRK, "lookup" || 0x01)  sent as 32 lower-case hex
secret = HKDF-Expand(PRK, info = "secret:" || guid || ":" || n, L = 32)
       = HMAC-SHA256(PRK, "secret:" || guid || ":" || n || 0x01)
```

- `code` is the normalized 26-character code. `guid` is `char.guid` exactly as in the envelope (`Player-4395-0ABCDEF1`).
  `n` is `p.n`: 32 lower-case hex characters (16 bytes) the addon picks (3.3.3).
- Node: `hkdfSync("sha256", code, "BF-LINK-V2", "lookup", 16)` and
  `hkdfSync("sha256", code, "BF-LINK-V2", "secret:" + guid + ":" + n, 32)` (each returns an `ArrayBuffer`).
- Lua: `ns.hkdf(salt, ikm, info, len)` in `addon/Codec.lua`, built on the existing `ns.hmac`.
- `lookup` depends on the code only, so the site can compute and index it when it issues the code.
- The secret is then an ordinary per-character secret: the raw 32 bytes are the HMAC key (2.5), the addon stores it as
  64 lower-case hex in `chars[guid].secret`, the site seals it.

**Signature.** The `link` v2 envelope carries `sig` = HMAC-SHA256(secret, canonical JSON of the envelope without `sig`),
the same rule as every other signed export (2.5, 2.6). It proves that whoever made the string knew the code and covers
every field (guid, class, lookup, `n`).

**Vectors.** `contract/golden/strings/link-kdf.v2.json` (inputs, normalization cases, `PRK`, `lookup`, `secret`, the signed
text and `sig`), `contract/golden/strings/link.v2.txt` and `.json` (the string the addon shows for the test code), and
`contract/golden/strings/bad/link-v2-bad-sig.txt` (a changed field under the old `sig`: refused).

#### 3.3.3 Addon state: the newest link wins

The site sends nothing back in v2, so the addon cannot know whether a paste worked. There is no separate pending slot:

1. `/<cmd> link <v2 code>` makes the derived secret the character's active secret at once:
   `chars[guid] = { secret, linkedAt, lookup, n }`. Exports from then on are signed with it, and the after-link hooks run
   (for example, an open guild bank is captured).
2. `n` is new (`ns.randomHex(16)`) unless the stored record already has the same `lookup`: running the same code again on
   the same character reuses `n`, so every string made from one code carries the same secret and pasting any of them works.
3. Any later link replaces the record: another v2 code, or a v1 `link-ok` import (v1 rule, unchanged). A failed or
   abandoned link therefore never gets in the way of a later one.
4. `/<cmd> link <8-character code>` changes nothing until its `link-ok` is imported (unchanged).

**Trade-off.** A relink of an already-linked character that is never pasted on the site leaves the addon signing with a
secret the site doesn't have, so that character's uploads are refused (`bad_sig`) until the player finishes a link with
a new code. In v1 the same abandoned relink was harmless, because the secret changed only on import. The addon warns
when it relinks a linked character. A character that wasn't linked before is no worse off: it isn't linked either way
(the site answers `not_linked` instead of `/<cmd> export` saying so). Rejected alternatives: keeping the old secret until
the site confirms needs a message back from the site, which is the hand-off v2 removes; signing with both secrets would
change the envelope of every signed type.

#### 3.3.4 Site rules for v2 (for the site's follow-up PR)

Issuing:
1. Generate the code (3.3.2). Store its `lookup` (unique index), the code sealed with the same AES-256-GCM key as the
   secrets (`sealSecret`), the user, `expiresAt` and `usedAt`. Erase the sealed code once used or expired.
2. Show `<ADDON_CMD> link <code>` on one line with a copy button that copies exactly that text, with no trailing newline.
   Keep an option for an 8-character v1 code for older addons (3.3.5).

Pasting:
1. `decodeString(value, { link: [1, 2] })`. v1 takes today's path unchanged, including the `link-ok` answer.
2. v2: `sig` matches `^[0-9a-f]{64}$`, `p.lookup` and `p.n` match `^[0-9a-f]{32}$`, and `char`, `class`, `race`, `level`
   follow the v1 rules; otherwise `decode_failed`.
3. Find the code by `p.lookup`. It must belong to the signed-in user, be unused and not expired (v1 messages).
4. Re-derive the secret from the stored code, `char.guid` and `p.n`; compute the HMAC over the canonical envelope without
   `sig`; compare in constant time. On a mismatch refuse with its own message (for example "That link string doesn't
   match your code. Run the command from this page again."), keep the code unused, and count the try against `linkpaste`.
5. Character ownership checks as v1 (a character linked to another account is refused).
6. In one transaction: mark the code used (`usedAt` null to now, exactly one row), save the character, store
   `sealSecret(secret)`, audit `character.link`.
7. Answer `{ linked }` with no `importString`.

The envelope `t` is not checked: the code's 10-minute life and single use already bound replay.

#### 3.3.5 Compatibility

| Case | Result |
|---|---|
| Already-linked characters | Keep their secrets on both sides. Nothing is re-derived and nobody relinks. |
| This addon and today's site (8-character codes) | v1 path, unchanged (`link.v1` golden file unchanged); `link-ok` import unchanged. |
| This addon and the v2 site | A 26-character code takes v2; a v1 short code still takes v1. |
| Older addons (0.2.2 and before) and the v2 site | They refuse a 26-character code with their usage line ("8-character code"). The site keeps the whole v1 path (short code, v1 paste, `link-ok` answer) until the owner retires v1. |
| `link-ok` import after a v2 link | Accepted as today; replaces the secret (3.3.3 rule 3). |

Retiring v1 is a later owner decision: the site stops issuing 8-character codes, then a later addon may drop the
`link-ok` import, which also closes gap 3 (section 6).

#### 3.3.6 Chat line

A WoW chat line holds 255 characters. `/<cmd> link <code>` is 1 + `len(cmd)` + 6 + 26 characters, 37 with a 4-letter
command; any slash command up to 222 characters fits. The site copies one line with no newline. The addon strips
whitespace and `-` from the code, so a grouped display (`01234-56789-…`) or a stray space pasted along also works.
Slash commands are not sent to any channel. The chat box does keep typed lines in its history (up arrow); that holds the
code but not `n`, so it cannot give the secret (3.3.8).

#### 3.3.7 Rollout

The addon ships first (this repo). Until the site's follow-up PR implements 3.3.4, the site issues only 8-character codes,
so a v2 code cannot exist and every link takes v1. The site must accept `link` v2 before it shows 26-character codes.

#### 3.3.8 Threat comparison

| Threat | v1 | v2 | Verdict |
|---|---|---|---|
| Guessing a live code on the site | 8 of 28 characters (38 bits); must be the signed-in owner's code; 10 min; single use; 20 pastes/h | 130 bits; same owner binding, life, single use and rate limits | better |
| Guessing a code offline | nothing derived from the code is published | the link string holds `lookup` and `sig`, both functions of the code, so it is an offline test for a guess; 2^129 HMAC pairs on average is out of reach. This is why the code must have at least 128 bits. | equal |
| Code stolen before use (screen, stream, shoulder) | useless without the victim's site session: the code is bound to the user who asked for it | same | equal |
| Code seen after use (chat history, screenshot) | useless | useless for linking (used). The secret also needs `n`, which is only in the link string. | equal |
| Secret in transit | the `link-ok` string carries the secret in clear; seeing it is enough to forge the character's exports | no string carries the secret; it takes both the code and the link string (`n`) | better |
| Replay of a link string | code single use; but the v1 string is unsigned, so anyone holding it before use could change its fields | code single use (atomic `usedAt` update); `sig` covers every field | better |
| Someone else's code typed in game (victim tricked into `/<cmd> link <attacker's code>`) | the victim's string only works in the attacker's session; if the victim hands it over, the attacker links the victim's character and gets the secret from `link-ok` | the attacker links the victim's character and can derive the secret (has the code and the string) | equal |
| Pasting another person's link string in your own session | refused: the code isn't yours | refused: the code (by `lookup`) isn't yours; the code is not consumed | equal |
| Forged import (gap 3, `link-ok` unchecked) | any pasted `link-ok` with the right GUID sets a secret the attacker knows | v2 needs no import; the v1 import stays accepted during the transition, so the risk is unchanged until v1 is retired (or A9 lands) | equal now, better later |
| Stale secret after an abandoned link | an old `link-ok` can be re-imported over a newer secret | newest link wins; an abandoned relink makes uploads fail until the next link (3.3.3 trade-off); nothing blocks the next link | equal (different failure) |
| Weak in-game randomness | not used | `n` comes from `math.random`; it is defence in depth only, the secret's strength comes from the site's 130-bit code | equal |
| Site database leak | secrets sealed; live v1 codes in clear for 10 min | secrets sealed; live codes sealed (3.3.4); a leaked code still needs `n` | equal or better |
| Secret strength | 256 random bits | at least the code's 130 bits | equal in practice (both out of reach) |
| Local disk (SavedVariables) | secret in clear | secret, `lookup` and `n` in clear | equal |

#### 3.3.9 Link v2 by the uploader

The addon also keeps the `!BF:link:v2:` string it shows in the outbox (key `link:<guid>`, `addon/Core.lua` `linkV2`), so the
uploader on the player's own PC posts it to `/api/uploader/ingest`; pasting it on the Link page stays the fallback (mockup b3,
"Link pending" until the feed confirms it: the `me` section's `links` (the uploader's own feed), or, on a PC without the uploader, the guild `chars` section, which relays carry and `me` never is). The site runs exactly the Link page's v2 rules (3.3.4,
`redeemLink`) as the **token's user**: the code must belong to that user, be unused and live; the HMAC must match the
re-derived secret; the `linkpaste` rate limit counts it. Answers (`results[]`): `{ ok: true }` when linked; otherwise
`{ ok: false, error }` with `not_allowed` (code not this user's, used or expired), `bad_sig`, `decode_failed`, `rate_limited`,
`taken` (the character, or one of that name, is linked to another account), the decoder's `too_large` / `bad_prefix`,
`unsupported_version` (also for a class the site doesn't know), or `forbidden` (the token's user may not link). The link
audit row says `via: "uploader"`. `link` v1 is `unsupported_version` on this path (it needs the `link-ok` answer pasted back).
The addon never relays a link string to a guildmate (3.4): the site would refuse it, because the code isn't the poster's.

Without the uploader on the player's PC nothing posts the string, so the player pastes it on the Link page, and the site's answer must reach the addon another way: `me` is the player's own scope and is never relayed, so the guild `chars` section (relayable) carries it. The addon confirms a waiting `link:<guid>` entry when `chars` lists that GUID and either `linkedAt >= entry.t - 600`, or `linkedAt` is absent and the GUID was not in `chars` when the string was made (`listedBefore`). The chip flips when the section is verified, with no reload on the receiving PC; the sending PC's uploader must have fetched it and its owner logged in or reloaded since (Feed.lua is read then).

### 3.4 Relays and who acts

A **relay** is a guildmate whose uploader posts strings another player whispered to them in game (3.7.6, mockups f1/f2). A
relay can carry a string but cannot change it: the string is HMAC-signed with the signing character's secret (2.5).

| Type | Who the site acts as | Posted by someone else's uploader? |
|---|---|---|
| `gbank`, `recipes`, `ranks` | the token's user (the signer must be theirs) | no |
| `signup` v2 | the **signing character's owner** | yes |
| `loot` v1 and v2 | the **signing character's owner** | yes |
| `link` v2 | the token's user (the code must be theirs, 3.3.4) | no (3.3.9) |

For `signup` and `loot` the site checks the HMAC, the time window and the envelope-id dedupe as for every type
(`verifyString` with `othersOk`), then runs every permission check as the character's owner. Its `Ingest` row records the
owner as `userId` and the token's user as `postedById`. A string that verified but was then refused (`bad_envelope` for its
payload, `forbidden`, `refused`, `superseded`, `no_event`) gets an `Ingest` row too (`status: "rejected"`, its `error`, and
`detail` = `{ reason }` or `{ applied, entries }`): that row is its receipt (3.7.2 `receipts`), and its envelope id is used
up, so posting the same string again answers `{ ok: false, error: "duplicate", prior: "<original error code>" }` (C3,
2026-12-14). The uploader treats `forbidden` and `bad_envelope` as final and shows a `duplicate` carrying `prior` as refused
with that code, never as "Sent". Strings that never verified (`bad_sig`, `stale`, `not_linked`, decoder errors) leave no row
and no receipt; only the uploader sees their error, in the ingest response.

Replay: the envelope id is single use (4.3 `duplicate`) and `t` must be within 30 days back / 15 minutes ahead (2.4). The
ordering rules (3.5.3, 3.6.4) stop an old string from undoing a newer change.

### 3.5 `signup` v2: raid sign-ups in game

Producer: `addon/Signup.lua` (mockups c1, c2). The character signed up is the signing character (`char.guid`): one character
per raid, so the string is signed as the character the player picks (the panel lists this WoW account's linked level-60
characters; the addon holds the secret of every character linked on the account and the envelope `char` comes from the
`toons` record of that character, `addon/Core.lua` `exportAs`). No `guild` block. Outbox key `signup:<group>`: a new
sign-up for the same raid replaces the old string.

#### 3.5.1 Payload `p`

| Field | Type | Rule |
|---|---|---|
| `group` | integer | `RaidGroup.number`, from feed `raids[].group` |
| `op` | `"set"` or `"withdraw"` | set = sign up or edit; withdraw = leave the raid |
| `spec` | string, at most 40 | required for `set`: a label of the character's class in feed `specs` (site `CLASS_SPECS`; the addon's fallback copy is `addon/Specs.lua`); the raid role comes from it when no `role` is sent. A label of another class is refused with reason `spec` |
| `note` | string, at most 140 characters after trim | `set` only, optional; empty means no note (the addon leaves the field out). Only officers ever see it (3.7.4). A longer note is refused with reason `note`, not `bad_envelope` |
| `level` | integer 1..60 | optional; the signing character's level. When higher than the site's `Character.level` the site stores it first |
| `role` | `"TANK"`, `"HEALER"` or `"DPS"` | `set` only, optional: the raid role chosen for this raid; one of TANK, HEALER, DPS; a site that does not know it ignores it and uses the spec's role. The addon sends it from the sign-up dialog's Role row (it starts as the spec's role, collapsed to the three raid roles) and refuses any other value with reason `role` before signing; with no role it leaves the field out, so the payload is exactly the one without it. Additive: `SignupV2Payload` is passthrough, so an older site accepts the string and drops the field. To honour it the site must read it (its `raidSignupRole`: the picked role first, then the spec's) |
| `dpsType` | `"melee"` or `"ranged"` | `set` only, optional: the melee/ranged type of a DPS sign-up, so the site can count melee vs ranged DPS. The addon sends it when `role` is DPS: Druid and Shaman pick it in the dialog (it starts as the spec: Feral and Enhancement are melee, Balance and Elemental are ranged); every other class is derived automatically; Hunters are always ranged (every spec, Survival included) and never get the choice. A site that does not know the field ignores it. The addon refuses any other value with reason `dpsType`. When `role` is not DPS, or no role is sent, the field is left out. Field name `dpsType` (values `melee` / `ranged`) is what this addon uses; it should match the site's ingest field once that exists |

Golden: `contract/golden/strings/signup.v2.set.txt/.json`, `signup.v2.withdraw.txt/.json` (made by the site).

#### 3.5.2 Site rules

1. `verifyString(raw, "signup", poster, othersOk = true)` restricted to version 2; payload by schema `SignupV2Payload`, else `bad_envelope`.
2. Actor = the character's owner. `op:"set"` runs `signUpForRaid(owner, { group, characterId, spec, note, role, replace: true })`
   (`role` and `dpsType` only when the string carries them, 3.5.1)
   (SIGNUP permission = Members and Trials, level 60, open raid, not archived or ended, one character per raid, no clash in
   the same instance). `replace: true` because switching characters in the panel is "edit sign-up with another character".
   `op:"withdraw"` runs `withdrawSignup(owner, group)`.
3. Ordering (3.5.3): a string older than the member's last sign-up change is refused `superseded`, checked before the
   other rules (so an old string for a raid that has since become a static roster is `superseded`, not `refused`) and again
   inside the write's transaction.
4. A refusal from those rules answers `{ ok: false, error: "refused", reason }` with the site's canonical `SignupErr` codes:
   `perm`, `group`, `static`, `char`, `level`, `clash`, `one`, `spec`, `role`, `dpsType`, `note`, `none`, `save` (the addon's
   sentences: `addon/Outbox.lua` `REASONS`; the uploader's: `uploader/app/ui/upload-lines.js` `SIGNUP_REASONS`).
5. Accepted: `{ ok: true }`; audit `raid.signup` / `raid.withdraw` with `source: "addon"` (and `postedBy` when relayed). The
   calendar rows the sign-up adds have `source: UPLOADER`.

#### 3.5.3 Ordering: the newest change wins

The site keeps one clock per (raid group, user): `RaidSignupClock.at`, the time of that member's last sign-up change from any
source (the site dialog, Withdraw, an officer's removal, an addon string). A `signup` v2 string applies only when
`t * 1000 > at`; otherwise `superseded` (the addon shows Conflict, mockup f1 "site copy newer", with Keep site / Send mine;
Send mine signs the same change again with a new `t`). Equal times lose (the site change came first). The sign-up dialog,
Withdraw and an officer's removal set the clock to "now"; an applied addon string sets it to its `t`.

`signup` v1 (3.2, per calendar event, produced by no addon) stays readable only by the calendar paste form; the uploader
path takes `signup` v2 only (site `ACCEPTED_VERSIONS.signup = [1, 2]`, narrowed per reader by `PATH_VERSIONS`).

### 3.6 `loot` v1: the loot tracker's list

Producer: `addon/Loot.lua` (mockups d1-d3, e). One string carries one recorder's list for one raid night ("Mark ready to
send"), at most 200 entries, signed as the recorder, outbox key `loot:<session id>`. No `guild` block.

#### 3.6.1 Payload `p`

| Field | Type | Rule |
|---|---|---|
| `group` | integer | `RaidGroup.number` (feed `raids[].group`); required |
| `event` | string | optional: `Event.id` from feed `raids[].next[].event`; when absent or wrong the site finds the event (3.6.3) |
| `ml` | string GUID | optional: the master looter when the list was made (the addon sets it when the recorder is the master looter) |
| `items` | array 1..200 of entries | |

Entry:

| Field | Type | Rule |
|---|---|---|
| `k` | string, 16 lower hex | the recorder's entry id (stable across edits); echoed in per-entry errors |
| `boss` | string 1..64 | boss name as the client shows it (`ENCOUNTER_END` name; "Trash" when no boss died in the last minutes) |
| `enc` | integer | optional `encounterId`; when it matches a `Boss` row the site uses that boss's name |
| `item` | integer 1..1000000 | item id |
| `name` | string 1..100 | optional item name (else the site's item cache) |
| `winner` | string GUID | the receiving character |
| `wname` | string 2..12 letters | optional winner name, used only when `winner` matches no linked character; the addon strips any `-Realm` suffix and NFC-normalizes it before signing, and the site also NFC-normalizes and strips `-Realm` before validating (C4) |
| `method` | `"MS"`, `"OS"`, `"COUNCIL"`, `"BANK"`, `"DE"`, `"TIER"` | the addon sets MS/OS from the winner's roll (`/roll 100` = MS, `/roll 99` = OS by default, Settings) and `"MS"` when nothing else was chosen |
| `note` | string 0..140 | optional; visible to officers before wishlists lock, and to every guild member once the raid instance's wishlist phase is locked (owner decision Dec 14 2026; 3.7.4) |
| `at` | integer Unix s | when it was looted; within the event window (3.6.3) |
| `ed` | integer Unix s, >= `at` | last edit time on the recorder's PC (= `at` when never edited); at most 15 minutes after the site's clock, else the entry is refused as `bad_entry`; the site stores it as a UTC instant, never later than its own now |
| `was` | string GUID | optional: the previous winner when the winner was changed after the list was sent |
| `gone` | `true` | optional: the entry was removed after the list was sent |

Golden: `contract/golden/strings/loot.v1.txt/.json` (made by the site).

#### 3.6.2 Who may send

Anyone may record in game. The addon enables "Mark ready to send" for the master looter (`GetLootMethod()`), the raid
leader (`UnitIsGroupLeader("player")`) and officers (an `officer` feed section is present). The site accepts a `loot` string
when the signing character's owner:
- has `LOOT_IMPORT` (Officer, GM, Webmaster), or
- leads the raid group (`RaidGroupLead`), or
- is the master looter: `p.ml == char.guid` and the signing character is on the event (a `Signup` row on it, or a
  `RaidGroupMember` of the group).

Otherwise `{ ok: false, error: "forbidden" }`. The site can't prove who was master looter: a raider on the roster who claims
`ml` is accepted (risk R-A in 6). Order of the checks: an unknown `group` is `no_event`; then who may send (`forbidden`); a
list with no valid entry is then `ok` with every entry `bad_entry`; then the event (3.6.3, `no_event`).

#### 3.6.3 Event

`p.event` when it is a non-cancelled event of `p.group`; else the group's non-cancelled event whose window
`[startsAt - 1 h, endsAt + 4 h]` holds the first entry's `at`; else `{ ok: false, error: "no_event" }`. Entries whose `at` is
outside that window are refused per entry (`outside_event`). The addon picks `group` and `event` the same way from the feed's
`raids[].next[]` when a session starts (`addon/Sync.lua` `raidAt`).

#### 3.6.4 Merge: the newest edit wins

The merge key is **(event, boss, item, winner)**. For each entry, in `ed` order:
1. Resolve the winner: the linked character with `guid == winner`; else, when `wname` names exactly one character the site
   knows (case-insensitive, linked or not), that one; else the entry is refused `unknown_winner`. `was` is resolved by GUID only.
2. Resolve the boss name (`enc` -> `Boss.name`, else `boss` trimmed).
3. `was` set: the row at (event, boss, item, `was`) is removed when its `editedAt` is older than `ed` (never a TMB row); then
   step 5 runs for the new winner.
4. `gone`: the row at the key is removed when its `editedAt` is older than `ed`; a row with an equal or newer edit stays
   (`superseded`); no row at the key is nothing.
5. Otherwise upsert the row at the key when it is new or its `editedAt` is older than `ed` (`method`, `isOffspec = (method ==
   "OS")`, `note`, `receivedAt = at`, `editedAt = ed`, `source = UPLOADER`, `recordedById` = owner, `importId = "addon:" +
   envelope id`). A row with a newer `editedAt`, or an equal one with other values, stays (`superseded`). A row that already
   holds exactly this edit (same `ed`, `method`, `note` and `at`: the same list sent again) is left alone and the entry is
   neither applied nor refused.
6. Two copies of one item from one boss to one winner are one row; the later one is `duplicate` per entry, as is an entry
   that would give the same character the same item at the same second as another row.

Rows from the TMB import are never changed or removed by an addon string (`superseded`). Result: `{ ok: true, applied,
entries: [{ k, error }] }`: `applied` counts entries that changed a row; only refused entries are listed, in list order
(`unknown_winner`, `outside_event`, `superseded`, `duplicate`, `bad_entry`; `k` null when a bad entry has no usable `k`).

### 3.7 Site feed: site -> uploader -> addon

#### 3.7.1 `GET /api/uploader/feed`

- Auth: `Authorization: Bearer <uploader token>` (4); 401 `{error:"bad_token"}`. Rate limit 60 per token per hour (429
  `{error:"rate_limited"}`). The uploader calls it after an upload pass that sent something, and otherwise at most every
  15 minutes (`uploader/core/src/feed.rs` `feed_due`).
- Query `have`: optional comma list of `<name>.<rev>` the caller already holds; those sections come back as
  `{ name, scope, rev, same: true }` without `body` and `sig` (the uploader keeps its last merged feed next to its state file).
- 200 body (JSON, `Cache-Control: no-store`):

```json
{ "feed": 1, "t": 1764547200, "kid": "<16 hex>",
  "sections": [ { "name": "raids", "scope": "guild", "rev": "<16 hex>", "t": 1764547200, "body": "<canonical JSON text>", "sig": "<128 hex>" } ] }
```

- 503 `{error:"not_configured"}` when `ADDON_SIGNING_KEY` is not set (after the token check, before the rate limit). The
  uploader logs it once and keeps any old Feed.lua.

#### 3.7.2 Sections

`scope` is `"guild"` (the same for every member; may be relayed) or `"chars:<guid>,<guid>,..."` (the caller's own linked
characters, sorted; never relayed). Every body is an object made with the site's `canonical()` (2.6). Times are Unix
seconds, ids are site ids, GUIDs are `Player-...`.

| Name | Scope | Body |
|---|---|---|
| `raids` | guild | `{ raids: [{ group, name, instance, size, mode: "open"\|"static", kind: "recurring"\|"one_off", oneOff: {start,end}\|null, nights: [{weekday, start, end, tz}], next: [{event, start, end, cancelled}] (next 3), counts: {TANK, HEALER, DPS, MELEE, RANGED, none, total} }] }`: active raids, soonest next start first. `counts` uses the site's raid roles Tank, Healer, DPS; `MELEE` and `RANGED` stay for older readers (0 on a current site); the addon shows `DPS` when the key is there, else `MELEE` + `RANGED` (`addon/UI/Kit.lua` `K.roleCount`). A role read from the feed (`me.signups[].role`, `rosters[].members[].role`, `specs`) shows in the sign-up dialog and on roster rows as its raid role: `MELEE` and `RANGED` are DPS (`addon/Specs.lua` `ns.raidRole`). `nights`: weekly rules, `weekday` (0 = Sunday), wall-clock `start`/`end` (`"19:00"`) in IANA zone `tz`; an `end` at or before `start` ends the next day; the addon shows times in the player's own zone. `oneOff` and every `next` event are UTC instants. `next`: the first 3 events (cancelled too) whose loot window (end + 4 h) hasn't closed |
| `rosters` | guild | `{ rosters: [{ group, members: [{ guid\|null, name, class, spec\|null, role\|null, party\|null, slot\|null, signed }] }] }`, same raids and order as `raids`; members by party and slot, then the pool by name; `party: null` is the pool (Sign-ups in open mode, Bench in static). **No notes.** |
| `chars` | guild | `{ chars: [{ guid, name, class, level, linkedAt? }] }` every linked character (with a GUID) of a guild member, by name (the loot "not linked" check). Optional `linkedAt` (Unix seconds): when the site last linked the character; left out by an older site, ignored by an older addon. Without the uploader this is how a link is confirmed (3.3.9). |
| `specs` | guild | `{ specs: { <CLASS>: [{ label, role }] } }` = site `CLASS_SPECS` |
| `loot` | guild | `{ loot: [{ event, group, boss, item, name, winner\|null, wname, method\|null, at, ed\|null, note? }] }` last 30 days, newest first, at most 500; TMB rows too (`method`, `ed` null; `event`, `group`, `boss` null when TMB had none). Optional `note` (string 0..140) is present only when the raid instance's wishlist phase is locked (`phaseState === "locked"`, owner decision Dec 14 2026, C1); otherwise omitted from the guild section (officers still receive it in `officer.lootNotes`). |
| `receipts` | guild | `{ receipts: [{ id, type, ok, error?, reason?, applied?, entries?, at }] }` every `signup` and `loot` envelope that verified in the last 7 days, accepted or refused (3.4), newest first; `at` = when the site read it |
| `me` | chars | `{ user: { display }, chars: [{ guid, name, class, level, main }], signups: [{ group, guid, spec, role, at }], links: [{ guid, at }] }`; `signups` in active raids with `at` = the member's last sign-up change (3.5.3); `links` = links of the last 7 days. Left out when the caller has no linked character with a GUID |
| `officer` | chars | only for callers with `ASSIGN` or `LOOT_IMPORT`: `{ notes: [{ group, guid, note }], lootNotes: [{ event, boss, item, winner, note }] }` |
| `wishlists` | guild | the active phase's wishlists (during a raid lock window or after the phase deadline), council items, item bindings, optional `window`, and optional deprecated `viewers`: 3.8.5. Relayed to every guild member. |

The addon's Characters list shows this WoW account's characters, then the `me.chars` it doesn't hold a link for (by GUID):
characters of the same site account on another WoW account that shares the addon folder and `Feed.lua`. Those show as
linked (main from `main`) with no link action; their link secrets stay with their own WoW account's SavedVariables.
The feed has no per-character upload time, so their last-upload cell is a dash and the row's tooltip says where their
uploads come from (`me.links[].at` is a link time, not an upload time).
`class` is a class file name (`MAGE`); the addon also accepts other casing and draws an unknown class with a neutral icon.

`rev` = the first 16 lower-hex characters of SHA-256(`body`): it changes only when the data changes. `t` = when the site made
the section. The response stays under 256 KiB; the site trims `loot`, then `receipts`, oldest first, and signs what it keeps.

#### 3.7.3 Signature and reader rules (normative)

Each section is signed on its own with Ed25519 and the site key `ADDON_SIGNING_KEY` (the key of 2.5's site-to-addon row):

```
msg = "BF-FEED-1" || 0x0A || name || 0x0A || scope || 0x0A || decimal(t) || 0x0A || body       (UTF-8 bytes)
sig = Ed25519(site key, msg)                                                                   (128 lower hex)
kid = first 16 lower hex of SHA-256(raw 32-byte public key)
```

The signature covers the exact `body` bytes, so a reader verifies **before** parsing and never re-serializes. The `BF-FEED-1`
prefix keeps feed signatures apart from import-string signatures.

Reader rules (the addon, `addon/Sync.lua`, and a relay's receiver):
1. The public key is the one shipped in the addon build (`ns.sitePubKey`, repo variable `ADDON_SITE_PUBKEY`, the raw key the
   site shows on its addon settings); the feed's `kid` must match it. A key inside the feed is never trusted. A build
   without the key uses no feed section and imports nothing (`ns.feed.available()` is false).
2. Verify `sig` over `msg`; drop the section on failure.
3. `rev` must equal SHA-256(body)[0..16].
4. A `chars:` section is used only when its scope lists the current character's GUID; it is never relayed or cached for
   another character.
5. Keep the section with the greatest `t` per name (an older valid section never replaces a newer one).
6. Verify once per (name, rev) and cache the result: the addon keeps `verified["<name>.<rev>"] = { scope, t, sig }` and
   re-uses it only when all three match (same signed message). Verified sections are cached in SavedVariables
   (`feedCache.guild[name]`, `feedCache.chars[guid][name]`) and used at the next login until a newer one arrives.

Verification is spread over frames (`ns.ed25519Job(pub, msg, sig)`, `job:step(budget)`, `addon/Crypto.lua`): a budget of
1000 field multiplications per frame, 4 steps per section. Measured cost per section: see `addon/Crypto.lua` and the PR.

#### 3.7.4 Notes privacy

- **Sign-up notes** travel only inside the signed string their author made (to the site) and in the `officer` section of an
  officer's own feed. They are never in a `guild` section, so never in a relayed section.
- **Loot notes** (owner decision Dec 14 2026, S3 / C1): visible to every guild member once the wishlist phase for that raid's
  instance is locked (`phaseState === "locked"`); before that (or when there is no phase for the instance), only officers
  (`ASSIGN` or `LOOT_IMPORT`) see them. Accordingly, the guild `loot` feed section carries an optional `note` (`string 0..140`)
  on a row only when that raid instance's wishlist phase is locked, and the addon shows a row's note to everyone when the feed
  carries it. The `officer` section's `lootNotes` stay as they are so officers always see loot notes even before lock.

#### 3.7.5 `Feed.lua` (uploader -> addon)

The uploader writes the merged 200 body to `Interface/AddOns/<Addon>/Feed.lua` (listed in the `.toc`, so the game never
overwrites it; never shipped in a release zip, and an addon update never replaces or deletes it), only when that addon
folder exists, atomically (temp file in the folder, then rename):

```lua
-- Written by the uploader. Do not edit.
<Addon>Feed = { feed = 1, fetched = 1764547200, kid = "…", sections = {
  { name = "raids", scope = "guild", rev = "…", t = 1764547200, sig = "…", body = [==[{"raids":[…]}]==] },
} }
```

- One line per section, fields in that order, two-space indent; `fetched` = when the uploader fetched it (Unix s).
- `name`, `scope`, `rev`, `sig`, `kid` are checked against their patterns before writing (`[a-z]{1,32}`, `guild` or
  `chars:` + GUIDs, 16 / 128 / 16 lower hex), so plain double quotes are safe. A section whose `rev` doesn't match its
  body is dropped.
- `body` is a Lua long string with the lowest level `n` (number of `=`) such that `]` + n`=` + `]` does not occur in
  `body .. "]"` and, for n = 0, `body` contains no `[[` (the Lua 5.1 lexer refuses `[[` inside a level-0 long string). Bodies
  start with `{` (canonical JSON objects), so the newline a long string drops after its opening bracket never matters.
- Reference writer: `tests/golden.py` `feed_lua`; `contract/golden/feed/feed.v1.lua` is the file for `feed.v1.json`
  (fetched 1764547200, addon `Guildaddon`), and the uploader's cargo test must produce it byte for byte.

The addon reads it only at login and `/reload` (`addon/Sync.lua` `feed.load`). It treats the uploader as running on this PC
when `fetched` is at most 20 minutes before login.

Reader display rule (not wire format): a section's `t` is when the site last changed it, and the site only re-signs a section
when its content changes, so an unchanged section keeps an old `t`. For a section carried by the Feed.lua read at login, the
addon shows it as current as of the later of `t` and `fetched` (the uploader asked the site then and got the section as
the latest). A section known only from a relay or the cache is as current as its own `t`. Age labels use that time
(fresh up to 2 h, aging up to 24 h, stale after).

#### 3.7.6 Guild relay (addon messages, this repo only)

Members without the uploader get `guild` sections from a guildmate who runs it, and hand their outgoing strings to one
(`addon/Relay.lua`, mockups f1/f2). Prefix: the addon message prefix (1). Messages:

| Message | Channel | Sender | Meaning |
|---|---|---|---|
| `HI uploader=1 rev=<8 hex> t=<unix>` | GUILD | a member whose uploader wrote Feed.lua | beacon, 20-40 s after login (once the feed is verified), then every 5 min. `rev` = first 8 hex of SHA-256 of the sorted `name.rev` list of its guild sections, joined by `,`; `t` = the newest guild section's `t` |
| `WHO` | GUILD | a member without the uploader, once after login | relays answer with a beacon after 2-8 s |
| `REQ <name>.<rev>,...` (or `REQ -`) | WHISPER | a member whose rev differs and whose sections are older | asks the freshest relay (greatest `t`, then name) after a 2-8 s random wait |
| `D<xid>:<i>:<n>:<data>` | WHISPER | relay | one guild section per transfer: `data` = chunk `i` of `n` (at most 240 bytes) of LibDeflate `EncodeForWoWAddonChannel(CompressDeflate(JSON {name, scope, rev, t, sig, body}))`; `xid` = 4 random `[0-9a-z]` |
| `O<xid>:<i>:<n>:<data>` | WHISPER | member without the uploader | the same framing for `{ strings: [...] }`: its pending `signup` and `loot` strings |
| `OK <id>,<id>` | WHISPER | relay | the envelope ids it kept in `relay[]`; the sender marks them Relayed |

Rules: every message is at most 255 bytes; bulk data goes only by WHISPER; one bulk transfer at a time; all sends go through
ChatThrottleLib when another addon loaded it, and through the addon's own cap of 600 bytes per second (burst 600); bulk
pauses in combat and during boss encounters; a partial transfer is dropped 30 s after its last chunk. A receiver verifies
every section (3.7.3) before using or caching it, and refuses a relayed `chars:` section. A relay keeps strings unchanged in
`<Addon>DB.relay = { { s, type, id, from, t } }` (only `signup` v2 and `loot` v1 / v2, at most 200, 7 days); its uploader extracts
them like outbox strings. Never relayed: `chars:` sections (so no notes and no `me`), link strings, anything unsigned.

#### 3.7.7 Outbox states (addon)

`addon/Outbox.lua`: Pending (in the outbox) -> Relayed (a relay acknowledged it) or Sent (this PC's uploader wrote Feed.lua
after the string was saved) -> Accepted / Refused (a receipt with `ok` / an error and reason) or Conflict (receipt
`superseded`), and Expired (no receipt within 7 days). Answered and expired entries are removed 7 days later. Links have no
receipts: the feed's `me.links` confirms them, and so does the guild `chars` section (3.3.9): the character is listed with a `linkedAt` at or after the string's time less 10 minutes, or, from a site that sends no `linkedAt`, listed now and not listed when the string was made (a relink waits for `me` there). `gbank`, `recipes` and `ranks` entries show only Pending and Sent.

### 3.8 Master loot: `loot` v2, the `wishlists` section and the raid messages

Rules: the guild's loot rules, sections 6 and 8 to 11 (wishlist priority, award order, master looter overrides, bank and
enchanting, received items). Producer: `addon/MasterLoot.lua` (rules, prompts) and `addon/Loot.lua` (the list), mockups
addon-loot-v1 (e, e2, e-pass, e-pass-done, e-pass-override, e-raider, d2, d2-raider, d2-raider-min, d2-override, d3,
settings-loot). Not verified in game.

#### 3.8.1 Compatibility and rollout

- **The site must accept `loot` v2 before an addon release produces it.** From the master-loot release on, "Mark ready to
  send" makes `loot` v2 only. The site keeps reading v1 (older addons and strings already in outboxes and relays).
- A v2 list whose entries carry no decision field is the v1 list with a new header: the envelope has no version field
  (2.4), so a v2 string of such a list has the same envelope and HMAC as the v1 string (`tests/sync_test.py` R2 checks it
  against the v1 golden file).
- The uploader extracts and posts both versions (`uploader/core/src/lib.rs` `VERSIONS`); relays keep both (3.7.6,
  `addon/Relay.lua` `TYPES`).
- Until the site serves the `wishlists` section (3.8.5) the addon has no wishlist data: the popup says so, no item is a
  council item, nobody has wishlist priority, and the master looter decides by MS / OS, Bank or Disenchant only.

#### 3.8.2 Award rules (what the addon enforces and records)

A **present raid member** is a character in the raid now who is in the player's guild (owner decision 2026-12-17;
replaces the earlier `groups` roster gate). The addon checks `GetGuildInfo(unit)` against `GetGuildInfo("player")`,
falls back to the guild roster (`ns.guildMembers()`) when `GetGuildInfo(unit)` is unavailable (out of range or offline),
and does not reject a present raider when guild membership cannot be determined (guild roster not loaded yet, APIs
missing, or the player is not in a guild). A list's `groups` field is ignored for eligibility.
**Wishlist priority**: the character has a list in the section with at least one entry and `priority` not `false` (rules
section 6; an empty list or `priority: false` means none). For each item, the first matching step:

1. **Council item** (`council` holds its id): no rank line. The master looter records the loot council's choice of any
   present raid member, with or without priority. Decision `council`.
2. **Wishlist rank**: among present raid members with priority whose list has an entry for the item in state 0, the best
   (lowest) rank. Ranks are fixed with gaps; a raider's rank is their best state-0 copy (`copy` = its copy number).
   Received copies (state 2) and struck-through ones (state 1) are not in line. One raider at that rank: they get it, no
   roll. Two or more: each gets Roll / Pass; Roll is `/roll` 1-100; the highest roll wins; a tie at the top rolls again
   among the tied only until one is the sole highest. Pass or no answer when the time is up drops that raider from the
   item; when everyone at a rank has dropped out, the next best rank is prompted, and so on. Decision `rank-roll` with
   `rank`, `copy`, `tied` (how many held that rank when its first round started) and `roll` (the winning roll; absent for
   a single raider).
3. **MS / OS**: opens when no present raider has priority for the item, when every present listed raider has passed, or
   when the master looter overrides with a reason. Every present raider may answer MS (`/roll 100`), OS (`/roll 99`) or
   Pass. Any MS roll beats every OS roll; the highest MS wins, else the highest OS; a tie at the top rolls again on the same
   type among the tied only. Decision `ms-roll` / `os-roll` with `roll`.
4. **Bank** (bind-on-equip only: `items[].boe`, else the client's item info) gives to the master looter's Banker;
   **Disenchant** gives to the Enchanter (Settings > Loot, picked from guild members). When that character is not in the
   raid or the setting is empty, the decision is still recorded and the master looter gives the item by hand; the entry
   then has no `winner` (3.8.3). Decisions `bank` / `disenchant`; they strike nothing through on the site.

Rolls are read from the client's `/roll` system lines: only a prompted raider's first roll of the right range in a round
counts (1-100 for rank rolls and MS, 1-99 for OS). The roll window is the game's own Need/Greed roll time: the `rollTime`
the client reported in its last `START_LOOT_ROLL` (kept in saved variables), else 60 s, the Classic group-loot roll time
(not verified in game).

**Priority rule.** A character without wishlist priority can be recorded for an ordinary (non-council) item only as
`ms-roll` or `os-roll`. The addon refuses `rank-roll` and `override` to them; an outcome override to them is recorded as
`ms-roll` / `os-roll`.

**Reason rule.** A reason is free text, 3 to 200 characters after trimming (control characters count as spaces). It is
required, and the addon sends it, when the master looter overrode: decision `override` (a different recipient after a
rank or roll decision), an `ms-roll` / `os-roll` / `bank` / `disenchant` recorded or started before every present listed raider had passed, a `rank-roll` for a raider below the best remaining rank, and
any other change of an earlier decision's destination (for example a rank winner changed to Bank, or to a character
without priority, recorded as MS / OS). The reason is public: the addon shows it in its loot tracker and Review & send,
and the site shows it in the public loot record.

#### 3.8.3 `loot` v2 payload `p`

`p` is the v1 payload (3.6.1: `group`, `event`, `ml`, `items` 1..200). Each entry is the v1 entry plus these optional
fields; v1 rules apply to the v1 fields except where stated.

| Field | Type | Rule |
|---|---|---|
| `decision` | `"rank-roll"`, `"council"`, `"ms-roll"`, `"os-roll"`, `"bank"`, `"disenchant"`, `"override"` | how the item was decided (3.8.2). Absent on entries recorded without the master-loot rules (they read as v1) |
| `reason` | string, 3..200 characters after trimming | required when the master looter overrode (3.8.2 reason rule); otherwise absent |
| `rank` | integer 1..1000 | `rank-roll` only: the wishlist rank that won |
| `copy` | integer 1..20 | `rank-roll` only: the copy number of that wishlist entry |
| `tied` | integer 1..40 | `rank-roll` only: raiders at that rank when its first round started (1 = no roll) |
| `roll` | integer 1..100 | the winning roll (`rank-roll` after a roll, `ms-roll`, `os-roll`, and an `override` that keeps the new recipient's roll); never on `bank` / `disenchant` |
| `winner` | string GUID | as v1, except **optional when `decision` is `bank` or `disenchant`** (the banker or enchanter the addon couldn't name; `wname` may still name them) |

`method` stays, so v1 readers keep working: `rank-roll` -> `MS`, `council` -> `COUNCIL`, `ms-roll` -> `MS`, `os-roll` ->
`OS`, `bank` -> `BANK`, `disenchant` -> `DE`, `override` -> `MS`. Golden: `contract/golden/strings/loot.v2.txt/.json` (made
by the addon, 3.8.7).

#### 3.8.4 Site rules for `loot` v2 (built on the site)

1. Accept `loot` v2 on ingest (`ACCEPTED_VERSIONS.loot = [1, 2]`), with every v1 rule (who may send, event, merge, 3.6.2-3.6.4).
2. Validate the new fields as in 3.8.3. An entry with an unknown `decision`, a field out of range, `rank` / `copy` /
   `tied` outside `rank-roll`, or no `reason` where 3.8.2 requires one, is refused per entry (`bad_entry`).
3. **Priority rule**: an entry for an ordinary (non-council) item whose recipient has no wishlist priority in that phase
   and whose `decision` is anything but `ms-roll` / `os-roll` is refused per entry with the new error `no_priority`
   (`{ k, error: "no_priority" }`). The rest of the list still applies. An officer recording an award by hand on the site
   follows the same rule.
4. Store `decision` and `reason` with the award and show the reason in the **public loot record** on the website (not
   only to officers); also `rank`, `copy`, `tied` and `roll` for the record's detail.
5. `bank` / `disenchant` without `winner` (or whose `winner` GUID/name matches no site character, C6 / X2): an award to the
   guild bank or to disenchanting stored winnerless (`characterId: null`, not refused as `unknown_winner`); merge key
   (event, boss, item, decision); nothing is struck through. The addon keeps sending the banker/enchanter GUID when known;
   with a linked `winner` nothing is struck through either.
6. Every other decision marks the recipient's highest-ranked open copy of the item received (rules section 11), a council
   award too when the item is on an older locked list. A changed recipient (v1 `was`, or a new entry for the same item
   from the same boss with a newer `ed`) is an award correction: un-strike the old recipient's copy, strike the new one's.
7. List `no_priority` entries in the receipt's `entries` like the other per-entry errors (3.7.2): the addon then shows
   that row as Refused on This raid, and the uploader counts it with the other refused entries of the list.

#### 3.8.5 Feed section `wishlists` (guild scope)

Signed and read like every section (3.7.3). Served to every guild member during any active raid lock window (3 hours before a scheduled raid starts until 3 hours after its scheduled end) and after the phase deadline, and relayed to every guild member. Body:

```json
{ "phase": { "id": "phase1", "name": "Phase 1", "raids": [2], "lockAt": 1764460800 },
  "window": { "from": "2026-12-15T16:00:00Z", "until": "2026-12-16T01:00:00Z" },
  "council": [17182],
  "items": [ { "id": 17107, "unique": false, "boe": false } ],
  "viewers": [ "Player-1234-0ABCDEF1", "Player-1234-0ABCDEF2" ],
  "lists": [ { "guid": "Player-1234-0ABCDEF2", "name": "Testwin", "class": "WARRIOR", "groups": [2], "lockedAt": 1764460800,
               "priority": true, "entries": [ [17107, 1, 1, 0] ] } ] }
```

- `phase`: the active phase: id, name, the raid groups it covers, `lockAt` (Unix s).
- `window` (optional, owner decision Dec 15 2026): `{ "from": "<ISO-8601 UTC>", "until": "<ISO-8601 UTC>" }`, present only
  while a raid lock window is active before the phase deadline (informational: the current lock window, from 3 hours before
  a scheduled raid starts until 3 hours after its scheduled end). Absent after the deadline; addons accept it when present
  and do not break when absent.
- `council`: item ids reserved for the loot council (never on a list).
- `items`: per listed or council item, `unique` (unique-equipped) and `boe` (binds when equipped). An item not here takes its
  binding from the client's item info; unknown means Bank stays off.
- `viewers` (optional, **deprecated**, owner decision Dec 15 2026): array of character GUIDs kept by the site for backwards
  compatibility with older addons that gated relay on `viewers`. Current addons ignore `viewers`: `Relay.lua` sends
  `wishlists` to any guild member who requests it, and `Sync.lua` accepts a relayed `wishlists` section for any guild member
  (signature and `chars:` scope checks stay unchanged).
- `lists`: one per character with a list this phase: `groups` = the raid groups the character belongs to (may be empty;
  ignored for wishlist eligibility as of owner decision 2026-12-17),
  `lockedAt`, `priority` (`false` = this character has no wishlist priority this phase, rules section 6; a
  missing `priority` means `true`), `entries` = `[itemId, rank, copyNumber, state]`, state 0 wanted, 1 struck through by
  the player, 2 received. Ranks are fixed with gaps. The addon uses only state-0 entries for the rank line.
- During a pre-deadline raid lock window, every list is included as it stands and `priority` is `true` for every list
  (priority is still decided at the deadline). After the deadline, locked lists are served.
- A feed without this section means no wishlist data (3.8.1). Goldens: `contract/golden/feed/wishlists.v1.json` (post-deadline)
  and `contract/golden/feed/wishlists.window.v1.json` (during a raid lock window), each signed with the test key with its exact
  signed message (made by this repo, 3.8.7).

#### 3.8.6 Master-loot addon messages (RAID, this repo only)

Addon messages on the RAID channel (PARTY outside a raid), prefix as in 3.7.6, each at most 255 bytes, form
`<TYPE>:<version>:<fields>`; version 1 below. A receiver ignores a version it doesn't know and never trusts `MLP`, `MLE`
or `MLD` from anyone but the current master looter (`GetLootMethod()`'s master looter, by name). `addon/Comms.lua` frames
and dispatches them; `addon/MasterLoot.lua` handles them.

| Message | Sender | Meaning |
|---|---|---|
| `MLV:1` | master looter | presence check, when the master looter opens a loot window (at most every 5 min) |
| `MLY:1` | every raider with the addon | answer to `MLV`; raiders who don't answer are prompted in raid chat |
| `MLD:1:<item>:<C\|R\|N>:<rank>:<count>` | master looter | an item dropped: `C` council item, `R` rank `<rank>` (`<count>` raiders) rolls first, `N` nobody present has it listed. Raiders who are not prompted show a one-line note |
| `MLP:1:<id>:<kind>:<item>:<secs>:<rank>:<tied>:<names>` | master looter | a prompt round: `id` 6 hex, `kind` `R` (Roll / Pass at `rank`, `tied` raiders), `B` (MS / OS / Pass), `M` (MS tie, roll again), `O` (OS tie); `secs` the roll time; `names` a comma list of the prompted raiders, or `*` for every raider. A long list is split over several `MLP` with the same id |
| `MLA:1:<id>:<P\|R\|M\|O>` | prompted raider | the raider's answer: `P` Pass counts at once; `R` / `M` / `O` say a roll is coming (the roll itself is read from the `/roll` system line) |
| `MLE:1:<id>` | master looter | the round ended (time up, everyone answered, or the master looter started MS / OS over it): raiders close the prompt, minimized or not |

Raid chat (`SendChatMessage`, RAID), at most one line per prompt round and one per result: the round's line names the
prompted raiders without the addon and what to type (`/roll`, `/roll 100`, `/roll 99`, or `pass` in raid chat), capped to
255 bytes with "and N more"; a prompted raider's `pass` in raid chat counts as Pass; when the round ends the result is one
line (`[item] goes to X (rank 1 roll 87).`, `... tied at 87 and roll again.`, `... everyone passed. Rank 2 is next.`).
The master looter's own client handles a prompt that names the master looter like everyone else's (rules section 8).

#### 3.8.7 Golden files made by this repo

`contract/golden/README.md` says the site makes the addon sync strings. The site has no generator for `loot` v2 or the
`wishlists` section yet, so this repo makes them, add-only, with `python tests/run.py --write-golden`
(`tests/golden.py` `LOOT_V2_P`, `WISHLISTS_BODY`, `WISHLISTS_WINDOW_BODY`): `strings/loot.v2.txt/.json` (signed with the test secret as
`Player-4395-0ABCDEF1`; `tests/ml_test.py` R13 proves `Loot.lua` makes exactly this payload from the rows in
`tests/golden.py` `LOOT_V2_ROWS`), `feed/wishlists.v1.json`, and `feed/wishlists.window.v1.json`. When the site builds its own generator it adds its files
next to these (new names), and `MANIFEST.json` lists both.

---

## 4. Uploader to site HTTP API

All site JSON calls use one agent: 5 s connect, 30 s overall, `User-Agent: guild-uploader/<ver>` (`uploader/core/src/http.rs:201,254-256`). Token format: `upl_` + 43 base64url chars, header `Authorization: Bearer <token>` (`site:src/lib/uploader.ts:19,23`). A token is valid only while its user is a member (`site:src/lib/uploader.ts:26-28`). Rate limits are per clock hour (`site:src/lib/rateLimit.ts:24`).

### 4.1 OAuth sign-in (authorization code + PKCE S256, loopback redirect)

Constants: `client_id=guild-uploader`, `scope=ingest`, transaction 5 min, code 60 s, max 5 tokens per user (`site:src/lib/uploader-oauth.ts:13-18`).

1. Preflight: `GET /api/uploader/oauth/authorize` with no query and `Accept: application/json`. Expect `400 {"error":"invalid_request"}` (`site:src/app/api/uploader/oauth/authorize/route.ts:16-18`). Any other answer is `NotDeployed`; transport failure is `Network` (`uploader/core/src/browser_auth.rs:220-245`).
2. Uploader binds `127.0.0.1:0`, makes a 32-byte verifier and 32-byte state, base64url (`uploader/core/src/browser_auth.rs:479-482`).
3. Browser opens `authorize?response_type=code&client_id&redirect_uri=http://127.0.0.1:<port>/callback&state&code_challenge&code_challenge_method=S256&scope=ingest[&prompt=login]` (`uploader/core/src/browser_auth.rs:484-491`).
4. Site validates (`site:src/lib/uploader-oauth.ts:143-160`): no duplicate keys; only `prompt=login` extra; challenge 43 base64url; state `[A-Za-z0-9_-]{22,128}`; redirect exactly `http://127.0.0.1:<1024-65535>/callback` (`site:src/lib/oauth-form-action.ts:10-21`).
5. No session: `302` to `/signin?callbackUrl=<authorize path>` (`authorize/route.ts:23-27`). With `prompt=login`: a switch page that posts to `/switch` (`authorize/route.ts:29-36`).
6. Consent page posts `txn`, `csrfToken`, `decision=approve|deny` to `/consent` (`site:src/lib/uploader-oauth.ts:242`). A `upl_txn` cookie binds the browser.
7. Approve: `302 {redirect_uri}?code=&state=`. Deny: `302 {redirect_uri}?error=access_denied&state=` (`site:src/lib/uploader-oauth.ts:369,383`).
8. Uploader checks `state` in constant time; up to 8 bad callbacks are ignored, then `BadResponse` (`uploader/core/src/browser_auth.rs:377-383`). `access_denied` is `Denied`; a token in the callback fails closed (`:374-376,385-387`).
9. `POST /api/uploader/oauth/token` JSON `{grant_type:"authorization_code", client_id, code, redirect_uri, code_verifier, state}` (`uploader/core/src/browser_auth.rs:404-418`). Site checks verifier shape `[A-Za-z0-9._~-]{43,128}`, PKCE, state, redirect, one use (`site:src/lib/uploader-oauth.ts:412-428`). At 5 tokens it revokes the oldest desktop token (`:431-437`).
10. Whole flow times out after 5 min (`uploader/app/src-tauri/src/lib.rs:233`).

### 4.2 Endpoint table

| Endpoint | Method | Auth | Request | Responses (status, body) | Uploader reaction |
|---|---|---|---|---|---|
| `/api/uploader/oauth/authorize` | GET | site session cookie | query (4.1) | 400 `{error:"invalid_request"}` (JSON, empty or bad query); 429 `{error:"rate_limited"}` (30/h per IP); 302 to sign-in; 200 consent/switch HTML; 400 HTML `invalid`; 403 HTML `forbidden` (`authorize/route.ts:16-45`) | preflight: only 400 `invalid_request` is OK; 429 counts as `NotDeployed` (`browser_auth.rs:236-239`) |
| `/api/uploader/oauth/consent` | POST form | session + `upl_txn` cookie + csrf; same origin | `txn, csrfToken, decision` | 302 to loopback; 400 HTML `invalid`; 400 HTML `expired`; 403 HTML `forbidden`; 429 HTML `invalid` (20/h per user) (`consent/route.ts:12-34`) | browser only; uploader waits for the callback |
| `/api/uploader/oauth/switch` | POST form | session + cookie + csrf; same origin | `txn, csrfToken, decision=switch` | sign-out then redirect to sign-in; 400 HTML `invalid`/`expired`; 429 (`switch/route.ts:15-33`) | browser only |
| `/api/uploader/oauth/token` | POST JSON | none (no cookies) | 4.1 step 9 | 200 `{token, token_type:"Bearer"}`; 400 `{error:"invalid_grant"}`; 403 `{error:"forbidden"}`; 429 `{error:"rate_limited"}` (60/h per IP) (`token/route.ts:16-24`) | 400 `InvalidGrant`, 403 `Forbidden`, 404 `NotDeployed`, other (incl. 429) `BadResponse` (`browser_auth.rs:436-443`); token must start `upl_`, <= 512 chars (`:452-457`) |
| `/api/uploader/ingest` | POST JSON | Bearer token | `{strings: string[1..20]}` (types and versions: 3.1) | 200 `{results:[{type, ok, error?, reason?, applied?, entries?, skipped?}]}` in input order (`reason` on signup refusals, `applied`/`entries` on loot, `skipped`: see 4.3); 401 `{error:"bad_token"}`; 429 `{error:"rate_limited"}` (120/h per token); 413 `{error:"too_large"}`; 400 `{error:"bad_request"}` (`ingest/route.ts:15-29`) | 200 parsed (a result with `skipped` is done, silent and not counted as sent: 4.3); 401 `bad_token` drops the saved token; other 401 shown; 429 `RateLimited`; other codes shown redacted (`uploader/core/src/lib.rs:112-129`). Network and 429 retried up to 3 times, 200-1000 ms pause (`uploader/app/src-tauri/src/upload_gate.rs:167-173`) |
| `/api/uploader/feed` | GET | Bearer token | query `have=<name>.<rev>,...` (optional) | 200 feed (3.7.1); 401 `{error:"bad_token"}`; 429 `{error:"rate_limited"}` (60/h per token); 503 `{error:"not_configured"}` | 200: sections checked and merged, Feed.lua written (3.7.5); 401 `bad_token` drops the saved token like ingest; 429 waits 15 min; 503 logged once, old Feed.lua kept; network or other: next due time (`uploader/core/src/feed.rs`) |
| `/api/uploader/ranks` | POST JSON | Bearer token | `{guild, t, ranks[]}` | 200 `{stored:true}` (stored or unchanged); 200 `{stored:false}` (older); 200 `{stored:false, skipped:"not_officer"}` (non-officer uploader, 4.3); 400 `{error}` = `bad_request`, `other_guild`, `bad_time`, `bad_ranks`, `invalid`; 401 `bad_token`; 403 `not_on_roster`/`not_officer` (only a user with the site officer role); 413 `too_large` (16 KiB); 429 `rate_limited` (60/h) (`site:src/app/api/uploader/ranks/route.ts:12-17`, `site:src/lib/rank-sync.ts:19-31`, `site:src/lib/rank-names.ts:117-126`) | 200 final; 200 with `skipped` final and silent (`RanksOutcome::Skipped`: no line, no card, not counted as sent; logged as `ranks skipped (not_officer)`); 401 `bad_token` stops the pass; 403/400 final refusal, not resent for that block; 404/429/other retry next pass (`uploader/core/src/ranks.rs:397-422`, `lib.rs:203-213`) |
| `/api/uploader/logs` | POST JSON | Bearer optional | `{errorCode, message, appVersion, os, addonVersion?, log}` (log <= 64 KiB, body <= 80 KiB) | 201 `{ok, id}`; 400 `bad_request`, `bad_error_code`, `bad_app_version`, `bad_os`, `bad_addon_version`, `bad_log`; 413 `too_large`/`log_too_large`; 429 `rate_limited` (20/h token; 3/h per IP and 60/h total anonymous) (`site:src/lib/uploader-logs.ts:14-35`, `site:src/lib/uploader-log-rules.ts:5-50`) | any status is final, never retried; one report per code per hour (`uploader/core/src/report.rs:77-107`). Codes: `addon_check`, `addon_install`, `upload`, `app_update_check`, `app_update_install` (`report.rs:15-21`) |
| `/api/addon/latest` | GET | none | - | 200 `{version, tag, publishedAt, assets:[{name, sizeBytes, sha256, url}]}`, cached 300 s; 404 `{error:"No release published yet"}` (`site:src/app/api/addon/latest/route.ts:8-9`) | needs a `<Addon>-*.zip` asset with 64-hex sha256 and https URL, else falls back to GitHub `addon-v*` + `SHA256SUMS` (`uploader/core/src/update.rs:65-127`) |
| `/api/uploader/latest` | GET | none | - | same shape for `uploader-app-v*`; 404 until published (`site:src/app/api/uploader/latest/route.ts:8-9`) | not called. App updates read GitHub `uploader-app-v*` directly (`uploader/core/src/update.rs:487-494`, `uploader/app/src-tauri/src/app_update.rs:164`) |

### 4.3 Per-string ingest errors

`results[].error` values, from `site:src/lib/ingest.ts:8-21` and `site:src/lib/uploader.ts:34`:

| Code | Cause | Uploader treats as done? | UI sentence (`uploader/app/ui/upload-lines.js:98-126`) |
|---|---|---|---|
| (ok) | accepted | yes | "accepted" |
| `duplicate` (no `prior`) | envelope id seen (previously accepted) | yes (`uploader/core/src/lib.rs`) | counted as accepted (`upload-lines.js:29`) |
| `duplicate` (+ `prior`) | envelope id seen (previously rejected, C3 / X3) | **yes (final)** | shown as refused with the `prior` error code, never as "Sent" |
| `forbidden` | role check failed (`uploader.ts:38,55,78,83`) | **yes (final, C3)** | "The site didn't accept the guild bank scan." / "...this." |
| `bad_envelope` | missing fields, or payload parse failed | **yes (final, C3)** | "The site couldn't use this scan." |
| `unknown_type` | type not in ingest map (`ingest/route.ts:25-27`) | no | "The site doesn't take this kind of scan yet." |
| `bad_prefix`, `unsupported_version`, `decode_failed`, `too_large`, `not_linked`, `bad_sig`, `stale`, `not_allowed` | `site:src/lib/ingest.ts:28-43` | no | generic "The site didn't accept this."; `not_allowed` on a link: "The link code isn't yours, was used, or expired." |
| `refused` (+ `reason`) | a `signup` v2 refused by the sign-up rules (3.5.2) | **yes (final)** | one sentence per reason code |
| `superseded` | an older `signup` v2 than the site's last change (3.5.3) | **yes (final)** | "The site already has a newer change." (the addon shows Conflict) |
| `no_event` | a `loot` list for no known raid night (3.6.3) | **yes (final)** | "The site found no raid night for this loot list." |
| `taken` | a `link` v2 for a character linked to another account (3.3.9) | **yes (final)** | "That character is linked to another account." |
| `rate_limited` (per string) | a `link` v2 over the `linkpaste` limit | **yes (final)** | "Too many link attempts; get a new code later." |
| ok with `applied`, `entries` | a `loot` list read; `entries` lists refused entries `{k, error}` | yes | "accepted N (M entries refused)" |
| `site_refused` | never sent by the site | - | mapped anyway (`upload-lines.js:118`) |
| (`ok:true, skipped:"not_officer"`) | `ranks` string from a non-officer uploader (below) | yes (`uploader/core/src/lib.rs` `done`, `skipped`) | nothing: no line, no card, not counted as sent |

**Skipped results.** A *non-officer uploader* is a signed-in uploader user with no character at in-game rank 0 or 1 on
the synced guild roster (the site's officer-character check answers `not_officer` or `not_on_roster`) and without the
site's own officer role. The site does not refuse rank names from such a user; it skips them:

- `POST /api/uploader/ranks` answers 200 `{"stored":false,"skipped":"not_officer"}`.
- A `ranks` string in `POST /api/uploader/ingest` gets the result `{"type":"ranks","ok":true,"skipped":"not_officer"}`.
- A `guild` block riding on a `gbank` or `recipes` string is ignored; that string's own result is unchanged.

None of these writes an audit row or a warning. A user *with* the site officer role but no rank 0/1 character still
gets the genuine refusal (403 `not_officer`/`not_on_roster` on `/ranks`, `forbidden` on ingest), so they learn to link
an officer character. `skipped` is a short `[a-z_]` reason code; the uploader keeps only such codes (anything else is
read as `other`) and treats every skipped answer as done (never resent), silent in the window, and not counted as sent.
A pass where only skipped answers came back shows "Nothing new to send". Older uploaders read `{stored:false}` as
"unchanged" and `ok:true` as done, so they are silent too.

A refusal card shows each distinct refusal sentence once, in first-seen order, and ends with "This sign-in is still saved." once for the whole message (`upload-lines.js:135-156`). Only `rejected the uploader token` text drops the token (`upload-lines.js:158-160`, `uploader/core/src/lib.rs:89`). Sign-in error sentences come from Rust `AuthError` (`uploader/core/src/browser_auth.rs:79-88`).

The uploader remembers handled strings by SHA-256 of the full string (`uploader/core/src/lib.rs:51,223,228`). The site dedupes by envelope `id` (`site:src/lib/ingest.ts:43`).

---

## 5. Versioning and compatibility

### 5.1 As implemented today

| Situation | Addon | Uploader | Site |
|---|---|---|---|
| Unknown type | import: "aren't supported" (`addon/Core.lua`) | not extracted; counted in the log line of skipped strings (`lib.rs` `extract_counted`) | `unknown_type` (`addon-codec.ts:54`; `ingest/route.ts:27`) |
| Version the reader doesn't take | import: `v > 1` refused (`addon/Core.lua`) | only the pairs in 3.1 are extracted; others are counted in the log | `unsupported_version` (`addon-codec.ts:55`) |
| Feed version | `feed ~= 1` ignored (`addon/Sync.lua`); a new meaning needs `feed: 2` and `BF-FEED-2`, served side by side for one addon release | `feed != 1` keeps the old Feed.lua | serves `feed: 1` |
| Old addon version | - | - | Not refused. `addon` string stored per ingest (`ingest.ts:48-50`); `AddonOutdated` banner if older than latest release (`ingest.ts:55-59`, `site:src/components/AddonOutdated.tsx:6-10`) |
| Addon update | in-game `VER` warning after 2 newer senders (`addon/Comms.lua:27-36`) | site then GitHub, sha256 checked (`update.rs:80-127,234-244`) | `/api/addon/latest` |
| App update | - | semver compare, deferred version skipped (`app_update.rs:49-60`) | `/api/uploader/latest` exists, unused |
| Stored version | - | - | always `version: 1` (`ingest.ts:50`, `site:src/app/calendar/actions.ts:178`) |

### 5.2 Rules going forward

1. Changing an existing type's payload, envelope, signing or encoding requires `v<n+1>`. Adding an optional field that old readers ignore does not.
2. The site must accept the current and the previous version of every type it reads. Replace the hard-coded `[1]` with one accepted-versions map.
3. The uploader must extract every version the site accepts (today it matches only `v1`).
4. Golden fixtures live under `contract/golden/` in this repo. They are add-only. Never edit an existing `v<n>` file; a change is a new `v<n+1>` file.
5. This repo is the single home of this contract. The site vendors the fixtures under `scripts/tests/fixtures/contract/` with a `SOURCE` file recording the addon commit SHA (`site:docs/workflow/01-decisions.md:10-13`).
6. A new type is added to this file, the registry, the site's accepted map, and (if uploaded) `uploader/core/src/lib.rs` `TYPES`/`VERSIONS` in the same change.
7. The feed is versioned by `feed: 1` and the `BF-FEED-1` signing prefix together. A new optional field in a section body needs
   no new version; a changed meaning needs `feed: 2` and `BF-FEED-2`, served side by side for one addon release. A new
   section name needs no new version (old addons ignore it).
8. `signup` v2 is a new version of `signup` because the payload changed meaning (a raid group, not a calendar event).
9. `loot` v2 is a new version because `winner` becomes optional for Bank and Disenchant and new entries may be refused
   (`no_priority`, a missing `reason`), which a v1 reader would get wrong (3.8).

---

## 6. Gaps and inconsistencies

1. **`export-format.md` does not exist.** Cited at `addon/Codec.lua:1`, `addon/Core.lua:5,26,82`, `addon/Bank.lua:1`, `addon/Recipes.lua:1`, `addon/Comms.lua:1`, `uploader/core/src/envelope.rs:2`, `site:src/lib/addon-codec.ts:5,68`, `site:src/lib/ingest.ts:24`, `site:src/lib/crafting.ts:14`, `site:src/lib/raids.ts:62`, `site:prisma/schema.prisma:322`, `site:docs/workflow/01-decisions.md:12`. Point them at `contract/SPEC.md`.
2. **No cross-language signature test.** `tests/run.py:1` says it writes for `verify.mjs`, which exists in neither repo. It writes `/tmp/addon-out.json` (`tests/run.py:97`) that nothing reads. Nothing proves the site verifies a Lua HMAC. The site test only round-trips TS (`site:scripts/tests/addon-codec.test.ts:9-17`).
3. ~~**Import signatures are not verified.**~~ Fixed by A9 (2026-12-01): the addon checks Ed25519 on `link-ok` and `signups` with the key from the build config (`ADDON_SITE_PUBKEY`) and refuses unsigned or forged strings; a build without the key refuses them with a message. Until the owner sets the repo variable, release builds have no key (see `docs/workflow/07-open-questions.md` Q9).
4. **`signups` produced, barely consumed.** The addon now checks its signature and notes it, but the raid list in game comes from the feed (3.7); the paste flow could be retired by the site.
5. **`signup` v1, `attendance`, `kills` accepted, never produced.** No producer in `addon/` (sign-ups now go as `signup` v2, 3.5; loot as `loot` v1, 3.6). Their payloads are defined only by site readers (`site:src/app/calendar/actions.ts:38`, `site:src/lib/raids.ts:67,105`).
6. **Version 1 hard-coded.** `addon/Core.lua` (`ns.export` still signs v1 for gbank, recipes, ranks), `site:src/lib/ingest.ts:50`, `site:src/app/calendar/actions.ts:178`. The uploader now extracts each accepted pair (3.1) and logs the count of the others instead of skipping them silently.
7. **Duplicated constants.** ALPHA, MAX_STRING, MAX_DECODED in `site:src/lib/addon-codec.ts:6-9` and `uploader/core/src/envelope.rs:8-10`. Type list in `uploader/core/src/lib.rs:29`, the regex at `lib.rs:34`, and `site:src/app/api/uploader/ingest/route.ts:13`. The Lua decoder has no size limits (`addon/Codec.lua:178-187`).
8. **Rank-name limits disagree.** Addon: 160 bytes (`addon/Guild.lua:23`). Uploader: 160 bytes, guild 96 bytes (`uploader/core/src/ranks.rs:20-21`). Site envelope path: 40 chars, guild 64 (`site:src/lib/rank-names.ts:10,44`). `/ranks` endpoint: 32 chars (`site:src/lib/rank-names.ts:114`). A 33-40 char name is accepted in a `ranks` string but refused by `/ranks`.
9. **Two paths for rank names, one unsigned.** `/api/uploader/ranks` takes a block the uploader reads from SavedVariables, with no HMAC (`uploader/core/src/lib.rs:198-216`). The signed `ranks` string goes through ingest. Both end in `storeRankNames` (`site:src/lib/rank-sync.ts:26`, `site:src/lib/uploader.ts:81`).
10. **`/ranks` response shape drift.** Site sends `{stored: boolean}` (`site:src/lib/rank-sync.ts:27-28`); uploader tests use `{"stored":"stored"}` (`uploader/core/src/lib.rs:337`). The parser accepts both (`uploader/core/src/ranks.rs:403-408`).
11. **UI error map drift.** UI maps `site_refused` which the site never sends (`uploader/app/ui/upload-lines.js:118`). `bad_sig`, `not_linked`, `stale`, `unsupported_version` still show one generic line; the new addon sync codes (4.3) have their own sentences.
12. **Canonical JSON edge cases.** DEL (0x7F) is escaped by Lua (`addon/Codec.lua:14`) but not by `JSON.stringify` (`site:src/lib/addon-codec.ts:72`), so a tab name containing it fails with `bad_sig`. Invalid UTF-8 and `-0` also break. The Lua decoder has no surrogate pairs (`addon/Codec.lua:63-67`).
13. **`link` identity field mismatch.** The addon sends `char.realm` (`addon/Core.lua:20-23`); the site wants `char.surname` and falls back to `realm` (`site:src/app/settings/link/actions.ts:56`). A bad class gives the "too old or too new" message (`:61`).
14. **Fields sent but unused or unvalidated.** `recipes.skill` is ignored (`site:src/lib/crafting.ts:15-20`). Bad recipe ids are dropped, not refused (`:18`). `char.name`/`realm` in signed exports are never read. `envelope.addon` is optional in the TS type (`site:src/lib/ingest.ts:7`).
15. **Addon text points to a missing paste box.** `/cmd export` says paste on the "Bank or Crafting page" (`addon/Core.lua:170`). No recipes paste form exists; the crafting page says nothing needs pasting (`site:src/app/crafting/page.tsx:156`).
16. **Stale uploader comment.** `uploader/core/src/browser_auth.rs:7-11` says the site routes 404 and are "not deployed". They exist (`site:src/app/api/uploader/oauth/*/route.ts`).
17. **429 not handled on sign-in.** Preflight 429 becomes `NotDeployed` (`browser_auth.rs:236-239`); token 429 becomes `BadResponse` (`:442`). Ranks 413 becomes a retry (`ranks.rs:420`) and will repeat each pass.
18. **Ingest size check trusts the header.** `Content-Length` is checked but `req.json()` reads the full body (`site:src/app/api/uploader/ingest/route.ts:18-20`). `/logs` reads with a cap (`site:src/lib/uploader-log-rules.ts:53-68`).
19. **`pasteRaid` guesses the type.** Anything not starting `!BF:kills:` is treated as `attendance` (`site:src/app/calendar/actions.ts:164`).
20. **`/api/uploader/latest` is unused** by the uploader (section 4.2). Its contract has no client.
21. **Open risks from the addon sync contract** (owner): R-A the master looter is self-claimed (3.6.2); R-B loot recorded by
    the addon and the same loot later imported from TMB are separate rows until TMB is retired; R-C feed bodies list every
    linked character's GUID, name, class and level to every member; R-D a relay can delay or drop strings it carries (it
    can't change them); the receipts section shows what arrived.
22. ~~**The master looter's Bank / DE buttons only set the method.**~~ Fixed by the master-loot task (2026-12-02): Settings >
    Loot has a Banker and an Enchanter picked from guild members (mockup settings-loot, 3.8.2).
23. ~~**Master loot is proposed, not built on the site** (3.8).~~ Built on the site (C7 / X6, 2026-12-14): `loot` v2, the
    `wishlists` feed section, the `no_priority` entry error and public override reasons are live on both repos. As of 2026-12-15,
    `wishlists` is served and relayed to every guild member (`viewers` is optional and deprecated/ignored by current addons, kept
    by the site for older addons) and carries optional `window` during pre-deadline raid lock windows.

---

## 7. Golden fixtures (planned)

Generated in task A2: see `contract/golden/README.md` for how, and `contract/golden/MANIFEST.json` for the inventory and the files still pending (site-produced types, OAuth pairs, `stale` and `bad-envelope`). Strings use a fixed test secret (`11` x 32), `Player-1234-0ABCDEF1`, "Testchar", "Example Guild", fixed `t`.

Export strings (`contract/golden/strings/`), each a `.txt` (the string) plus `.json` (decoded envelope):

- `link.v1.txt`, `link.v1.json`
- `link.v2.txt`, `link.v2.json`, `link-kdf.v2.json` (key-derivation vectors, section 3.3.2), `bad/link-v2-bad-sig.txt`
- `link-ok.v1.txt`, `link-ok.v1.json` (signed with a test Ed25519 key; `link-ok.v1.pub.hex`)
- `gbank.v1.txt`, `gbank.v1.json`
- `gbank.v1.no-guild.txt`, `gbank.v1.no-guild.json`
- `recipes.v1.txt`, `recipes.v1.json`
- `ranks.v1.txt`, `ranks.v1.json`
- `signup.v1.txt`, `signup.v1.json`
- `attendance.v1.txt`, `attendance.v1.json`
- `kills.v1.txt`, `kills.v1.json`
- `signups.v1.txt`, `signups.v1.json`
- `signup.v2.set.txt/.json`, `signup.v2.withdraw.txt/.json`, `loot.v1.txt/.json`: made by the site (deflate stored blocks,
  so compare decoded canonical envelopes and HMACs, not body bytes); `tests/sync_test.py` R1/R2 make the same envelopes and
  signatures in Lua
- `loot.v2.txt/.json`: made by this repo until the site has a generator (3.8.7)
- `canonical.v1.json` (input object and expected canonical text, including non-ASCII and control chars)
- `secret.v1.hex` (the test HMAC secret)

Negative strings (`contract/golden/strings/bad/`):

- `bad-prefix.txt`, `unknown-type.txt`, `unsupported-version.txt`, `decode-failed.txt`, `too-large.txt`, `bad-envelope.txt`, `bad-sig.txt`, `stale.txt`

Feed (`contract/golden/feed/`): `feed.v1.json` (a whole officer's feed made by the site, every section signed with the test
key whose seed is the bytes 00..1f), `feed.v1.pub.hex` (its raw public key), `feed.v1.msg.txt` (the `raids` section's exact
signed bytes), `feed.v1.bad-sig.json` (the `raids` signature changed), `SITE-README.md` (the site's notes), and
`feed.v1.lua` (the Feed.lua the uploader writes for `feed.v1.json`, 3.7.5), `wishlists.v1.json` (one signed `wishlists`
section and its signed message, made by this repo, 3.8.5 and 3.8.7), and `wishlists.window.v1.json` (signed `wishlists` section
with optional `window` during a pre-deadline raid lock window, 3.8.5).

HTTP pairs (`contract/golden/http/<endpoint>/<case>.request.json` and `.response.json`):

- `oauth-authorize/`: `preflight`, `bad-query`, `rate-limited`, `no-session-redirect`
- `oauth-consent/`: `approve`, `deny`, `expired`, `invalid`, `forbidden`
- `oauth-switch/`: `switch`, `invalid`
- `oauth-token/`: `ok`, `invalid-grant`, `forbidden`, `rate-limited`
- `ingest/`: `ok-mixed-results`, `ok-skipped`, `duplicate`, `forbidden-gbank`, `unknown-type`, `bad-token`, `rate-limited`, `too-large`, `bad-request`, `sync-results`, `sync-final-results`
- `feed/`: `ok`, `same`, `bad-token`, `rate-limited`, `not-configured`
- `ranks/`: `stored`, `older`, `skipped-not-officer`, `other-guild`, `bad-ranks`, `bad-time`, `not-officer`, `not-on-roster`, `bad-token`, `rate-limited`
- `logs/`: `stored-token`, `stored-anonymous`, `bad-error-code`, `log-too-large`, `rate-limited`
- `addon-latest/`: `ok`, `not-published`
- `uploader-latest/`: `ok`, `not-published`
