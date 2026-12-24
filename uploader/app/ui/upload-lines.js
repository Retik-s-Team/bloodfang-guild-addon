/* Per-string ingest lines. The site's error text is shown as sent.
   A refusal does not mean the saved sign-in is dead. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.uploaderLines = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const TYPE_LABELS = {
    gbank: "Guild bank",
    recipes: "Recipes",
    signup: "Raid sign-up",
    signups: "Raid sign-up",
    loot: "Loot",
    link: "Character link",
    attendance: "Attendance",
    ranks: "Rank names",
  };

  const SENT_UNITS = {
    ranks: { one: "rank", many: "ranks" },
    gbank: { one: "item", many: "items" },
    recipes: { one: "recipe", many: "recipes" },
    loot: { one: "entry", many: "entries" },
  };

  const SENT_ORDER = ["ranks", "gbank", "recipes", "signup", "loot", "link"];

  /* Accepted lines: "accepted", "duplicate", "accepted 2", "accepted 2 (1 entry refused)" (a loot list). */
  const ACCEPTED_RE = /^(accepted|duplicate)( (\d+))?( \((\d+) entr(?:y|ies) refused(?:: ([a-zA-Z_, ]+))?\))?$/;
  /* A duplicate whose stored ingest row was rejected (C3): "duplicate (prior forbidden)". */
  const DUP_PRIOR_RE = /^duplicate \(prior ([a-zA-Z_]+)\)$/;
  /* A final sign-up refusal with the site's reason code: "refused level" or "refused dpsType". */
  const REFUSED_RE = /^refused(?: ([a-zA-Z_]+))?$/;

  /* The site's sign-up refusal codes (contract/SPEC.md 3.5.2, C5). */
  const SIGNUP_REASONS = {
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

  /* Per-entry loot refusal codes (contract/SPEC.md 3.6.4, 3.8.4, A14). */
  const LOOT_ENTRY_REASONS = {
    no_priority: "A winner had no wishlist priority for that decision.",
    unknown_winner: "A winner wasn't matched to a character on the site.",
    outside_event: "An entry's time was outside the raid night window.",
    superseded: "The site already has a newer edit for those entries.",
    duplicate: "Those entries were already recorded on the site.",
    bad_entry: "One or more loot entries couldn't be used by the site.",
    not_in_raid: "That character wasn't in that raid.",
    not_found: "That loot award wasn't found on the site.",
    same_holder: "That item is already recorded for that holder.",
  };

  /* "<type> skipped" or "<type> skipped (<code>)": the site chose not to use it (contract/SPEC.md 4.2).
     Neither sent nor refused, so it never makes "Couldn't send" or a card. */
  const SKIPPED = /^skipped( \([a-zA-Z_]+\))?$/;

  function partitionUploadLines(lines) {
    const accepted = [];
    const refused = [];
    const skipped = [];
    for (const line of lines || []) {
      const text = String(line);
      const sp = text.indexOf(" ");
      const ty = (sp === -1 ? text : text.slice(0, sp)).toLowerCase();
      const rest = sp === -1 ? "" : text.slice(sp + 1);
      const dp = DUP_PRIOR_RE.exec(rest);
      if (dp) {
        refused.push({ ty, error: dp[1] });
        continue;
      }
      const am = ACCEPTED_RE.exec(rest);
      if (am) {
        const applied = am[3] != null ? Number(am[3]) : null;
        const refusedEntries = am[5] != null ? Number(am[5]) : 0;
        if (ty === "loot" && applied === 0 && refusedEntries > 0) {
          const codes = am[6] ? am[6].split(",").map((c) => c.trim()).filter(Boolean) : [];
          if (codes.length) {
            for (const code of codes) refused.push({ ty, error: "entry_refused", reason: code });
          } else {
            refused.push({ ty, error: "entry_refused" });
          }
          continue;
        }
        accepted.push(text);
        continue;
      }
      if (SKIPPED.test(rest)) {
        skipped.push(text);
        continue;
      }
      const r = REFUSED_RE.exec(rest);
      if (r && r[1]) refused.push({ ty, error: "refused", reason: r[1] });
      else if (rest) refused.push({ ty, error: rest });
    }
    return { accepted, refused, skipped };
  }

  function typeOfLine(line) {
    return String(line).split(/\s+/)[0].toLowerCase();
  }

  function humanizeUploadLines(lines) {
    const labels = [];
    const seen = new Set();
    for (const line of partitionUploadLines(lines).accepted) {
      const ty = typeOfLine(line);
      const label = TYPE_LABELS[ty] || ty.replace(/_/g, " ");
      if (label === "?" || seen.has(label)) continue;
      seen.add(label);
      labels.push(label);
    }
    return labels.join(" · ");
  }

  function sentenceCase(s) {
    const t = String(s).trim();
    if (!t) return t;
    return t.charAt(0).toUpperCase() + t.slice(1);
  }

  function refusalSentence(ty, error, reason) {
    const e = String(error).trim();
    if (/\s/.test(e)) {
      const body = /[.!?]$/.test(e) ? e : `${e}.`;
      return sentenceCase(body);
    }
    if (e === "refused") {
      if (ty === "signup") {
        return Object.prototype.hasOwnProperty.call(SIGNUP_REASONS, reason)
          ? SIGNUP_REASONS[reason]
          : "The site didn't accept the sign-up.";
      }
      return "The site didn't accept this.";
    }
    if (e === "entry_refused") {
      return Object.prototype.hasOwnProperty.call(LOOT_ENTRY_REASONS, reason)
        ? LOOT_ENTRY_REASONS[reason]
        : "The site refused every entry in this loot list.";
    }
    if (e === "superseded") return "The site already has a newer change.";
    if (e === "no_event") return "The site found no raid night for this loot list.";
    if (e === "taken") return "That character is already linked to another account.";
    if (e === "rate_limited") return "The site asked us to slow down. Try again in an hour.";
    if (e === "not_allowed") {
      if (ty === "link") return "The link code isn't yours, was already used, or has expired. Make a new one in game.";
      return "The site didn't accept this.";
    }
    if (e === "bad_sig") return "The scan's signature didn't match. Relink the character on the site.";
    if (e === "not_linked") return "That character isn't linked to the site yet.";
    if (e === "stale") return "That scan is too old for the site to accept.";
    if (e === "unsupported_version") return "Update the addon and try again.";
    if (e === "server_error") return "The site hit an error. Try again later.";
    if (e === "site_refused" || e === "forbidden") {
      if (ty === "gbank") return "The site didn't accept the guild bank scan.";
      if (ty === "loot") return "Only an officer, the raid lead or the master looter can send a loot list.";
      if (ty === "link") return "The site doesn't let this account link characters.";
      return "The site didn't accept this.";
    }
    if (e === "bad_envelope") return "The site couldn't use this scan.";
    if (e === "unknown_type") return "The site doesn't take this kind of scan yet.";
    return "The site didn't accept this.";
  }

  function withSignInSaved(sentence) {
    return /this sign-in is still saved/i.test(sentence)
      ? sentence
      : `${sentence} This sign-in is still saved.`;
  }

  function refusalMessage(refused) {
    /* Two accounts on one PC can send the same refusal twice: show each sentence once, then the suffix once. */
    const sentences = [];
    for (const row of refused) {
      const sentence = refusalSentence(row.ty, row.error, row.reason);
      if (!sentences.includes(sentence)) sentences.push(sentence);
    }
    const message = withSignInSaved(sentences.join(" "));
    const all = (ty) => refused.every((row) => row.ty === ty);
    const title = refused.some((row) => row.ty === "gbank")
      ? "Couldn't send guild bank"
      : all("ranks")
        ? "Rank names not sent"
        : all("signup")
          ? "Sign-up not saved"
          : all("loot")
            ? "Loot list not saved"
            : all("link")
              ? "Character not linked"
              : "Some strings were not accepted";
    return { title, message, dropsToken: false };
  }

  function uploadFailureDropsToken(message) {
    return /rejected the uploader token/i.test(String(message));
  }

  function uploadFailureMessage(message) {
    const m = String(message || "").trim();
    if (/couldn'?t reach the site/i.test(m)) {
      return "Couldn't reach the site. This sign-in is still saved. The uploader will try again on its own.";
    }
    if (!m) return "Couldn't send. This sign-in is still saved.";
    return withSignInSaved(sentenceCase(/[.!?]$/.test(m) ? m : `${m}.`));
  }

  /* "Last checked" shows only when a later pass sent nothing (unix-second strings). */
  function showLastChecked(uploadAt, checkedAt) {
    const c = Number(checkedAt);
    if (!checkedAt || !Number.isFinite(c)) return false;
    const u = Number(uploadAt);
    return !uploadAt || !Number.isFinite(u) || c > u;
  }

  function formatUploadTime(raw, now, locale) {
    if (raw == null || raw === "" || raw === "—") return "Never";
    let d;
    if (typeof raw === "number" || /^\d{9,12}$/.test(String(raw).trim())) {
      d = new Date(Number(raw) * 1000);
    } else {
      d = new Date(raw);
    }
    if (Number.isNaN(d.getTime())) return String(raw);
    const opts = { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };
    const current = now ? new Date(now) : new Date();
    if (d.getFullYear() !== current.getFullYear()) opts.year = "numeric";
    return d.toLocaleString(locale, opts);
  }

  function formatStatus(opts) {
    const o = opts || {};
    if (o.sending) return "Sending…";
    if (o.failed) return "Couldn't send";
    if (o.checkedOnly) return "Nothing new to send";
    const accepted = o.acceptedCount;
    const refused = o.refusedCount || 0;
    if (typeof accepted === "number") {
      if (accepted === 0 && refused === 0) return "Nothing new to send";
      if (accepted === 0 && refused > 0) return "Couldn't send";
      return refused > 0 ? "Sent, with an error" : "Sent";
    }
    const raw = o.raw;
    if (raw == null || raw === "" || raw === "—" || raw === "Waiting for SavedVariables") return "Not uploaded yet";
    const m = String(raw).match(/^sent\s+(\d+)$/i);
    if (m) {
      const n = Number(m[1]);
      return n === 0 ? "Nothing new to send" : "Sent";
    }
    if (/^nothing new( to send)?$/i.test(String(raw))) return "Nothing new to send";
    if (String(raw).toLowerCase() === "ready") return "Not uploaded yet";
    return String(raw);
  }

  function sentLine(ty, n) {
    const label = TYPE_LABELS[ty] || String(ty).replace(/_/g, " ");
    const units = SENT_UNITS[ty];
    if (!units || n == null || !Number.isFinite(Number(n))) return label;
    const count = Number(n);
    const unit = count === 1 ? units.one : units.many;
    return `${label}: ${count} ${unit}`;
  }

  function countMap(counts) {
    const map = new Map();
    for (const row of counts || []) {
      if (!row) continue;
      const ty = String(row.ty || row.type || "").toLowerCase();
      const n = Number(row.n);
      if (!ty || !Number.isFinite(n)) continue;
      map.set(ty, (map.get(ty) || 0) + n);
    }
    return map;
  }

  function sentList(lines, counts) {
    const parts = partitionUploadLines(lines);
    const map = countMap(counts);
    const seen = new Set();
    const types = [];
    const entriesRefused = new Map();
    for (const line of parts.accepted) {
      const ty = typeOfLine(line);
      const m = ACCEPTED_RE.exec(String(line).slice(String(line).indexOf(" ") + 1));
      if (m && m[5]) entriesRefused.set(ty, (entriesRefused.get(ty) || 0) + Number(m[5]));
      if (!ty || ty === "?" || seen.has(ty)) continue;
      seen.add(ty);
      types.push(ty);
    }
    types.sort((a, b) => {
      const ia = SENT_ORDER.indexOf(a);
      const ib = SENT_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });
    return types.map((ty) => {
      const line = sentLine(ty, map.has(ty) ? map.get(ty) : null);
      const left = entriesRefused.get(ty);
      return left ? `${line} (${left} refused)` : line;
    });
  }

  function sentHeading(opts) {
    const o = opts || {};
    if (o.failed) return null;
    if (o.sending || o.checkedOnly) return "Last sent";
    return "What was sent";
  }

  return {
    TYPE_LABELS,
    SIGNUP_REASONS,
    showLastChecked,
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
  };
});
