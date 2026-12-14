const assert = require("assert");
const {
  partitionUploadLines,
  humanizeUploadLines,
  refusalMessage,
  uploadFailureDropsToken,
  uploadFailureMessage,
  formatUploadTime,
  formatStatus,
  sentLine,
  sentList,
  sentHeading,
  showLastChecked,
} = require("./upload-lines.js");

const mixed = partitionUploadLines([
  "gbank site_refused",
  "recipes accepted",
]);
assert.deepStrictEqual(mixed.refused, [{ ty: "gbank", error: "site_refused" }]);
assert.deepStrictEqual(mixed.accepted, ["recipes accepted"]);
assert.strictEqual(humanizeUploadLines(["gbank site_refused", "recipes accepted"]), "Recipes");

const bank = refusalMessage(mixed.refused);
assert.strictEqual(bank.dropsToken, false);
assert.strictEqual(bank.title, "Couldn't send guild bank");
assert.match(bank.message, /The site didn't accept the guild bank scan\./);
assert.match(bank.message, /still saved/);
assert.doesNotMatch(bank.message, /site_refused/);
assert.doesNotMatch(bank.message, /Officer/);
assert.doesNotMatch(bank.message, /Recipes/);

const own = refusalMessage([{ ty: "recipes", error: "site_refused" }]);
assert.strictEqual(own.title, "Some strings were not accepted");
assert.match(own.message, /The site didn't accept this\./);
assert.doesNotMatch(own.message, /site_refused/);
assert.doesNotMatch(own.message, /Officer/);
assert.strictEqual(own.dropsToken, false);

// Two accounts on one PC: the same refusal shows once, and the suffix once.
const twoRanks = refusalMessage(partitionUploadLines(["ranks forbidden", "ranks forbidden"]).refused);
assert.strictEqual(twoRanks.title, "Rank names not sent");
assert.strictEqual(twoRanks.message, "The site didn't accept this. This sign-in is still saved.");

const twoKinds = refusalMessage([
  { ty: "gbank", error: "forbidden" },
  { ty: "recipes", error: "bad_envelope" },
]);
assert.strictEqual(twoKinds.title, "Couldn't send guild bank");
assert.strictEqual(
  twoKinds.message,
  "The site didn't accept the guild bank scan. The site couldn't use this scan. This sign-in is still saved.",
);

const repeatedText = refusalMessage([
  { ty: "ranks", error: "Rank names need a Guild Master or officer character linked" },
  { ty: "ranks", error: "Rank names need a Guild Master or officer character linked" },
]);
assert.strictEqual(
  repeatedText.message,
  "Rank names need a Guild Master or officer character linked. This sign-in is still saved.",
);

assert.deepStrictEqual(partitionUploadLines(["gbank duplicate"]).refused, []);
assert.strictEqual(uploadFailureDropsToken("the site rejected the uploader token; make a new one"), true);
assert.strictEqual(uploadFailureDropsToken("The site didn't accept the guild bank scan. This sign-in is still saved."), false);
assert.strictEqual(uploadFailureDropsToken("Sign in again with a Discord account that has the right role."), false);
assert.strictEqual(
  uploadFailureMessage("couldn't reach the site: example.invalid: Connection Failed"),
  "Couldn't reach the site. This sign-in is still saved. The uploader will try again on its own.",
);

console.log("upload-lines.test.js ok");

// Rank names and version A copy
{
  const api = require("./upload-lines.js");
  assert.strictEqual(api.humanizeUploadLines(["ranks accepted"]), "Rank names");
  assert.strictEqual(api.sentLine("ranks", 5), "Rank names: 5 ranks");
  assert.strictEqual(api.sentLine("ranks", 1), "Rank names: 1 rank");
  assert.strictEqual(api.sentLine("gbank", 214), "Guild bank: 214 items");
  assert.strictEqual(api.sentLine("recipes", 93), "Recipes: 93 recipes");
  assert.deepStrictEqual(
    api.sentList(
      ["recipes accepted", "gbank accepted", "ranks accepted"],
      [{ ty: "recipes", n: 93 }, { ty: "gbank", n: 214 }, { ty: "ranks", n: 5 }],
    ),
    ["Rank names: 5 ranks", "Guild bank: 214 items", "Recipes: 93 recipes"],
  );
  const parts = api.partitionUploadLines(["ranks Rank names need a Guild Master or officer character linked"]);
  assert.strictEqual(parts.accepted.length, 0);
  const note = api.refusalMessage(parts.refused);
  assert.strictEqual(note.title, "Rank names not sent");
  assert.strictEqual(note.message, "Rank names need a Guild Master or officer character linked. This sign-in is still saved.");
  assert.strictEqual(note.dropsToken, false);
  assert.strictEqual(api.showLastChecked("100", "200"), true);
  assert.strictEqual(api.showLastChecked("200", "200"), false);
  assert.strictEqual(api.showLastChecked(null, "200"), true);
  assert.strictEqual(api.showLastChecked("100", null), false);

  const now = Date.parse("2026-11-10T20:00:00-08:00");
  const loc = "en-US";
  assert.strictEqual(formatUploadTime(null), "Never");
  assert.strictEqual(formatUploadTime(""), "Never");
  // Local wall time, no zone label, no relative phrases. Year only when it is not the current year.
  // 1794356280 / 1794348240 are the mockup instants (4:18 PM and 2:04 PM Pacific on 10 Nov 2026).
  const expectLocal = (raw, withYear) => {
    const d = new Date(Number(raw) * 1000);
    const opts = { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };
    if (withYear) opts.year = "numeric";
    return d.toLocaleString(loc, opts);
  };
  assert.strictEqual(formatUploadTime("1794356280", now, loc), expectLocal("1794356280", false));
  assert.strictEqual(formatUploadTime("1794348240", now, loc), expectLocal("1794348240", false));
  assert.strictEqual(formatUploadTime("1762820280", now, loc), expectLocal("1762820280", true));
  assert.doesNotMatch(formatUploadTime("1794356280", now, loc), /Just now|ago|Yesterday|\bPST\b|\bGMT\b|\bUTC\b|timeZoneName/);

  assert.strictEqual(formatStatus({ raw: null }), "Not uploaded yet");
  assert.strictEqual(formatStatus({ raw: "Waiting for SavedVariables" }), "Not uploaded yet");
  assert.strictEqual(formatStatus({ sending: true }), "Sending…");
  assert.strictEqual(formatStatus({ failed: true }), "Couldn't send");
  assert.strictEqual(formatStatus({ checkedOnly: true, raw: "sent 2" }), "Nothing new to send");
  assert.strictEqual(formatStatus({ acceptedCount: 3, refusedCount: 0 }), "Sent");
  assert.strictEqual(formatStatus({ acceptedCount: 2, refusedCount: 1 }), "Sent, with an error");
  assert.strictEqual(formatStatus({ raw: "sent 1" }), "Sent");
  assert.strictEqual(formatStatus({ raw: "nothing new" }), "Nothing new to send");
  assert.strictEqual(sentHeading({}), "What was sent");
  assert.strictEqual(sentHeading({ checkedOnly: true }), "Last sent");
  assert.strictEqual(sentHeading({ sending: true }), "Last sent");
  assert.strictEqual(sentHeading({ failed: true }), null);
}

// Addon sync (contract/SPEC.md 4.3): signup, loot and link results, and the final codes.
{
  const api = require("./upload-lines.js");
  assert.strictEqual(api.TYPE_LABELS.signup, "Raid sign-up");
  assert.strictEqual(api.TYPE_LABELS.loot, "Loot");
  assert.strictEqual(api.TYPE_LABELS.link, "Character link");

  const lines = [
    "signup refused level",
    "loot accepted 2 (1 entry refused)",
    "link taken",
    "signup accepted",
    "link accepted",
  ];
  const parts = api.partitionUploadLines(lines);
  assert.deepStrictEqual(parts.accepted, ["loot accepted 2 (1 entry refused)", "signup accepted", "link accepted"]);
  assert.deepStrictEqual(parts.refused, [
    { ty: "signup", error: "refused", reason: "level" },
    { ty: "link", error: "taken" },
  ]);
  assert.strictEqual(api.humanizeUploadLines(lines), "Loot · Raid sign-up · Character link");
  assert.deepStrictEqual(
    api.sentList(lines, [{ ty: "loot", n: 2 }]),
    ["Raid sign-up", "Loot: 2 entries (1 refused)", "Character link"],
  );
  assert.deepStrictEqual(api.sentList(["loot accepted 1 (3 entries refused)"], [{ ty: "loot", n: 1 }]), ["Loot: 1 entry (3 refused)"]);
  assert.deepStrictEqual(api.sentList(["loot accepted 0"], [{ ty: "loot", n: 0 }]), ["Loot: 0 entries"]);
  assert.strictEqual(api.formatStatus({ acceptedCount: parts.accepted.length, refusedCount: parts.refused.length }), "Sent, with an error");

  const one = (line) => api.refusalMessage(api.partitionUploadLines([line]).refused);
  const reasons = {
    perm: "This character's rank can't sign up for raids.",
    group: "That raid isn't open for sign-ups.",
    static: "That raid has a fixed roster. Ask an officer.",
    char: "That character isn't linked to your account on the site.",
    level: "Only level 60 characters can sign up.",
    clash: "You're already signed up for a raid in the same instance at that time.",
    one: "Another of your characters is already signed up for that raid.",
    spec: "That spec doesn't belong to the character's class.",
    role: "Pick a role for this raid: Tank, Healer or DPS.",
    dpsType: "Pick Melee or Ranged for this raid.",
    note: "The note is too long (140 characters at most).",
    none: "There was no sign-up to withdraw.",
    save: "The site couldn't save the sign-up. Try again later.",
  };
  assert.deepStrictEqual(Object.keys(api.SIGNUP_REASONS).sort(), Object.keys(reasons).sort());
  for (const [code, sentence] of Object.entries(reasons)) {
    const note = one(`signup refused ${code}`);
    assert.strictEqual(note.title, "Sign-up not saved");
    assert.strictEqual(note.message, `${sentence} This sign-in is still saved.`, code);
    assert.strictEqual(note.dropsToken, false);
    assert.doesNotMatch(note.message, /refused/);
  }
  // An unknown or missing reason, and odd codes that look like object keys, fall back to a plain sentence.
  assert.strictEqual(one("signup refused").message, "The site didn't accept the sign-up. This sign-in is still saved.");
  assert.strictEqual(one("signup refused brand_new").message, "The site didn't accept the sign-up. This sign-in is still saved.");
  assert.strictEqual(one("signup refused constructor").message, "The site didn't accept the sign-up. This sign-in is still saved.");
  assert.strictEqual(one("loot refused").message, "The site didn't accept this. This sign-in is still saved.");

  const cases = [
    ["signup superseded", "Sign-up not saved", "The site already has a newer change."],
    ["loot superseded", "Loot list not saved", "The site already has a newer change."],
    ["loot no_event", "Loot list not saved", "The site found no raid night for this loot list."],
    ["link taken", "Character not linked", "That character is already linked to another account."],
    ["link rate_limited", "Character not linked", "The site asked us to slow down. Try again in an hour."],
    ["link not_allowed", "Character not linked", "The link code isn't yours, was already used, or has expired. Make a new one in game."],
    ["loot forbidden", "Loot list not saved", "Only an officer, the raid lead or the master looter can send a loot list."],
    ["link forbidden", "Character not linked", "The site doesn't let this account link characters."],
    ["signup forbidden", "Sign-up not saved", "The site didn't accept this."],
  ];
  for (const [line, title, sentence] of cases) {
    const note = one(line);
    assert.strictEqual(note.title, title, line);
    assert.strictEqual(note.message, `${sentence} This sign-in is still saved.`, line);
    assert.doesNotMatch(note.message, /superseded|no_event|rate_limited|not_allowed|_/, line);
    assert.strictEqual(note.dropsToken, false);
  }
  // Mixed types keep the general title; guild bank still wins.
  assert.strictEqual(one("recipes taken").title, "Some strings were not accepted");
  const mixedSync = api.refusalMessage(api.partitionUploadLines(["signup superseded", "link taken"]).refused);
  assert.strictEqual(mixedSync.title, "Some strings were not accepted");
  assert.strictEqual(mixedSync.message, "The site already has a newer change. That character is already linked to another account. This sign-in is still saved.");
  assert.strictEqual(api.refusalMessage(api.partitionUploadLines(["gbank forbidden", "loot no_event"]).refused).title, "Couldn't send guild bank");
}
console.log("upload-lines.test.js addon sync ok");

{
  /* R3: a row the site skipped on purpose ("ranks skipped (not_officer)") is neither sent nor refused. */
  const only = partitionUploadLines(["ranks skipped (not_officer)", "ranks skipped"]);
  assert.deepStrictEqual(only.accepted, []);
  assert.deepStrictEqual(only.refused, []);
  assert.deepStrictEqual(only.skipped, ["ranks skipped (not_officer)", "ranks skipped"]);
  assert.strictEqual(
    formatStatus({ acceptedCount: only.accepted.length, refusedCount: only.refused.length }),
    "Nothing new to send",
  );
  assert.deepStrictEqual(sentList(["ranks skipped (not_officer)"], []), []);
  assert.strictEqual(humanizeUploadLines(["ranks skipped (not_officer)"]), "");

  const mixedSkip = partitionUploadLines(["gbank accepted", "ranks skipped (not_officer)"]);
  assert.deepStrictEqual(mixedSkip.accepted, ["gbank accepted"]);
  assert.deepStrictEqual(mixedSkip.refused, []);
  assert.strictEqual(
    formatStatus({ acceptedCount: mixedSkip.accepted.length, refusedCount: mixedSkip.refused.length }),
    "Sent",
  );

  /* Old lines are unchanged: a real officer refusal still makes the card. */
  const refusedRanks = partitionUploadLines(["ranks Rank names need a Guild Master or officer character linked"]);
  assert.deepStrictEqual(refusedRanks.skipped, []);
  assert.strictEqual(refusedRanks.refused.length, 1);
  assert.strictEqual(refusalMessage(refusedRanks.refused).title, "Rank names not sent");
  assert.strictEqual(
    formatStatus({ acceptedCount: 0, refusedCount: refusedRanks.refused.length }),
    "Couldn't send",
  );

  /* A14: loot with 0 applied and refused entries is shown as refused with reasons, never "Sent". */
  const allRefused = partitionUploadLines(["loot accepted 0 (2 entries refused: no_priority, unknown_winner)"]);
  assert.deepStrictEqual(allRefused.accepted, []);
  assert.deepStrictEqual(allRefused.refused, [
    { ty: "loot", error: "entry_refused", reason: "no_priority" },
    { ty: "loot", error: "entry_refused", reason: "unknown_winner" },
  ]);
  assert.strictEqual(
    formatStatus({ acceptedCount: allRefused.accepted.length, refusedCount: allRefused.refused.length }),
    "Couldn't send",
  );
  const allRefMsg = refusalMessage(allRefused.refused);
  assert.strictEqual(allRefMsg.title, "Loot list not saved");
  assert.match(allRefMsg.message, /no wishlist priority/);
  assert.match(allRefMsg.message, /wasn't matched to a character/);

  /* A14: not_allowed only blames the link code for link strings; bad_sig/stale/not_linked get clear copy. */
  const nonLinkNotAllowed = refusalMessage(partitionUploadLines(["gbank not_allowed"]).refused);
  assert.doesNotMatch(nonLinkNotAllowed.message, /link code/i);
  assert.match(refusalMessage(partitionUploadLines(["loot bad_sig"]).refused).message, /Relink/);
  assert.match(refusalMessage(partitionUploadLines(["loot duplicate (prior forbidden)"]).refused).message, /Only an officer/);
}
