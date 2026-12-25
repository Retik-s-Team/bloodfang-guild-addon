-- Site feed (contract/SPEC.md 3.7): sections the uploader wrote to Feed.lua (`<Addon>Feed`, read at login and
-- /reload only) or a guildmate relayed, each Ed25519-signed by the site. Reader rules (3.7.3): the key is the one shipped
-- in this build (`ns.sitePubKey`) and the feed's kid must match it; rev = sha256(body)[1..16]; a `chars:` section only for
-- the character it lists (never relayed or cached for another); the newest `t` per name wins; each (name, rev) is verified
-- once. Verification runs in slices over frames (mockup risk R5) and verified sections are cached in SavedVariables.
local ADDON, ns = ...
local feed = {}
ns.feed = feed

local FRESH, AGING = 2 * 3600, 24 * 3600
local HERE_WINDOW = 20 * 60 -- Feed.lua written this long before login: the uploader runs on this PC
ns.VERIFY_BUDGET = ns.VERIFY_BUDGET or 1000 -- field multiplications per frame (Crypto.lua ns.ed25519Job): about 0.13 ms under LuaJIT

local sections = {}   -- name -> verified section for this character
local parsed = {}     -- name -> { rev, data }
local queue = {}      -- verification jobs { s, from, job }
local pumping = false
local loginAt
feed.onChange = {}
feed.newerAnnounced = false
feed.file = nil       -- { fetched, kid } of Feed.lua, when it was there at login
local confirmed = {}  -- name -> true: the Feed.lua read at login carried this section (current as of its `fetched`)

local function db() return ns.db() end
local function now() return GetServerTime() end
local function guid() return UnitGUID("player") end
local function changed() for _, fn in ipairs(feed.onChange) do pcall(fn) end end

function feed.available() return ns.sitePubKey ~= "" and ns.ed25519Job ~= nil end
function feed.kid() return feed.available() and ns.toHex(ns.sha256(ns.fromHex(ns.sitePubKey))):sub(1, 16) or nil end
function feed.message(s) return "BF-FEED-1\n" .. s.name .. "\n" .. s.scope .. "\n" .. string.format("%d", s.t) .. "\n" .. s.body end

-- The GUIDs a `chars:` scope lists, or nil for `guild`.
local function scopeGuids(scope)
  local list = scope:match("^chars:(.+)$")
  if not list then return nil end
  local out = {}
  for g in list:gmatch("[^,]+") do out[g] = true end
  return out
end

local function validScope(scope)
  if scope == "guild" then return true end
  local list = type(scope) == "string" and scope:match("^chars:(.+)$")
  if not list then return false end
  for g in (list .. ","):gmatch("([^,]*),") do
    if not g:match("^Player%-%d+%-%x+$") then return false end
  end
  return true
end

local function valid(s)
  return type(s) == "table" and type(s.name) == "string" and s.name:match("^[a-z]+$") and #s.name <= 32
    and validScope(s.scope)
    and type(s.rev) == "string" and s.rev:match("^%x+$") and #s.rev == 16
    and type(s.sig) == "string" and s.sig:match("^%x+$") and #s.sig == 128
    and type(s.body) == "string" and s.body:sub(1, 1) == "{"
    and type(s.t) == "number" and s.t > 0 and s.t == math.floor(s.t)
end

local function vkey(s) return s.name .. "." .. s.rev end

local function store(s, from)
  local rec = { name = s.name, scope = s.scope, rev = s.rev, t = s.t, sig = s.sig, body = s.body, from = from, at = now() }
  sections[s.name] = rec
  parsed[s.name] = nil
  local d = db()
  if s.scope == "guild" then
    d.feedCache.guild[s.name] = rec
  else
    local g = guid()
    d.feedCache.chars[g] = d.feedCache.chars[g] or {}
    d.feedCache.chars[g][s.name] = rec
  end
  d.verified[vkey(s)] = { scope = s.scope, t = s.t, sig = s.sig }
end

-- Offers a section from Feed.lua ("file") or a relay ("relay:<sender>"). Returns "queued", "used" or why it was dropped.
function feed.offer(s, from)
  if not feed.available() then return "nokey" end
  if not valid(s) then return "invalid" end
  local relayed = from and from:sub(1, 6) == "relay:"
  local list = scopeGuids(s.scope)
  if list and (relayed or not list[guid()]) then return "scope" end
  local have = sections[s.name]
  if have and (have.t > s.t or (have.t == s.t and have.rev == s.rev)) then return "older" end
  if ns.toHex(ns.sha256(s.body)):sub(1, 16) ~= s.rev:lower() then return "rev" end
  for _, q in ipairs(queue) do
    if q.s.name == s.name and q.s.rev == s.rev and q.s.t == s.t then return "queued" end
  end
  local v = db().verified[vkey(s)]
  if v and v.scope == s.scope and v.t == s.t and v.sig == s.sig then
    store(s, from)
    changed()
    if ns.outbox then ns.outbox.refresh() end -- a relayed or cached section may answer a waiting link or sign-up
    return "used"
  end
  queue[#queue + 1] = { s = s, from = from, job = ns.ed25519Job(ns.fromHex(ns.sitePubKey), feed.message(s), ns.fromHex(s.sig)) }
  feed.pump()
  return "queued"
end

-- One slice of verification work; reschedules itself for the next frame while jobs remain.
local function slice()
  local q = queue[1]
  if not q then pumping = false return end
  local done, ok = q.job:step(ns.VERIFY_BUDGET)
  if done then
    table.remove(queue, 1)
    local have = sections[q.s.name]
    if ok and not (have and have.t > q.s.t) then
      store(q.s, q.from)
      changed()
      if ns.outbox then ns.outbox.refresh() end
    end
  end
  if queue[1] then C_Timer.After(0, slice) else pumping = false end
end
function feed.pump()
  if pumping or not queue[1] then return end
  pumping = true
  C_Timer.After(0, slice)
end
-- Tests and /reload-free checks: finish every queued verification now.
function feed.verifyNow()
  while queue[1] do
    local q = table.remove(queue, 1)
    local done, ok
    repeat done, ok = q.job:step(1e9) until done
    local have = sections[q.s.name]
    if ok and not (have and have.t > q.s.t) then store(q.s, q.from) end
  end
  pumping = false
  changed()
  if ns.outbox then ns.outbox.refresh() end
end
function feed.pending() return #queue end

-- Login and /reload: the cache first, then Feed.lua (SPEC 3.7.5).
function feed.load()
  loginAt = now()
  local d = db()
  d.feedCache = d.feedCache or { guild = {}, chars = {} }
  d.verified = d.verified or {}
  sections, parsed, queue, pumping = {}, {}, {}, false
  confirmed = {}
  if feed.available() then
    for name, s in pairs(d.feedCache.guild) do sections[name] = s end
    for name, s in pairs(d.feedCache.chars[guid()] or {}) do sections[name] = s end
  end
  local F = _G[ADDON .. "Feed"]
  feed.file = nil
  if type(F) == "table" and F.feed == 1 and type(F.sections) == "table" then
    local fetched = tonumber(F.fetched)
    feed.file = { fetched = fetched, kid = F.kid }
    if feed.available() and F.kid == feed.kid() then
      -- Evict cached guild and chars: sections omitted by a newer Feed.lua snapshot (A19: e.g. demoted officer, unlinked
      -- char, or a guild section like wishlists no longer served by the site). Keep any cached guild section whose own
      -- timestamp is newer than this file's `fetched` (e.g. received via relay after Feed.lua was written).
      local prevFetched = tonumber(d.feedCache.fileFetched) or 0
      local g = guid()
      if fetched and fetched >= prevFetched then
        local presentGuild, presentChars = {}, {}
        for _, s in ipairs(F.sections) do
          if type(s) == "table" and type(s.name) == "string" and type(s.scope) == "string" then
            if s.scope == "guild" then
              presentGuild[s.name] = true
            elseif g then
              local sg = scopeGuids(s.scope)
              if sg and sg[g] then presentChars[s.name] = true end
            end
          end
        end
        if type(d.feedCache.guild) == "table" then
          for name, s in pairs(d.feedCache.guild) do
            local st = type(s) == "table" and tonumber(s.t) or 0
            if not presentGuild[name] and st <= fetched then
              d.feedCache.guild[name] = nil
              if sections[name] and sections[name].scope == "guild" then sections[name] = nil end
            end
          end
        end
        if g and type(d.feedCache.chars[g]) == "table" then
          for name in pairs(d.feedCache.chars[g]) do
            if not presentChars[name] then
              d.feedCache.chars[g][name] = nil
              if sections[name] and scopeGuids(sections[name].scope) then sections[name] = nil end
            end
          end
        end
        d.feedCache.fileFetched = fetched
      end
      for _, s in ipairs(F.sections) do
        local r = feed.offer(s, "file")
        local have = type(s) == "table" and sections[s.name]
        -- Carried by the file and not older than what is held: the uploader confirmed it current when it fetched.
        if (r == "queued" or r == "used" or (r == "older" and have and have.t == s.t)) and type(s.name) == "string" then confirmed[s.name] = true end
      end
    end
  end
  changed()
  if ns.outbox then ns.outbox.refresh() end
end

function feed.section(name) return sections[name] end
function feed.sections() return sections end
function feed.get(name)
  local s = sections[name]
  if not s then return nil end
  local p = parsed[name]
  if p and p.rev == s.rev then return p.data end
  local data = ns.jsonDecode(s.body)
  if type(data) ~= "table" then return nil end
  parsed[name] = { rev = s.rev, data = data }
  return data
end

function feed.fetched() return feed.file and feed.file.fetched end
function feed.uploaderHere()
  local f = feed.fetched()
  return f ~= nil and (loginAt or now()) - f <= HERE_WINDOW
end
function feed.isOfficer() return sections.officer ~= nil end

-- When a section was last known current. A section's own `t` is when the site last CHANGED it (the site only re-signs a
-- section when its content changes, so a quiet one keeps an old `t`), while the uploader's `fetched` is when it last asked
-- the site and was told this was still the latest. A section carried by the Feed.lua read at login is current as of
-- `fetched`; a relayed or cached one is only as new as its own `t`.
function feed.asOf(name)
  local s = sections[name]
  if not s then return nil end
  local f = feed.fetched()
  if f and confirmed[name] and f > s.t then return f end
  return s.t
end

-- Newest "as of" time (the "Synced" line).
function feed.lastUpdate()
  local t
  for name in pairs(sections) do
    local a = feed.asOf(name)
    if not t or a > t then t = a end
  end
  return t
end
function feed.freshness(name)
  local s = sections[name]
  if not s then return "none" end
  local age = now() - feed.asOf(name)
  if age > AGING then return "stale", age end
  if age > FRESH or (feed.newerAnnounced and s.scope == "guild") then return "aging", age end
  return "fresh", age
end

-- Guild sections only (what a relay may pass on), the relay beacon's rev over them and their newest time.
function feed.guildSections()
  local out = {}
  for _, s in pairs(sections) do if s.scope == "guild" then out[#out + 1] = s end end
  table.sort(out, function(a, b) return a.name < b.name end)
  return out
end
function feed.combinedRev()
  local parts = {}
  for _, s in ipairs(feed.guildSections()) do parts[#parts + 1] = s.name .. "." .. s.rev end
  if #parts == 0 then return "0" end
  return ns.toHex(ns.sha256(table.concat(parts, ","))):sub(1, 8)
end
function feed.guildT()
  local t = 0
  for _, s in ipairs(feed.guildSections()) do if s.t > t then t = s.t end end
  return t
end

-- ---------- derived views for the window ----------
local function list(name, field)
  local b = feed.get(name)
  return (b and type(b[field]) == "table") and b[field] or {}
end
function feed.raids() return list("raids", "raids") end
function feed.raid(group)
  for _, r in ipairs(feed.raids()) do if r.group == group then return r end end
end
function feed.roster(group)
  for _, r in ipairs(list("rosters", "rosters")) do if r.group == group then return r.members or {} end end
  return {}
end
function feed.chars() return list("chars", "chars") end
function feed.linkedChar(g)
  for _, c in ipairs(feed.chars()) do if c.guid == g then return c end end
end
function feed.charByName(name)
  if type(name) ~= "string" then return nil end
  local n = name:match("^([^%-]+)") or name
  n = n:lower()
  for _, c in ipairs(feed.chars()) do if type(c.name) == "string" and c.name:lower() == n then return c end end
end
function feed.myChars()
  local me = feed.get("me")
  return (me and type(me.chars) == "table") and me.chars or {}
end
function feed.main()
  for _, c in ipairs(feed.myChars()) do if c.main then return c.guid end end
end
function feed.mySignup(group)
  local me = feed.get("me")
  for _, s in ipairs((me and me.signups) or {}) do if s.group == group then return s end end
end
function feed.receipt(id)
  for _, r in ipairs(list("receipts", "receipts")) do if r.id == id then return r end end
end
function feed.lootHistory() return list("loot", "loot") end
-- Public reason on a site loot history row (correction reason or master-loot override reason).
function feed.lootReason(r)
  if type(r) ~= "table" then return nil end
  if type(r.reason) == "string" and r.reason ~= "" then return r.reason end
end
-- Per-event raid roster from the officer feed section (Attendance ∪ loot winners, or Signup ∪ RaidGroupMember ∪ loot
-- winners when Attendance is absent). Returns { { guid, name, class }, ... } or nil.
function feed.raidRosterForEvent(eventId)
  if type(eventId) ~= "string" or eventId == "" then return nil end
  local o = feed.get("officer")
  if type(o) ~= "table" or type(o.raidRosters) ~= "table" then return nil end
  for _, entry in ipairs(o.raidRosters) do
    if type(entry) == "table" and entry.event == eventId and type(entry.members) == "table" then
      return entry.members
    end
  end
  return nil
end
-- Loot row note: visible to everyone when the guild `loot` feed carries `note` (locked phase, S3/C1),
-- otherwise officers see it from the `officer` section's `lootNotes`.
function feed.lootNote(r)
  if type(r) ~= "table" then return nil end
  if type(r.note) == "string" and r.note ~= "" then return r.note end
  local o = feed.get("officer")
  for _, n in ipairs((o and o.lootNotes) or {}) do
    if n.event == r.event and n.boss == r.boss and n.item == r.item and n.winner == r.winner and type(n.note) == "string" and n.note ~= "" then
      return n.note
    end
  end
end
function feed.officerNote(group, g)
  local o = feed.get("officer")
  for _, n in ipairs((o and o.notes) or {}) do if n.group == group and n.guid == g then return n.note end end
end
-- The soonest event of a raid that isn't cancelled and hasn't ended, as start, end, event id.
function feed.nextOccurrence(raid, at)
  at = at or now()
  local best
  for _, e in ipairs(raid.next or {}) do
    if not e.cancelled and (e["end"] or e.start or 0) > at and (not best or e.start < best.start) then best = e end
  end
  if best then return best.start, best["end"], best.event end
end
-- Upcoming raid nights across raids, soonest first: { { raid, start, end, event }, ... } (at most n).
function feed.upcoming(n, at)
  local out = {}
  for _, r in ipairs(feed.raids()) do
    local s, e, ev = feed.nextOccurrence(r, at)
    if s then out[#out + 1] = { raid = r, start = s, ["end"] = e, event = ev } end
  end
  table.sort(out, function(a, b) return a.start < b.start end)
  while n and #out > n do table.remove(out) end
  return out
end
-- Canonical instance names for scheduled-raid matching when the game client and the site use different forms.
local INSTANCE_ALIAS = {
  ["barrow deeps"] = "the barrow deeps",
  ["the barrow deeps"] = "the barrow deeps",
}
local function normInstance(name)
  if type(name) ~= "string" then return nil end
  local k = name:gsub("\226\128\153", "'"):lower()
  return INSTANCE_ALIAS[k] or k
end
-- The raid night a loot list belongs to (SPEC 3.6.3: [start - 1 h, end + 4 h]): raid, event id, occurrence.
-- When multiple raids overlap, prefer one matching the current instance and the player's roster membership.
-- opts (all optional) make the match strict, for "is this group a scheduled guild raid?":
--   instance: only a raid whose instance is instanceName (the name must be given);
--   member: only a raid the player is signed up for or is on the roster of (playerGuid).
function feed.raidAt(at, instanceName, playerGuid, opts)
  opts = opts or {}
  local inst = normInstance(instanceName)
  local bestRaid, bestEv, bestOcc, bestScore, bestDist
  for _, r in ipairs(feed.raids()) do
    for _, e in ipairs(r.next or {}) do
      if not e.cancelled and at >= (e.start or 0) - 3600 and at <= (e["end"] or 0) + 4 * 3600 then
        local score = 0
        local sameInstance = inst ~= nil and normInstance(r.instance) == inst
        if sameInstance then score = score + 2 end
        local onRoster = false
        if playerGuid then
          for _, m in ipairs(feed.roster(r.group)) do
            if m.guid == playerGuid then onRoster = true score = score + 1 break end
          end
        end
        local member = onRoster or feed.mySignup(r.group) ~= nil
        if (not opts.instance or sameInstance) and (not opts.member or member) then
          local dist = math.abs(at - (e.start or 0))
          if not bestRaid or score > bestScore or (score == bestScore and dist < bestDist) then
            bestRaid, bestEv, bestOcc, bestScore, bestDist = r, e.event, e, score, dist
          end
        end
      end
    end
  end
  return bestRaid, bestEv, bestOcc
end

ns.on("PLAYER_LOGIN", function() feed.load() end)
