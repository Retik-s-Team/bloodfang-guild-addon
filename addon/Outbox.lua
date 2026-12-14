-- Outbox states (mockups f1/f2, contract/SPEC.md 3.4 and 3.7.7). Every signed string waits in `<Addon>DB.outbox` until the
-- uploader on this PC (or a guildmate's, by relay) posts it; the site's answer comes back as a receipt in the feed.
-- Draft (a loot list not marked ready yet: lives in Loot.lua) -> Pending -> Relayed (a guildmate holds it) or Sent (this
-- PC's uploader ran after it was saved) -> Accepted / Refused, plus Conflict (the site has a newer change) and Expired
-- (no receipt after 7 days). gbank, recipes and ranks entries keep their old shape and only show Pending / Sent.
local _, ns = ...
local outbox = {}
ns.outbox = outbox

local WEEK = 7 * 86400
local TRACKED = { signup = true, loot = true, link = true }
local WAITING = { Pending = true, Relayed = true, Sent = true, Conflict = true }
outbox.onChange = {}

local function db() return ns.db() end
local function now() return GetServerTime() end
local function changed() for _, fn in ipairs(outbox.onChange) do pcall(fn) end end

-- The envelope id of a string (decoded once).
local function envelopeId(s)
  local ok, ty, _, j = pcall(ns.decodeString, s)
  if ok and ty and type(j) == "table" and type(j.id) == "string" then return j.id end
end

-- Stores a new string under `key`, replacing what was there. meta: label, sub, group, guid, id, args. Every entry names
-- the character that signed it (guid) and this WoW account (db().account), so the uploader or the site can merge several
-- accounts' SavedVariables without doubt; the string itself carries its envelope id, so a merge is idempotent.
function outbox.put(key, ty, s, meta)
  meta = meta or {}
  local e = { type = ty, s = s, t = now(), id = meta.id or envelopeId(s), state = "Pending", label = meta.label, sub = meta.sub,
    group = meta.group, guid = meta.guid or UnitGUID("player"), args = meta.args, account = db().account }
  db().outbox[key] = e
  changed()
  return e
end

function outbox.get(key) return db().outbox[key] end
function outbox.drop(key) db().outbox[key] = nil changed() end

-- Applies the feed's receipts and the clock to every tracked entry (see the header). Returns how many changed.
function outbox.refresh()
  local list, n, t = db().outbox, 0, now()
  local fetched = ns.feed and ns.feed.uploaderHere and ns.feed.uploaderHere() and ns.feed.fetched() or nil
  local me = ns.feed and ns.feed.get and ns.feed.get("me")
  for key, e in pairs(list) do
    local before = e.state
    if TRACKED[e.type] then
      local r = e.id and ns.feed and ns.feed.receipt and ns.feed.receipt(e.id)
      if r then
        e.receiptAt = r.at
        if r.ok then
          e.state, e.applied, e.entries, e.error, e.reason = "Accepted", r.applied, r.entries, nil, nil
        elseif r.error == "superseded" then
          e.state, e.error, e.reason = "Conflict", r.error, r.reason
        else
          e.state, e.error, e.reason = "Refused", r.error, r.reason
        end
      elseif e.type == "link" then
        -- No receipts for links: the feed's `me.links` lists links of the last 7 days (mockup b3/b4). Only the uploader's
        -- own feed has `me`.
        if me and type(me.links) == "table" then
          for _, l in ipairs(me.links) do
            if l.guid == e.guid and tonumber(l.at) and l.at >= (e.t or 0) - 600 then e.state, e.receiptAt = "Accepted", l.at end
          end
        end
        -- Without the uploader `me` never arrives (it is never relayed), but the guild `chars` section does: it lists every
        -- linked character, with `linkedAt` once the site sends it. A character listed with a link time at or after the
        -- string was made is linked now; on an older site (no `linkedAt`) a listing counts only if the character wasn't
        -- listed before the string was made (a relink can't be told from the old link there, so it waits for `me`).
        if WAITING[e.state] and e.guid and ns.feed and ns.feed.linkedChar then
          local c = ns.feed.linkedChar(e.guid)
          if c then
            local at = tonumber(c.linkedAt)
            if at and at >= (e.t or 0) - 600 then e.state, e.receiptAt = "Accepted", at
            elseif not at and not e.listedBefore then e.state, e.receiptAt = "Accepted", now() end
          end
        end
      end
      if (e.state == "Pending" or e.state == "Sent") and fetched and fetched >= (e.t or 0) then e.state = "Sent" end
      if WAITING[e.state] and e.state ~= "Conflict" and t - (e.t or t) > WEEK then e.state, e.expiredAt = "Expired", t end
      if (e.state == "Accepted" or e.state == "Refused" or e.state == "Expired") and t - (e.expiredAt or e.receiptAt or e.t or t) > WEEK then
        list[key] = nil
      end
    elseif fetched and fetched >= (e.t or 0) then
      e.state = "Sent"
    end
    if list[key] and e.state ~= before then n = n + 1 end
  end
  if n > 0 then changed() end
  return n
end

-- Entries newest first, each with its key.
function outbox.list()
  local out = {}
  for key, e in pairs(db().outbox) do
    e.key = key
    e.state = e.state or "Pending"
    out[#out + 1] = e
  end
  table.sort(out, function(a, b) if (a.t or 0) ~= (b.t or 0) then return (a.t or 0) > (b.t or 0) end return a.key < b.key end)
  return out
end

-- Signup and loot strings waiting for the site (the Sync badge).
function outbox.waiting()
  local n = 0
  for _, e in pairs(db().outbox) do if TRACKED[e.type] and WAITING[e.state or "Pending"] then n = n + 1 end end
  return n
end

-- Strings a relay may carry: signup and loot only (never link), not yet answered.
function outbox.relayable()
  local out = {}
  for key, e in pairs(db().outbox) do
    if (e.type == "signup" or e.type == "loot") and (e.state == "Pending" or e.state == nil) then e.key = key out[#out + 1] = e end
  end
  table.sort(out, function(a, b) return (a.t or 0) < (b.t or 0) end)
  return out
end

-- A relay's ack ("OK <ids>"): only then is an entry Relayed. Returns how many entries it marked.
function outbox.markRelayed(id, to)
  local n = 0
  for _, e in pairs(db().outbox) do
    if e.id == id and (e.state == "Pending" or e.state == nil) then e.state, e.relayedTo, e.relayedAt = "Relayed", to, now() n = n + 1 end
  end
  changed()
  return n
end

-- The sync log (Sync page, Log tab): what happened to waiting strings, newest last, at most LOG_MAX lines, account-wide.
local LOG_MAX = 60
function outbox.log(text, tone)
  local d = db()
  d.syncLog = d.syncLog or {}
  d.syncLog[#d.syncLog + 1] = { t = now(), text = text, tone = tone }
  while #d.syncLog > LOG_MAX do table.remove(d.syncLog, 1) end
end
function outbox.logLines()
  local out, l = {}, db().syncLog or {}
  for i = #l, 1, -1 do out[#out + 1] = l[i] end
  return out
end

-- The site's sign-up refusal codes (SignupErr) as one sentence each.
local REASONS = {
  perm = "Your rank can't sign up for raids on the site.",
  group = "That raid isn't open for sign-ups any more.",
  static = "That raid has a fixed roster; an officer adds members.",
  char = "The site doesn't know this character as yours.",
  level = "The character must be level 60.",
  clash = "You're already signed up for another raid at that time.",
  one = "Another of your characters is already signed up for this raid.",
  spec = "That spec isn't one of this character's class.",
  role = "Pick a role for this raid: Tank, Healer or DPS.",
  dpsType = "Pick Melee or Ranged for this raid.",
  note = "The note is longer than 140 characters.",
  none = "There was no sign-up to withdraw.",
  save = "The site couldn't save it. Try again.",
}
local ERRORS = {
  superseded = "The site has a newer change for this.",
  refused = "The site refused it.",
  forbidden = "Only the master looter, the raid leader or an officer can send the loot list.",
  no_event = "The site found no raid night for this list.",
  bad_envelope = "The site couldn't read it.",
  taken = "That character is linked to another account.",
  not_allowed = "The link code isn't yours, was used, or expired. Get a new code on the site.",
}
function outbox.reasonText(e)
  if not e then return nil end
  if e.reason and REASONS[e.reason] then return REASONS[e.reason] end
  if e.error then return ERRORS[e.error] or ("The site answered " .. e.error .. ".") end
  if e.state == "Expired" then return "No answer from the site in 7 days." end
end
