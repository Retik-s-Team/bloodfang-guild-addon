# Golden fixtures

What the addon and the uploader put on the wire, as files. The site repo vendors this folder and proves it can
read every file (site plan P5.1). Rules: `../SPEC.md` section 5.2. Inventory: `MANIFEST.json`.

| Folder | What | Made by |
|---|---|---|
| `strings/` | export strings (`<type>.v<n>.txt`) and their decoded envelopes (`.json`), the canonical-JSON case, the test secret, and `bad/` strings with the error each must give (`bad/expected.json`) | `python tests/run.py --write-golden` (Lua 5.1 writes, LuaJIT must decode the same, Python re-checks decoding and HMAC) |
| `http/<endpoint>/<case>.request.json` | what the uploader sends | `WRITE_GOLDEN=1 cargo test -p guild-uploader-core golden` |
| `http/<endpoint>/<case>.response.json` | what the site answers (`status`, `body`) | written by hand from SPEC 4.2; the core test proves the uploader reads each as SPEC says, the site test proves the site sends it |
| `strings/signup.v2.*`, `strings/loot.v1.*` | the addon sync export strings, made by the **site** (deflate stored blocks, so compare decoded envelopes and HMACs, never body bytes) | copied unchanged from the site's addon sync golden; `tests/sync_test.py` R1/R2 prove the addon makes the same envelopes and signatures |
| `feed/feed.v1.json`, `feed.v1.bad-sig.json`, `feed.v1.msg.txt`, `feed.v1.pub.hex`, `SITE-README.md` | a whole `GET /api/uploader/feed` answer signed with the test Ed25519 key (seed bytes 00..1f), the key, the exact signed bytes of the `raids` section, and a copy with that signature broken | copied unchanged from the site; `tests/crypto_test.py` and `tests/sync_test.py` verify them in Lua |
| `feed/feed.v1.lua` | the Feed.lua the uploader writes for `feed.v1.json` (fetched 1764547200, addon `Guildaddon`, SPEC 3.7.5) | `tests/golden.py` `feed_lua`; the cargo golden test writes the same bytes |
| `strings/loot.v2.*`, `feed/wishlists.v1.json`, `feed/wishlists.window.v1.json` | the master-loot list (`loot` v2) and signed `wishlists` feed sections (post-deadline and during a raid lock `window`) with their signed messages (SPEC 3.8) | made by **this repo** (`python tests/run.py --write-golden`, `tests/golden.py` `LOOT_V2_P`, `WISHLISTS_BODY`, `WISHLISTS_WINDOW_BODY`) because the site has no generator for them yet (SPEC 3.8.7); `tests/ml_test.py` R13 proves `Loot.lua` makes that payload |

**Add-only.** Never edit, rename or delete an existing file here. A changed encoding is a new `v<n+1>` file; a changed
request or response is a new case. The previous version stays until the site has dropped it; only then may a PR
labelled `golden-break` remove it. `tests/golden-add-only.sh` enforces this in CI. `MANIFEST.json` is regenerated
whenever files are added: run the cargo command first, then `run.py --write-golden`.

Link v2 (`../SPEC.md` 3.3): `strings/link-kdf.v2.json` holds the key-derivation vectors (code, salt, PRK, lookup, secret,
signed text, signature, normalization cases) for the string in `strings/link.v2.txt`; `run.py` recomputes them in Python.

Test data only: the secret `"11" * 32`, `Player-4395-0ABCDEF1` (the site's files use `Player-1234-0ABCDEF1`), "Testchar",
"Example Guild", the test Ed25519 key above, fixed times. MANIFEST.json also lists the copied site files, so a changed byte
in any of them fails `run.py`.
