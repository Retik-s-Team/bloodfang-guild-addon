# Addon sync golden files (generated: do not edit)

Made by the site (`npm run gen:addon-sync-golden`, `scripts/addon-sync-golden.ts`) for docs/workflow/addon-sync-contract.md §9;
checked byte for byte by `scripts/tests/addon-sync-golden.test.ts`. The addon repo copies them into its `contract/golden/`.

- `signup.v2.set`, `signup.v2.withdraw`, `loot.v1`: `.txt` is the export string, `.json` its decoded envelope. Signed with
  the test secret `11` x 32 (HMAC-SHA256 over canonical JSON without `sig`). The strings use deflate stored blocks.
- `feed.v1.json`: a whole `GET /api/uploader/feed` response, every section signed with the Ed25519 test key whose seed is the bytes
  00 01 … 1f; `feed.v1.pub.hex` is its raw 32-byte public key; `feed.v1.msg.txt` the exact bytes signed for the `raids` section
  (no trailing newline). `feed.v1.bad-sig.json` is the same feed with the `raids` signature's last hex digit changed: a reader drops
  that section.
