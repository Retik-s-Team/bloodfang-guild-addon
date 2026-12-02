# Plan (addon and uploader)

Each task is one PR with **goal, read, deliver, acceptance**. Every task follows `05-verification.md` §4 and spec-first (AD5). ∥ = can run in parallel. **[Owner]** = only the owner can do it. Sizes: S ≤ half a day, M ≈ 1 day, L ≈ 2–3 days. Site tasks are `P<n>` in the site repo's `docs/workflow/06-plan.md`.

## Phase 0: Rules
| ID | Task | Size |
|---|---|---|
| A0.1 | **[Owner]** Read `contract/SPEC.md` and this folder; accept or answer `07-open-questions.md`; merge; close PR #8 with a link here. | – |
| A0.2 | **Agent files.** Read: `05-verification.md` §4–5, `01-decisions.md` AD6–AD7. Deliver: `AGENTS.md` (repo map, commands, rules), `CLAUDE.md` (`@AGENTS.md`), PR template. Acceptance: present; branding check green; AGENTS.md under 120 lines. | S |

## Phase 1: CI on every PR
| ID | Task | Size |
|---|---|---|
| A1.1 | **`ci.yml`.** Goal: every PR gets a fast verdict; native builds only when needed. Read: `05-verification.md` §3, `.github/workflows/*`. Deliver: path-filtered `branding`, `addon` (run.py + package-check), `core` (test), `ui` (node --test), `app` (test), `native` (the existing Windows/macOS build turned into a reusable `workflow_call` with `release: false|true`), `ci-ok`; read-only PR permissions; remove `pull_request:` from `uploader-app.yml`; tag workflows call the same jobs. Acceptance: a README-only PR runs only `branding` + `ci-ok` (< 1 min); a `Codec.lua` change runs `addon`; an uploader change runs `native`. **[Owner]** adds a `main` ruleset requiring `ci-ok`. *(2026-11-18, AD14: also the org conventions: `ready` step and labels, `timeout-minutes` everywhere, a `workflows` job; jobs stay on GitHub-hosted runners.)* | M |
| A1.2 ∥ | **Lint.** Deliver: `.luacheckrc` + luacheck in `addon`; `cargo fmt --check` and `clippy -D warnings` in `core` and `app`; fixes in this PR if small, else a first PR of fixes and then the blocking switch (no blanket `allow`s). `dependabot.yml`. Acceptance: all three linters blocking and green. | S–M |

## Phase 2: The contract is tested
| ID | Task | Size |
|---|---|---|
| A2 | **Golden fixtures.** Goal: this repo publishes exactly what it produces. Read: `contract/SPEC.md` (all), `tests/run.py`, `uploader/core/src/{envelope,ranks,log,http}.rs`. Deliver: `contract/golden/exports/<type>-v<n>.txt` + `.json` for every type the addon produces (`link`, `gbank`, `recipes`, `ranks`) and the site produces for the addon (`link-ok`, `signups`), generated from fixed inputs; `contract/golden/uploader/<endpoint>.request.json` / `.response.json` from a `cargo test` with a fixed clock; `reasons.json`; `MANIFEST.json`; `run.py --write-golden`; `run.py` and the cargo test fail on drift; the add-only rule with the `golden-break` label; remove the `/tmp/addon-out.json` write; repoint every `export-format.md` reference in this repo to `contract/SPEC.md`. Acceptance: golden files committed; changing one byte of `Codec.lua` output fails `addon` with the file named; editing an existing golden file fails without the label. Unblocks site P5.1. | M |
| A2.1 | **Contract gaps.** Read: `contract/SPEC.md` §6. Deliver: for each gap that is this repo's side, a fix with a test or a line in `07-open-questions.md`: version hard-coding (one constant per side; the uploader reports unknown versions instead of skipping silently), rank-name limits aligned with the site (owner picks the number, Q3), the UI reason map regenerated from `reasons.json`, Lua decoder size limits, DEL/surrogate canonical-JSON cases, stale comments. Acceptance: every §6 item is fixed, moved to a site task, or listed as an open question. | M |

## Phase 3: In-game testing with wowless
| ID | Task | Size |
|---|---|---|
| A3 ∥ | **API check (cheap, no emulator).** Read: wowless `data/products/wowf/{apis,events,globals}.yaml` at a pinned commit. Deliver: `tests/api-check.py`: parse `addon/*.lua` (excluding `Libs/`) for global calls, `C_*` namespaces and `RegisterEvent` names, and fail on any not in the wowless data (with an allow-list file for the addon's own globals); the pinned wowless commit in `tests/wowless/VERSION`. Acceptance: green on `main`; a misspelled API in a scratch commit fails with file:line. | S |
| A4 | **wowless harness (AD8).** Read: `01-decisions.md` AD8, `05-verification.md` §2.4, wowless README and `bin/run.sh`. Deliver: `tests/wowless/Dockerfile` (wowless at the pinned commit), cached in CI; `tests/wowless/run.sh` (build the addon zip with test config, run `wowless run -p wowf --addondir …`); scenario files per §2.4 with their own assertions; error attribution (addon file in the stack = fail; wowless-only stack = annotation); the `wowless` CI job. **Timebox: 3 days.** Acceptance: all scenarios run in CI in < 5 min with cache; a deliberate `nil` call in `Bank.lua` fails the bank scenario. If the timebox ends first: the job lands non-blocking, a report of what failed is added to `07-open-questions.md`, and the remaining scenarios move to `run.py` stubs. | L |

## Phase 4: Uploader HTTP, UI and native
| ID | Task | Size |
|---|---|---|
| A5 ∥ | **HTTP contract tests** (after A2). Read: `05-verification.md` §2.5–2.6, `contract/SPEC.md` §4. Deliver: `wiremock` tests for every endpoint and error class, OAuth sequence, `reasons.json` shared with the UI, update-check tests with recorded release JSON. Acceptance: every row of SPEC §4.2 has a test; 429 on sign-in and 413 on `/ranks` behave as SPEC §5.2 says after A2.1. | M |
| A6 ∥ | **Uploader UI tests** (AD11). Deliver: `uploader/app/ui/e2e/` (Playwright pinned, Chromium), `fake-tauri.js`, one test per state with ARIA snapshot and the window-fit layout check, in the `ui` job; step summary. Acceptance: green; removing a button from one state fails exactly that test with a YAML diff. | M |
| A7 | **Native smoke** (AD12). Deliver: `--smoke` flag in the app writing state JSON and exiting 0; assertions in the `native` job on Windows (extend `launch-smoke.ps1`) and macOS (`launch-smoke.sh`); `docs/testing/native-checklist.md` for the rest. Acceptance: both OS jobs assert on the JSON; a broken window title fails. | M |
| A8 | **In-game release checklist** (AD13): `docs/testing/in-game-checklist.md` (only what wowless can't do), release PR section. Acceptance: under 15 steps, each with an expected result. | XS |
| A9 | **Import signatures** (SPEC §6 gap 3; the owner's 2026-11-04 deferral). Deliver: ship the site's public key in the build config and verify Ed25519 on `link-ok` before replacing a secret, with a Lua implementation tested against site-generated golden strings. **[Owner]** decides when (Q2). *Done with A14 (2026-12-01): `addon/Crypto.lua` (SHA-512, Ed25519, sliced jobs), RFC 8032 vectors and the site feed golden in `tests/crypto_test.py`; `link-ok` and `signups` verified with `ADDON_SITE_PUBKEY` (Q9). Not run in wowless (Q2's default said after A4).* | M |

## Fixes
| ID | Task | Size |
|---|---|---|
| A10 | **Recipes on the WoW Forever client** (site P5.5; the owner, 2026-11-17: `Recipes.lua:29: attempt to call a nil value`, seen 14 times). Cause: that client (interface 16001) has `C_TradeSkillUI` only, no `GetTradeSkillLine` and the other old trade skill globals. Deliver: scan through `C_TradeSkillUI` when the old globals are absent; skip linked, guild and NPC windows; retry while the list loads; Classic Era unchanged; `run.py` cases for both APIs. Acceptance: the cases fail on `main` with the in-game error and pass after. | S |
| A11 | **Guild bank on the WoW Forever client** (the owner, 2026-11-19: opening the guild bank prints nothing and `export` finds nothing, on a linked character). Cause: that client opens the bank with `PLAYER_INTERACTION_MANAGER_FRAME_SHOW` (`Enum.PlayerInteractionType.GuildBanker`); `GUILDBANKFRAME_OPENED`/`_CLOSED` are still known events but never fire. Deliver: capture on the interaction-manager events, keep the old ones where they exist, register only events the client knows; capture when a character is linked while the bank is open; `export` says why nothing is there. Acceptance: `run.py` cases fail on `main` and pass after. | S |
| A12 | **One-click app update on Windows** (the owner, 2026-11-20: Update now opened the setup wizard, which uninstalled and reinstalled the app). Deliver: run the verified installer with the Tauri NSIS update flags (`/P /UPDATE /R`), exit the app so its files aren't locked, let the installer start the new version; wait for a running upload first; keep the SHA-256 and signature checks as they are; check in the Windows build that the generated installer reads those flags. Acceptance: unit tests for the arguments and the launch (no installer runs in CI); the owner's manual update from the previous version shows no installer pages. Automatic background updates: proposed in the PR, the owner decides. | S |
| A13 | **Link v2: two hand-offs** (the owner, 2026-11-21: drop the `link-ok` import from linking without weakening security). Deliver: `contract/SPEC.md` §3.3 (code, HKDF-SHA256 derivation, signature, state rule, site steps, compatibility, threat comparison), AD15, golden `link.v2` and `link-kdf.v2.json` vectors, addon `link` v2 with v1 kept; the site follows in its own PR. Acceptance: `run.py` cases fail on `main` and pass after; the vectors match a Python (and Node) derivation written from the SPEC; existing golden files unchanged. | M |

## Addon sync
| ID | Task | Size |
|---|---|---|
| A14 | **Addon sync** (site P6.3 built first; owner 2026-11-30). Read: `contract/SPEC.md` 3.3.9-3.7, the addon UI mockups v1 and the owner's answers Q1-Q10 (all option A). Deliver: the site's addon sync contract moved into SPEC and its golden files copied; Lua SHA-512 / Ed25519 (A9); `signup` v2 and `loot` v1 producers and outbox states; link v2 into the outbox; Feed.lua reader with the 3.7.3 rules and a cache; guild relay (3.7.6); the window and frames a-f1 plus Settings; the uploader extracts the new types, reads the new result fields, fetches the feed and writes Feed.lua; harness renders for review (`tools/render/`). Acceptance: `tests/sync_test.py`, `crypto_test.py`, `ui_test.py` (through `run.py`), the cargo tests and `node --test` green; golden add-only. *Built 2026-12-01 on `feat/addon-sync`; nothing verified in game or natively.* | L |

## Master loot
| ID | Task | Size |
|---|---|---|
| A15 | **Master loot by the loot rules** (rules sections 6 and 8-11; mockups addon-loot-v1; owner 2026-12-02). Read: `contract/SPEC.md` 3.6-3.8, the rules draft, the mockups and their notes. Deliver: `addon/MasterLoot.lua` (rank line of present raid members with priority, Roll / Pass rounds with tie rerolls, pass and timeout, MS / OS with the override and its required reason, council, Bank / Disenchant to the Settings > Loot characters, the priority rule, the outcome override); raid addon messages and the raid-chat fallback; the raider prompt (countdown, minimize, no close) and notes; the popup (e, e2, e-pass*), tracker (d2, d2-override), Review & send (d3) and Settings > Loot; `loot` v2 producer, SPEC 3.8, golden `loot.v2` and `wishlists.v1`; uploader and relay take `loot` v2. Acceptance: `tests/ml_test.py` R1-R16 and `ui_test.py` R-UI1-6 (through `run.py`) fail on `main` and pass after, existing golden files unchanged, cargo tests for `VERSIONS`. *Built 2026-12-02 on `feat/master-loot-rolls`; not verified in game; the site must build 3.8.4 before an addon release (Q14).* | L |

## Order
```
A0.2 → A1.1 → A1.2
A1.1 → A2 → (A2.1 ∥ A5 ∥ site P5.1)
A1.1 → A3 → A4
A1.1 → A6;  A1.1 → A7;  A8 any time;  A9 when the owner says;  A10, A11, A12, A13 any time
site P6.3 → A14 (includes A9)
A14 → A15 → site 3.8.4 (loot v2, wishlists section) → addon release with master loot
```
Before Tuesday 13:00 (Claude Code only): A0.2, A1.1, A1.2, A2 are realistic.

## Model guidance
Most capable model for A2, A4, A9 and reviews; a cheaper one is fine for A1.2, A3, A8.
